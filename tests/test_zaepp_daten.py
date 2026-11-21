"""Prüft den ZÄPP-Empfang mit archivierten Nutzlastfeldern ohne Live-Broker."""
from __future__ import annotations

import json
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from zaepp_daten import (
    ANZEIGEZEITRÄUME, MAXIMALE_NUTZLAST, STANDARD_TOPIC,
    Anzeigezeitraumfehler, Nutzlastfehler, ZaeppDienst,
    lade_konfiguration, prüfe_nutzlast,
)


# Originalfelder aus belege/mqtt-fahrzeug-beispiel.json der REA-Analyse,
# empfangen am 24.10.2026. Die Tests behandeln dies ausdrücklich als Aufzeichnung.
AUFZEICHNUNG = {
    "category": 5, "direction": "Borbeck", "latitude": 51.470516204833984,
    "longitude": 6.942694187164307, "line": "140", "vehicleId": 1127,
    "encodedPath": "oycyHm~ji@GK", "offline": False, "lineId": "140",
    "fillLevels": ["EMPTY"],
}
TOPIC = "ivanto/prod/evag/vehiclelivedata/1127"
ERFOLG = SimpleNamespace(is_failure=False)


class ZaeppDienstTest(unittest.TestCase):
    def setUp(self):
        self.filter = SimpleNamespace(
            quelle="bbox", enthaelt=lambda lat, lon: 51.3 < lat < 51.6 and 6.8 < lon < 7.2,
        )
        self.dienst = ZaeppDienst(self.filter, automatisch_starten=False)
        self.client = mock.Mock()
        self.client.subscribe.return_value = (0, 42)

    def tearDown(self):
        self.dienst.stop()

    def _verbinde(self):
        self.dienst._bei_verbindung(self.client, None, None, ERFOLG, None)
        self.dienst._bei_abonnement(self.client, None, 42, [ERFOLG], None)

    def _empfange(self, *, retained=False, **änderungen):
        daten = AUFZEICHNUNG | änderungen
        topic = STANDARD_TOPIC[:-1] + str(daten["vehicleId"])
        self.dienst.verarbeite_nachricht(topic, json.dumps(daten).encode(), retained=retained)

    def test_aufzeichnung_liefert_linie_und_fahrzeug_aber_keine_erfundene_messzeit(self):
        self._verbinde()
        self._empfange()
        daten = self.dienst.lade()
        fahrzeug = daten["fahrzeuge"][0]
        self.assertEqual(fahrzeug["id"], "ivanto:rbe:1127")
        self.assertEqual(fahrzeug["fahrzeug_id"], "1127")
        self.assertEqual(fahrzeug["linie"], "140")
        self.assertEqual(fahrzeug["ziel"], "Borbeck")
        self.assertEqual(fahrzeug["auslastungen"], ["EMPTY"])
        self.assertEqual(fahrzeug["verkehrsmittel"], "Bus")
        self.assertEqual(fahrzeug["status"], "aktuell")
        self.assertEqual(fahrzeug["quelle"], "zaepp")
        self.assertEqual(fahrzeug["genauigkeit"], "unbekannt")
        self.assertIsNone(fahrzeug["messzeit"])
        self.assertIsNone(fahrzeug["kursnummer"])
        self.assertIsNone(fahrzeug["richtung"])
        self.assertIsNone(fahrzeug["trip_id"])
        self.assertTrue(fahrzeug["empfangen_um"].endswith("Z"))
        self.assertTrue(daten["status"]["serverzeit"].endswith("Z"))
        self.assertEqual(daten["linien"], [{"linie": "140", "verkehrsmittel": "Bus"}])

    def test_auslastungen_erhalten_stufen_und_reihenfolge_auch_bei_unbekannten_werten(self):
        self._empfange(fillLevels=["FULL", "EMPTY", "HALF", "UNKNOWN", "FULL"])
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["auslastungen"],
                         ["FULL", "EMPTY", "HALF", "UNKNOWN", "FULL"])
        self._empfange(fillLevels=["HALF", "NEUE_STUFE", None, 50, {}, [], "EMPTY"])
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["auslastungen"],
                         ["HALF", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN", "EMPTY"])

    def test_fehlende_oder_ungültige_auslastung_ist_unbekannt_und_erhält_die_position(self):
        for wert in (None, [], "EMPTY", 0, False, {}):
            with self.subTest(wert=wert):
                self._empfange(fillLevels=wert)
                fahrzeug, = self.dienst.lade()["fahrzeuge"]
                self.assertEqual(fahrzeug["auslastungen"], ["UNKNOWN"])
                self.assertEqual(fahrzeug["lat"], AUFZEICHNUNG["latitude"])
        ohne_auslastung = {feld: wert for feld, wert in AUFZEICHNUNG.items() if feld != "fillLevels"}
        self.dienst.verarbeite_nachricht(TOPIC, json.dumps(ohne_auslastung).encode())
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["auslastungen"], ["UNKNOWN"])

    def test_retained_ist_kein_frischer_empfang_und_erneuert_die_frist_nicht(self):
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange(retained=True)
            self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
            self.assertIsNone(self.dienst.lade()["status"]["letzte_aktualisierung"])
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=159):
            self._empfange(retained=True, latitude=51.5)
            self.assertEqual(len(self.dienst.lade()["fahrzeuge"]), 1)
            self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["lat"], AUFZEICHNUNG["latitude"])
        with mock.patch("zaepp_daten.time.monotonic", return_value=160):
            self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
            self.assertEqual(self.dienst.lade()["status"]["anzahl_altstaende"], 2)

    def test_offline_und_stadtaustritt_archivieren_nur_die_letzte_stadtposition(self):
        self._verbinde()
        self._empfange()
        vorher = self.dienst.lade()["fahrzeuge"][0]
        offline = json.dumps({"vehicleId": 1127, "offline": True}).encode()
        self.dienst.verarbeite_nachricht(TOPIC, offline)
        self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
        archiviert, = self.dienst.lade(300)["fahrzeuge"]
        self.assertTrue(archiviert["archiviert"])
        self.assertEqual(archiviert["status"], "veraltet")
        self.assertEqual(archiviert["empfangen_um"], vorher["empfangen_um"])
        self._empfange()
        self.assertFalse(self.dienst.lade()["fahrzeuge"][0]["archiviert"])
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["status"], "aktuell")
        self._empfange(latitude=52.0)
        self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
        archiviert, = self.dienst.lade(300)["fahrzeuge"]
        self.assertEqual(archiviert["lat"], AUFZEICHNUNG["latitude"])
        self.assertTrue(archiviert["archiviert"])

    def test_kurzer_anzeigezeitraum_erhält_ältere_positionen_bis_sechs_stunden(self):
        self._verbinde()
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=159.999):
            self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["status"], "aktuell")
        with mock.patch("zaepp_daten.time.monotonic", return_value=160):
            self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
            stand = self.dienst.lade(21600)
            self.assertEqual(stand["fahrzeuge"][0]["status"], "veraltet")
            self.assertEqual(stand["status"]["anzeigezeitraum_sekunden"], 21600)
            self.assertEqual(stand["status"]["speicherdauer_sekunden"], 21600)
            self.assertEqual(stand["status"]["veraltet_nach_sekunden"], 60)
        with mock.patch("zaepp_daten.time.monotonic", return_value=21699.999):
            self.assertEqual(self.dienst.lade(3600)["fahrzeuge"], [])
            self.assertEqual(len(self.dienst.lade(21600)["fahrzeuge"]), 1)
        with mock.patch("zaepp_daten.time.monotonic", return_value=21700):
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"], [])
            self.assertEqual(self.dienst._fahrzeuge, {})

    def test_alle_zeitraumgrenzen_und_neue_position_ersetzen_den_alten_stand(self):
        self._verbinde()
        for zeitraum in ANZEIGEZEITRÄUME:
            with self.subTest(zeitraum=zeitraum):
                with mock.patch("zaepp_daten.time.monotonic", return_value=100):
                    self._empfange()
                with mock.patch("zaepp_daten.time.monotonic", return_value=100 + zeitraum - 0.001):
                    self.assertEqual(len(self.dienst.lade(zeitraum)["fahrzeuge"]), 1)
                with mock.patch("zaepp_daten.time.monotonic", return_value=100 + zeitraum):
                    self.assertEqual(self.dienst.lade(zeitraum)["fahrzeuge"], [])
                    self._empfange(line="145", latitude=51.5)
                    fahrzeug, = self.dienst.lade(zeitraum)["fahrzeuge"]
                    self.assertEqual(fahrzeug["linie"], "145")
                    self.assertEqual(fahrzeug["lat"], 51.5)
                    self.assertEqual(fahrzeug["status"], "aktuell")

    def test_offline_nach_61_sekunden_übersteht_wechsel_60_300_60_21600(self):
        self._verbinde()
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
            vorher = self.dienst.lade()["fahrzeuge"][0]
        with mock.patch("zaepp_daten.time.monotonic", return_value=161):
            self._empfange(offline=True)
            for zeitraum, anzahl in ((60, 0), (300, 1), (60, 0), (21600, 1)):
                with self.subTest(zeitraum=zeitraum):
                    fahrzeuge = self.dienst.lade(zeitraum)["fahrzeuge"]
                    self.assertEqual(len(fahrzeuge), anzahl)
                    if fahrzeuge:
                        self.assertEqual(fahrzeuge[0]["empfangen_um"], vorher["empfangen_um"])
                        self.assertEqual(fahrzeuge[0]["status"], "veraltet")
        with mock.patch("zaepp_daten.time.monotonic", return_value=399.999):
            self.assertEqual(len(self.dienst.lade(300)["fahrzeuge"]), 1)
        with mock.patch("zaepp_daten.time.monotonic", return_value=400):
            self.assertEqual(self.dienst.lade(300)["fahrzeuge"], [])
            self.assertEqual(len(self.dienst.lade(21600)["fahrzeuge"]), 1)

    def test_retained_offline_und_stadtgrenze_erneuern_die_sechsstundenfrist_nicht(self):
        self._verbinde()
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=400):
            self._empfange(retained=True, latitude=51.5)
            fahrzeug, = self.dienst.lade(21600)["fahrzeuge"]
            self.assertEqual(fahrzeug["lat"], AUFZEICHNUNG["latitude"])
            self.assertEqual(fahrzeug["status"], "veraltet")
            self._empfange(offline=True)
            self.assertTrue(self.dienst.lade(21600)["fahrzeuge"][0]["archiviert"])
            self._empfange(retained=True)
            self.assertTrue(self.dienst.lade(21600)["fahrzeuge"][0]["archiviert"])
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"][0]["empfangen_um"], fahrzeug["empfangen_um"])
            self._empfange(latitude=52.0)
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"][0]["lat"], AUFZEICHNUNG["latitude"])
        with mock.patch("zaepp_daten.time.monotonic", return_value=21699.999):
            self.assertEqual(len(self.dienst.lade(21600)["fahrzeuge"]), 1)
        with mock.patch("zaepp_daten.time.monotonic", return_value=21700):
            self.assertEqual(self.dienst.lade(21600)["fahrzeuge"], [])

    def test_retained_offline_und_außerhalb_archivieren_keinen_aktuellen_stand(self):
        self._verbinde()
        self._empfange()
        for änderung in ({"offline": True}, {"latitude": 52.0}):
            with self.subTest(änderung=änderung):
                self._empfange(retained=True, **änderung)
                fahrzeug, = self.dienst.lade()["fahrzeuge"]
                self.assertFalse(fahrzeug["archiviert"])
                self.assertEqual(fahrzeug["status"], "aktuell")

    def test_neue_meldungen_entfernen_abgelaufene_fahrzeuge_auch_ohne_abfrage(self):
        with mock.patch("zaepp_daten.time.monotonic", return_value=100):
            self._empfange()
        with mock.patch("zaepp_daten.time.monotonic", return_value=21700):
            self._empfange(vehicleId=1128)
            self.assertEqual(set(self.dienst._fahrzeuge), {"1128"})

    def test_ungültiger_dienstzeitraum_startet_keinen_empfänger(self):
        self.dienst.automatisch_starten = True
        with mock.patch.object(self.dienst, "starte") as starten:
            for zeitraum in (0, -1, 59, 21601, "60", 60.0, True, None, []):
                with self.subTest(zeitraum=zeitraum), self.assertRaises(Anzeigezeitraumfehler):
                    self.dienst.lade(zeitraum)
            starten.assert_not_called()

    def test_wiederverbindung_macht_alte_position_erst_nach_neuer_meldung_frisch(self):
        self._verbinde()
        self._empfange()
        self.dienst._bei_trennung(self.client, None, None, ERFOLG, None)
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["status"], "veraltet")
        self._verbinde()
        self._empfange(retained=True)
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["status"], "veraltet")
        self._empfange()
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["status"], "aktuell")

    def test_topic_koordinaten_und_schema_werden_geprüft(self):
        ungültig = [
            {"vehicleId": True}, {"vehicleId": -1}, {"vehicleId": 2**63},
            {"latitude": True}, {"latitude": 91}, {"longitude": -181},
            {"latitude": float("nan")}, {"longitude": float("inf")},
            {"offline": "false"}, {"category": True}, {"line": 140}, {"delay": 1.5},
        ]
        for änderung in ungültig:
            with self.subTest(änderung=änderung), self.assertRaises(Nutzlastfehler):
                prüfe_nutzlast(json.dumps(AUFZEICHNUNG | änderung).encode(), TOPIC)
        for topic in (TOPIC + "x", TOPIC + "/extra", "fremd/1127", STANDARD_TOPIC[:-1] + "01127"):
            with self.subTest(topic=topic), self.assertRaises(Nutzlastfehler):
                prüfe_nutzlast(json.dumps(AUFZEICHNUNG).encode(), topic)
        for nutzlast in (b"\xff", b"{" * (MAXIMALE_NUTZLAST + 1), b'{"vehicleId":1,"vehicleId":1}',
                         b'{"x":1e999}', b'{"x":"\\ud800"}', b"[" * 1000 + b"]" * 1000):
            with self.subTest(nutzlast=nutzlast[:30]), self.assertRaises(Nutzlastfehler):
                prüfe_nutzlast(nutzlast, TOPIC)
        self.dienst.verarbeite_nachricht(TOPIC + "x", json.dumps(AUFZEICHNUNG).encode())
        self.assertEqual(self.dienst.lade()["status"]["anzahl_ungueltige_meldungen"], 1)

    def test_processed_und_leere_meldungen_werden_ignoriert(self):
        for nachricht in (b"", b"processed", b'"processed"'):
            self.dienst.verarbeite_nachricht(TOPIC, nachricht)
        self.assertEqual(self.dienst.lade()["fahrzeuge"], [])
        self.assertEqual(self.dienst.lade()["status"]["anzahl_ungueltige_meldungen"], 0)

    def test_fahrzeugidentität_bleibt_bei_linienwechsel_und_großen_ids_stabil(self):
        self._empfange(vehicleId=2**63 - 1)
        self._empfange(vehicleId=2**63 - 1, line="145")
        self.assertEqual(len(self.dienst.lade()["fahrzeuge"]), 1)
        fahrzeug = self.dienst.lade()["fahrzeuge"][0]
        self.assertEqual(fahrzeug["id"], "ivanto:rbe:9223372036854775807")
        self.assertEqual(fahrzeug["linie"], "145")

    def test_snapshot_verändert_nicht_den_gemeinsamen_cache(self):
        self._empfange()
        daten = self.dienst.lade()
        daten["fahrzeuge"][0]["linie"] = "manipuliert"
        daten["fahrzeuge"][0]["auslastungen"][0] = "FULL"
        daten["fahrzeuge"][0]["auslastungen"].append("HALF")
        daten["status"]["verbunden"] = True
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["linie"], "140")
        self.assertEqual(self.dienst.lade()["fahrzeuge"][0]["auslastungen"], ["EMPTY"])
        self.assertFalse(self.dienst.lade()["status"]["verbunden"])

    def test_abgelehntes_abonnement_wird_nicht_als_verbundenes_liveangebot_gemeldet(self):
        self.dienst._bei_verbindung(self.client, None, None, ERFOLG, None)
        self.dienst._bei_abonnement(self.client, None, 42, [SimpleNamespace(is_failure=True)], None)
        self.assertFalse(self.dienst.lade()["status"]["abonniert"])
        self.client.disconnect.assert_called_once()

    def test_start_ist_asynchron_und_einmalig_auch_ohne_gtfs(self):
        begonnen = threading.Event()
        freigabe = threading.Event()
        def warte():
            begonnen.set()
            freigabe.wait(2)
        dienst = ZaeppDienst(self.filter)
        try:
            with mock.patch.object(dienst, "_empfange", side_effect=warte) as empfänger:
                self.assertEqual(dienst.lade()["fahrzeuge"], [])
                self.assertTrue(begonnen.wait(1))
                for _ in range(10):
                    dienst.lade()
                self.assertEqual(empfänger.call_count, 1)
        finally:
            freigabe.set()
            dienst.stop()
        self.assertFalse(dienst._thread.is_alive())

    def test_stop_räumt_status_trotz_disconnect_fehler_auf(self):
        self._verbinde()
        self.client.disconnect.side_effect = OSError("Verbindung bereits geschlossen")
        self.dienst._client = self.client
        self.dienst.stop()
        self.assertFalse(self.dienst.lade()["status"]["verbunden"])
        self.assertFalse(self.dienst.lade()["status"]["abonniert"])
        self.assertTrue(self.dienst._ende.is_set())

    def test_konfiguration_ist_begrenzt_und_prüft_topic_und_adresse(self):
        antwort = mock.MagicMock()
        antwort.__enter__.return_value = antwort
        konfiguration = {"mqttBrokerUrl": "tcp://mqtt.ivanto.de:2883",
                         "mqttHeagLivedataTopic": STANDARD_TOPIC}
        with mock.patch("zaepp_daten.urlopen", return_value=antwort) as öffnen:
            antwort.read.return_value = json.dumps(konfiguration).encode()
            self.assertEqual(lade_konfiguration(), {
                "host": "mqtt.ivanto.de", "port": 2883, "tls": False, "topic": STANDARD_TOPIC,
            })
            self.assertEqual(öffnen.call_args.kwargs["timeout"], 10)
            antwort.read.assert_called_with(MAXIMALE_NUTZLAST + 1)
            for änderung in (
                {"mqttBrokerUrl": "https://example.com"},
                {"mqttBrokerUrl": "mqtt://name:passwort@example.com"},
                {"mqttBrokerUrl": "mqtt://example.com:99999"},
                {"mqttHeagLivedataTopic": "anderes/#"},
            ):
                antwort.read.return_value = json.dumps(konfiguration | änderung).encode()
                with self.subTest(änderung=änderung), self.assertRaises(ValueError):
                    lade_konfiguration()

    def test_worker_verbindet_neu_und_lädt_nach_abbruch_die_konfiguration_erneut(self):
        dienst = self.dienst
        verbindungen = []

        class Testclient:
            def __init__(self, *argumente, **optionen):
                self.optionen = optionen
                self.schritt = 0
                self.getrennt = False
                verbindungen.append(self)

            def connect(self, host, port, keepalive):
                self.ziel = (host, port, keepalive)

            def subscribe(self, topic, qos):
                self.abonnement = (topic, qos)
                return 0, 42

            def disconnect(self):
                self.getrennt = True
                self.on_disconnect(self, None, None, ERFOLG, None)

            def loop(self, timeout):
                self.schritt += 1
                if self.schritt == 1:
                    self.on_connect(self, None, None, ERFOLG, None)
                elif self.schritt == 2:
                    self.on_subscribe(self, None, 42, [ERFOLG], None)
                elif self.schritt == 3:
                    if len(verbindungen) == 1:
                        self.on_message(self, None, SimpleNamespace(
                            topic=TOPIC, payload=json.dumps(AUFZEICHNUNG).encode(), retain=False,
                        ))
                    else:
                        dienst._ende.set()
                else:
                    raise OSError("Simulierter Verbindungsabbruch")
                return 0

        mqtt = SimpleNamespace(Client=Testclient, MQTT_ERR_SUCCESS=0, MQTTv311=4,
                               CallbackAPIVersion=SimpleNamespace(VERSION2=2))
        mqtt_paket = SimpleNamespace(client=mqtt)
        module = {"paho": SimpleNamespace(mqtt=mqtt_paket), "paho.mqtt": mqtt_paket,
                  "paho.mqtt.client": mqtt}
        konfiguration = {"host": "broker.example", "port": 2883, "tls": False,
                         "topic": STANDARD_TOPIC}
        with mock.patch.dict("sys.modules", module), \
                mock.patch("zaepp_daten.lade_konfiguration", return_value=konfiguration) as laden, \
                mock.patch.object(dienst._ende, "wait", return_value=False) as warten:
            dienst._empfange()
        self.assertEqual(laden.call_count, 2)
        self.assertEqual(len(verbindungen), 2)
        self.assertTrue(all(client.getrennt for client in verbindungen))
        self.assertEqual(verbindungen[0].abonnement, (STANDARD_TOPIC, 2))
        self.assertEqual(verbindungen[0].connect_timeout, 10)
        self.assertTrue(verbindungen[0].optionen["clean_session"])
        self.assertFalse(verbindungen[0].optionen["reconnect_on_failure"])
        self.assertEqual(warten.call_args_list[0].args, (1,))
        self.assertFalse(dienst.lade()["status"]["verbunden"])
        self.assertEqual(dienst.lade()["fahrzeuge"][0]["status"], "veraltet")


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
