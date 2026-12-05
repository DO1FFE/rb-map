"""Dauerhafter SQLite-Speicher der jeweils letzten ZÄPP-Fahrzeugposition."""
from __future__ import annotations

import json
import math
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from fahrtziele import normalisiere_fahrtziel, normalisiere_linie


SPEICHERDAUER_SEKUNDEN = 6 * 60 * 60
# Normalisierte UNKNOWN-Auslastungen können gegenüber kleinen JSON-Werten
# wachsen. Die MQTT-Grenze bleibt separat bei 64 KiB; auf Platte sind 512 KiB erlaubt.
MAXIMALE_GESPEICHERTE_POSITION = 512 * 1024


def empfangszeit_utc(zeit: str) -> datetime:
    """Akzeptiert ausschließlich vollständige Zeitangaben mit Zeitzone."""
    if not isinstance(zeit, str) or len(zeit) > 64:
        raise ValueError("Die gespeicherte Empfangszeit ist ungültig.")
    zeitpunkt = datetime.fromisoformat(zeit.replace("Z", "+00:00"))
    if zeitpunkt.tzinfo is None:
        raise ValueError("Die gespeicherte Empfangszeit hat keine Zeitzone.")
    return zeitpunkt.astimezone(timezone.utc)


def prüfe_ziellinienempfang(wert) -> float | None:
    """Validiert gespeicherte UTC-Sekunden; unbekannte Altbestände bleiben leer."""
    if wert is None:
        return None
    if type(wert) not in (float, int) or not math.isfinite(wert):
        raise ValueError("Der gespeicherte Linienempfang ist ungültig.")
    try:
        datetime.fromtimestamp(wert, timezone.utc)
    except (OverflowError, OSError, ValueError) as fehler:
        raise ValueError("Der gespeicherte Linienempfang liegt außerhalb des Zeitbereichs.") from fehler
    return float(wert)


