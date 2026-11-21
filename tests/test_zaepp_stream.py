"""Prüft sofortige Browserereignisse isoliert, ohne Produktionsdaten oder MQTT-Netzwerk."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app import erstelle_app
from tests.test_positionsspeicher import uhr
from tests.test_zaepp_daten import AUFZEICHNUNG, ERFOLG
from zaepp_daten import LIVE_HERZSCHLAG_SEKUNDEN, STANDARD_TOPIC, ZaeppDienst


class ZaeppStreamTest(unittest.TestCase):
    def setUp(self):
        self.filter = SimpleNamespace(
            quelle="prüfgebiet", enthaelt=lambda lat, lon: 51.3 < lat < 51.6 and 6.8 < lon < 7.2,
        )
        self.dienst = ZaeppDienst(self.filter, automatisch_starten=False)
        self.addCleanup(self.dienst.stop)
        self.client = mock.Mock()
        self.client.subscribe.return_value = (0, 42)
        self._verbinde()

    def _verbinde(self):
        self.dienst._bei_verbindung(self.client, None, None, ERFOLG, None)
        self.dienst._bei_abonnement(self.client, None, 42, [ERFOLG], None)

    def _empfange(self, *, retained=False, **änderungen):
        daten = AUFZEICHNUNG | änderungen
        self.dienst.verarbeite_nachricht(
            STANDARD_TOPIC[:-1] + str(daten["vehicleId"]),
            json.dumps(daten, ensure_ascii=False).encode(), retained=retained,
        )

    def _strom(self, zeitraum=60):
        strom = self.dienst.live_ereignisse(zeitraum)
        self.addCleanup(strom.close)
        return strom

    def test_erster_bestand_ist_kohärent_und_jede_meldung_folgt_ohne_polling(self):
        with uhr(0):
            self._empfange()
            strom = self._strom()
            art, bestand = next(strom)
        self.assertEqual(art, "bestand")
        self.assertEqual(bestand["status"]["anzahl_fahrzeuge"], 1)
        self.assertEqual(bestand["linien"], [{"linie": "140", "verkehrsmittel": "Bus"}])
        originalzeit = bestand["fahrzeuge"][0]["empfangen_um"]
        for sekunde in range(1, 4):
            with uhr(sekunde):
                self._empfange(latitude=51.47 + sekunde / 1000)
        for sekunde in range(1, 4):
            art, daten = next(strom)
            self.assertEqual(art, "fahrzeug")
            self.assertEqual(daten["id"], "ivanto:rbe:1127")
            self.assertEqual(daten["fahrzeug"]["lat"], 51.47 + sekunde / 1000)
            self.assertEqual(daten["fahrzeug"]["empfangen_um"], daten["status"]["serverzeit"])
            self.assertEqual(daten["fahrzeug"]["status"], "aktuell")
            self.assertIsNone(daten["fahrzeug"]["messzeit"])
        self.assertEqual(bestand["fahrzeuge"][0]["empfangen_um"], originalzeit)
        self.assertEqual(len(next(iter(self.dienst._live_abonnements)).warteschlange), 0)

    def test_offline_und_stadtaustritt_entfernen_kurzfristig_und_erhalten_originalposition(self):
        for änderung in ({"offline": True}, {"latitude": 52.0}):
            with self.subTest(änderung=änderung), uhr(0):
                self._empfange()
                kurz, lang = self._strom(), self._strom(300)
                _, bestand = next(kurz)
                next(lang)
                vorher = bestand["fahrzeuge"][0]
            with uhr(4):
                self._empfange(**änderung)
                art, entfernt = next(kurz)
                _, archiviert = next(lang)
            self.assertEqual(art, "fahrzeug")
            self.assertEqual(entfernt["id"], vorher["id"])
            self.assertIsNone(entfernt["fahrzeug"])
            self.assertEqual(entfernt["status"]["anzahl_fahrzeuge"], 0)
            self.assertTrue(archiviert["fahrzeug"]["archiviert"])
            self.assertEqual(archiviert["fahrzeug"]["status"], "veraltet")
            self.assertEqual(archiviert["fahrzeug"]["empfangen_um"], vorher["empfangen_um"])
            self.assertEqual(archiviert["fahrzeug"]["lat"], vorher["lat"])
            kurz.close()
            lang.close()

    def test_retained_und_ungültige_meldungen_erzeugen_keine_neue_position(self):
        with uhr(0):
            self._empfange()
            strom = self._strom()
            _, bestand = next(strom)
        with uhr(1):
            self._empfange(retained=True, latitude=51.49)
            self._empfange(latitude=999)
        abonnement, = self.dienst._live_abonnements
        self.assertEqual(list(abonnement.warteschlange), [])
        with uhr(15), mock.patch.object(abonnement.signal, "wait", return_value=False) as warten:
            art, daten = next(strom)
        self.assertEqual(art, "status")
        warten.assert_called_once_with(timeout=LIVE_HERZSCHLAG_SEKUNDEN)
        self.assertLessEqual(LIVE_HERZSCHLAG_SEKUNDEN, 15)
        self.assertEqual(daten["status"]["letzte_aktualisierung"],
                         bestand["fahrzeuge"][0]["empfangen_um"])
        self.assertNotEqual(daten["status"]["serverzeit"], daten["status"]["letzte_aktualisierung"])
        self.assertEqual(daten["status"]["anzahl_altstaende"], 1)
        self.assertEqual(daten["status"]["anzahl_ungueltige_meldungen"], 1)

    def test_verbindungswechsel_melden_status_und_markieren_alte_generation_als_veraltet(self):
        with uhr(0):
            self._empfange()
            strom = self._strom()
            _, original = next(strom)
        with uhr(1):
            self.dienst._bei_trennung(self.client, None, None, ERFOLG, None)
            art, status = next(strom)
            bestandart, bestand = next(strom)
            self.assertEqual((art, bestandart), ("status", "bestand"))
            self.assertFalse(status["status"]["verbunden"])
            self.assertEqual(bestand["fahrzeuge"][0]["status"], "veraltet")
            self._verbinde()
            for _ in range(2):
                self.assertEqual(next(strom)[0], "status")
                _, bestand = next(strom)
                self.assertEqual(bestand["fahrzeuge"][0]["status"], "veraltet")
                self.assertEqual(bestand["fahrzeuge"][0]["empfangen_um"],
                                 original["fahrzeuge"][0]["empfangen_um"])
            self._empfange()
            self.assertEqual(next(strom)[1]["fahrzeug"]["status"], "aktuell")

    def test_abgelehntes_abonnement_wird_sofort_mitgeteilt(self):
        with uhr(0):
            strom = self._strom()
            next(strom)
            self.dienst._bei_abonnement(self.client, None, 42, [SimpleNamespace(is_failure=True)], None)
            art, daten = next(strom)
        self.assertEqual(art, "status")
        self.assertFalse(daten["status"]["abonniert"])
        self.assertIn("nicht bestätigt", daten["status"]["fehler"])
        self.assertEqual(next(strom)[0], "bestand")

    def test_langsamer_browser_erhält_neuen_bestand_ohne_unbegrenzte_queue_oder_alte_nachläufer(self):
        with uhr(0), mock.patch("zaepp_daten.LIVE_WARTESCHLANGENGRENZE", 3):
            langsam, schnell = self._strom(), self._strom()
            next(langsam)
            next(schnell)
            for nummer in range(7):
                self._empfange(vehicleId=2000 + nummer, latitude=51.47 + nummer / 1000)
                art, daten = next(schnell)
                self.assertEqual(art, "fahrzeug")
                self.assertEqual(daten["id"], f"ivanto:rbe:{2000 + nummer}")
                self.assertTrue(all(len(abo.warteschlange) <= 3 for abo in self.dienst._live_abonnements))
            art, bestand = next(langsam)
            self.assertEqual(art, "bestand")
            self.assertEqual(len(bestand["fahrzeuge"]), 7)
            self._empfange(vehicleId=2000, latitude=51.49)
            art, daten = next(langsam)
            self.assertEqual(art, "fahrzeug")
            self.assertEqual(daten["fahrzeug"]["lat"], 51.49)
            self.assertFalse(any(abo.neuabgleich for abo in self.dienst._live_abonnements))

    def test_bestand_und_anmeldung_lassen_keine_meldung_im_übergang_verloren_gehen(self):
        erfasst, freigabe, empfang_begonnen, empfang_fertig = [threading.Event() for _ in range(4)]
        original = self.dienst._lade_unter_sperre
        ergebnis = []

        def angehalten(zeitraum):
            daten = original(zeitraum)
            erfasst.set()
            if not freigabe.wait(2):
                raise TimeoutError("Die isolierte Prüfung hat den Anfangsbestand nicht freigegeben.")
            return daten

        def empfange():
            empfang_begonnen.set()
            self._empfange()
            empfang_fertig.set()

        strom = self._strom()
        leser = threading.Thread(target=lambda: ergebnis.append(next(strom)))
        empfänger = threading.Thread(target=empfange)
        with uhr(0), mock.patch.object(self.dienst, "_lade_unter_sperre", side_effect=angehalten):
            try:
                leser.start()
                self.assertTrue(erfasst.wait(1))
                empfänger.start()
                self.assertTrue(empfang_begonnen.wait(1))
                self.assertFalse(empfang_fertig.wait(0.03))
            finally:
                freigabe.set()
                leser.join(2)
                if empfänger.ident is not None:
                    empfänger.join(2)
            self.assertFalse(leser.is_alive())
            self.assertFalse(empfänger.is_alive())
            self.assertEqual(ergebnis[0][1]["fahrzeuge"], [])
            self.assertEqual(next(strom)[1]["fahrzeug"]["id"], "ivanto:rbe:1127")

    def test_schließen_meldet_browser_ab_und_stop_weckt_wartenden_leser(self):
        strom = self._strom()
        next(strom)
        self.assertEqual(len(self.dienst._live_abonnements), 1)
        strom.close()
        self.assertEqual(len(self.dienst._live_abonnements), 0)
        strom = self._strom()
        next(strom)
        abonnement, = self.dienst._live_abonnements
        wartet, beendet = threading.Event(), threading.Event()
        original = abonnement.signal.wait

        def warte(**argumente):
            wartet.set()
            return original(**argumente)

        def lies():
            try:
                next(strom)
            except StopIteration:
                beendet.set()

        with mock.patch.object(abonnement.signal, "wait", side_effect=warte):
            leser = threading.Thread(target=lies)
            leser.start()
            try:
                self.assertTrue(wartet.wait(1))
                self.dienst.stop()
                self.assertTrue(beendet.wait(1))
            finally:
                self.dienst.stop()
                leser.join(2)
        self.assertFalse(leser.is_alive())
        self.assertEqual(len(self.dienst._live_abonnements), 0)

    def test_mehrere_browser_teilen_sich_einen_mqtt_empfänger(self):
        self.dienst.automatisch_starten = True
        läuft = threading.Event()

        def empfange():
            läuft.set()
            self.dienst._ende.wait(2)

        with mock.patch.object(self.dienst, "_empfange", side_effect=empfange) as empfangen:
            erster, zweiter = self._strom(), self._strom(300)
            next(erster)
            self.assertTrue(läuft.wait(1))
            next(zweiter)
            self.assertEqual(empfangen.call_count, 1)
            self.assertEqual(len(self.dienst._live_abonnements), 2)
            self.dienst.stop()


class ZaeppStreamHttpTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory(prefix="zäpp-streamprüfung-")
        self.addCleanup(ordner.cleanup)
        pfad = Path(ordner.name)
        self.app = erstelle_app({
            "ZAEPP_AUTO_START": False, "ZAEPP_CACHE_DB": "", "GTFS_AUTO_IMPORT": False,
            "GTFS_CACHE_DB": str(pfad / "fehlende_gtfs.sqlite3"),
            "ESSEN_GRENZE_GEOJSON": str(pfad / "fehlende_grenze.geojson"),
        })
        self.dienst = self.app.config["realtime_dienst"]
        self.addCleanup(self.dienst.stop)
        self.client = self.app.test_client()

    def _lese(self, abschnitt):
        zeilen = abschnitt.decode().strip().splitlines()
        self.assertEqual(len(zeilen), 2)
        self.assertTrue(zeilen[0].startswith("event: "))
        self.assertTrue(zeilen[1].startswith("data: "))
        return zeilen[0][7:], json.loads(zeilen[1][6:])

    def test_http_stream_sendet_sofort_header_daten_und_meldet_sich_beim_schließen_ab(self):
        manager = self.app.config["datenbasis_manager"]
        with uhr(0), mock.patch.object(manager, "status", side_effect=AssertionError("Keine GTFS-Abfrage.")):
            antwort = self.client.get("/api/live?zeitraum=300", buffered=False)
            self.addCleanup(antwort.close)
            self.assertEqual(antwort.status_code, 200)
            self.assertEqual(antwort.mimetype, "text/event-stream")
            self.assertEqual(antwort.headers["X-Accel-Buffering"], "no")
            self.assertEqual(antwort.headers["Cache-Control"], "no-store, no-transform")
            art, daten = self._lese(next(antwort.response))
            self.assertEqual(art, "bestand")
            self.assertEqual(daten["status"]["anzeigegebiet"], "Essen")
            self.assertEqual(daten["status"]["anzeigezeitraum_sekunden"], 300)
            self.assertNotIn("datenbasis", daten["status"])
            self.dienst.verarbeite_nachricht(
                STANDARD_TOPIC[:-1] + "1127", json.dumps(AUFZEICHNUNG | {"direction": "Mülheim"}).encode(),
            )
            art, daten = self._lese(next(antwort.response))
            self.assertEqual(art, "fahrzeug")
            self.assertEqual(daten["fahrzeug"]["ziel"], "Mülheim")
            self.assertEqual(daten["fahrzeug"]["empfangen_um"], daten["status"]["serverzeit"])
            self.assertEqual(len(self.dienst._live_abonnements), 1)
            antwort.close()
            self.assertEqual(len(self.dienst._live_abonnements), 0)
            self.assertIsNone(self.dienst._thread)

    def test_wiederverbindung_bekommt_frischen_bestand_statt_alter_replay_ereignisse(self):
        with uhr(0):
            erste = self.client.get("/api/live", buffered=False)
            self.addCleanup(erste.close)
            next(erste.response)
            erste.close()
            self.dienst.verarbeite_nachricht(STANDARD_TOPIC[:-1] + "1127", json.dumps(AUFZEICHNUNG).encode())
        with uhr(2):
            zweite = self.client.get("/api/live", headers={"Last-Event-ID": "alte-verbindung"}, buffered=False)
            self.addCleanup(zweite.close)
            art, daten = self._lese(next(zweite.response))
            self.assertEqual(art, "bestand")
            self.assertEqual(len(daten["fahrzeuge"]), 1)
            self.assertNotEqual(daten["fahrzeuge"][0]["empfangen_um"], daten["status"]["serverzeit"])

    def test_ungültige_zeiträume_und_head_legen_keine_browserpuffer_an(self):
        for query in ("zeitraum=1", "zeitraum=60&zeitraum=300", "zeitraum=NaN"):
            with self.subTest(query=query):
                antwort = self.client.get("/api/live?" + query)
                self.assertEqual(antwort.status_code, 400)
                self.assertIn("fehler", antwort.get_json())
        antwort = self.client.head("/api/live")
        antwort.close()
        self.assertEqual(antwort.status_code, 200)
        self.assertEqual(len(self.dienst._live_abonnements), 0)


# © 2026 Erik Schauer, do1ffe@darc.de
