"""Prüft Essen und Mülheim mit echten Grenzen und ausschließlich temporären Speichern."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import STANDARD_GRENZE, erstelle_app
from gtfs_cache import ESSEN_BBOX, RUHRBAHN_BEREICHE, StadtFilter
from positionsspeicher import Positionsspeicher
from tests.test_positionsspeicher import uhr
from tests.test_zaepp_app import AUFGEZEICHNETE_MELDUNG


class StadtgebietTest(unittest.TestCase):
    def setUp(self) -> None:
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner = Path(ordner.name)
        umgebung = mock.patch.dict(os.environ, {
            "RUHRBAHN_GRENZE_GEOJSON": "", "ESSEN_GRENZE_GEOJSON": "",
        })
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.konfiguration = {
            "GTFS_CACHE_DB": str(self.ordner / "haltestellen.sqlite3"),
            "GTFS_STATIC_ZIP": str(self.ordner / "fahrplan.zip"),
            "GTFS_AUTO_IMPORT": False,
            "ZAEPP_AUTO_START": False,
            "ZAEPP_CACHE_DB": str(self.ordner / "positionen.sqlite3"),
        }

    def _app(self, **änderungen):
        app = erstelle_app({**self.konfiguration, **änderungen})
        self.addCleanup(app.config["realtime_dienst"].stop)
        return app

    def _empfange(self, app, **änderungen) -> None:
        meldung = {**AUFGEZEICHNETE_MELDUNG, **änderungen}
        app.config["realtime_dienst"].verarbeite_nachricht(
            f"ivanto/prod/evag/vehiclelivedata/{meldung['vehicleId']}",
            json.dumps(meldung, ensure_ascii=False).encode("utf-8"),
        )

    def test_standard_nimmt_beide_städte_auf_und_schließt_nachbarstädte_aus(self) -> None:
        app = self._app()
        self._empfange(app)
        self._empfange(app, vehicleId=9001, latitude=51.4308, longitude=6.8864,
                      line="133", direction="Mülheim Hbf")
        self._empfange(app, vehicleId=9002, latitude=51.4298, longitude=6.7761)
        self._empfange(app, vehicleId=9003, latitude=51.4745, longitude=6.8518)
        client = app.test_client()
        fahrzeuge = client.get("/api/fahrzeuge").get_json()
        self.assertEqual({fahrzeug["fahrzeug_id"] for fahrzeug in fahrzeuge}, {"1127", "9001"})
        self.assertEqual({linie["linie"] for linie in client.get("/api/linien").get_json()}, {"133", "140"})
        status = client.get("/api/status").get_json()
        self.assertEqual(status["anzeigegebiet"], "Essen und Mülheim an der Ruhr")
        self.assertEqual(status["stadtfilter"], "stadtgrenze")

    def test_fahrt_von_essen_nach_mülheim_bleibt_aktiv_und_archiviert_erst_außerhalb(self) -> None:
        with uhr(0):
            app = self._app()
            self._empfange(app)
        client = app.test_client()
        with uhr(15):
            self._empfange(app, latitude=51.4308, longitude=6.8864)
            fahrzeug, = client.get("/api/fahrzeuge").get_json()
            self.assertEqual(fahrzeug["fahrzeug_id"], "1127")
            self.assertEqual((fahrzeug["lat"], fahrzeug["lon"]), (51.4308, 6.8864))
            self.assertFalse(fahrzeug["archiviert"])
        with uhr(30):
            self._empfange(app, latitude=51.4298, longitude=6.7761)
            self.assertEqual(client.get("/api/fahrzeuge").get_json(), [])
            archiviert, = client.get("/api/fahrzeuge?zeitraum=300").get_json()
            self.assertTrue(archiviert["archiviert"])
            self.assertEqual(archiviert["empfangen_um"], fahrzeug["empfangen_um"])
            self.assertEqual((archiviert["lat"], archiviert["lon"]), (51.4308, 6.8864))

    def test_neustart_erhält_mülheim_position_mit_originalfrist_und_prüft_grenzen_erneut(self) -> None:
        with uhr(0):
            app = self._app()
            self._empfange(app)
            self._empfange(app, vehicleId=9001, latitude=51.4308, longitude=6.8864, line="133")
            vorher = app.test_client().get("/api/fahrzeuge").get_json()
            app.config["realtime_dienst"].stop()
            speicher = Positionsspeicher(self.konfiguration["ZAEPP_CACHE_DB"])
            try:
                speicher.speichere({**vorher[0], "fahrzeug_id": "9002", "id": "ivanto:rbe:9002",
                                   "lat": 51.4298, "lon": 6.7761})
            finally:
                speicher.schließe()
        with uhr(120, monoton=10):
            neuer_client = self._app().test_client()
            self.assertEqual(neuer_client.get("/api/fahrzeuge").get_json(), [])
            fahrzeuge = neuer_client.get("/api/fahrzeuge?zeitraum=300").get_json()
            self.assertEqual({fahrzeug["fahrzeug_id"] for fahrzeug in fahrzeuge}, {"1127", "9001"})
            for fahrzeug in fahrzeuge:
                original = next(alt for alt in vorher if alt["id"] == fahrzeug["id"])
                self.assertEqual(fahrzeug["empfangen_um"], original["empfangen_um"])
                self.assertEqual(fahrzeug["status"], "veraltet")
        with uhr(300, monoton=190):
            self.assertEqual(neuer_client.get("/api/fahrzeuge?zeitraum=300").get_json(), [])
            self.assertEqual(len(neuer_client.get("/api/fahrzeuge?zeitraum=21600").get_json()), 2)

    def test_ersatzgebiet_ist_vereinigung_statt_großem_rechteck(self) -> None:
        for inhalt in (None, "kaputt", '{"type":"FeatureCollection","features":[]}'):
            with self.subTest(inhalt=inhalt):
                pfad = self.ordner / "grenze.geojson"
                if inhalt is not None:
                    pfad.write_text(inhalt, encoding="utf-8")
                stadt_filter = StadtFilter.aus_cache_oder_bbox(pfad, ersatzgebiete=RUHRBAHN_BEREICHE)
                self.assertEqual(stadt_filter.quelle, "bbox")
                self.assertTrue(stadt_filter.enthaelt(51.45, 7.01))
                self.assertTrue(stadt_filter.enthaelt(51.4308, 6.82))
                # Im umfassenden Rechteck, aber weder in Essens noch Mülheims Teilrechteck.
                self.assertFalse(stadt_filter.enthaelt(51.54, 6.82))
                self.assertFalse(stadt_filter.enthaelt(51.43, 6.77))

    def test_bisheriger_einzelstadtfilter_bleibt_essen(self) -> None:
        stadt_filter = StadtFilter.aus_cache_oder_bbox(self.ordner / "fehlt.geojson")
        self.assertEqual(stadt_filter.bbox, ESSEN_BBOX)
        self.assertFalse(stadt_filter.enthaelt(51.4308, 6.82))
        app = self._app(ESSEN_GRENZE_GEOJSON=str(STANDARD_GRENZE.parent / "essen_grenze.geojson"))
        self._empfange(app, latitude=51.4308, longitude=6.8864)
        self.assertEqual(app.test_client().get("/api/fahrzeuge").get_json(), [])
        self.assertEqual(app.test_client().get("/api/status").get_json()["anzeigegebiet"], "Essen")

    def test_eigene_ruhrbahngrenze_hat_vorrang_vor_alter_konfiguration(self) -> None:
        eigene_grenze = self.ordner / "eigenes_gebiet.geojson"
        eigene_grenze.write_text(json.dumps({
            "type": "Polygon",
            "coordinates": [[[6.8, 51.4], [6.9, 51.4], [6.9, 51.45], [6.8, 51.45], [6.8, 51.4]]],
        }), encoding="utf-8")
        app = self._app(RUHRBAHN_GRENZE_GEOJSON=str(eigene_grenze),
                        ESSEN_GRENZE_GEOJSON=str(STANDARD_GRENZE.parent / "essen_grenze.geojson"))
        self._empfange(app)
        self._empfange(app, vehicleId=9001, latitude=51.4308, longitude=6.8864)
        fahrzeug, = app.test_client().get("/api/fahrzeuge").get_json()
        self.assertEqual(fahrzeug["fahrzeug_id"], "9001")
        self.assertEqual(app.test_client().get("/api/status").get_json()["anzeigegebiet"],
                         "Konfiguriertes Anzeigegebiet")


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
