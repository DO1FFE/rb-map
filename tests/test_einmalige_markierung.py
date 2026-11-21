"""Prüft feste einmalige Markierungen ohne erfundene Ziel-Erstempfänge."""
from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from app import erstelle_app
from fahrtziele import fasse_abfahrtsziele_zusammen, lade_einmalige_zielmarkierung
from positionsspeicher import Positionsspeicher
from tests.test_fahrtziele import Listenleser
from tests.test_positionsspeicher import ANFANG, uhr
from tests.test_zaepp_app import AUFGEZEICHNETE_MELDUNG


class EinmaligeMarkierungTest(unittest.TestCase):
    def setUp(self):
        verzeichnis = tempfile.TemporaryDirectory(prefix="einmalige-zielmarkierung-")
        self.addCleanup(verzeichnis.cleanup)
        self.pfad = Path(verzeichnis.name)
        self.datei = self.pfad / "markierungen.json"
        self.datenbank = self.pfad / "positionen.sqlite3"
        self.frist = {"von": self._zeit(0), "bis": self._zeit(86400)}
        self.auswahl = ["Mülheim Hbf", "Abfahrt in 49 Minuten"]
        self._schreibe({**self.frist, "ziele": self.auswahl})
        speicher = Positionsspeicher(self.datenbank)
        speicher.speichere_fahrtziele([
            *self.auswahl, "Essen Hbf", "Abfahrt in 3 Minuten", "Nur alter Bestand"])
        speicher.schließe()
        self.konfiguration = {
            "GTFS_CACHE_DB": str(self.pfad / "haltestellen.sqlite3"),
            "GTFS_STATIC_ZIP": str(self.pfad / "fahrplan.zip"),
            "ESSEN_GRENZE_GEOJSON": str(self.pfad / "grenze.geojson"),
            "GTFS_AUTO_IMPORT": False,
            "ZAEPP_AUTO_START": False,
            "ZAEPP_CACHE_DB": str(self.datenbank),
            "ZAEPP_ZIELMARKIERUNGEN": str(self.datei),
        }

    @staticmethod
    def _zeit(sekunden):
        return (ANFANG + timedelta(seconds=sekunden)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _schreibe(self, daten):
        self.datei.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")

    def _app(self):
        app = erstelle_app(self.konfiguration)
        app.config["TESTING"] = True
        self.addCleanup(app.config["realtime_dienst"].stop)
        return app

    def _empfange(self, app, ziel, linie="140", kennung=1001):
        daten = {**AUFGEZEICHNETE_MELDUNG, "vehicleId": kennung,
                 "direction": ziel, "line": linie, "lineId": linie}
        app.config["realtime_dienst"].verarbeite_nachricht(
            f"ivanto/prod/evag/vehiclelivedata/{kennung}", json.dumps(daten, ensure_ascii=False).encode())

    def _erstzeiten(self):
        with sqlite3.connect(self.datenbank) as db:
            return dict(db.execute("SELECT ziel, zuerst_empfangen_utc FROM fahrtziele"))

    def test_feste_frist_hat_exakte_grenzen_und_erfindet_keine_erstzeiten(self):
        with uhr(-1):
            app = self._app()
        vorher = self._erstzeiten()
        for sekunden, aktiv in ((-1, False), (0, True), (86399.999, True), (86400, False), (172800, False)):
            with self.subTest(sekunden=sekunden), uhr(sekunden):
                client = app.test_client()
                api = client.get("/api/fahrtziele").get_json()
                antwort = client.get("/liste")
                self.assertEqual(antwort.status_code, 200)
                html = Listenleser(antwort.get_data(as_text=True))
                for ziel in api["ziele"]:
                    ausgewählt = ziel in {"Mülheim Hbf", "Abfahrt in … Minuten"}
                    self.assertEqual(api["einmalige_markierung_je_ziel"][ziel], self.frist if ausgewählt else None)
                    self.assertIsNone(api["erster_empfang_je_ziel"][ziel])
                    self.assertEqual("ziel-neu" in html.zielattribute[ziel].get("class", "").split(), aktiv and ausgewählt)
                    self.assertEqual("hidden" not in html.neumarken[ziel], aktiv and ausgewählt)
                self.assertEqual(set(api["einmalige_markierung_je_ziel"]), set(api["ziele"]))
        self.assertEqual(self._erstzeiten(), vorher)

    def test_neustarts_und_erneute_meldungen_verlängern_die_frist_nicht(self):
        datei_vorher = self.datei.read_bytes()
        with uhr(0):
            app = self._app()
            self._empfange(app, "Mülheim Hbf", "140")
            self._empfange(app, "Abfahrt in 49 Minuten", "180")
            self._empfange(app, "Abfahrt in 3 Minuten", "140")
            vorher = app.test_client().get("/api/fahrtziele").get_json()
            app.config["realtime_dienst"].stop()
        for sekunden in (3600, 86400, 172800):
            with self.subTest(sekunden=sekunden), uhr(sekunden):
                neu = self._app()
                self._empfange(neu, "MÜLHEIM HBF", "NE11")
                daten = neu.test_client().get("/api/fahrtziele").get_json()
                self.assertEqual(daten["einmalige_markierung_je_ziel"], vorher["einmalige_markierung_je_ziel"])
                self.assertEqual(daten["erster_empfang_je_ziel"], vorher["erster_empfang_je_ziel"])
                self.assertEqual(daten["abfahrtsmaximum_je_linie"], vorher["abfahrtsmaximum_je_linie"])
                self.assertEqual(set(daten["linien_je_ziel"]["Mülheim Hbf"]), {"140", "NE11"})
                html = Listenleser(neu.test_client().get("/liste").get_data(as_text=True))
                self.assertEqual("hidden" not in html.neumarken["Mülheim Hbf"], sekunden < 86400)
                neu.config["realtime_dienst"].stop()
        self.assertEqual(self.datei.read_bytes(), datei_vorher)
        self.assertTrue(all(zeit is None for zeit in self._erstzeiten().values()))

    def test_regulär_neue_ziele_behalten_ihren_eigenen_24_stunden_ablauf(self):
        with uhr(0):
            app = self._app()
        with uhr(3600):
            self._empfange(app, "Tatsächlich neues Ziel")
        for sekunden, regulär_neu in ((86400, True), (90000, False)):
            with self.subTest(sekunden=sekunden), uhr(sekunden):
                client = app.test_client()
                daten = client.get("/api/fahrtziele").get_json()
                html = Listenleser(client.get("/liste").get_data(as_text=True))
                self.assertEqual(daten["erster_empfang_je_ziel"]["Tatsächlich neues Ziel"], self._zeit(3600))
                self.assertIsNone(daten["einmalige_markierung_je_ziel"]["Tatsächlich neues Ziel"])
                self.assertIn("hidden", html.neumarken["Mülheim Hbf"])
                self.assertEqual("hidden" not in html.neumarken["Tatsächlich neues Ziel"], regulär_neu)

    def test_41_ausgewählte_rohziele_ergeben_32_markierte_anzeigen_ohne_fremdziele(self):
        ausgewählt = [f"Ziel {nummer}" for nummer in range(31)] + [f"Abfahrt in {nummer} Minuten" for nummer in range(40, 50)]
        ziele = [*ausgewählt, "Nicht ausgewählt", "Abfahrt in 3 Minuten"]
        daten = {"ziele": ziele, "erster_empfang_je_ziel": dict.fromkeys(ziele),
                 "linien_je_ziel": {ziel: ["140"] for ziel in ziele},
                 "letzter_empfang_je_ziellinie": {ziel: {"140": self._zeit(-3600)} for ziel in ziele}}
        markierung = {**self.frist, "ziele": ausgewählt}
        vorher = deepcopy(daten)
        auswahl_vorher = deepcopy(markierung)
        ohne = fasse_abfahrtsziele_zusammen(daten)
        mit = fasse_abfahrtsziele_zusammen(daten, markierung)
        self.assertEqual(sum(frist is not None for frist in mit["einmalige_markierung_je_ziel"].values()), 32)
        self.assertIsNone(mit["einmalige_markierung_je_ziel"]["Nicht ausgewählt"])
        self.assertEqual(mit["einmalige_markierung_je_ziel"]["Abfahrt in … Minuten"], self.frist)
        self.assertIsNone(mit["erster_empfang_je_ziel"]["Abfahrt in … Minuten"])
        for schlüssel in ohne:
            if schlüssel != "einmalige_markierung_je_ziel":
                self.assertEqual(mit[schlüssel], ohne[schlüssel])
        self.assertEqual(daten, vorher)
        self.assertEqual(markierung, auswahl_vorher)

    def test_auswahl_normalisiert_umlaute_leerzeichen_und_großschreibung(self):
        self._schreibe({**self.frist, "ziele": ["  MU\u0308LHEIM\tHBF  "]})
        with uhr(0):
            app = self._app()
            daten = app.test_client().get("/api/fahrtziele").get_json()
        self.assertEqual(daten["einmalige_markierung_je_ziel"]["Mülheim Hbf"], self.frist)
        self.assertEqual(sum(wert is not None for wert in daten["einmalige_markierung_je_ziel"].values()), 1)

    def test_fehlende_oder_deaktivierte_datei_ergänzt_keine_einmaligen_markierungen(self):
        for pfad in (None, self.pfad / "fehlt.json"):
            with self.subTest(pfad=pfad), uhr(0):
                self.konfiguration["ZAEPP_ZIELMARKIERUNGEN"] = pfad
                app = self._app()
                daten = app.test_client().get("/api/fahrtziele").get_json()
                self.assertTrue(all(wert is None for wert in daten["einmalige_markierung_je_ziel"].values()))

    def test_ungültige_fristen_oder_doppelte_ziele_werden_abgelehnt(self):
        gültig = {**self.frist, "ziele": self.auswahl}
        for änderung in (
                {"bis": self._zeit(86401)}, {"bis": self._zeit(-1)},
                {"von": "2026-10-25"}, {"von": None}, {"ziele": []},
                {"ziele": ["Mülheim Hbf", "MÜLHEIM HBF"]}, {"ziele": ["Unbekannt"]},
                {"ziele": [17]}, {"ziele": "Mülheim Hbf"}):
            with self.subTest(änderung=änderung):
                self._schreibe({**gültig, **änderung})
                with self.assertRaises(ValueError):
                    lade_einmalige_zielmarkierung(self.datei)
        with uhr(0), self.assertLogs("app", level="WARNING") as protokoll:
            app = self._app()
            antwort = app.test_client().get("/api/fahrtziele")
        self.assertEqual(antwort.status_code, 200)
        self.assertTrue(all(wert is None for wert in antwort.get_json()["einmalige_markierung_je_ziel"].values()))
        self.assertIn("wird nicht angewendet", " ".join(protokoll.output))


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
