"""Prüft die Fahrtzielliste mit isolierten ZÄPP-Meldungen bis zur HTML-Antwort."""
from __future__ import annotations

import json
from copy import deepcopy
import sqlite3
import tempfile
import unittest
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from app import erstelle_app
from tests.test_positionsspeicher import uhr
from tests.test_zaepp_app import AUFGEZEICHNETE_MELDUNG


class Listenleser(HTMLParser):
    """Liest sichtbare Listeneinträge unabhängig von Einrückung und HTML-Escapes."""

    def __init__(self, inhalt: str) -> None:
        super().__init__(convert_charrefs=True)
        self.ziele: list[str] = []
        self.anzahl = ""
        self.linien_je_ziel: dict[str, list[str]] = {}
        self.empfangszeiten_je_ziel: dict[str, dict[str, str | None]] = {}
        self.empfangstexte_je_ziel: dict[str, dict[str, str]] = {}
        self.linienmaxima_je_ziel: dict[str, dict[str, str | None]] = {}
        self.linienmaximumtexte_je_ziel: dict[str, dict[str, str]] = {}
        self._linienmaxima: dict[str, str | None] = {}
        self._linienmaximumtexte: dict[str, str] = {}
        self._linienmaximumtext: list[str] | None = None
        self._empfangszeiten: dict[str, str | None] = {}
        self._empfangstexte: dict[str, str] = {}
        self._aktuelle_linie: str | None = None
        self._empfangstext: list[str] | None = None
        self.leerhinweis_versteckt: dict[str, bool] = {}
        self.details: list[dict] = []
        self.abfahrtsmaxima: list[dict] = []
        self._maximumtext: list[str] | None = None
        self._maximum_versteckt = False
        self.maximumzeiten: dict[str, str | None] = {}
        self.maximumtexte: dict[str, str] = {}
        self._maximum_linie: str | None = None
        self._maximumlinientext: list[str] | None = None
        self._maximum_linienspannen = 0
        self._in_zielname = False
        self._in_neumarke = False
        self._aktuelles_ziel = None
        self.zielattribute: dict[str, dict] = {}
        self.neumarken: dict[str, dict] = {}
        self._linien: list[str] = []
        self._linie: list[str] | None = None
        self._leer_versteckt = False
        self.verweise: list[str] = []
        self.elemente: dict[str, dict] = {}
        self._in_liste = False
        self._eintrag: list[str] | None = None
        self._zählertag: str | None = None
        self.feed(inhalt)

    def handle_starttag(self, tag: str, attribute: list[tuple[str, str | None]]) -> None:
        werte = dict(attribute)
        if werte.get("id"):
            self.elemente[werte["id"]] = werte
        if tag == "a" and werte.get("href"):
            self.verweise.append(werte["href"])
        if tag == "ul" and werte.get("id") == "fahrtzielliste":
            self._in_liste = True
        if tag == "li" and self._in_liste:
            self._aktuelles_ziel = werte["data-ziel"]
            self.zielattribute[self._aktuelles_ziel] = werte
            self._eintrag = []
            self._linien = []
            self._linienmaxima = {}
            self._linienmaximumtexte = {}
            self._empfangszeiten = {}
            self._empfangstexte = {}
        if self._in_liste and tag == "details":
            self.details.append(werte)
        if self._in_liste and tag == "summary":
            self._in_zielname = True
        if self._in_zielname and "zielneumarke" in werte.get("class", "").split():
            self._in_neumarke = True
            self.neumarken[self._aktuelles_ziel] = werte
        if self._in_zielname and tag == "small" and "abfahrtsmaximum" in werte.get("class", "").split():
            self._maximumtext = []
            self._maximum_versteckt = "hidden" in werte
        if self._maximumtext is not None and tag == "span":
            if "maximumlinie" in werte.get("class", "").split():
                self._maximum_linie = werte["data-linie"]
                self.maximumzeiten[self._maximum_linie] = None
                self._maximumlinientext = []
                self._maximum_linienspannen = 1
            elif self._maximum_linie is not None:
                self._maximum_linienspannen += 1
        if tag == "time" and self._maximum_linie is not None:
            self.maximumzeiten[self._maximum_linie] = werte.get("datetime")
        if self._in_liste and "linieneintrag" in werte.get("class", "").split():
            self._aktuelle_linie = werte["data-linie"]
            self._empfangszeiten[self._aktuelle_linie] = None
            if "data-maximum" in werte:
                self._linienmaxima[self._aktuelle_linie] = werte["data-maximum"] or None
        if self._in_liste and "linienmaximum" in werte.get("class", "").split():
            self._linienmaximumtext = []
        if self._in_liste and "linienempfang" in werte.get("class", "").split():
            self._empfangstext = []
        if self._in_liste and not self._in_zielname and tag == "time" and self._aktuelle_linie is not None:
            self._empfangszeiten[self._aktuelle_linie] = werte.get("datetime")
        if self._in_liste and "linienmarke" in werte.get("class", "").split():
            self._linie = []
        if self._in_liste and "linienleer" in werte.get("class", "").split():
            self._leer_versteckt = "hidden" in werte
        if werte.get("id") == "zielanzahl":
            self._zählertag = tag

    def handle_data(self, daten: str) -> None:
        if (self._eintrag is not None and self._in_zielname and self._maximumtext is None
                and not self._in_neumarke):
            self._eintrag.append(daten)
        if self._maximumtext is not None:
            self._maximumtext.append(daten)
        if self._maximumlinientext is not None:
            self._maximumlinientext.append(daten)
        if self._linie is not None:
            self._linie.append(daten)
        if self._empfangstext is not None:
            self._empfangstext.append(daten)
        if self._linienmaximumtext is not None:
            self._linienmaximumtext.append(daten)
        if self._zählertag:
            self.anzahl += daten

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self._in_neumarke:
            self._in_neumarke = False
        if tag == "summary":
            self._in_zielname = False
        if tag == "small" and self._maximumtext is not None:
            self.abfahrtsmaxima.append({"text": " ".join("".join(self._maximumtext).split()),
                                       "versteckt": self._maximum_versteckt})
            self._maximumtext = None
        if tag == "span" and self._maximumtext is not None:
            self._maximumtext.append(" ")
            if self._maximum_linie is not None:
                self._maximum_linienspannen -= 1
                if self._maximum_linienspannen == 0:
                    self.maximumtexte[self._maximum_linie] = " ".join("".join(self._maximumlinientext).split())
                    self._maximum_linie = None
                    self._maximumlinientext = None
        if tag == "span" and self._linie is not None:
            self._linien.append("".join(self._linie))
            self._linie = None
        if tag == "p" and self._linienmaximumtext is not None:
            self._linienmaximumtexte[self._aktuelle_linie] = " ".join("".join(self._linienmaximumtext).split())
            self._linienmaximumtext = None
        if tag == "p" and self._empfangstext is not None:
            self._empfangstexte[self._aktuelle_linie] = "".join(self._empfangstext)
            self._empfangstext = None
        if tag == "li" and self._eintrag is not None:
            ziel = "".join(self._eintrag).strip()
            self.ziele.append(ziel)
            self.linien_je_ziel[ziel] = self._linien
            self.linienmaxima_je_ziel[ziel] = self._linienmaxima
            self.linienmaximumtexte_je_ziel[ziel] = self._linienmaximumtexte
            self.empfangszeiten_je_ziel[ziel] = self._empfangszeiten
            self.empfangstexte_je_ziel[ziel] = self._empfangstexte
            self.leerhinweis_versteckt[ziel] = self._leer_versteckt
            self._eintrag = None
        if tag == "ul":
            self._in_liste = False
        if tag == self._zählertag:
            self._zählertag = None


class FahrtzieleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.verzeichnis = tempfile.TemporaryDirectory(prefix="fahrtziele-prüfung-")
        self.addCleanup(self.verzeichnis.cleanup)
        pfad = Path(self.verzeichnis.name)
        self.konfiguration = {
            "GTFS_CACHE_DB": str(pfad / "fehlende_haltestellen.sqlite3"),
            "GTFS_STATIC_ZIP": str(pfad / "fehlender_fahrplan.zip"),
            "ESSEN_GRENZE_GEOJSON": str(pfad / "fehlende_grenze.geojson"),
            "GTFS_AUTO_IMPORT": True,
            "ZAEPP_AUTO_START": False,
            "ZAEPP_CACHE_DB": str(pfad / "positionen.sqlite3"),
            "ZAEPP_ZIELMARKIERUNGEN": None,
        }
        self.app = erstelle_app(self.konfiguration)
        self.app.config["TESTING"] = True
        self.dienst = self.app.config["realtime_dienst"]
        self.addCleanup(self.dienst.stop)
        self.client = self.app.test_client()

    def _empfange(self, kennung: int, ziel, linie: str = "140", **änderungen) -> None:
        meldung = {**AUFGEZEICHNETE_MELDUNG, "vehicleId": kennung,
                   "direction": ziel, "line": linie, "lineId": linie, **änderungen}
        self.dienst.verarbeite_nachricht(
            f"ivanto/prod/evag/vehiclelivedata/{kennung}",
            json.dumps(meldung, ensure_ascii=False).encode("utf-8"),
        )

    def _lese(self, adresse: str = "/liste") -> tuple[object, Listenleser]:
        antwort = self.client.get(adresse)
        self.assertEqual(antwort.status_code, 200)
        self.assertEqual(antwort.mimetype, "text/html")
        return antwort, Listenleser(antwort.get_data(as_text=True))

    def _starte_neu(self) -> None:
        self.dienst.stop()
        self.app = erstelle_app(self.konfiguration)
        self.app.config["TESTING"] = True
        self.dienst = self.app.config["realtime_dienst"]
        self.addCleanup(self.dienst.stop)
        self.client = self.app.test_client()

    def test_mehrere_fahrzeuge_und_linien_erzeugen_keine_doppelten_ziele(self) -> None:
        with uhr(0):
            self._empfange(1001, "  Essen\t Hbf  ", "100")
            self._empfange(1002, "ESSEN\u00a0HBF", "101")
            self._empfange(1003, "Mülheim Hbf", "102")
            self._empfange(1004, "Mu\u0308lheim  Hbf", "103")
            self._empfange(1005, "Straße", "104")
            self._empfange(1006, "STRASSE", "105")
            _, liste = self._lese()
        self.assertEqual(liste.ziele, ["Essen Hbf", "Mülheim Hbf", "Straße"])
        self.assertEqual(liste.anzahl.strip(), "3")

    def test_alphabetische_reihenfolge_ordnet_umlaute_bei_den_grundbuchstaben_ein(self) -> None:
        with uhr(0):
            for kennung, ziel in enumerate(
                ["Zollverein", "Österfeld", "Essen Hbf", "Ägidiplatz", "Überruhr", "Borbeck"], 1100
            ):
                self._empfange(kennung, ziel)
            _, liste = self._lese()
        self.assertEqual(liste.ziele,
                         ["Ägidiplatz", "Borbeck", "Essen Hbf", "Österfeld", "Überruhr", "Zollverein"])

    def test_leere_unbekannte_und_ungültige_ziele_erscheinen_nicht_als_fahrtziele(self) -> None:
        with uhr(0):
            for kennung, ziel in enumerate(["", " \t\n", "Unbekannt", " UNBEKANNT ", None, {}, 35], 1200):
                self._empfange(kennung, ziel)
            self._empfange(1210, "Mülheim Hbf")
            _, liste = self._lese()
        self.assertEqual(liste.ziele, ["Mülheim Hbf"])
        self.assertEqual(liste.anzahl.strip(), "1")

    def test_zieltexte_werden_als_text_und_nicht_als_ausführbares_html_angezeigt(self) -> None:
        ziel = '<script>alert("Ziel")</script> & Stadtmitte'
        with uhr(0):
            self._empfange(1300, ziel)
            antwort, liste = self._lese()
        self.assertEqual(liste.ziele, [ziel])
        inhalt = antwort.get_data(as_text=True)
        self.assertNotIn('<script>alert(', inhalt)
        self.assertIn('&lt;script&gt;', inhalt)
        self.assertIn('&amp; Stadtmitte', inhalt)

    def test_ziele_bleiben_auch_nach_ablauf_der_fahrzeugposition_dauerhaft_erhalten(self) -> None:
        with uhr(0):
            self._empfange(1400, "Altenessen")
        with uhr(20):
            self._empfange(1400, "Altenessen", offline=True)
        with uhr(61):
            self.assertEqual(self.client.get("/api/fahrzeuge").get_json(), [])
            _, liste = self._lese()
            self.assertEqual(liste.ziele, ["Altenessen"])
        with uhr(21599.999):
            self.assertEqual(self._lese()[1].ziele, ["Altenessen"])
        with uhr(21600):
            self.assertEqual(self.client.get("/api/fahrzeuge?zeitraum=21600").get_json(), [])
            self.assertEqual(self._lese()[1].ziele, ["Altenessen"])
        with uhr(86400):
            self.assertEqual(self._lese()[1].ziele, ["Altenessen"])

    def test_neue_meldungen_ergänzen_ziele_auch_ohne_zwischenzeitlichen_seitenaufruf(self) -> None:
        with uhr(0):
            self._empfange(1500, "Essen Hbf")
            self._empfange(1501, "Borbeck")
        with uhr(15):
            self._empfange(1500, "Mülheim Hbf")
        with uhr(30):
            self._empfange(1500, "Borbeck")
            self.assertEqual(self._lese()[1].ziele, ["Borbeck", "Essen Hbf", "Mülheim Hbf"])
        with uhr(40):
            self._empfange(1500, "Altenessen")
            antwort, liste = self._lese()
            self.assertEqual(liste.ziele, ["Altenessen", "Borbeck", "Essen Hbf", "Mülheim Hbf"])
            self.assertEqual(liste.anzahl.strip(), "4")
            self.assertEqual(antwort.headers.get("Cache-Control"), "no-store")

    def test_leere_liste_ist_auf_beiden_adressen_ohne_cache_mit_navigation_und_farbschema_erreichbar(self) -> None:
        for adresse in ("/liste", "/liste/"):
            with self.subTest(adresse=adresse), uhr(0):
                antwort, liste = self._lese(adresse)
                inhalt = antwort.get_data(as_text=True)
                self.assertEqual(liste.ziele, [])
                self.assertEqual(liste.anzahl.strip(), "0")
                self.assertEqual(antwort.headers.get("Cache-Control"), "no-store")
                self.assertIn("/", liste.verweise)
                self.assertIn("/liste", liste.verweise)
                self.assertIn("farbschemaschalter", liste.elemente)
                self.assertIn("/static/farbschema.js", inhalt)
                self.assertIn(f"© 2025 - {datetime.now().year} Erik Schauer, do1ffe@darc.de", inhalt)
        self.assertIn('href="/liste"', self.client.get("/").get_data(as_text=True))

    def test_liste_startet_keinen_gtfs_import_und_keinen_zusätzlichen_mqtt_empfänger(self) -> None:
        manager = self.app.config["datenbasis_manager"]
        with uhr(0):
            self._empfange(1600, "Borbeck")
            with mock.patch.object(manager, "vorbereiten_im_hintergrund",
                                   side_effect=AssertionError("Kein GTFS-Import für Fahrtziele")), \
                    mock.patch("app.lade_zip_bei_bedarf",
                               side_effect=AssertionError("Kein Download für Fahrtziele")), \
                    mock.patch.object(self.dienst, "starte",
                                      side_effect=AssertionError("Prüfdienst darf kein MQTT starten")):
                self.assertEqual(self._lese()[1].ziele, ["Borbeck"])
        self.assertIsNone(self.dienst._thread)
        self.assertFalse(Path(manager.speicher.datenbank_pfad).exists())

    def test_neustart_nach_mehreren_tagen_lädt_alle_gesammelten_ziele_ohne_fahrzeugpositionen(self) -> None:
        with uhr(0):
            self._empfange(1700, "Essen Hbf")
        with uhr(1):
            self._empfange(1700, "Mülheim Hbf")
        with uhr(3 * 86400):
            self._starte_neu()
            self.assertEqual(self.client.get("/api/fahrzeuge?zeitraum=21600").get_json(), [])
            self.assertEqual(self._lese()[1].ziele, ["Essen Hbf", "Mülheim Hbf"])
            daten = self.client.get("/api/fahrtziele").get_json()
            self.assertEqual(daten["ziele"], ["Essen Hbf", "Mülheim Hbf"])
            self.assertTrue(daten["dauerhaft"])

    def test_bestehender_positionsspeicher_ohne_zielliste_sät_nur_gültige_stadtpositionen_ein(self) -> None:
        with uhr(0):
            self._empfange(1800, "Essen Hbf")
            self._empfange(1801, "Ungültiger Altbestand")
            self.dienst.stop()
        with sqlite3.connect(self.konfiguration["ZAEPP_CACHE_DB"]) as verbindung:
            # Simuliert die bereits vorhandene Datenbank vor Einführung der Zielliste.
            verbindung.execute("DROP TABLE IF EXISTS fahrtziele")
            nutzlast, = verbindung.execute(
                "SELECT nutzlast FROM fahrzeugpositionen WHERE kennung = ?", ("1801",)
            ).fetchone()
            ungültig = {**json.loads(nutzlast), "lat": 52.0}
            verbindung.execute("UPDATE fahrzeugpositionen SET nutzlast = ? WHERE kennung = ?",
                               (json.dumps(ungültig), "1801"))
        with uhr(61):
            self._starte_neu()
            self.assertEqual(self._lese()[1].ziele, ["Essen Hbf"])
        with sqlite3.connect(self.konfiguration["ZAEPP_CACHE_DB"]) as verbindung:
            self.assertEqual(verbindung.execute("SELECT ziel FROM fahrtziele").fetchall(), [("Essen Hbf",)])

    def test_gesammelte_ziele_stammen_nur_aus_akzeptierten_stadtmeldungen(self) -> None:
        with uhr(0):
            self._empfange(1900, "Essen Hbf")
            self._empfange(1900, "Nur Offline gemeldet", offline=True)
            self._empfange(1901, "Außerhalb des Stadtgebiets", latitude=52.0)
            self._empfange(1902, "Ungültige Koordinaten", longitude=200.0)
            retained = {**AUFGEZEICHNETE_MELDUNG, "vehicleId": 1903, "direction": "Alter Brokerstand"}
            self.dienst.verarbeite_nachricht(
                "ivanto/prod/evag/vehiclelivedata/1903", json.dumps(retained).encode(), retained=True
            )
            self.assertEqual(self._lese()[1].ziele, ["Essen Hbf"])
        with uhr(86400):
            self._starte_neu()
            self.assertEqual(self._lese()[1].ziele, ["Essen Hbf"])

    def test_schreibfehler_verliert_keine_ziele_im_speicher_und_wird_später_nachgeholt(self) -> None:
        with uhr(0):
            self._empfange(2000, "Essen Hbf")
            speicher = self.dienst._speicher
            with mock.patch.object(speicher, "speichere", side_effect=sqlite3.OperationalError("Prüffehler")), \
                    mock.patch.object(speicher, "speichere_fahrtziele",
                                      side_effect=sqlite3.OperationalError("Prüffehler")):
                self._empfange(2000, "Mülheim Hbf")
                daten = self.client.get("/api/fahrtziele").get_json()
                self.assertEqual(daten["ziele"], ["Essen Hbf", "Mülheim Hbf"])
                self.assertTrue(daten["status"]["speicherfehler"])
            # Der nächste Zugriff darf ausstehende Namen dauerhaft nachholen.
            daten = self.client.get("/api/fahrtziele").get_json()
            self.assertEqual(daten["ziele"], ["Essen Hbf", "Mülheim Hbf"])
            self.assertTrue(daten["status"]["speicherfehler"],
                            "Ein erfolgreicher Einzelzugriff darf frühere Speicherfehler nicht verschweigen")
        with uhr(86400):
            self._starte_neu()
            self.assertEqual(self._lese()[1].ziele, ["Essen Hbf", "Mülheim Hbf"])

    def test_fahrtziel_api_kennzeichnet_flüchtigen_betrieb_und_liefert_keine_gecachte_antwort(self) -> None:
        self.konfiguration["ZAEPP_CACHE_DB"] = ""
        with uhr(0):
            self._starte_neu()
            self._empfange(2100, "Borbeck")
            self._empfange(2100, "Altenessen")
            antwort = self.client.get("/api/fahrtziele")
            self.assertEqual(antwort.status_code, 200)
            self.assertTrue(antwort.is_json)
            self.assertEqual(antwort.headers.get("Cache-Control"), "no-store")
            daten = antwort.get_json()
            self.assertEqual(daten["ziele"], ["Altenessen", "Borbeck"])
            self.assertFalse(daten["dauerhaft"])
            self.assertIn("serverzeit", daten["status"])

    def test_vorübergehender_ziel_lesefehler_blockiert_weder_positionswiederherstellung_noch_spätere_ziele(self) -> None:
        with uhr(0):
            self._empfange(2200, "Altenessen")
        with uhr(1):
            self._empfange(2200, "Essen Hbf")
        with uhr(2), mock.patch("zaepp_daten.Positionsspeicher.lade_fahrtziele",
                                side_effect=sqlite3.OperationalError("Vorübergehender Lesefehler")):
            self._starte_neu()
            fahrzeuge = self.client.get("/api/fahrzeuge?zeitraum=21600").get_json()
            self.assertEqual([fahrzeug["ziel"] for fahrzeug in fahrzeuge], ["Essen Hbf"],
                             "Ein Fehler der neuen Zieltabelle darf die bisherige Fahrzeugwiederherstellung nicht blockieren")
        with uhr(3):
            daten = self.client.get("/api/fahrtziele").get_json()
            self.assertEqual(daten["ziele"], ["Altenessen", "Essen Hbf"],
                             "Nach Ende der Lesestörung müssen auch frühere Ziele nachgeladen werden")
            self.assertTrue(daten["status"]["speicherfehler"])

    def test_anklickbare_ziele_enthalten_alle_dauerhaften_linien_ohne_zählung(self) -> None:
        with uhr(0):
            for linie in ("NE11", "10", "2", "NE2", "U11", "ne11", "2"):
                self._empfange(2300, "Essen Hbf", linie)
            antwort, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        erwartet = {"Essen Hbf": ["2", "10", "NE2", "NE11", "U11"]}
        self.assertEqual(daten["linien_je_ziel"], erwartet)
        self.assertEqual(liste.linien_je_ziel, erwartet)
        self.assertEqual(liste.ziele, ["Essen Hbf"])
        self.assertEqual(liste.details, [{"class": "zieldetails"}])
        self.assertEqual(daten["abfahrtsmaximum_je_linie"], {})
        self.assertEqual(liste.linienmaxima_je_ziel, {"Essen Hbf": {}})
        self.assertTrue(liste.leerhinweis_versteckt["Essen Hbf"])
        self.assertEqual(set(daten), {"ziele", "linien_je_ziel", "letzter_empfang_je_ziellinie",
                                     "erster_empfang_je_ziel", "einmalige_markierung_je_ziel",
                                     "höchste_abfahrtsminuten", "linien_zum_abfahrtsmaximum",
                                     "letzter_empfang_je_maximumlinie", "abfahrtsmaximum_je_linie", "dauerhaft", "status"})
        inhalt = antwort.get_data(as_text=True)
        self.assertIn('<summary class="zielname"><span class="zielbeschriftung">Essen Hbf</span>', inhalt)
        self.assertIn('Gemeldete Linien, dauerhaft gesammelt.', inhalt)
        self.assertNotIn('zielbeobachtungen', inhalt)
        self.assertNotIn('seltene-fahrtziele', inhalt)

    def test_ziel_ohne_gespeicherte_linie_bleibt_anklickbar_und_erhält_einen_ehrlichen_hinweis(self) -> None:
        with uhr(0):
            self._empfange(2400, "Nur Zielname", "")
            antwort, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["linien_je_ziel"], {"Nur Zielname": []})
        self.assertEqual(liste.linien_je_ziel, {"Nur Zielname": []})
        self.assertEqual(len(liste.details), 1)
        self.assertFalse(liste.leerhinweis_versteckt["Nur Zielname"])
        self.assertIn('Noch keine Linie zu diesem Ziel gespeichert.', antwort.get_data(as_text=True))

    def test_linientexte_bleiben_ohne_javascript_sicher_lesbar_und_überstehen_neustarts(self) -> None:
        linie = '<img src=x onerror="alert(1)"> & Linie'
        with uhr(0):
            self._empfange(2500, "Sonderziel", linie)
        with uhr(3 * 86400):
            self._starte_neu()
            antwort, liste = self._lese()
        self.assertEqual(liste.linien_je_ziel, {"Sonderziel": [linie]})
        inhalt = antwort.get_data(as_text=True)
        self.assertNotIn('<img src=x', inhalt)
        self.assertIn('&lt;img', inhalt)
        self.assertIn('&amp; Linie', inhalt)
        self.assertIn('<details class="zieldetails">', inhalt)
        self.assertEqual(liste.empfangszeiten_je_ziel,
                         {"Sonderziel": {linie: "2026-10-25T08:00:00.000Z"}})
        self.assertEqual(liste.empfangstexte_je_ziel,
                         {"Sonderziel": {linie: "Zuletzt gemeldet: 25.10.2026, 09:00:00 Uhr"}})

    def test_letzter_empfang_bleibt_je_ziellinie_getrennt_und_übersteht_neustarts(self) -> None:
        with uhr(0):
            self._empfange(2600, "Essen Hbf", "NE11")
        with uhr(15):
            self._empfange(2601, "Essen Hbf", "140")
        with uhr(30):
            self._empfange(2600, "Essen Hbf", "NE11")
        with uhr(3 * 86400):
            self._starte_neu()
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        erwartet = {"Essen Hbf": {"140": "2026-10-25T08:00:15.000Z",
                                   "NE11": "2026-10-25T08:00:30.000Z"}}
        self.assertEqual(daten["letzter_empfang_je_ziellinie"], erwartet)
        self.assertEqual(liste.empfangszeiten_je_ziel, erwartet)
        self.assertEqual(liste.empfangstexte_je_ziel, {"Essen Hbf": {
            "140": "Zuletzt gemeldet: 25.10.2026, 09:00:15 Uhr",
            "NE11": "Zuletzt gemeldet: 25.10.2026, 09:00:30 Uhr",
        }})

    def test_empfangszeiten_werden_mit_sommerzeit_und_tageswechsel_in_berlin_angezeigt(self) -> None:
        with uhr(0):
            self._empfange(2700, "Mülheim Hbf", "102")
            daten = self.client.get("/api/fahrtziele").get_json()
        for zeit, erwartet in (
            ("2026-11-12T14:30:24.123Z", "12.11.2026, 15:30:24 Uhr"),
            ("2026-07-11T22:30:24.000Z", "12.07.2026, 00:30:24 Uhr"),
            ("2026-10-25T00:30:24.000Z", "25.10.2026, 02:30:24 Uhr"),
            ("2026-10-25T01:30:24.000Z", "25.10.2026, 02:30:24 Uhr"),
        ):
            daten["letzter_empfang_je_ziellinie"] = {"Mülheim Hbf": {"102": zeit}}
            with self.subTest(zeit=zeit), \
                    mock.patch.object(self.dienst, "lade_fahrtziele", return_value=daten):
                _, liste = self._lese()
            self.assertEqual(liste.empfangszeiten_je_ziel, {"Mülheim Hbf": {"102": zeit}})
            self.assertEqual(liste.empfangstexte_je_ziel,
                             {"Mülheim Hbf": {"102": f"Zuletzt gemeldet: {erwartet}"}})

    def test_unbekannte_empfangszeit_einer_altlinie_erfindet_kein_datum(self) -> None:
        with uhr(0):
            self._empfange(2800, "Altes Fahrtziel", "NE12")
            self._empfange(2801, "Altes Fahrtziel", "140")
            daten = self.client.get("/api/fahrtziele").get_json()
        daten["letzter_empfang_je_ziellinie"]["Altes Fahrtziel"]["NE12"] = None
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=daten):
            _, liste = self._lese()
        self.assertEqual(liste.linien_je_ziel, {"Altes Fahrtziel": ["140", "NE12"]})
        self.assertEqual(liste.empfangszeiten_je_ziel, {"Altes Fahrtziel": {
            "140": "2026-10-25T08:00:00.000Z", "NE12": None,
        }})
        self.assertEqual(liste.empfangstexte_je_ziel, {"Altes Fahrtziel": {
            "140": "Zuletzt gemeldet: 25.10.2026, 09:00:00 Uhr",
            "NE12": "Letzter Empfang noch unbekannt.",
        }})

    def test_aktivierter_empfänger_startet_bereits_beim_appstart_ohne_besucher(self) -> None:
        with mock.patch("zaepp_daten.ZaeppDienst.starte", autospec=True) as starten:
            neue_app = erstelle_app({**self.konfiguration, "ZAEPP_AUTO_START": True})
            neuer_dienst = neue_app.config["realtime_dienst"]
            self.addCleanup(neuer_dienst.stop)
            starten.assert_called_once_with(neuer_dienst)

    def test_minutenanzeigen_vereinen_linien_mit_ihrem_neuesten_empfang(self) -> None:
        with uhr(0):
            self._empfange(2900, "Abfahrt in 3 Minuten", "NE11")
            self._empfange(2901, "Abfahrt in 4 Minuten", "10")
            self._empfange(2902, "Essen Hbf", "NE11")
        with uhr(15):
            self._empfange(2903, "Abfahrt in 4 Minuten", "ne11")
        with uhr(30):
            self._empfange(2904, "Abfahrt in 3 Minuten", "2")
            self._empfange(2905, "Abfahrt in 4 Minuten", "NE2")
            roh = self.dienst.lade_fahrtziele()
            unverändert = deepcopy(roh)
            with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
                _, liste = self._lese()
                daten = self.client.get("/api/fahrtziele").get_json()
        gruppe = "Abfahrt in … Minuten"
        self.assertEqual(daten["ziele"], [gruppe, "Essen Hbf"])
        self.assertEqual(liste.ziele, daten["ziele"])
        self.assertEqual(liste.anzahl.strip(), "2")
        self.assertEqual(daten["linien_je_ziel"][gruppe], ["2", "NE2", "NE11", "10"])
        self.assertEqual(liste.linien_je_ziel, daten["linien_je_ziel"])
        self.assertEqual(daten["letzter_empfang_je_ziellinie"][gruppe], {
            "2": "2026-10-25T08:00:30.000Z", "NE2": "2026-10-25T08:00:30.000Z",
            "NE11": "2026-10-25T08:00:15.000Z", "10": "2026-10-25T08:00:00.000Z",
        })
        self.assertEqual(liste.empfangszeiten_je_ziel, daten["letzter_empfang_je_ziellinie"])
        self.assertEqual(roh, unverändert, "Die Darstellung darf den gelieferten Rohbestand nicht verändern")

    def test_gruppierung_erhält_rohdaten_und_zeiten_nach_neustart_und_ablauf(self) -> None:
        with uhr(0):
            self._empfange(3000, "Abfahrt in 3 Minuten", "101")
        with uhr(30):
            self._empfange(3000, "Abfahrt in 4 Minuten", "NE11")
            roh = self.dienst.lade_fahrtziele()
            vorher = self.client.get("/api/fahrtziele").get_json()
        with uhr(3 * 86400):
            self._starte_neu()
            _, liste = self._lese()
            nachher = self.client.get("/api/fahrtziele").get_json()
            restauriert = self.dienst.lade_fahrtziele()
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"], [])
        for feld in ("ziele", "linien_je_ziel", "letzter_empfang_je_ziellinie"):
            self.assertEqual(nachher[feld], vorher[feld])
            self.assertEqual(restauriert[feld], roh[feld])
        self.assertEqual(liste.ziele, ["Abfahrt in … Minuten"])
        with sqlite3.connect(self.konfiguration["ZAEPP_CACHE_DB"]) as verbindung:
            self.assertEqual(verbindung.execute("SELECT ziel FROM fahrtziele ORDER BY ziel").fetchall(),
                             [("Abfahrt in 3 Minuten",), ("Abfahrt in 4 Minuten",)])

    def test_minutengruppe_akzeptiert_nur_vollständige_minutenanzeigen(self) -> None:
        ähnliche_ziele = ["Abfahrt in 3 Minuten nach Essen", "Abfahrt in xx Minuten",
                         "Abfahrt in -1 Minuten", "Nächste Abfahrt in 3 Minuten",
                         "Abfahrt in 1,5 Minuten", "Abfahrt in 3 Sekunden"]
        with uhr(0):
            for kennung, ziel in enumerate([" Abfahrt\tin 1 Minute ", "ABFAHRT IN 0002 MINUTEN", *ähnliche_ziele], 3100):
                self._empfange(kennung, ziel, "")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(set(liste.ziele), {*ähnliche_ziele, "Abfahrt in … Minuten"})
        self.assertEqual(liste.anzahl.strip(), "7")
        self.assertEqual(daten["linien_je_ziel"]["Abfahrt in … Minuten"], [])
        self.assertFalse(liste.leerhinweis_versteckt["Abfahrt in … Minuten"])

    def test_gruppenname_nullzeiten_und_verschiedene_zeitzonen_verlieren_keine_linie(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            for kennung, (ziel, linie) in enumerate([
                ("Abfahrt in 3 Minuten", "1"), ("Abfahrt in 3 Minuten", "NE11"),
                ("Abfahrt in 4 Minuten", "ne11"), ("Abfahrt in 4 Minuten", "2"),
                (gruppe, "U11"), (gruppe, "10"),
            ], 3200):
                self._empfange(kennung, ziel, linie)
            roh = self.dienst.lade_fahrtziele()
        roh["letzter_empfang_je_ziellinie"] = {
            "Abfahrt in 3 Minuten": {"1": None, "NE11": "2026-10-25T10:00:00+02:00"},
            "Abfahrt in 4 Minuten": {"ne11": "2026-10-25T09:30:00+01:00", "2": None},
            gruppe: {"U11": "2026-10-25T08:15:00Z", "10": None},
        }
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(liste.ziele, [gruppe])
        self.assertEqual(daten["linien_je_ziel"][gruppe], ["NE11", "1", "2", "10", "U11"])
        self.assertEqual(liste.linien_je_ziel, daten["linien_je_ziel"])
        self.assertEqual(daten["letzter_empfang_je_ziellinie"][gruppe], {
            "NE11": "2026-10-25T09:30:00+01:00", "U11": "2026-10-25T08:15:00Z",
            "1": None, "2": None, "10": None,
        })

    def test_abfahrtsmaximum_vergleicht_zahlen_und_erfasst_ziele_ohne_linie(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            for ziffern, erwartet in (("0000", "0"), ("0001", "1"), ("0009", "9"),
                                      ("10", "10"), ("99", "99"), ("0100", "100"), ("2", "100")):
                with self.subTest(ziffern=ziffern):
                    einheit = "Minute" if ziffern == "0001" else "Minuten"
                    self._empfange(3300, f"Abfahrt in {ziffern} {einheit}", "")
                    _, liste = self._lese()
                    daten = self.client.get("/api/fahrtziele").get_json()
                    self.assertEqual(daten["höchste_abfahrtsminuten"], erwartet)
                    self.assertEqual(liste.ziele, [gruppe])
                    self.assertEqual(liste.anzahl.strip(), "1")
                    self.assertEqual(liste.linien_je_ziel, {gruppe: []})
                    suffix = "Minute" if erwartet == "1" else "Minuten"
                    self.assertEqual(liste.abfahrtsmaxima, [{
                        "text": f"Höchster Wert: {erwartet} {suffix} Linie noch unbekannt", "versteckt": False,
                    }])

    def test_abfahrtsmaximum_ohne_belegte_zahl_bleibt_ausgeblendet(self) -> None:
        with uhr(0):
            _, leer = self._lese()
            self.assertIsNone(self.client.get("/api/fahrtziele").get_json()["höchste_abfahrtsminuten"])
            self.assertEqual(leer.abfahrtsmaxima, [])
            self._empfange(3400, "Abfahrt in … Minuten", "101")
            self._empfange(3401, "Abfahrt in 999 Minuten nach Essen", "102")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertIsNone(daten["höchste_abfahrtsminuten"])
        self.assertEqual(len(liste.ziele), 2)
        self.assertEqual(liste.abfahrtsmaxima, [{"text": "", "versteckt": True}])

    def test_abfahrtsmaximum_bleibt_nach_neustart_ablauf_und_kleineren_neumeldungen_erhalten(self) -> None:
        with uhr(0):
            self._empfange(3500, "Abfahrt in 100 Minuten", "140")
        with uhr(30):
            self._empfange(3500, "Abfahrt in 3 Minuten", "140")
        with uhr(3 * 86400):
            self._starte_neu()
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"], [])
            self.assertEqual(self.client.get("/api/fahrtziele").get_json()["höchste_abfahrtsminuten"], "100")
            self._empfange(3501, "Abfahrt in 2 Minuten", "NE11")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["höchste_abfahrtsminuten"], "100")
        self.assertEqual(daten["linien_zum_abfahrtsmaximum"], ["140"])
        self.assertEqual(daten["letzter_empfang_je_maximumlinie"], {"140": "2026-10-25T08:00:00.000Z"})
        self.assertEqual(liste.maximumzeiten, daten["letzter_empfang_je_maximumlinie"])
        self.assertEqual(liste.abfahrtsmaxima, [{"text": "Höchster Wert: 100 Minuten Linie 140 · Zuletzt gemeldet: 25.10.2026, 09:00:00 Uhr", "versteckt": False}])
        self.assertEqual(daten["linien_je_ziel"]["Abfahrt in … Minuten"], ["NE11", "140"])
        with sqlite3.connect(self.konfiguration["ZAEPP_CACHE_DB"]) as verbindung:
            self.assertEqual(verbindung.execute("SELECT ziel FROM fahrtziele ORDER BY ziel").fetchall(),
                             [("Abfahrt in 100 Minuten",), ("Abfahrt in 2 Minuten",), ("Abfahrt in 3 Minuten",)])

    def test_abfahrtsmaximum_verliert_bei_langen_zahlen_keine_genauigkeit(self) -> None:
        höchste_zahl = "9" * 5000
        with uhr(0):
            self._empfange(3600, f"Abfahrt in {höchste_zahl} Minuten", "")
            self._empfange(3601, f"Abfahrt in {'1' + '0' * 4999} Minuten", "")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["höchste_abfahrtsminuten"], höchste_zahl)
        self.assertEqual(liste.ziele, ["Abfahrt in … Minuten"])
        self.assertEqual(liste.abfahrtsmaxima, [{
            "text": f"Höchster Wert: {höchste_zahl} Minuten Linie noch unbekannt", "versteckt": False,
        }])


    def test_maximumlinien_stammen_nur_vom_höchsten_konkreten_minutenwert(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            self._empfange(3700, "Abfahrt in 99 Minuten", "180")
        with uhr(30):
            self._empfange(3701, "Abfahrt in 3 Minuten", "140")
            self._empfange(3702, gruppe, "U11")
            self._empfange(3703, "Abfahrt in 3 Minuten", "180")
            self._empfange(3704, "A", "700")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["höchste_abfahrtsminuten"], "99")
        self.assertEqual(daten["linien_zum_abfahrtsmaximum"], ["180"])
        self.assertEqual(daten["letzter_empfang_je_maximumlinie"], {"180": "2026-10-25T08:00:00.000Z"})
        self.assertEqual(liste.maximumzeiten, daten["letzter_empfang_je_maximumlinie"])
        self.assertEqual(daten["letzter_empfang_je_ziellinie"][gruppe]["180"], "2026-10-25T08:00:30.000Z")
        self.assertEqual(liste.empfangszeiten_je_ziel, {
            "A": {"700": "2026-10-25T08:00:30.000Z"},
            gruppe: {"140": "2026-10-25T08:00:30.000Z", "180": "2026-10-25T08:00:00.000Z", "U11": None},
        })
        self.assertEqual(liste.abfahrtsmaxima, [{
            "text": "Höchster Wert: 99 Minuten Linie 180 · Zuletzt gemeldet: 25.10.2026, 09:00:00 Uhr", "versteckt": False,
        }])
        self.assertEqual(set(daten["linien_je_ziel"][gruppe]), {"140", "180", "U11"})

    def test_gleiches_maximum_vereint_linien_und_nutzt_nur_dessen_empfangszeiten(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            for kennung, (ziel, linie) in enumerate([
                ("Abfahrt in 99 Minuten", "NE11"), ("Abfahrt in 99 Minuten", "2"),
                ("Abfahrt in 99 Minuten", "10"), ("ABFAHRT IN 0099 MINUTEN", "ne11"),
                ("ABFAHRT IN 0099 MINUTEN", "180"), ("Abfahrt in 3 Minuten", "NE11"),
                ("Abfahrt in 3 Minuten", "999"), (gruppe, "U11"),
            ], 3800):
                self._empfange(kennung, ziel, linie)
            roh = self.dienst.lade_fahrtziele()
        roh["letzter_empfang_je_ziellinie"] = {
            "Abfahrt in 99 Minuten": {"NE11": "2026-10-25T08:00:00Z", "2": None, "10": None},
            "ABFAHRT IN 0099 MINUTEN": {"ne11": "2026-10-25T09:05:00+01:00", "180": "2026-10-25T08:10:00Z"},
            "Abfahrt in 3 Minuten": {"NE11": "2026-10-25T08:20:00Z", "999": "2026-10-25T08:30:00Z"},
            gruppe: {"U11": "2026-10-25T08:40:00Z"},
        }
        vorher = deepcopy(roh)
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["höchste_abfahrtsminuten"], "99")
        self.assertEqual([linie.casefold() for linie in daten["linien_zum_abfahrtsmaximum"]],
                         ["180", "ne11", "2", "10"])
        self.assertEqual(len(daten["linien_zum_abfahrtsmaximum"]), 4)
        maximumzeiten = {linie.casefold(): zeit for linie, zeit in daten["letzter_empfang_je_maximumlinie"].items()}
        self.assertEqual(maximumzeiten, {"180": "2026-10-25T08:10:00Z",
                                       "ne11": "2026-10-25T09:05:00+01:00", "2": None, "10": None})
        self.assertEqual(liste.maximumzeiten, daten["letzter_empfang_je_maximumlinie"])
        self.assertEqual({linie.casefold(): text for linie, text in liste.maximumtexte.items()}, {
            "180": "Linie 180 · Zuletzt gemeldet: 25.10.2026, 09:10:00 Uhr",
            "ne11": "Linie " + next(linie for linie in daten["linien_zum_abfahrtsmaximum"] if linie.casefold() == "ne11")
                    + " · Zuletzt gemeldet: 25.10.2026, 09:05:00 Uhr",
            "2": "Linie 2 · Letzter Empfang noch unbekannt",
            "10": "Linie 10 · Letzter Empfang noch unbekannt",
        })
        self.assertEqual([linie.casefold() for linie in daten["linien_je_ziel"][gruppe]],
                         ["999", "180", "ne11", "2", "10", "u11"])
        self.assertEqual(roh, vorher)

    def test_höheres_maximum_verwirft_alte_linien_bis_eine_echte_zuordnung_eintrifft(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            self._empfange(3900, "Abfahrt in 99 Minuten", "180")
            self._empfange(3901, "Abfahrt in 3 Minuten", "140")
        with uhr(15):
            self._empfange(3902, "Abfahrt in 100 Minuten", "")
            _, unbekannt = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["linien_zum_abfahrtsmaximum"], [])
        self.assertEqual(daten["letzter_empfang_je_maximumlinie"], {})
        self.assertEqual(unbekannt.maximumzeiten, {})
        self.assertEqual(unbekannt.abfahrtsmaxima, [{
            "text": "Höchster Wert: 100 Minuten Linie noch unbekannt", "versteckt": False,
        }])
        with uhr(30):
            self._empfange(3903, "Abfahrt in 0100 Minuten", "NE11")
            _, bekannt = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["linien_zum_abfahrtsmaximum"], ["NE11"])
        self.assertEqual(daten["letzter_empfang_je_maximumlinie"], {"NE11": "2026-10-25T08:00:30.000Z"})
        self.assertEqual(bekannt.maximumzeiten, daten["letzter_empfang_je_maximumlinie"])
        self.assertEqual(bekannt.abfahrtsmaxima, [{
            "text": "Höchster Wert: 100 Minuten Linie NE11 · Zuletzt gemeldet: 25.10.2026, 09:00:30 Uhr", "versteckt": False,
        }])
        self.assertEqual(set(daten["linien_je_ziel"][gruppe]), {"140", "180", "NE11"})
        with uhr(3 * 86400):
            self._starte_neu()
            wiederhergestellt = self.client.get("/api/fahrtziele").get_json()
            self.assertEqual(wiederhergestellt["linien_zum_abfahrtsmaximum"], ["NE11"])
            self.assertEqual(wiederhergestellt["letzter_empfang_je_maximumlinie"], {"NE11": "2026-10-25T08:00:30.000Z"})


    def test_jede_linie_erhält_eigenen_höchstwert_und_dessen_letzten_empfang(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            self._empfange(4000, "Abfahrt in 99 Minuten", "180")
        with uhr(10):
            self._empfange(4001, "Abfahrt in 29 Minuten", "145")
        with uhr(20):
            self._empfange(4000, "Abfahrt in 3 Minuten", "180")
        with uhr(30):
            self._empfange(4001, "Abfahrt in 0029 Minuten", "145")
        with uhr(40):
            self._empfange(4002, "Essen Hbf", "140")
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        erwartet = {
            "180": {"minuten": "99", "empfangen_um": "2026-10-25T08:00:00.000Z"},
            "145": {"minuten": "29", "empfangen_um": "2026-10-25T08:00:30.000Z"},
        }
        self.assertEqual(daten["abfahrtsmaximum_je_linie"], erwartet)
        self.assertEqual(daten["linien_je_ziel"][gruppe], ["145", "180"])
        self.assertEqual(liste.linien_je_ziel[gruppe], ["145", "180"])
        self.assertEqual(liste.linienmaxima_je_ziel, {gruppe: {"145": "29", "180": "99"}, "Essen Hbf": {}})
        self.assertEqual(liste.linienmaximumtexte_je_ziel[gruppe], {
            "145": "Höchster Wert: 29 Minuten", "180": "Höchster Wert: 99 Minuten",
        })
        self.assertEqual(liste.empfangszeiten_je_ziel[gruppe], {
            "145": "2026-10-25T08:00:30.000Z", "180": "2026-10-25T08:00:00.000Z",
        })
        self.assertEqual(liste.empfangstexte_je_ziel[gruppe], {
            "145": "Zuletzt mit diesem Wert gemeldet: 25.10.2026, 09:00:30 Uhr",
            "180": "Zuletzt mit diesem Wert gemeldet: 25.10.2026, 09:00:00 Uhr",
        })
        self.assertEqual(daten["letzter_empfang_je_ziellinie"][gruppe]["180"], "2026-10-25T08:00:20.000Z")
        self.assertEqual(liste.empfangstexte_je_ziel["Essen Hbf"], {"140": "Zuletzt gemeldet: 25.10.2026, 09:00:40 Uhr"})
        with uhr(3 * 86400):
            self._starte_neu()
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"], [])
            wiederhergestellt = self.client.get("/api/fahrtziele").get_json()
            self.assertEqual(wiederhergestellt["abfahrtsmaximum_je_linie"], erwartet)
        with uhr(3 * 86400 + 10):
            self._empfange(4001, "Abfahrt in 2 Minuten", "145")
            self.assertEqual(self.client.get("/api/fahrtziele").get_json()["abfahrtsmaximum_je_linie"], erwartet)

    def test_eigene_linienhöchstwerte_vereinen_schreibweisen_und_behalten_nullzeiten(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(0):
            for kennung, (ziel, linie) in enumerate([
                ("Abfahrt in 09 Minuten", "NE11"), ("Abfahrt in 9 Minuten", "ne11"),
                ("Abfahrt in 10 Minuten", "2"), ("Abfahrt in 11 Minuten", "2"),
                ("Abfahrt in 0 Minuten", "10"), ("Abfahrt in 1 Minute", "101"),
                (gruppe, "U11"),
            ], 4100):
                self._empfange(kennung, ziel, linie)
            roh = self.dienst.lade_fahrtziele()
        roh["letzter_empfang_je_ziellinie"] = {
            "Abfahrt in 09 Minuten": {"NE11": "2026-10-25T10:00:00+02:00"},
            "Abfahrt in 9 Minuten": {"ne11": "2026-10-25T09:15:00+01:00"},
            "Abfahrt in 10 Minuten": {"2": "2026-10-25T09:30:00Z"},
            "Abfahrt in 11 Minuten": {"2": None},
            "Abfahrt in 0 Minuten": {"10": None},
            "Abfahrt in 1 Minute": {"101": "2026-10-25T08:20:00Z"},
            gruppe: {"U11": "2026-10-25T09:40:00Z"},
        }
        original = deepcopy(roh)
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        werte = {linie.casefold(): wert for linie, wert in daten["abfahrtsmaximum_je_linie"].items()}
        self.assertEqual(werte, {
            "ne11": {"minuten": "9", "empfangen_um": "2026-10-25T09:15:00+01:00"},
            "2": {"minuten": "11", "empfangen_um": None},
            "10": {"minuten": "0", "empfangen_um": None},
            "101": {"minuten": "1", "empfangen_um": "2026-10-25T08:20:00Z"},
            "u11": {"minuten": None, "empfangen_um": None},
        })
        self.assertEqual([linie.casefold() for linie in daten["linien_je_ziel"][gruppe]], ["101", "ne11", "2", "10", "u11"])
        self.assertEqual(set(daten["abfahrtsmaximum_je_linie"]), set(daten["linien_je_ziel"][gruppe]))
        self.assertEqual(liste.linienmaximumtexte_je_ziel[gruppe]["101"], "Höchster Wert: 1 Minute")
        self.assertEqual(liste.linienmaxima_je_ziel[gruppe]["10"], "0")
        self.assertIsNone(liste.linienmaxima_je_ziel[gruppe]["U11"])
        self.assertIsNone(liste.empfangszeiten_je_ziel[gruppe]["2"])
        self.assertIsNone(liste.empfangszeiten_je_ziel[gruppe]["U11"])
        self.assertEqual(roh, original)

    def test_neumarkierung_folgt_dauerhaftem_erstempfang_statt_wiederholungen(self) -> None:
        with uhr(0):
            self._empfange(4500, "Neues Ziel", "140")
            _, liste = self._lese()
            self.assertNotIn("hidden", liste.neumarken["Neues Ziel"])
        with uhr(3600):
            self._empfange(4501, "NEUES ZIEL", "180")
            _, liste = self._lese()
            self.assertNotIn("hidden", liste.neumarken["Neues Ziel"])
            self.assertEqual(liste.zielattribute["Neues Ziel"]["data-erster-empfang"],
                             "2026-10-25T08:00:00.000Z")
        with uhr(86400):
            self._starte_neu()
            self._empfange(4502, "Neues Ziel", "190")
            _, liste = self._lese()
            self.assertIn("hidden", liste.neumarken["Neues Ziel"])
            self.assertEqual(liste.ziele, ["Neues Ziel"])
            self.assertEqual(liste.zielattribute["Neues Ziel"]["data-erster-empfang"],
                             "2026-10-25T08:00:00.000Z")
            self.assertEqual(liste.linien_je_ziel["Neues Ziel"], ["190", "180", "140"])

    def test_neumarkierung_verwendet_serverzeit_und_exakte_24_stunden_grenze(self) -> None:
        erste_zeiten = {
            "Altbestand": None,
            "Gerade neu": "2026-10-26T08:00:00.000Z",
            "Noch neu": "2026-10-25T08:00:00.001Z",
            "Genau 24 Stunden": "2026-10-25T08:00:00.000Z",
            "Schon länger bekannt": "2026-10-25T07:59:59.999Z",
            "Zukünftige Zeit": "2026-10-26T08:00:00.001Z",
        }
        with uhr(86400):
            for kennung, ziel in enumerate(erste_zeiten, 4200):
                self._empfange(kennung, ziel)
            roh = self.dienst.lade_fahrtziele()
        roh["erster_empfang_je_ziel"] = erste_zeiten
        vorher = deepcopy(roh)
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
            antwort, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["erster_empfang_je_ziel"], erste_zeiten)
        self.assertEqual(liste.elemente["fahrtzielliste"]["data-serverzeit"], roh["status"]["serverzeit"])
        for ziel, zeit in erste_zeiten.items():
            with self.subTest(ziel=ziel):
                neu = ziel in {"Gerade neu", "Noch neu"}
                self.assertEqual("ziel-neu" in liste.zielattribute[ziel].get("class", "").split(), neu)
                self.assertEqual("hidden" not in liste.neumarken[ziel], neu)
                self.assertEqual(liste.zielattribute[ziel]["data-erster-empfang"], zeit or "")
        self.assertIn("Erstmals empfangen: 26.10.2026, 09:00:00 Uhr", antwort.get_data(as_text=True))
        self.assertIn("Neu · 24h", antwort.get_data(as_text=True))
        self.assertEqual(roh, vorher)

    def test_neue_minutenvariante_verjüngt_alte_oder_unbekannte_gruppe_nicht(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(2 * 86400):
            self._empfange(4300, "Abfahrt in 3 Minuten", "140")
            self._empfange(4301, "Abfahrt in 99 Minuten", "180")
            roh = self.dienst.lade_fahrtziele()
        for älteste_zeit in (None, "2026-10-25T08:00:00.000Z"):
            with self.subTest(älteste_zeit=älteste_zeit):
                roh["erster_empfang_je_ziel"] = {
                    "Abfahrt in 3 Minuten": älteste_zeit,
                    "Abfahrt in 99 Minuten": "2026-10-27T08:00:00.000Z",
                }
                vorher = deepcopy(roh)
                with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
                    _, liste = self._lese()
                    daten = self.client.get("/api/fahrtziele").get_json()
                self.assertEqual(daten["erster_empfang_je_ziel"], {gruppe: älteste_zeit})
                self.assertIn("hidden", liste.neumarken[gruppe])
                self.assertNotIn("ziel-neu", liste.zielattribute[gruppe].get("class", "").split())
                self.assertEqual(daten["höchste_abfahrtsminuten"], "99")
                self.assertEqual(daten["abfahrtsmaximum_je_linie"]["140"]["minuten"], "3")
                self.assertEqual(roh, vorher)

    def test_neue_minutengruppe_nimmt_früheste_zeit_auch_über_zeitzonen(self) -> None:
        gruppe = "Abfahrt in … Minuten"
        with uhr(86400):
            for kennung, ziel in enumerate(["Abfahrt in 3 Minuten", "Abfahrt in 99 Minuten", gruppe], 4400):
                self._empfange(kennung, ziel)
            roh = self.dienst.lade_fahrtziele()
        roh["erster_empfang_je_ziel"] = {
            "Abfahrt in 3 Minuten": "2026-10-26T09:00:00+02:00",
            "Abfahrt in 99 Minuten": "2026-10-26T08:30:00+01:00",
            gruppe: "2026-10-26T07:15:00Z",
        }
        with mock.patch.object(self.dienst, "lade_fahrtziele", return_value=roh):
            _, liste = self._lese()
            daten = self.client.get("/api/fahrtziele").get_json()
        self.assertEqual(daten["erster_empfang_je_ziel"], {gruppe: "2026-10-26T09:00:00+02:00"})
        self.assertNotIn("hidden", liste.neumarken[gruppe])
        self.assertIn("ziel-neu", liste.zielattribute[gruppe]["class"].split())


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
