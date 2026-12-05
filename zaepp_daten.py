"""ZÄPP-Fahrzeugdaten aus ivanto, ohne Fahrplanberechnung oder Gerätezugriff.

Eine Instanz unterhält einen MQTT-Empfänger im Hintergrund. Empfangszeiten sind
keine Messzeiten. Gespeicherte Broker-Nachrichten werden nicht als live gezeigt.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from positionsspeicher import (MAXIMALE_GESPEICHERTE_POSITION, Positionsspeicher,
                              empfangszeit_utc, prüfe_ziellinienempfang)
from fahrtziele import normalisiere_fahrtziel, normalisiere_linie, sortiere_fahrtziele, sortiere_ziellinien


KONFIGURATIONSADRESSE = "https://service.ivanto.de/srs/api/v1/mqtt/info/?" + urlencode({
    "tenant": "rbe", "bundleIdentifier": "de.ivanto.evag",
    "appVersion": "Android 15---9.0.2-100290",
})
STANDARD_TOPIC = "ivanto/prod/evag/vehiclelivedata/+"
VERALTET_NACH_SEKUNDEN = 60
SPEICHERDAUER_SEKUNDEN = 6 * 60 * 60
ANZEIGEZEITRÄUME = {
    60: "60 Sekunden", 120: "120 Sekunden", 300: "300 Sekunden",
    1800: "30 Minuten", 3600: "1 Stunde", 21600: "6 Stunden",
}
MAXIMALE_NUTZLAST = 64 * 1024
FAHRZEUGARTEN = {1: "Straßenbahn", 2: "U-Bahn", 5: "Bus"}
AUSLASTUNGSWERTE = frozenset({"EMPTY", "HALF", "FULL", "UNKNOWN"})
LIVE_WARTESCHLANGENGRENZE = 128
LIVE_HERZSCHLAG_SEKUNDEN = 15


class LiveAbonnement:
    """Begrenzter Browserpuffer; dieselbe Sperre schützt Bestand und Ereignisse."""

    def __init__(self, zeitraum: int, sperre):
        self.zeitraum = zeitraum
        self.warteschlange = deque()
        self.neuabgleich = False
        self.signal = threading.Condition(sperre)


class Nutzlastfehler(ValueError):
    """Ungültige oder nicht zum Topic passende Fahrzeugmeldung."""


class Anzeigezeitraumfehler(ValueError):
    """Nicht unterstützter oder mehrfach angegebener Anzeigezeitraum."""


def prüfe_anzeigezeitraum(zeitraum_sekunden: int) -> int:
    if type(zeitraum_sekunden) is not int or zeitraum_sekunden not in ANZEIGEZEITRÄUME:
        raise Anzeigezeitraumfehler(
            "Der Zeitraum muss einmalig als 60, 120, 300, 1800, 3600 oder 21600 Sekunden angegeben werden."
        )
    return zeitraum_sekunden


def positionshinweis(zeitraum_sekunden: int) -> str:
    dauer = ANZEIGEZEITRÄUME[prüfe_anzeigezeitraum(zeitraum_sekunden)]
    zeitraum = "der letzten Stunde" if zeitraum_sekunden == 3600 else f"der letzten {dauer}"
    return (
        f"Fahrzeugdaten aus ZÄPP. Angezeigt wird je Fahrzeug die letzte empfangene Position {zeitraum}. "
        "Ab 60 Sekunden gelten Positionen als veraltet. Die angegebene Zeit ist die Empfangszeit."
    )


def _utc_jetzt() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def normalisiere_auslastungen(werte) -> list[str]:
    """Erhält gemeldete Stufen und ihre Reihenfolge ohne erfundene Auslastung."""
    if not isinstance(werte, list) or not werte:
        return ["UNKNOWN"]
    return [wert if isinstance(wert, str) and wert in AUSLASTUNGSWERTE else "UNKNOWN"
            for wert in werte]


def _ohne_doppelte_schlüssel(paare):
    ergebnis = {}
    for schlüssel, wert in paare:
        if schlüssel in ergebnis:
            raise Nutzlastfehler("Die Nachricht enthält doppelte JSON-Schlüssel.")
        ergebnis[schlüssel] = wert
    return ergebnis


def _unzulässige_zahl(wert):
    raise Nutzlastfehler("Die Nachricht enthält eine nicht endliche Zahl.")


def _lade_json(nutzlast: bytes, *, größenlimit: int = MAXIMALE_NUTZLAST):
    if len(nutzlast) > größenlimit:
        raise Nutzlastfehler(f"Die Nachricht überschreitet {größenlimit // 1024} KiB.")
    try:
        daten = json.loads(nutzlast.decode("utf-8"),
                           object_pairs_hook=_ohne_doppelte_schlüssel,
                           parse_constant=_unzulässige_zahl)
        offen = [(daten, 0)]
        while offen:
            wert, tiefe = offen.pop()
            if tiefe > 32:
                raise Nutzlastfehler("Die JSON-Verschachtelung ist zu tief.")
            if isinstance(wert, str):
                wert.encode("utf-8")
            elif isinstance(wert, float) and not math.isfinite(wert):
                raise Nutzlastfehler("Die Nachricht enthält eine nicht endliche Zahl.")
            elif isinstance(wert, dict):
                offen.extend((eintrag, tiefe + 1) for eintrag in wert.keys())
                offen.extend((eintrag, tiefe + 1) for eintrag in wert.values())
            elif isinstance(wert, list):
                offen.extend((eintrag, tiefe + 1) for eintrag in wert)
        return daten
    except (UnicodeError, ValueError, RecursionError) as fehler:
        raise Nutzlastfehler("Die Nachricht enthält kein gültiges, begrenztes UTF-8-JSON.") from fehler


def prüfe_nutzlast(nutzlast: bytes, topic: str, topicfilter: str = STANDARD_TOPIC) -> dict | None:
    """Prüft echte ZÄPP-Felder einschließlich Übereinstimmung von Topic und ID."""
    if not isinstance(nutzlast, bytes) or len(nutzlast) > MAXIMALE_NUTZLAST:
        raise Nutzlastfehler("Die Nachricht fehlt oder überschreitet 64 KiB.")
    if nutzlast.strip() in (b"", b"processed", b'"processed"'):
        return None
    daten = _lade_json(nutzlast)
    if not isinstance(daten, dict):
        raise Nutzlastfehler("Eine Fahrzeugmeldung muss ein JSON-Objekt sein.")
    kennung = daten.get("vehicleId")
    if type(kennung) is not int or not 0 <= kennung <= 2**63 - 1:
        raise Nutzlastfehler("Die Fahrzeug-ID muss eine nichtnegative 64-Bit-Ganzzahl sein.")
    if topic != topicfilter[:-1] + str(kennung):
        raise Nutzlastfehler("Topic und Fahrzeug-ID stimmen nicht überein.")
    if type(daten.get("offline", False)) is not bool:
        raise Nutzlastfehler("offline muss ein boolescher Wert sein.")
    for feld, grenze in (("latitude", 90), ("longitude", 180)):
        if daten.get("offline", False) and feld not in daten:
            continue
        wert = daten.get(feld)
        if type(wert) not in (float, int) or not -grenze <= wert <= grenze or not math.isfinite(wert):
            raise Nutzlastfehler("Die Fahrzeugposition ist ungültig.")
    for feld in ("line", "lineId", "direction", "encodedPath"):
        if feld in daten and (not isinstance(daten[feld], str) or len(daten[feld]) > 32768):
            raise Nutzlastfehler("Ein Textfeld der Fahrzeugmeldung ist ungültig.")
    if "category" in daten and type(daten["category"]) is not int:
        raise Nutzlastfehler("Die Fahrzeugkategorie muss eine Ganzzahl sein.")
    if daten.get("delay") is not None and type(daten["delay"]) is not int:
        raise Nutzlastfehler("Die Verspätung muss eine ganze Sekundenzahl sein.")
    return daten


def lade_konfiguration() -> dict:
    """Lädt die veröffentlichte Brokerkonfiguration mit begrenzter Wartezeit."""
    anfrage = Request(KONFIGURATIONSADRESSE, headers={"Accept": "application/json"})
    with urlopen(anfrage, timeout=10) as antwort:
        daten = _lade_json(antwort.read(MAXIMALE_NUTZLAST + 1))
    if not isinstance(daten, dict):
        raise ValueError("Die Brokerkonfiguration muss ein JSON-Objekt sein.")
    adresse = daten.get("mqttBrokerUrl")
    topic = daten.get("mqttHeagLivedataTopic")
    if not isinstance(adresse, str) or not isinstance(topic, str):
        raise ValueError("Brokeradresse oder Fahrzeugtopic fehlt.")
    teile = urlsplit(adresse)
    if (teile.scheme not in ("tcp", "mqtt", "ssl", "mqtts") or not teile.hostname
            or teile.username is not None or teile.password is not None
            or teile.path not in ("", "/") or teile.query or teile.fragment):
        raise ValueError("Die Brokeradresse ist keine zulässige MQTT-Adresse.")
    if (not topic.endswith("/+") or topic.count("+") != 1 or "#" in topic
            or "\x00" in topic or len(topic) > 1024):
        raise ValueError("Der Fahrzeugtopic muss genau eine Fahrzeug-ID am Ende zulassen.")
    tls = teile.scheme in ("ssl", "mqtts")
    port = teile.port or (8883 if tls else 1883)
    if not 1 <= port <= 65535:
        raise ValueError("Der MQTT-Port ist ungültig.")
    return {"host": teile.hostname, "port": port, "tls": tls, "topic": topic}


class ZaeppDienst:
    """Threadgeschützter Cache mit einem Empfänger; lädt keine GTFS-Daten."""

    def __init__(self, stadt_filter, *, automatisch_starten: bool = True, speicher_pfad=None):
        self.stadt_filter = stadt_filter
        self.automatisch_starten = automatisch_starten
        self._sperre = threading.RLock()
        self._ende = threading.Event()
        self._thread = None
        self._client = None
        self._ausfallpositionen = {}
        self._letzter_liveempfang = None
        self._fahrzeuge = {}
        self._fahrtziele = {}
        self._fahrtziel_empfang = {}
        self._ungesicherte_fahrtziele = {}
        self._zielspeicher_geladen = False
        self._zielspeicher_erwartet = speicher_pfad is not None
        self._fahrtziellinien = {}
        self._ziellinien_empfang = {}
        self._ungesicherte_fahrtziellinien = {}
        self._ziellinien_geladen = False
        self._topic = STANDARD_TOPIC
        self._verbunden = False
        self._abonniert = False
        self._abonnement_id = None
        self._verbindungsgeneration = 0
        self._altstände = 0
        self._ungültige = 0
        self._letzte_aktualisierung = None
        self._fehler = ""
        self._speicher = None
        self._speicherfehler = ""
        self._live_abonnements = set()
        if speicher_pfad is not None:
            try:
                self._speicher = Positionsspeicher(speicher_pfad)
            except (OSError, ValueError, sqlite3.Error) as fehler:
                self._melde_speicherfehler(fehler)
            if self._speicher is not None:
                # Ein gestörter Zielabruf darf vorhandene Fahrzeugpositionen
                # nicht am Wiederherstellen hindern; Ziele später erneut einlesen.
                for laden in (self._lade_ausfallpositionen, self._lade_zielspeicher, self._lade_ziellinien,
                              self._lade_positionsspeicher, self._sichere_fahrtziele,
                              self._sichere_ziellinien):
                    try:
                        laden()
                    except (OSError, ValueError, sqlite3.Error) as fehler:
                        self._melde_speicherfehler(fehler)

    def _melde_speicherfehler(self, fehler) -> None:
        self._speicherfehler = f"Der dauerhafte Fahrzeugspeicher ist gestört: {fehler}"

    def _prüfe_gespeicherte_position(self, fahrzeug: dict, jetzt: datetime) -> tuple[dict, float]:
        """Vertraut auch lokalen Daten erst nach erneuter Schema- und Stadtprüfung."""
        if not isinstance(fahrzeug, dict):
            raise ValueError("Die gespeicherte Fahrzeugposition ist kein Objekt.")
        kennung = fahrzeug.get("fahrzeug_id")
        if (not isinstance(kennung, str) or not kennung.isascii() or not kennung.isdigit()
                or len(kennung) > 19 or str(int(kennung)) != kennung
                or not 0 <= int(kennung) <= 2**63 - 1
                or fahrzeug.get("id") != "ivanto:rbe:" + kennung
                or fahrzeug.get("quelle") != "zaepp"
                or fahrzeug.get("broker_altstand") is not False):
            raise ValueError("Die gespeicherte Fahrzeugkennung oder Quelle ist ungültig.")
        alter = (jetzt - empfangszeit_utc(fahrzeug.get("empfangen_um"))).total_seconds()
        if not 0 <= alter < SPEICHERDAUER_SEKUNDEN:
            raise ValueError("Die gespeicherte Fahrzeugposition liegt außerhalb der Speicherfrist.")
        for feld, grenze in (("lat", 90), ("lon", 180)):
            wert = fahrzeug.get(feld)
            if type(wert) not in (float, int) or not math.isfinite(wert) or not -grenze <= wert <= grenze:
                raise ValueError("Die gespeicherten Koordinaten sind ungültig.")
        if not self.stadt_filter.enthaelt(fahrzeug["lat"], fahrzeug["lon"]):
            raise ValueError("Die gespeicherte Position liegt außerhalb des Stadtgebiets.")
        for feld in ("linie", "ziel"):
            if not isinstance(fahrzeug.get(feld), str) or len(fahrzeug[feld]) > 32768:
                raise ValueError("Die gespeicherte Linie oder das Ziel ist ungültig.")
        for feld in ("linien_id", "encoded_path"):
            if fahrzeug.get(feld) is not None and (not isinstance(fahrzeug[feld], str)
                                                 or len(fahrzeug[feld]) > 32768):
                raise ValueError("Ein gespeichertes Textfeld ist ungültig.")
        if (not isinstance(fahrzeug.get("verkehrsmittel"), str)
                or fahrzeug["verkehrsmittel"] not in {*FAHRZEUGARTEN.values(), "Unbekannt"}):
            raise ValueError("Das gespeicherte Verkehrsmittel ist ungültig.")
        if fahrzeug.get("verspaetung_s") is not None and type(fahrzeug["verspaetung_s"]) is not int:
            raise ValueError("Die gespeicherte Verspätung ist ungültig.")
        position = {feld: fahrzeug.get(feld) for feld in (
            "id", "fahrzeug_id", "linie", "linien_id", "ziel", "lat", "lon", "verkehrsmittel",
            "quelle", "empfangen_um", "verspaetung_s", "encoded_path",
        )}
        position.update({"genauigkeit": "unbekannt", "aktualisiert_um": fahrzeug["empfangen_um"],
                         "messzeit": None, "broker_altstand": False, "kursnummer": None,
                         "trip_id": None, "richtung": None,
                         "auslastungen": normalisiere_auslastungen(fahrzeug.get("auslastungen"))})
        return position, alter

    def _lade_positionsspeicher(self) -> None:
        jetzt = empfangszeit_utc(_utc_jetzt())
        monotone_zeit = time.monotonic()
        ungültige = []
        for kennung, nutzlast, archiviert in self._speicher.lade(jetzt):
            try:
                if not isinstance(nutzlast, str):
                    raise ValueError("Die gespeicherte Fahrzeugmeldung ist kein Text.")
                daten = _lade_json(nutzlast.encode(), größenlimit=MAXIMALE_GESPEICHERTE_POSITION)
                fahrzeug, alter = self._prüfe_gespeicherte_position(daten, jetzt)
                if kennung != fahrzeug["fahrzeug_id"]:
                    raise ValueError("Die gespeicherten Fahrzeugkennungen widersprechen sich.")
            except (ValueError, TypeError, UnicodeError, OverflowError):
                ungültige.append(kennung)
                self._ungültige += 1
                continue
            self._fahrzeuge[kennung] = (fahrzeug, monotone_zeit - alter, -1, archiviert)
            self._merke_fahrtziel(fahrzeug.get("ziel"), fahrzeug["empfangen_um"])
            self._merke_ziellinie(fahrzeug.get("ziel"), fahrzeug.get("linie"), fahrzeug["empfangen_um"])
        if ungültige:
            self._speicher.entferne(ungültige)

    def übernehme_positionen(self, fahrzeuge: list[dict]) -> int:
        """Übernimmt einen echten API-Snapshot ohne neue Empfangszeit oder Live-Status."""
        with self._sperre:
            jetzt = empfangszeit_utc(_utc_jetzt())
            monotone_zeit = time.monotonic()
            übernommen = 0
            for eintrag in fahrzeuge:
                try:
                    fahrzeug, alter = self._prüfe_gespeicherte_position(eintrag, jetzt)
                    archiviert = eintrag.get("archiviert", False)
                    if type(archiviert) is not bool:
                        raise ValueError("Die Archivmarkierung ist ungültig.")
                except (ValueError, TypeError, OverflowError):
                    self._ungültige += 1
                    continue
                kennung = fahrzeug["fahrzeug_id"]
                vorher = self._fahrzeuge.get(kennung)
                empfang = monotone_zeit - alter
                if vorher and vorher[1] >= empfang:
                    continue
                self._fahrzeuge[kennung] = (fahrzeug, empfang, -1, archiviert)
                self._speichere_position(fahrzeug, archiviert)
                self._veröffentliche_fahrzeug(kennung)
                übernommen += 1
            return übernommen

    def _speichere_position(self, fahrzeug, archiviert=False) -> None:
        ziel = self._merke_fahrtziel(fahrzeug.get("ziel"), fahrzeug["empfangen_um"])
        zuordnung = self._merke_ziellinie(ziel, fahrzeug.get("linie"), fahrzeug["empfangen_um"])
        if self._speicher is not None:
            try:
                self._speicher.speichere(fahrzeug, archiviert=archiviert)
                offenes_ziel = self._ungesicherte_fahrtziele.get(ziel.casefold())
                if offenes_ziel is not None and (offenes_ziel[1] is None
                        or offenes_ziel[1] >= empfangszeit_utc(fahrzeug["empfangen_um"]).timestamp()):
                    self._ungesicherte_fahrtziele.pop(ziel.casefold(), None)
                offen = self._ungesicherte_fahrtziellinien.get(zuordnung)
                if offen is not None and (offen[2] is None
                        or offen[2] <= empfangszeit_utc(fahrzeug["empfangen_um"]).timestamp()):
                    self._ungesicherte_fahrtziellinien.pop(zuordnung, None)
                self._sichere_fahrtziele()
                self._sichere_ziellinien()
            except (OSError, ValueError, sqlite3.Error) as fehler:
                self._melde_speicherfehler(fehler)
            else:
                self._speicherfehler = ""

    def _merke_fahrtziel(self, wert, empfangen_um=None) -> str:
        ziel = normalisiere_fahrtziel(wert)
        if ziel:
            kennung = ziel.casefold()
            empfang = empfangszeit_utc(empfangen_um).timestamp() if empfangen_um is not None else None
            bisher = self._fahrtziel_empfang.get(kennung)
            if (kennung not in self._fahrtziel_empfang
                    or (bisher is not None and empfang is not None and empfang < bisher)):
                self._fahrtziele.setdefault(kennung, ziel)
                self._fahrtziel_empfang[kennung] = empfang
                self._ungesicherte_fahrtziele[kennung] = (self._fahrtziele[kennung], empfang)
        return ziel

    def _sichere_fahrtziele(self) -> None:
        if self._speicher is not None and self._ungesicherte_fahrtziele:
            self._speicher.speichere_fahrtziele(self._ungesicherte_fahrtziele.values())
            self._ungesicherte_fahrtziele.clear()

    def _lade_zielspeicher(self) -> None:
        if self._speicher is None or self._zielspeicher_geladen:
            return
        for wert, gespeichert in self._speicher.lade_fahrtziele(mit_empfang=True):
            ziel = normalisiere_fahrtziel(wert)
            if ziel:
                kennung = ziel.casefold()
                self._fahrtziele[kennung] = ziel
                offen = self._ungesicherte_fahrtziele.get(kennung)
                if (gespeichert is not None and offen is not None
                        and offen[1] is not None and offen[1] < gespeichert):
                    self._fahrtziel_empfang[kennung] = offen[1]
                    self._ungesicherte_fahrtziele[kennung] = (ziel, offen[1])
                else:
                    # NULL kennzeichnet einen Altbestand, auch wenn während eines
                    # Lesefehlers zwischenzeitlich eine Meldung eingegangen ist.
                    self._fahrtziel_empfang[kennung] = gespeichert
                    self._ungesicherte_fahrtziele.pop(kennung, None)
        self._zielspeicher_geladen = True

    def _merke_ziellinie(self, zielwert, linienwert, empfangen_um=None) -> tuple[str, str] | None:
        ziel = normalisiere_fahrtziel(zielwert)
        linie = normalisiere_linie(linienwert)
        if not ziel or not linie:
            return None
        empfang = empfangszeit_utc(empfangen_um).timestamp() if empfangen_um is not None else None
        schlüssel = ziel.casefold(), linie.casefold()
        linien = self._fahrtziellinien.setdefault(schlüssel[0], {})
        bisher = self._ziellinien_empfang.get(schlüssel)
        if schlüssel[1] not in linien or (empfang is not None and (bisher is None or empfang > bisher)):
            linien.setdefault(schlüssel[1], linie)
            self._ziellinien_empfang[schlüssel] = empfang
            self._ungesicherte_fahrtziellinien[schlüssel] = (ziel, linien[schlüssel[1]], empfang)
        return schlüssel

    def _sichere_ziellinien(self) -> None:
        if self._speicher is not None and self._ungesicherte_fahrtziellinien:
            # Ein gescheiterter Zielschreibvorgang darf durch den nachfolgenden
            # Linienabgleich keinen vermeintlichen Altbestand ohne Erstzeit erzeugen.
            sicherbar = {schlüssel: zuordnung for schlüssel, zuordnung in self._ungesicherte_fahrtziellinien.items()
                         if schlüssel[0] not in self._ungesicherte_fahrtziele}
            if sicherbar:
                self._speicher.speichere_fahrtziellinien(sicherbar.values())
                for schlüssel in sicherbar:
                    self._ungesicherte_fahrtziellinien.pop(schlüssel, None)

    def _lade_ziellinien(self) -> None:
        if self._speicher is None or self._ziellinien_geladen:
            return
        for zielwert, linienwert, gespeichert in self._speicher.lade_fahrtziellinien():
            ziel = normalisiere_fahrtziel(zielwert)
            linie = normalisiere_linie(linienwert)
            if ziel and linie:
                gespeichert = prüfe_ziellinienempfang(gespeichert)
                zielkennung, linienkennung = ziel.casefold(), linie.casefold()
                schlüssel = zielkennung, linienkennung
                self._fahrtziele[zielkennung] = ziel
                self._fahrtziellinien.setdefault(zielkennung, {})[linienkennung] = linie
                bisher = self._ziellinien_empfang.get(schlüssel)
                if gespeichert is not None and (bisher is None or gespeichert > bisher):
                    self._ziellinien_empfang[schlüssel] = gespeichert
                else:
                    self._ziellinien_empfang.setdefault(schlüssel, None)
                offen = self._ungesicherte_fahrtziellinien.get(schlüssel)
                if offen is not None and (offen[2] is None
                        or (gespeichert is not None and gespeichert >= offen[2])):
                    self._ungesicherte_fahrtziellinien.pop(schlüssel, None)
        self._ziellinien_geladen = True

    def lade_fahrtziele(self) -> dict:
        """Die dauerhafte Sammlung ist unabhängig von Positionen und deren Ablauf."""
        if self.automatisch_starten:
            self.starte()
        with self._sperre:
            for zugriff in (self._lade_zielspeicher, self._lade_ziellinien,
                            self._sichere_fahrtziele, self._sichere_ziellinien):
                try:
                    zugriff()
                except (OSError, ValueError, sqlite3.Error) as fehler:
                    self._melde_speicherfehler(fehler)
            ziele = sortiere_fahrtziele(self._fahrtziele.values())
            linien_je_ziel = {}
            for ziel in ziele:
                linien = sortiere_ziellinien(self._fahrtziellinien.get(ziel.casefold(), {}).values())
                # Stabile Sortierung: neuester Empfang zuerst, unbekannte Zeiten zuletzt.
                # Bei gleicher Zeit bleibt die natürliche Reihenfolge der Linien erhalten.
                linien.sort(key=lambda linie: (
                    self._ziellinien_empfang.get((ziel.casefold(), linie.casefold()))
                    if self._ziellinien_empfang.get((ziel.casefold(), linie.casefold())) is not None
                    else float("-inf")), reverse=True)
                linien_je_ziel[ziel] = linien
            return {"ziele": ziele,
                    "erster_empfang_je_ziel": {ziel: (
                        datetime.fromtimestamp(empfang, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
                        if (not self._zielspeicher_erwartet or self._zielspeicher_geladen)
                        and (empfang := self._fahrtziel_empfang.get(ziel.casefold())) is not None else None)
                        for ziel in ziele},
                    "linien_je_ziel": linien_je_ziel,
                    "letzter_empfang_je_ziellinie": {ziel: {
                        linie: (datetime.fromtimestamp(empfang, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
                                if (empfang := self._ziellinien_empfang.get((ziel.casefold(), linie.casefold()))) is not None else None)
                        for linie in linien_je_ziel[ziel]}
                        for ziel in ziele},
                    "dauerhaft": self._speicher is not None,
                    "status": self._status_unter_sperre(SPEICHERDAUER_SEKUNDEN, time.monotonic())}

    def starte(self) -> None:
        """Startet höchstens einen Thread; wartet nie auf HTTP oder MQTT."""
        with self._sperre:
            if self._ende.is_set() or (self._thread and self._thread.is_alive()):
                return
            self._thread = threading.Thread(target=self._empfange, name="ZÄPP-Empfänger", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._ende.set()
        with self._sperre:
            client = self._client
            thread = self._thread
            self._verbunden = self._abonniert = False
            for abonnement in self._live_abonnements:
                abonnement.signal.notify()
        if client is not None:
            self._trenne_client(client)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=12)
        with self._sperre:
            if self._speicher is not None and (thread is None or not thread.is_alive()):
                self._speicher.schließe()
                self._speicher = None

    def _bereinige_fahrzeuge(self, jetzt: float) -> None:
        """Wird unter der Sperre aufgerufen; kurze Abfragen kürzen den Speicher nicht."""
        abgelaufene = [kennung for kennung, eintrag in self._fahrzeuge.items()
                      if jetzt - eintrag[1] >= SPEICHERDAUER_SEKUNDEN]
        for kennung in abgelaufene:
            del self._fahrzeuge[kennung]
        if abgelaufene and self._speicher is not None:
            try:
                self._speicher.entferne(abgelaufene)
            except (OSError, sqlite3.Error) as fehler:
                self._melde_speicherfehler(fehler)

    def lade(self, zeitraum_sekunden: int = VERALTET_NACH_SEKUNDEN) -> dict:
        prüfe_anzeigezeitraum(zeitraum_sekunden)
        if self.automatisch_starten:
            self.starte()
        with self._sperre:
            return self._lade_unter_sperre(zeitraum_sekunden)

    def _position_im_zeitraum(self, eintrag, zeitraum: int, jetzt: float) -> dict | None:
        if eintrag is None:
            return None
        fahrzeug, empfang, generation, archiviert = eintrag
        alter = jetzt - empfang
        if alter >= zeitraum or (archiviert and zeitraum == VERALTET_NACH_SEKUNDEN):
            return None
        kopie = dict(fahrzeug)
        kopie["auslastungen"] = list(fahrzeug["auslastungen"])
        kopie["archiviert"] = archiviert
        kopie["status"] = ("aktuell" if alter < VERALTET_NACH_SEKUNDEN
                            and self._verbunden and self._abonniert
                            and generation == self._verbindungsgeneration
                            and not archiviert else "veraltet")
        return kopie

    def _status_unter_sperre(self, zeitraum: int, jetzt: float, anzahl=None) -> dict:
        if anzahl is None:
            anzahl = sum(jetzt - empfang < zeitraum
                         and not (archiviert and zeitraum == VERALTET_NACH_SEKUNDEN)
                         for _, empfang, _, archiviert in self._fahrzeuge.values())
        return {
            "quelle": "ZÄPP / ivanto", "verbunden": self._verbunden, "abonniert": self._abonniert,
            "anzahl_fahrzeuge": anzahl, "anzahl_altstaende": self._altstände,
            "ausfallanzeige": self._ausfall_aktiv(),
            "anzahl_ungueltige_meldungen": self._ungültige,
            "letzte_aktualisierung": self._letzte_aktualisierung, "serverzeit": _utc_jetzt(),
            "fehler": self._fehler, "hinweis": positionshinweis(zeitraum),
            "speicherfehler": self._speicherfehler, "stadtfilter": self.stadt_filter.quelle,
            "veraltet_nach_sekunden": VERALTET_NACH_SEKUNDEN,
            "anzeigezeitraum_sekunden": zeitraum, "speicherdauer_sekunden": SPEICHERDAUER_SEKUNDEN,
        }

    def _lade_unter_sperre(self, zeitraum: int) -> dict:
        jetzt = time.monotonic()
        self._bereinige_fahrzeuge(jetzt)
        fahrzeuge = [position for eintrag in self._fahrzeuge.values()
                     if (position := self._position_im_zeitraum(eintrag, zeitraum, jetzt)) is not None]
        fahrzeuge.sort(key=lambda eintrag: (eintrag["linie"], eintrag["id"]))
        linien = [{"linie": linie, "verkehrsmittel": art} for linie, art in sorted({
            (eintrag["linie"], eintrag["verkehrsmittel"]) for eintrag in fahrzeuge if eintrag["linie"]
        })]
        return {"fahrzeuge": fahrzeuge, "linien": linien,
                "status": self._status_unter_sperre(zeitraum, jetzt, len(fahrzeuge))}

    def _stelle_ereignis_bereit(self, abonnement: LiveAbonnement, art: str, daten: dict) -> None:
        """Wartet niemals auf einen Browser; langsame Leser bekommen einen neuen Bestand."""
        if not abonnement.neuabgleich:
            if len(abonnement.warteschlange) >= LIVE_WARTESCHLANGENGRENZE:
                abonnement.warteschlange.clear()
                abonnement.neuabgleich = True
            else:
                abonnement.warteschlange.append((art, daten))
        abonnement.signal.notify()

    def _veröffentliche_fahrzeug(self, kennung: str) -> None:
        jetzt = time.monotonic()
        daten_je_zeitraum = {}
        for abonnement in self._live_abonnements:
            zeitraum = abonnement.zeitraum
            if zeitraum not in daten_je_zeitraum:
                daten_je_zeitraum[zeitraum] = {
                    "id": "ivanto:rbe:" + kennung,
                    "fahrzeug": self._position_im_zeitraum(self._fahrzeuge.get(kennung), zeitraum, jetzt),
                    "status": self._status_unter_sperre(zeitraum, jetzt),
                }
            self._stelle_ereignis_bereit(abonnement, "fahrzeug", daten_je_zeitraum[zeitraum])

    def _veröffentliche_status(self, *, mit_bestand: bool = False) -> None:
        jetzt = time.monotonic()
        daten_je_zeitraum = {}
        for abonnement in self._live_abonnements:
            zeitraum = abonnement.zeitraum
            if zeitraum not in daten_je_zeitraum:
                daten_je_zeitraum[zeitraum] = (self._lade_unter_sperre(zeitraum) if mit_bestand
                                             else {"status": self._status_unter_sperre(zeitraum, jetzt)})
            daten = daten_je_zeitraum[zeitraum]
            self._stelle_ereignis_bereit(abonnement, "status", {"status": daten["status"]})
            if mit_bestand:
                # Verbindungswechsel ändern auch den Live-Status schon angezeigter Fahrzeuge.
                self._stelle_ereignis_bereit(abonnement, "bestand", daten)

    def live_ereignisse(self, zeitraum_sekunden: int = VERALTET_NACH_SEKUNDEN):
        """Liefert Änderungen ohne Polling; ein Browser besitzt keinen eigenen MQTT-Empfänger."""
        prüfe_anzeigezeitraum(zeitraum_sekunden)
        if self.automatisch_starten:
            self.starte()
        abonnement = LiveAbonnement(zeitraum_sekunden, self._sperre)
        with self._sperre:
            # Zwischen Erfassung und Anmeldung darf keine Fahrzeugmeldung verloren gehen.
            bestand = self._lade_unter_sperre(zeitraum_sekunden)
            self._live_abonnements.add(abonnement)
        try:
            yield "bestand", bestand
            while True:
                with self._sperre:
                    if (not abonnement.neuabgleich and not abonnement.warteschlange
                            and not self._ende.is_set()):
                        abonnement.signal.wait(timeout=LIVE_HERZSCHLAG_SEKUNDEN)
                    if self._ende.is_set():
                        return
                    if abonnement.neuabgleich:
                        # Unter derselben Sperre neu lesen und alte Ereignisse verwerfen.
                        # Spätere Meldungen folgen garantiert erst auf diesen Bestand.
                        ereignis = ("bestand", self._lade_unter_sperre(zeitraum_sekunden))
                        abonnement.warteschlange.clear()
                        abonnement.neuabgleich = False
                    elif abonnement.warteschlange:
                        ereignis = abonnement.warteschlange.popleft()
                    else:
                        ereignis = ("status", {"status": self._status_unter_sperre(
                            zeitraum_sekunden, time.monotonic())})
                # Die Dienstsperre ist während JSON-Ausgabe und Netzübertragung frei.
                yield ereignis
        finally:
            with self._sperre:
                self._live_abonnements.discard(abonnement)

    def _lade_ausfallpositionen(self):
        for kennung, meldung, empfang in self._speicher.lade_ausfallpositionen():
            try:
                daten = prüfe_nutzlast(meldung, STANDARD_TOPIC[:-1] + kennung)
                if empfang is not None:
                    empfangszeit_utc(empfang)
                if daten and not daten.get("offline") and self.stadt_filter.enthaelt(
                        daten["latitude"], daten["longitude"]):
                    self._ausfallpositionen[kennung] = (daten, empfang)
            except (ValueError, TypeError, OverflowError):
                continue

    def _merke_ausfallposition(self, daten, meldung, empfang):
        kennung = str(daten["vehicleId"])
        bisher = self._ausfallpositionen.get(kennung)
        if daten.get("offline") or not self.stadt_filter.enthaelt(daten["latitude"], daten["longitude"]):
            if bisher is None:
                return
            del self._ausfallpositionen[kennung]
            meldung = None
        else:
            if empfang is None and bisher and bisher[0] == daten:
                return
            self._ausfallpositionen[kennung] = (daten, empfang)
        if self._speicher is not None:
            try:
                self._speicher.merke_ausfallposition(kennung, meldung, empfang)
            except (OSError, sqlite3.Error) as fehler:
                self._melde_speicherfehler(fehler)

    def lade_ausfallanzeige(self):
        with self._sperre:
            if not self._ausfall_aktiv():
                return []
            return [{"id": "ivanto:rbe:" + kennung, "linie": daten.get("line", ""),
                     "ziel": daten.get("direction", ""), "lat": daten["latitude"], "lon": daten["longitude"],
                     "verkehrsmittel": FAHRZEUGARTEN.get(daten.get("category"), "Unbekannt"),
                     "auslastungen": [], "quelle": "zaepp", "status": "veraltet",
                     "ausfallposition": True, "empfangen_um": empfang}
                    for kennung, (daten, empfang) in self._ausfallpositionen.items()]

    def _ausfall_aktiv(self):
        return (not self._verbunden or not self._abonniert or self._letzter_liveempfang is None
                or time.monotonic() - self._letzter_liveempfang >= VERALTET_NACH_SEKUNDEN)

    def verarbeite_nachricht(self, topic: str, nutzlast: bytes, *, retained: bool = False) -> None:
        """Verarbeitet Empfang oder eine Testaufzeichnung ohne Netzverbindung."""
        try:
            daten = prüfe_nutzlast(nutzlast, topic, self._topic)
        except (Nutzlastfehler, OverflowError):
            with self._sperre:
                self._ungültige += 1
            return
        if daten is None:
            return
        with self._sperre:
            if retained:
                self._merke_ausfallposition(daten, nutzlast, None)
                self._altstände += 1
                return
            jetzt = time.monotonic()
            self._bereinige_fahrzeuge(jetzt)
            zeit = _utc_jetzt()
            self._letzter_liveempfang = jetzt
            self._merke_ausfallposition(daten, nutzlast, zeit)
            self._letzte_aktualisierung = zeit
            kennung = str(daten["vehicleId"])
            if daten.get("offline", False) or not self.stadt_filter.enthaelt(daten["latitude"], daten["longitude"]):
                vorher = self._fahrzeuge.get(kennung)
                if vorher and not vorher[3]:
                    fahrzeug, empfang, generation, _ = vorher
                    self._fahrzeuge[kennung] = (fahrzeug, empfang, generation, True)
                    self._speichere_position(fahrzeug, True)
                    self._veröffentliche_fahrzeug(kennung)
                return
            fahrzeug = {
                "id": "ivanto:rbe:" + kennung, "fahrzeug_id": kennung,
                "linie": daten.get("line", ""), "linien_id": daten.get("lineId"),
                "ziel": daten.get("direction", ""), "lat": daten["latitude"], "lon": daten["longitude"],
                "verkehrsmittel": FAHRZEUGARTEN.get(daten.get("category"), "Unbekannt"),
                "quelle": "zaepp", "genauigkeit": "unbekannt", "empfangen_um": zeit,
                "aktualisiert_um": zeit, "messzeit": None, "broker_altstand": False,
                "kursnummer": None, "trip_id": None, "richtung": None,
                "verspaetung_s": daten.get("delay"), "encoded_path": daten.get("encodedPath"),
                "auslastungen": normalisiere_auslastungen(daten.get("fillLevels")),
            }
            self._fahrzeuge[kennung] = (fahrzeug, jetzt, self._verbindungsgeneration, False)
            self._speichere_position(fahrzeug)
            self._veröffentliche_fahrzeug(kennung)

    def _bei_verbindung(self, client, nutzerdaten, flags, grund, eigenschaften):
        with self._sperre:
            if grund.is_failure:
                self._fehler = f"MQTT-Verbindung abgelehnt: {grund}"
                self._verbunden = self._abonniert = False
                self._veröffentliche_status(mit_bestand=True)
                client.disconnect()
                return
            self._verbindungsgeneration += 1
            self._verbunden = True
            self._abonniert = False
            ergebnis, kennung = client.subscribe(self._topic, qos=2)
            if int(ergebnis) != 0:
                self._fehler = "Das Fahrzeugabonnement konnte nicht gesendet werden."
                client.disconnect()
            else:
                self._abonnement_id = kennung
            self._veröffentliche_status(mit_bestand=True)

    def _bei_abonnement(self, client, nutzerdaten, kennung, gründe, eigenschaften):
        with self._sperre:
            if kennung != self._abonnement_id or len(gründe) != 1 or any(grund.is_failure for grund in gründe):
                self._fehler = "Das Fahrzeugabonnement wurde nicht bestätigt."
                self._abonniert = False
                self._veröffentliche_status(mit_bestand=True)
                client.disconnect()
                return
            self._abonniert = True
            self._fehler = ""
            self._veröffentliche_status(mit_bestand=True)

    def _bei_trennung(self, client, nutzerdaten, flags, grund, eigenschaften):
        with self._sperre:
            self._verbunden = self._abonniert = False
            if not self._ende.is_set():
                self._fehler = "Die Verbindung zum Fahrzeugdienst wurde unterbrochen."
            self._veröffentliche_status(mit_bestand=True)

    def _bei_nachricht(self, client, nutzerdaten, nachricht):
        self.verarbeite_nachricht(nachricht.topic, nachricht.payload, retained=bool(nachricht.retain))

    def _trenne_client(self, client) -> None:
        try:
            client.disconnect()
        except Exception as fehler:
            with self._sperre:
                self._fehler = f"Die MQTT-Verbindung konnte nicht regulär beendet werden: {fehler}"

    def _empfange(self) -> None:
        wartezeit = 1
        while not self._ende.is_set():
            client = None
            try:
                import paho.mqtt.client as mqtt

                konfiguration = lade_konfiguration()
                if self._ende.is_set():
                    break
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                     client_id="rb-karte-" + uuid.uuid4().hex,
                                     clean_session=True, protocol=mqtt.MQTTv311,
                                     reconnect_on_failure=False)
                client.connect_timeout = 10
                client.on_connect = self._bei_verbindung
                client.on_subscribe = self._bei_abonnement
                client.on_disconnect = self._bei_trennung
                client.on_message = self._bei_nachricht
                if konfiguration["tls"]:
                    client.tls_set()
                with self._sperre:
                    self._client = client
                    self._topic = konfiguration["topic"]
                    self._abonnement_id = None
                client.connect(konfiguration["host"], konfiguration["port"], keepalive=45)
                beginn = time.monotonic()
                while not self._ende.is_set():
                    ergebnis = client.loop(timeout=1.0)
                    if ergebnis != mqtt.MQTT_ERR_SUCCESS:
                        raise ConnectionError("Die MQTT-Verbindung ist nicht verfügbar.")
                    if self._abonniert:
                        wartezeit = 1
                    elif time.monotonic() - beginn > 15:
                        raise ConnectionError("Das Fahrzeugabonnement wurde nicht rechtzeitig bestätigt.")
            except Exception as fehler:
                with self._sperre:
                    self._fehler = f"ZÄPP-Datenabruf nicht verfügbar: {fehler}"
            finally:
                if client is not None:
                    self._trenne_client(client)
                with self._sperre:
                    self._client = None
                    self._verbunden = self._abonniert = False
                    self._veröffentliche_status(mit_bestand=True)
            if self._ende.wait(wartezeit):
                break
            wartezeit = min(wartezeit * 2, 60)


# © 2026 Erik Schauer, do1ffe@darc.de
