"""Offline-Prüfungen der ZÄPP-Verarbeitung bis zu den öffentlichen Flask-APIs."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from app import erstelle_app
from tests.test_positionsspeicher import uhr
from zaepp_daten import ANZEIGEZEITRÄUME, ZaeppDienst


# Aufgezeichnete Feldbelegung aus der ZÄPP-Analyse; kein aktueller Live-Stand.
AUFGEZEICHNETE_MELDUNG = {
    "category": 5,
    "direction": "Borbeck",
    "latitude": 51.470516204833984,
    "longitude": 6.942694187164307,
    "line": "140",
    "vehicleId": 1127,
    "encodedPath": "oycyHm~ji@GK",
    "offline": False,
    "lineId": "140",
    "fillLevels": ["EMPTY"],
}


class ZaeppAppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.pfad = Path(self.ordner.name)
        self.konfiguration = {
            "GTFS_CACHE_DB": str(self.pfad / "fehlender_cache.sqlite3"),
            "GTFS_STATIC_ZIP": str(self.pfad / "fehlender_fahrplan.zip"),
            "ESSEN_GRENZE_GEOJSON": str(self.pfad / "fehlende_grenze.geojson"),
            "GTFS_AUTO_IMPORT": True,
            "ZAEPP_AUTO_START": False,
            "ZAEPP_CACHE_DB": str(self.pfad / "fahrzeugpositionen.sqlite3"),
        }
        self.app = erstelle_app(self.konfiguration)
        self.dienst = self.app.config["realtime_dienst"]
        self.assertIsInstance(self.dienst, ZaeppDienst)
        self.addCleanup(self.dienst.stop)
        self.client = self.app.test_client()

    def _empfange(self, *, retained: bool = False, **änderungen) -> None:
        meldung = {**AUFGEZEICHNETE_MELDUNG, **änderungen}
        self.dienst.verarbeite_nachricht(
            f"ivanto/prod/evag/vehiclelivedata/{meldung['vehicleId']}",
            json.dumps(meldung, ensure_ascii=False).encode("utf-8"),
            retained=retained,
        )

    def test_fahrzeuge_ohne_gtfs_übernehmen_nur_belegte_felder(self) -> None:
        self._empfange()
        antwort = self.client.get("/api/fahrzeuge")
        self.assertEqual(antwort.status_code, 200)
        fahrzeug, = antwort.get_json()
        self.assertEqual(fahrzeug["linie"], "140")
        self.assertEqual(fahrzeug["ziel"], "Borbeck")
        self.assertEqual(fahrzeug["auslastungen"], ["EMPTY"])
        self.assertEqual(fahrzeug["verkehrsmittel"], "Bus")
        self.assertEqual(fahrzeug["fahrzeug_id"], "1127")
        self.assertEqual(fahrzeug["id"], "ivanto:rbe:1127")
        self.assertEqual(fahrzeug["lat"], AUFGEZEICHNETE_MELDUNG["latitude"])
        self.assertEqual(fahrzeug["lon"], AUFGEZEICHNETE_MELDUNG["longitude"])
        self.assertEqual(fahrzeug["quelle"], "zaepp")
        self.assertEqual(fahrzeug["genauigkeit"], "unbekannt")
        for feld in ("kursnummer", "trip_id", "richtung", "messzeit"):
            self.assertIsNone(fahrzeug[feld], feld)
        self.assertIsNotNone(fahrzeug["empfangen_um"])
        self.assertFalse(Path(self.konfiguration["GTFS_CACHE_DB"]).exists())

    def test_karten_und_fahrzeugabfragen_starten_keinen_gtfs_download(self) -> None:
        self._empfange()
        manager = self.app.config["datenbasis_manager"]
        with mock.patch.object(
            manager, "vorbereiten_im_hintergrund",
            side_effect=AssertionError("Die Fahrzeuganzeige darf keinen Fahrplanimport starten."),
        ), mock.patch(
            "app.lade_zip_bei_bedarf",
            side_effect=AssertionError("In diesem Test ist kein Download erlaubt."),
        ):
            for adresse in ("/", "/api/fahrzeuge", "/api/linien", "/api/status",
                            "/vehicles", "/lines", "/essen_lines"):
                with self.subTest(adresse=adresse):
                    self.assertEqual(self.client.get(adresse).status_code, 200)
        status = self.client.get("/api/status").get_json()
        self.assertEqual(status["anzahl_fahrzeuge"], 1)
        self.assertEqual(status["quelle"], "ZÄPP / ivanto")
        self.assertFalse(status["verbunden"])
        self.assertFalse(status["abonniert"])
        self.assertEqual(status["veraltet_nach_sekunden"], 60)
        self.assertFalse(status["datenbasis"]["bereit"])
        self.assertFalse(status["datenbasis"]["laeuft"])
        self.assertIsNone(self.dienst._thread)

    def test_linien_stammen_ausschließlich_aus_zäpp_meldungen(self) -> None:
        speicher = self.app.config["datenbasis_manager"].speicher
        with mock.patch.object(speicher, "bereit", return_value=True), mock.patch.object(
            speicher, "linien", side_effect=AssertionError("Keine GTFS-Linien als Ersatz verwenden."),
        ):
            self.assertEqual(self.client.get("/api/linien").get_json(), [])
            self._empfange()
            self.assertEqual(self.client.get("/api/linien").get_json(), [
                {"linie": "140", "verkehrsmittel": "Bus"},
            ])
            self.assertEqual(self.client.get("/lines").get_json(), ["140"])

    def test_fahrzeugfilter_erhalten_die_zäpp_zuordnung(self) -> None:
        self._empfange()
        self._empfange(vehicleId=1128, line="107", lineId="107", category=1)
        for filterung in ("linie=140", "line=140", "verkehrsmittel=Bus"):
            with self.subTest(filterung=filterung):
                daten = self.client.get("/api/fahrzeuge?" + filterung).get_json()
                self.assertEqual([fahrzeug["fahrzeug_id"] for fahrzeug in daten], ["1127"])
        self.assertEqual(len(self.client.get("/api/fahrzeuge?genauigkeit=unbekannt").get_json()), 2)
        self.assertEqual(self.client.get("/api/fahrzeuge?genauigkeit=gps").get_json(), [])
        self.assertEqual(self.client.get("/api/fahrzeuge?linie=999").get_json(), [])

    def test_stadtgrenze_filtert_auch_innerhalb_der_bounding_box(self) -> None:
        grenze = self.pfad / "grenze.geojson"
        grenze.write_text(json.dumps({
            "type": "Polygon",
            "coordinates": [[[7.0, 51.4], [7.1, 51.4], [7.0, 51.5], [7.0, 51.4]]],
        }), encoding="utf-8")
        self.app = erstelle_app({**self.konfiguration, "ESSEN_GRENZE_GEOJSON": str(grenze)})
        self.client = self.app.test_client()
        self.dienst = self.app.config["realtime_dienst"]
        self.addCleanup(self.dienst.stop)
        # Synthetische Koordinaten prüfen die Polygonfilterung unabhängig vom Ort des Fixtures.
        self._empfange(latitude=51.42, longitude=7.02)
        self._empfange(vehicleId=1128, latitude=51.48, longitude=7.08)
        self.assertEqual([fahrzeug["fahrzeug_id"] for fahrzeug in
                          self.client.get("/api/fahrzeuge").get_json()], ["1127"])
        self.assertEqual(self.client.get("/api/status").get_json()["stadtfilter"], "stadtgrenze")

    def test_altstände_offline_und_ablauf_entfernen_marker_aus_der_api(self) -> None:
        self._empfange(retained=True)
        self.assertEqual(self.client.get("/api/fahrzeuge").get_json(), [])
        self._empfange()
        self.assertEqual(len(self.client.get("/api/fahrzeuge").get_json()), 1)
        self._empfange(offline=True)
        self.assertEqual(self.client.get("/api/fahrzeuge").get_json(), [])
        with mock.patch("zaepp_daten.time.monotonic", return_value=100.0):
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=159.999):
            self.assertEqual(len(self.client.get("/api/fahrzeuge").get_json()), 1)
        with mock.patch("zaepp_daten.time.monotonic", return_value=160.0):
            self.assertEqual(self.client.get("/api/fahrzeuge").get_json(), [])
            self.assertEqual(self.client.get("/api/linien").get_json(), [])

    def test_kompatibilitäts_api_erfindet_keine_kursnummer(self) -> None:
        self._empfange()
        fahrzeug, = self.client.get("/vehicles?line=140").get_json()
        self.assertEqual(fahrzeug["line"], "140")
        self.assertIsNone(fahrzeug["course"])
        self.assertEqual(fahrzeug["vehicle_id"], "1127")
        self.assertEqual(fahrzeug["source"], "zaepp")
        self.assertEqual(self.client.get("/courses").get_json(), [])
        self.assertEqual(self.client.get("/missing_courses").get_json(), [])

    def test_alle_anzeigezeiträume_filtern_fahrzeuge_linien_und_status_konsistent(self) -> None:
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
        for zeitraum, beschriftung in ANZEIGEZEITRÄUME.items():
            with self.subTest(zeitraum=zeitraum):
                with mock.patch("zaepp_daten.time.monotonic", return_value=100 + zeitraum - 0.001):
                    fahrzeuge = self.client.get(f"/api/fahrzeuge?zeitraum={zeitraum}")
                    self.assertEqual(fahrzeuge.status_code, 200)
                    self.assertEqual(len(fahrzeuge.get_json()), 1)
                    self.assertEqual(len(self.client.get(f"/api/linien?zeitraum={zeitraum}").get_json()), 1)
                    status = self.client.get(f"/api/status?zeitraum={zeitraum}").get_json()
                    self.assertEqual(status["anzahl_fahrzeuge"], 1)
                    self.assertEqual(status["anzeigezeitraum_sekunden"], zeitraum)
                    self.assertEqual(status["veraltet_nach_sekunden"], 60)
                    self.assertEqual(status["speicherdauer_sekunden"], 21600)
                    self.assertIn("letzte empfangene Position", status["hinweis"])
                    self.assertIn("letzten Stunde" if zeitraum == 3600 else beschriftung, status["hinweis"])
                with mock.patch("zaepp_daten.time.monotonic", return_value=100 + zeitraum):
                    self.assertEqual(self.client.get(f"/api/fahrzeuge?zeitraum={zeitraum}").get_json(), [])
                    self.assertEqual(self.client.get(f"/api/linien?zeitraum={zeitraum}").get_json(), [])
                    self.assertEqual(self.client.get(f"/api/status?zeitraum={zeitraum}").get_json()["anzahl_fahrzeuge"], 0)

    def test_standard_bleibt_sechzig_sekunden_ohne_ältere_positionen_zu_löschen(self) -> None:
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=200):
            self.assertEqual(self.client.get("/api/fahrzeuge").get_json(), [])
            self.assertEqual(self.client.get("/api/linien").get_json(), [])
            status = self.client.get("/api/status").get_json()
            self.assertEqual(status["anzeigezeitraum_sekunden"], 60)
            self.assertEqual(status["anzahl_fahrzeuge"], 0)
            fahrzeug, = self.client.get("/api/fahrzeuge?zeitraum=21600").get_json()
            self.assertEqual(fahrzeug["status"], "veraltet")
            self.assertEqual(self.client.get("/vehicles").get_json(), [])
            self.assertEqual(self.client.get("/lines").get_json(), [])

    def test_offline_nach_61_sekunden_erhält_fahrzeug_und_linie_bei_längeren_api_zeiträumen(self) -> None:
        with uhr(0):
            self._empfange()
            vorher, = self.client.get("/api/fahrzeuge").get_json()
        with uhr(61):
            self._empfange(offline=True)
            for zeitraum, anzahl in ((60, 0), (300, 1), (60, 0), (21600, 1)):
                with self.subTest(zeitraum=zeitraum):
                    antwort = self.client.get(f"/api/fahrzeuge?zeitraum={zeitraum}&linie=140&verkehrsmittel=Bus")
                    self.assertEqual(antwort.status_code, 200)
                    self.assertEqual(antwort.headers["Cache-Control"], "no-store")
                    fahrzeuge = antwort.get_json()
                    self.assertEqual(len(fahrzeuge), anzahl)
                    linien = self.client.get(f"/api/linien?zeitraum={zeitraum}").get_json()
                    self.assertEqual(linien, [{"linie": "140", "verkehrsmittel": "Bus"}] if anzahl else [])
                    status = self.client.get(f"/api/status?zeitraum={zeitraum}").get_json()
                    self.assertEqual(status["anzahl_fahrzeuge"], anzahl)
                    self.assertEqual(status["speicherfehler"], "")
                    if anzahl:
                        self.assertEqual(fahrzeuge[0]["empfangen_um"], vorher["empfangen_um"])
                        self.assertTrue(fahrzeuge[0]["archiviert"])
                        self.assertEqual(fahrzeuge[0]["status"], "veraltet")
            self.assertEqual(self.client.get("/api/fahrzeuge?zeitraum=300&linie=999").get_json(), [])
        with uhr(300):
            self.assertEqual(self.client.get("/api/fahrzeuge?zeitraum=300").get_json(), [])
            self.assertEqual(self.client.get("/api/linien?zeitraum=300").get_json(), [])
            self.assertEqual(len(self.client.get("/api/fahrzeuge?zeitraum=21600").get_json()), 1)

    def test_sqlite_neustart_stellt_fahrzeug_und_linie_mit_originalfrist_wieder_her(self) -> None:
        with uhr(0):
            self._empfange()
            vorher, = self.client.get("/api/fahrzeuge").get_json()
        with uhr(61):
            self._empfange(offline=True)
            self.dienst.stop()
        with uhr(62, monoton=10):
            neue_app = erstelle_app(self.konfiguration)
            neuer_dienst = neue_app.config["realtime_dienst"]
            self.addCleanup(neuer_dienst.stop)
            neuer_client = neue_app.test_client()
            for zeitraum, anzahl in ((60, 0), (300, 1), (21600, 1)):
                with self.subTest(zeitraum=zeitraum):
                    fahrzeuge = neuer_client.get(f"/api/fahrzeuge?zeitraum={zeitraum}").get_json()
                    self.assertEqual(len(fahrzeuge), anzahl)
                    self.assertEqual(neuer_client.get(f"/api/linien?zeitraum={zeitraum}").get_json(),
                                     [{"linie": "140", "verkehrsmittel": "Bus"}] if anzahl else [])
                    status = neuer_client.get(f"/api/status?zeitraum={zeitraum}").get_json()
                    self.assertEqual(status["anzahl_fahrzeuge"], anzahl)
                    self.assertEqual(status["speicherfehler"], "")
                    if anzahl:
                        self.assertEqual(fahrzeuge[0]["empfangen_um"], vorher["empfangen_um"])
                        self.assertEqual(fahrzeuge[0]["status"], "veraltet")
                        self.assertTrue(fahrzeuge[0]["archiviert"])
        with uhr(299.999, monoton=247.999):
            self.assertEqual(len(neuer_client.get("/api/fahrzeuge?zeitraum=300").get_json()), 1)
        with uhr(300, monoton=248):
            self.assertEqual(neuer_client.get("/api/fahrzeuge?zeitraum=300").get_json(), [])
            self.assertEqual(len(neuer_client.get("/api/fahrzeuge?zeitraum=21600").get_json()), 1)
        with uhr(21600, monoton=21548):
            self.assertEqual(neuer_client.get("/api/fahrzeuge?zeitraum=21600").get_json(), [])
            self.assertEqual(neuer_client.get("/api/linien?zeitraum=21600").get_json(), [])
            self.assertEqual(neuer_client.get("/api/status?zeitraum=21600").get_json()["anzahl_fahrzeuge"], 0)

    def test_ungültige_und_mehrfache_zeitraumparameter_sind_deutsche_json_fehler(self) -> None:
        with mock.patch.object(self.dienst, "lade") as laden:
            for adresse in ("/api/fahrzeuge", "/api/linien", "/api/status"):
                for parameter in ("zeitraum=", "zeitraum=0", "zeitraum=-60", "zeitraum=61",
                                  "zeitraum=21601", "zeitraum=60.0", "zeitraum=true",
                                  "zeitraum=060", "zeitraum=+60", "zeitraum=60&zeitraum=60",
                                  "zeitraum=60&zeitraum=21600"):
                    with self.subTest(adresse=adresse, parameter=parameter):
                        antwort = self.client.get(f"{adresse}?{parameter}")
                        self.assertEqual(antwort.status_code, 400)
                        self.assertTrue(antwort.is_json)
                        self.assertIn("Zeitraum", antwort.get_json()["fehler"])
                        self.assertEqual(antwort.headers["Cache-Control"], "no-store")
            laden.assert_not_called()

    def test_startseite_nennt_zäpp_und_den_aktuellen_copyright_zeitraum(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("ZÄPP", html)
        self.assertNotIn("GPS wird bevorzugt", html)
        self.assertNotIn("GPS-Positionen", html)
        self.assertIn(f"© 2025 - {datetime.now().year} Erik Schauer, do1ffe@darc.de", html)

    def test_startseite_initialisiert_das_farbschema_vor_den_styles(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        skript = '<script src="/static/farbschema.js?v=20261025-darkmode1"></script>'
        self.assertIn(skript, html)
        self.assertLess(html.index(skript), html.index('<link rel="stylesheet"'))
        self.assertIn('id="farbschemaschalter"', html)
        self.assertIn('role="switch" aria-checked="false" aria-label="Dunkle Darstellung"', html)
        with self.client.get("/static/farbschema.js") as antwort:
            self.assertEqual(antwort.status_code, 200)


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