class Positionsspeicher:
    """Schreibt atomar und schützt dieselbe Verbindung vor parallelen Zugriffen."""

    def __init__(self, pfad):
        self._sperre = threading.RLock()
        self._verbindung = None
        datei = Path(pfad)
        datei.parent.mkdir(parents=True, exist_ok=True)
        verbindung = sqlite3.connect(datei, timeout=1, check_same_thread=False)
        try:
            with verbindung:
                verbindung.execute("""CREATE TABLE IF NOT EXISTS fahrzeugpositionen (
                    kennung TEXT PRIMARY KEY,
                    empfangen_utc REAL NOT NULL,
                    archiviert INTEGER NOT NULL CHECK (archiviert IN (0, 1)),
                    nutzlast TEXT NOT NULL
                )""")
                verbindung.execute("""CREATE TABLE IF NOT EXISTS ausfallpositionen (
                    kennung TEXT PRIMARY KEY, meldung BLOB NOT NULL, empfang TEXT)""")
                verbindung.execute("""CREATE TABLE IF NOT EXISTS fahrtziele (
                    kennung TEXT PRIMARY KEY,
                    ziel TEXT NOT NULL,
                    zuerst_empfangen_utc REAL
                )""")
                zielspalten = {spalte[1] for spalte in verbindung.execute("PRAGMA table_info(fahrtziele)")}
                if "zuerst_empfangen_utc" not in zielspalten:
                    # Für bisher gesammelte Ziele ist der erste Empfang unbekannt.
                    verbindung.execute("ALTER TABLE fahrtziele ADD COLUMN zuerst_empfangen_utc REAL")
                verbindung.execute("""CREATE TABLE IF NOT EXISTS fahrtziel_linien (
                    zielkennung TEXT NOT NULL,
                    linienkennung TEXT NOT NULL,
                    linie TEXT NOT NULL,
                    zuletzt_empfangen_utc REAL,
                    PRIMARY KEY (zielkennung, linienkennung)
                )""")
                spalten = {spalte[1] for spalte in verbindung.execute("PRAGMA table_info(fahrtziel_linien)")}
                if "zuletzt_empfangen_utc" not in spalten:
                    # Bestehende Zuordnungen erhalten keinen erfundenen Zeitpunkt.
                    verbindung.execute("ALTER TABLE fahrtziel_linien ADD COLUMN zuletzt_empfangen_utc REAL")
        except Exception:
            verbindung.close()
            raise
        self._verbindung = verbindung

    def speichere(self, fahrzeug: dict, *, archiviert: bool = False) -> None:
        """Bewahrt die tatsächliche Empfangszeit auch beim Archivieren unverändert."""
        zeitpunkt = empfangszeit_utc(fahrzeug["empfangen_um"]).timestamp()
        nutzlast = json.dumps(fahrzeug, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":"))
        if len(nutzlast.encode("utf-8")) > MAXIMALE_GESPEICHERTE_POSITION:
            raise ValueError("Die gespeicherte Fahrzeugposition überschreitet 512 KiB.")
        with self._sperre, self._verbindung:
            self._verbindung.execute("""INSERT INTO fahrzeugpositionen
                (kennung, empfangen_utc, archiviert, nutzlast) VALUES (?, ?, ?, ?)
                ON CONFLICT(kennung) DO UPDATE SET
                    empfangen_utc = excluded.empfangen_utc,
                    archiviert = excluded.archiviert,
                    nutzlast = excluded.nutzlast""",
                (fahrzeug["fahrzeug_id"], zeitpunkt, int(archiviert), nutzlast))
            self._ergänze_fahrtziel(fahrzeug.get("ziel"), zeitpunkt)
            self._ergänze_fahrtziellinie(fahrzeug.get("ziel"), fahrzeug.get("linie"), zeitpunkt)

    def _ergänze_fahrtziel(self, wert, empfang=None) -> None:
        """Bewahrt den frühesten Empfang; unbekannte Altbestände bleiben unbekannt."""
        ziel = normalisiere_fahrtziel(wert)
        if ziel:
            empfang = prüfe_ziellinienempfang(empfang)
            self._verbindung.execute("""INSERT INTO fahrtziele
                (kennung, ziel, zuerst_empfangen_utc) VALUES (?, ?, ?)
                ON CONFLICT(kennung) DO UPDATE SET
                    zuerst_empfangen_utc = excluded.zuerst_empfangen_utc
                WHERE fahrtziele.zuerst_empfangen_utc IS NOT NULL
                  AND typeof(fahrtziele.zuerst_empfangen_utc) IN ('integer', 'real')
                  AND excluded.zuerst_empfangen_utc IS NOT NULL
                  AND excluded.zuerst_empfangen_utc < fahrtziele.zuerst_empfangen_utc""",
                (ziel.casefold(), ziel, empfang))

    def speichere_fahrtziele(self, ziele) -> None:
        """Ergänzt Startbestand oder nachzuholende Ziele ohne Ablaufdatum."""
        with self._sperre, self._verbindung:
            for eintrag in ziele:
                if isinstance(eintrag, str):
                    self._ergänze_fahrtziel(eintrag)
                else:
                    ziel, empfang = eintrag
                    self._ergänze_fahrtziel(ziel, empfang)

    def lade_fahrtziele(self, *, mit_empfang=False) -> list:
        with self._sperre:
            if mit_empfang:
                zeilen = self._verbindung.execute("SELECT ziel, zuerst_empfangen_utc FROM fahrtziele").fetchall()
                return [(ziel, prüfe_ziellinienempfang(empfang)) for ziel, empfang in zeilen]
            zeilen = self._verbindung.execute("SELECT ziel FROM fahrtziele").fetchall()
        return [ziel for (ziel,) in zeilen]

    def _ergänze_fahrtziellinie(self, zielwert, linienwert, empfang=None) -> None:
        """Speichert ein Paar und ausschließlich dessen neuesten belegten Empfang."""
        ziel = normalisiere_fahrtziel(zielwert)
        linie = normalisiere_linie(linienwert)
        if ziel and linie:
            empfang = prüfe_ziellinienempfang(empfang)
            self._verbindung.execute("""INSERT INTO fahrtziel_linien
                (zielkennung, linienkennung, linie, zuletzt_empfangen_utc) VALUES (?, ?, ?, ?)
                ON CONFLICT(zielkennung, linienkennung) DO UPDATE SET
                    zuletzt_empfangen_utc = excluded.zuletzt_empfangen_utc
                WHERE excluded.zuletzt_empfangen_utc IS NOT NULL
                  AND (fahrtziel_linien.zuletzt_empfangen_utc IS NULL
                    OR excluded.zuletzt_empfangen_utc > fahrtziel_linien.zuletzt_empfangen_utc)""",
                (ziel.casefold(), linie.casefold(), linie, empfang))

    def speichere_fahrtziellinien(self, zuordnungen) -> None:
        """Holt Paare und Originalzeiten nach; ältere Schreibversuche stufen nichts zurück."""
        with self._sperre, self._verbindung:
            for zuordnung in zuordnungen:
                ziel, linie, *zeit = zuordnung
                if len(zeit) > 1:
                    raise ValueError("Die Linienzuordnung enthält zu viele Zeitangaben.")
                empfang = zeit[0] if zeit else None
                self._ergänze_fahrtziel(ziel)
                self._ergänze_fahrtziellinie(ziel, linie, empfang)

    def lade_fahrtziellinien(self) -> list[tuple[str, str, float | None]]:
        with self._sperre:
            return self._verbindung.execute("""SELECT z.ziel, l.linie, l.zuletzt_empfangen_utc
                FROM fahrtziel_linien AS l JOIN fahrtziele AS z
                ON z.kennung = l.zielkennung""").fetchall()

    def lade(self, jetzt: datetime | None = None) -> list[tuple[str, str, bool]]:
        """Liefert begrenzte JSON-Texte; der Dienst prüft deren gesamtes Fachschema."""
        jetzt = jetzt or datetime.now(timezone.utc)
        with self._sperre, self._verbindung:
            self._verbindung.execute("""DELETE FROM fahrzeugpositionen
                WHERE empfangen_utc <= ? OR empfangen_utc > ?""",
                (jetzt.timestamp() - SPEICHERDAUER_SEKUNDEN, jetzt.timestamp()))
            zeilen = self._verbindung.execute("""SELECT kennung, nutzlast, archiviert
                FROM fahrzeugpositionen WHERE length(CAST(nutzlast AS BLOB)) <= ?""",
                (MAXIMALE_GESPEICHERTE_POSITION,)).fetchall()
            self._verbindung.execute("""DELETE FROM fahrzeugpositionen
                WHERE length(CAST(nutzlast AS BLOB)) > ?""", (MAXIMALE_GESPEICHERTE_POSITION,))
        return [(kennung, nutzlast, bool(archiviert)) for kennung, nutzlast, archiviert in zeilen]

    def lade_ausfallpositionen(self):
        with self._sperre:
            return self._verbindung.execute(
                "SELECT kennung, meldung, empfang FROM ausfallpositionen"
            ).fetchall()

    def merke_ausfallposition(self, kennung, meldung, empfang):
        with self._sperre, self._verbindung:
            if meldung is None:
                self._verbindung.execute("DELETE FROM ausfallpositionen WHERE kennung = ?", (kennung,))
            else:
                self._verbindung.execute("INSERT OR REPLACE INTO ausfallpositionen VALUES (?, ?, ?)",
                                         (kennung, meldung, empfang))

    def entferne(self, kennungen) -> None:
        with self._sperre, self._verbindung:
            self._verbindung.executemany("DELETE FROM fahrzeugpositionen WHERE kennung = ?",
                                        ((kennung,) for kennung in kennungen))

    def schließe(self) -> None:
        with self._sperre:
            if self._verbindung is not None:
                self._verbindung.close()
                self._verbindung = None


# © 2026 Erik Schauer, do1ffe@darc.de
