from __future__ import annotations

import json
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from unittest import mock
from zipfile import ZipFile

from google.transit import gtfs_realtime_pb2

from app import DatenbasisManager, STANDARD_GRENZE, erstelle_app
from gtfs_cache import GTFSSpeicher, StadtFilter, baue_gtfs_cache, sekunden_aus_gtfs_zeit
from live_daten import CACHE_SEKUNDEN, RealtimeDienst


class LiveOepnvTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.ordner = Path(self.tempdir.name)
        self.zip_pfad = self.ordner / "mini_gtfs.zip"
        self.db_pfad = self.ordner / "gtfs.sqlite3"
        self._schreibe_mini_gtfs(self.zip_pfad)
        self.stadt_filter = StadtFilter()
        baue_gtfs_cache(self.zip_pfad, self.db_pfad, self.stadt_filter)
        self.speicher = GTFSSpeicher(self.db_pfad)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_gtfs_zeit_erlaubt_stunden_ueber_24(self) -> None:
        self.assertEqual(sekunden_aus_gtfs_zeit("25:01:02"), 90062)
        self.assertIsNone(sekunden_aus_gtfs_zeit("kaputt"))

    def test_import_filtert_fahrten_mit_essen_haltestelle(self) -> None:
        self.assertTrue(self.speicher.hat_fahrt("essen-trip"))
        self.assertFalse(self.speicher.hat_fahrt("auswaerts-trip"))
        fahrt = self.speicher.lade_fahrt("essen-trip")
        self.assertIsNotNone(fahrt)
        self.assertEqual(fahrt["nummer"], "107")
        self.assertEqual(len(fahrt["halte"]), 3)

    def test_stadtgrenze_geojson_liefert_polygon_und_bbox(self) -> None:
        grenze = self.ordner / "grenze.geojson"
        grenze.write_text(
            """
            {
              "type": "Polygon",
              "coordinates": [[
                [7.0, 51.4],
                [7.1, 51.4],
                [7.1, 51.5],
                [7.0, 51.5],
                [7.0, 51.4]
              ]]
            }
            """,
            encoding="utf-8",
        )

        stadt_filter = StadtFilter.aus_geojson(grenze)

        self.assertEqual(stadt_filter.quelle, "stadtgrenze")
        self.assertEqual(stadt_filter.bbox, (51.4, 7.0, 51.5, 7.1))
        self.assertTrue(stadt_filter.enthaelt(51.45, 7.05))
        self.assertFalse(stadt_filter.enthaelt(51.55, 7.05))

    def test_schaetzt_position_zwischen_zwei_halten(self) -> None:
        jetzt = int(datetime(2026, 5, 18, 12, 5, tzinfo=timezone.utc).timestamp())
        feed = self._trip_update_feed(jetzt)
        dienst = RealtimeDienst(self.speicher, self.stadt_filter, "http://example.invalid/feed.pb")

        with mock.patch("live_daten.time.time", return_value=jetzt):
            daten = dienst._verarbeite(feed, None)

        self.assertEqual(daten["status"]["anzahl_fahrzeuge"], 1)
        fahrzeug = daten["fahrzeuge"][0]
        self.assertEqual(fahrzeug["linie"], "107")
        self.assertEqual(fahrzeug["quelle"], "geschaetzt")
        self.assertEqual(fahrzeug["kursnummer"], "wagen-1")
        self.assertEqual(fahrzeug["status"], "faehrt")
        self.assertAlmostEqual(fahrzeug["lat"], 51.455, places=3)
        self.assertAlmostEqual(fahrzeug["lon"], 7.015, places=3)

    def test_gps_hat_vorrang_vor_schaetzung(self) -> None:
        jetzt = int(datetime(2026, 5, 18, 12, 5, tzinfo=timezone.utc).timestamp())
        feed = self._trip_update_feed(jetzt)
        gps_feed = gtfs_realtime_pb2.FeedMessage()
        gps_feed.header.gtfs_realtime_version = "2.0"
        gps_feed.header.timestamp = jetzt
        entity = gps_feed.entity.add()
        entity.id = "gps-1"
        vehicle = entity.vehicle
        vehicle.trip.trip_id = "essen-trip"
        vehicle.position.latitude = 51.46
        vehicle.position.longitude = 7.02
        vehicle.timestamp = jetzt

        dienst = RealtimeDienst(self.speicher, self.stadt_filter, "http://example.invalid/feed.pb")
        with mock.patch("live_daten.time.time", return_value=jetzt):
            daten = dienst._verarbeite(feed, gps_feed)

        fahrzeug = daten["fahrzeuge"][0]
        self.assertEqual(fahrzeug["quelle"], "gps")
        self.assertEqual(fahrzeug["kursnummer"], "essen-trip")
        self.assertAlmostEqual(fahrzeug["lat"], 51.46, places=5)
        self.assertAlmostEqual(fahrzeug["lon"], 7.02, places=5)

    def test_alte_feeddaten_werden_markiert(self) -> None:
        jetzt = int(datetime(2026, 5, 18, 12, 5, tzinfo=timezone.utc).timestamp())
        feed = self._trip_update_feed(jetzt - 300, zeitbasis=jetzt)
        dienst = RealtimeDienst(self.speicher, self.stadt_filter, "http://example.invalid/feed.pb")

        with mock.patch("live_daten.time.time", return_value=jetzt):
            daten = dienst._verarbeite(feed, None)

        self.assertEqual(daten["fahrzeuge"][0]["status"], "veraltet")
        self.assertEqual(daten["fahrzeuge"][0]["genauigkeit"], "ungenau")

    def test_veralteter_cache_startet_hintergrundaktualisierung(self) -> None:
        dienst = RealtimeDienst(self.speicher, self.stadt_filter, "http://example.invalid/feed.pb")
        alter_cache = {
            "fahrzeuge": [],
            "linien": [],
            "status": {"anzahl_fahrzeuge": 1, "hinweis": "alt"},
        }
        neuer_cache = {
            "fahrzeuge": [],
            "linien": [],
            "status": {"anzahl_fahrzeuge": 2, "hinweis": "neu"},
        }
        gestartet = Event()
        freigabe = Event()

        def aktualisieren() -> dict:
            gestartet.set()
            freigabe.wait(2)
            return neuer_cache

        dienst._cache = {"zeit": 1.0, "daten": alter_cache}
        dienst._aktualisieren = aktualisieren  # type: ignore[method-assign]

        with mock.patch("live_daten.time.time", return_value=1.0 + CACHE_SEKUNDEN + 1):
            daten = dienst.lade()

        self.assertEqual(daten["status"]["anzahl_fahrzeuge"], 1)
        self.assertTrue(daten["status"]["aktualisierung_laeuft"])
        self.assertTrue(gestartet.wait(1))
        freigabe.set()
        for _ in range(30):
            if not dienst._aktualisierung_laeuft:
                break
            time.sleep(0.02)
        self.assertFalse(dienst._aktualisierung_laeuft)

    def test_api_liefert_deutsche_felder(self) -> None:
        app = erstelle_app(
            {
                "GTFS_CACHE_DB": str(self.db_pfad),
                "GTFS_STATIC_ZIP": str(self.zip_pfad),
                "GTFS_AUTO_IMPORT": False,
                "ZAEPP_AUTO_START": False,
                "ZAEPP_CACHE_DB": None,
            }
        )
        app.config["realtime_dienst"].verarbeite_nachricht(
            "ivanto/prod/evag/vehiclelivedata/1127",
            json.dumps({
                "vehicleId": 1127,
                "line": "107",
                "category": 1,
                "direction": "Essen Nord",
                "latitude": 51.45,
                "longitude": 7.01,
                "offline": False,
            }).encode("utf-8"),
        )

        antwort = app.test_client().get("/api/fahrzeuge?linie=107")
        self.assertEqual(antwort.status_code, 200)
        daten = antwort.get_json()
        self.assertEqual(daten[0]["linie"], "107")
        self.assertIn("verkehrsmittel", daten[0])
        self.assertIsNone(daten[0]["kursnummer"])
        self.assertEqual(daten[0]["fahrzeug_id"], "1127")
        self.assertEqual(daten[0]["quelle"], "zaepp")

    def test_api_liefert_haltestellen(self) -> None:
        app = erstelle_app(
            {
                "GTFS_CACHE_DB": str(self.db_pfad),
                "GTFS_STATIC_ZIP": str(self.zip_pfad),
                "GTFS_AUTO_IMPORT": False,
                "ZAEPP_AUTO_START": False,
                "ZAEPP_CACHE_DB": None,
            }
        )
        antwort = app.test_client().get("/api/haltestellen")
        self.assertEqual(antwort.status_code, 200)
        daten = antwort.get_json()
        self.assertTrue(any(zeile["name"] == "Essen Süd" for zeile in daten))
        self.assertIn("stop_id", daten[0])
        self.assertIn("lat", daten[0])
        self.assertIn("lon", daten[0])

    def test_alter_essen_import_liefert_mülheim_haltestellen_ohne_neuimport(self) -> None:
        # Das alte Importverfahren speichert alle Haltestellen, auch außerhalb
        # der gewählten Fahrtenregion. Eine fehlende neue Metadatenangabe soll
        # deshalb keinen mehrere Gigabyte großen Neuimport auslösen.
        with sqlite3.connect(self.db_pfad) as verbindung:
            verbindung.execute("DELETE FROM meta WHERE schluessel = 'haltestellen_umfang'")
        app = erstelle_app({
            "GTFS_CACHE_DB": str(self.db_pfad), "GTFS_STATIC_ZIP": str(self.zip_pfad),
            "GTFS_AUTO_IMPORT": True, "ZAEPP_AUTO_START": False, "ZAEPP_CACHE_DB": None,
        })
        self.addCleanup(app.config["realtime_dienst"].stop)
        manager = app.config["datenbasis_manager"]
        self.assertNotEqual(manager.speicher.meta()["stadtfilter"], manager.stadt_filter.quelle)
        with mock.patch.object(manager, "_vorbereiten", side_effect=AssertionError("Kein Neuimport.")), \
                mock.patch("app.lade_zip_bei_bedarf", side_effect=AssertionError("Kein Download.")):
            antwort = app.test_client().get("/api/haltestellen")
            self.assertEqual(antwort.status_code, 200)
            self.assertEqual({zeile["stop_id"] for zeile in antwort.get_json()},
                             {"essen-1", "essen-2", "essen-3", "mülheim-1"})
            self.assertTrue(app.test_client().get("/api/status").get_json()["datenbasis"]["bereit"])
            self.assertIsNone(manager._thread)

    def test_haltestellencache_berücksichtigt_wechsel_des_gebiets(self) -> None:
        essen = StadtFilter.aus_geojson(STANDARD_GRENZE.parent / "essen_grenze.geojson")
        beide_städte = StadtFilter.aus_geojson(STANDARD_GRENZE)
        for gebiet, erwartete_anzahl in ((essen, 3), (beide_städte, 4), (essen, 3)):
            self.assertEqual(len(self.speicher.haltestellen(gebiet)), erwartete_anzahl)

    def test_metadaten_allein_machen_keinen_haltestellenbestand_bereit(self) -> None:
        with sqlite3.connect(self.db_pfad) as verbindung:
            verbindung.execute("DROP TABLE haltestellen")
        manager = DatenbasisManager(self.speicher, self.stadt_filter, "https://example.invalid",
                                    str(self.zip_pfad), auto_import=False)
        self.assertTrue(self.speicher.bereit())
        self.assertFalse(manager.bereit())

    def _trip_update_feed(self, feed_zeit: int, zeitbasis: int | None = None) -> gtfs_realtime_pb2.FeedMessage:
        zeitbasis = zeitbasis or feed_zeit
        erster_halt = int(datetime(2026, 5, 18, 12, 0, tzinfo=timezone.utc).timestamp())
        zweiter_halt = int(datetime(2026, 5, 18, 12, 10, tzinfo=timezone.utc).timestamp())
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.header.gtfs_realtime_version = "2.0"
        feed.header.timestamp = feed_zeit
        entity = feed.entity.add()
        entity.id = "tu-1"
        trip_update = entity.trip_update
        trip_update.trip.trip_id = "essen-trip"
        trip_update.trip.start_date = "20260518"
        trip_update.vehicle.id = "wagen-1"
        stop0 = trip_update.stop_time_update.add()
        stop0.stop_sequence = 0
        stop0.stop_id = "essen-1"
        stop0.departure.time = erster_halt + (zeitbasis - zeitbasis)
        stop1 = trip_update.stop_time_update.add()
        stop1.stop_sequence = 1
        stop1.stop_id = "essen-2"
        stop1.arrival.time = zweiter_halt + (zeitbasis - zeitbasis)
        return feed

    def _schreibe_mini_gtfs(self, ziel: Path) -> None:
        with ZipFile(ziel, "w") as zipdatei:
            zipdatei.writestr(
                "agency.txt",
                "agency_id,agency_name\nruhrbahn,Ruhrbahn\nextern,Extern\n",
            )
            zipdatei.writestr(
                "routes.txt",
                "route_long_name,route_short_name,agency_id,route_type,route_id,route_color,route_text_color\n"
                "Bredeney - Essen,107,ruhrbahn,0,route-107,04756f,FFFFFF\n"
                "Woanders,9,extern,3,route-9,c53f32,FFFFFF\n",
            )
            zipdatei.writestr(
                "trips.txt",
                "route_id,service_id,trip_id\n"
                "route-107,service,essen-trip\n"
                "route-9,service,auswaerts-trip\n",
            )
            zipdatei.writestr(
                "stops.txt",
                "stop_name,parent_station,stop_id,stop_lat,stop_lon,location_type,platform_code\n"
                "Essen Süd,,essen-1,51.4500,7.0100,,\n"
                "Essen Mitte,,essen-2,51.4600,7.0200,,\n"
                "Essen Nord,,essen-3,51.4700,7.0300,,\n"
                "Mülheim Hbf,,mülheim-1,51.4308,6.8864,,\n"
                "Köln Halt,,koeln-1,50.9400,6.9500,,\n",
            )
            zipdatei.writestr(
                "stop_times.txt",
                "trip_id,arrival_time,departure_time,stop_id,stop_sequence,stop_headsign,pickup_type,drop_off_type\n"
                "essen-trip,14:00:00,14:00:00,essen-1,0,Essen Nord,,\n"
                "essen-trip,14:10:00,14:10:00,essen-2,1,Essen Nord,,\n"
                "essen-trip,14:20:00,14:20:00,essen-3,2,Essen Nord,,\n"
                "auswaerts-trip,14:00:00,14:00:00,koeln-1,0,Köln,,\n",
            )
            zipdatei.writestr(
                "feed_info.txt",
                "feed_publisher_name,feed_publisher_url,feed_lang,feed_version\n"
                "Test,http://example.invalid,de,fixture\n",
            )


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
