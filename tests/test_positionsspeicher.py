"""Prüft die sechs Stunden haltbaren Positionen einschließlich echter Neustarts."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from zaepp_daten import MAXIMALE_NUTZLAST, STANDARD_TOPIC, ZaeppDienst
from tests.test_zaepp_daten import AUFZEICHNUNG, ERFOLG, TOPIC


ANFANG = datetime(2026, 10, 25, 8, tzinfo=timezone.utc)


@contextmanager
def uhr(sekunden, monoton=None):
    zeit = (ANFANG + timedelta(seconds=sekunden)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with mock.patch("zaepp_daten._utc_jetzt", return_value=zeit), \
            mock.patch("zaepp_daten.time.monotonic", return_value=sekunden + 100 if monoton is None else monoton):
        yield


class PositionsspeicherTest(unittest.TestCase):
    def setUp(self):
        self.verzeichnis = tempfile.TemporaryDirectory(prefix="zäpp-speicherprüfung-")
        self.pfad = Path(self.verzeichnis.name) / "fahrzeuge.sqlite3"
        self.filter = SimpleNamespace(
            quelle="bbox", enthaelt=lambda lat, lon: 51.3 < lat < 51.6 and 6.8 < lon < 7.2,
        )
        self.dienste = []

    def tearDown(self):
        for dienst in self.dienste:
            dienst.stop()
        self.verzeichnis.cleanup()

    def _dienst(self, pfad=None):
        dienst = ZaeppDienst(self.filter, automatisch_starten=False,
                            speicher_pfad=self.pfad if pfad is None else pfad)
        self.dienste.append(dienst)
        return dienst

    def _empfange(self, dienst, retained=False, **änderungen):
        dienst.verarbeite_nachricht(TOPIC, json.dumps(AUFZEICHNUNG | änderungen).encode(), retained=retained)

    def _verbinde(self, dienst):
        client = mock.Mock()
        client.subscribe.return_value = (0, 42)
        dienst._bei_verbindung(client, None, None, ERFOLG, None)
        dienst._bei_abonnement(client, None, 42, [ERFOLG], None)

    def test_ausfallanzeige_überlebt_neustart_und_endet_beim_liveempfang(self):
        with uhr(0):
            dienst = self._dienst()
            self._verbinde(dienst)
            self._empfange(dienst, retained=True)
            self.assertIsNone(dienst.lade_ausfallanzeige()[0]["empfangen_um"])
            self._empfange(dienst)
            self.assertEqual(dienst.lade_ausfallanzeige(), [])
            empfang = dienst.lade()["fahrzeuge"][0]["empfangen_um"]
            dienst.stop()
        with uhr(86400):
            neu = self._dienst()
            self._verbinde(neu)
            self._empfange(neu, retained=True)
            position, = neu.lade_ausfallanzeige()
            self.assertEqual(position["empfangen_um"], empfang)
            self.assertEqual(position["status"], "veraltet")
            self._empfange(neu)
            self.assertEqual(neu.lade_ausfallanzeige(), [])
        with uhr(86460):
            self.assertEqual(len(neu.lade_ausfallanzeige()), 1)
            self._empfange(neu, offline=True)
        with uhr(86520):
            self.assertEqual(neu.lade_ausfallanzeige(), [])

    def test_neustart_stellt_originalzeit_wieder_her_und_erreicht_die_exakte_sechsstundengrenze(self):
        with uhr(0):
            dienst = self._dienst()
            self._verbinde(dienst)
            self._empfange(dienst)
            vorher, = dienst.lade()["fahrzeuge"]
            dienst.stop()
        with uhr(61, monoton=10):
            neu = self._dienst()
            self._verbinde(neu)
            self.assertEqual(neu.lade()["fahrzeuge"], [])
            fahrzeug, = neu.lade(300)["fahrzeuge"]
            self.assertEqual(fahrzeug["empfangen_um"], vorher["empfangen_um"])
            self.assertEqual(fahrzeug["status"], "veraltet")
            self.assertEqual(fahrzeug["lat"], vorher["lat"])
        with uhr(299.999, monoton=248.999):
            self.assertEqual(len(neu.lade(300)["fahrzeuge"]), 1)
        with uhr(300, monoton=249):
            self.assertEqual(neu.lade(300)["fahrzeuge"], [])
            self.assertEqual(len(neu.lade(21600)["fahrzeuge"]), 1)
        with uhr(21599.999, monoton=21548.999):
            self.assertEqual(len(neu.lade(21600)["fahrzeuge"]), 1)
        with uhr(21600, monoton=21549):
            self.assertEqual(neu.lade(21600)["fahrzeuge"], [])
        with sqlite3.connect(self.pfad) as verbindung:
            self.assertEqual(verbindung.execute("SELECT count(*) FROM fahrzeugpositionen").fetchone()[0], 0)

    def test_offline_archivierung_übersteht_neustart_und_neue_position_bestätigt_wieder(self):
        with uhr(0):
            dienst = self._dienst()
            self._verbinde(dienst)
            self._empfange(dienst)
            vorher, = dienst.lade()["fahrzeuge"]
        with uhr(20):
            self._empfange(dienst, offline=True)
            dienst.stop()
        with uhr(30):
            neu = self._dienst()
            self._verbinde(neu)
            self.assertEqual(neu.lade()["fahrzeuge"], [])
            archiviert, = neu.lade(300)["fahrzeuge"]
            self.assertTrue(archiviert["archiviert"])
            self.assertEqual(archiviert["status"], "veraltet")
            self.assertEqual(archiviert["empfangen_um"], vorher["empfangen_um"])
            self._empfange(neu, latitude=51.5, line="145")
            bestätigt, = neu.lade()["fahrzeuge"]
            self.assertFalse(bestätigt["archiviert"])
            self.assertEqual(bestätigt["status"], "aktuell")
            self.assertEqual(bestätigt["linie"], "145")
            self.assertNotEqual(bestätigt["empfangen_um"], vorher["empfangen_um"])
            neu.stop()
            nochmals = self._dienst()
            self.assertEqual(nochmals.lade(300)["fahrzeuge"][0]["lat"], 51.5)

    def test_retained_und_wiederholte_offline_meldungen_schreiben_keine_neuen_empfangszeiten(self):
        with uhr(0):
            dienst = self._dienst()
            self._verbinde(dienst)
            self._empfange(dienst)
            vorher, = dienst.lade()["fahrzeuge"]
        with uhr(61), mock.patch.object(dienst._speicher, "speichere", wraps=dienst._speicher.speichere) as schreiben:
            self._empfange(dienst, retained=True, offline=True)
            self._empfange(dienst, retained=True, latitude=52)
            schreiben.assert_not_called()
            self._empfange(dienst, offline=True)
            schreiben.assert_called_once()
            self._empfange(dienst, offline=True)
            self._empfange(dienst, latitude=52)
            self._empfange(dienst, retained=True)
            self.assertEqual(schreiben.call_count, 1)
            self.assertEqual(schreiben.call_args.args[0]["empfangen_um"], vorher["empfangen_um"])
            self.assertEqual(dienst.lade(300)["fahrzeuge"][0]["empfangen_um"], vorher["empfangen_um"])
            dienst.stop()
        with uhr(21600):
            neu = self._dienst()
            self.assertEqual(neu.lade(21600)["fahrzeuge"], [])

    def test_start_prüft_stadtgrenze_koordinaten_quelle_schema_und_utc_zeit(self):
        änderungen = (
            {"lat": 52}, {"lon": 190}, {"lat": True}, {"lat": float("nan")},
            {"empfangen_um": "keine Zeit"}, {"empfangen_um": "2026-10-25T08:00:00"},
            {"empfangen_um": "2026-10-25T08:00:02Z"},
            {"empfangen_um": "2026-10-25T02:00:01Z"},
            {"quelle": "fremd"}, {"broker_altstand": True}, {"id": "ivanto:rbe:2"},
            {"fahrzeug_id": "01127"}, {"verkehrsmittel": []}, {"linie": 140},
            {"verspaetung_s": True}, {"encoded_path": {}},
        )
        for nummer, änderung in enumerate(änderungen):
            with self.subTest(änderung=änderung):
                datei = Path(self.verzeichnis.name) / f"ungültig-{nummer}.sqlite3"
                with uhr(0):
                    dienst = self._dienst(datei)
                    self._empfange(dienst)
                    dienst.stop()
                with sqlite3.connect(datei) as verbindung:
                    nutzlast, = verbindung.execute("SELECT nutzlast FROM fahrzeugpositionen").fetchone()
                    verbindung.execute("UPDATE fahrzeugpositionen SET nutzlast = ?",
                                       (json.dumps(json.loads(nutzlast) | änderung),))
                with uhr(1):
                    neu = self._dienst(datei)
                    self.assertEqual(neu.lade(21600)["fahrzeuge"], [])
                    self.assertEqual(neu.lade()["status"]["anzahl_ungueltige_meldungen"], 1)
                    self.assertEqual(neu.lade()["status"]["speicherfehler"], "")

    def test_zukunft_und_exakt_sechs_stunden_alte_positionen_werden_beim_start_entfernt(self):
        for nummer, zeit in enumerate((-1, 21600)):
            with self.subTest(zeit=zeit):
                datei = Path(self.verzeichnis.name) / f"zeit-{nummer}.sqlite3"
                with uhr(0):
                    dienst = self._dienst(datei)
                    self._empfange(dienst)
                    dienst.stop()
                with uhr(zeit):
                    neu = self._dienst(datei)
                    self.assertEqual(neu.lade(21600)["fahrzeuge"], [])
                with sqlite3.connect(datei) as verbindung:
                    self.assertEqual(verbindung.execute("SELECT count(*) FROM fahrzeugpositionen").fetchone()[0], 0)

    def test_api_übernahme_bewahrt_zeit_und_überschreibt_keine_neueren_positionen(self):
        with uhr(0):
            quelle = ZaeppDienst(self.filter, automatisch_starten=False)
            self.dienste.append(quelle)
            self._verbinde(quelle)
            self._empfange(quelle)
            fahrzeug, = quelle.lade()["fahrzeuge"]
        with uhr(61):
            dienst = self._dienst()
            self.assertEqual(dienst.übernehme_positionen([fahrzeug]), 1)
            self.assertEqual(dienst.übernehme_positionen([fahrzeug]), 0)
            übernommen, = dienst.lade(300)["fahrzeuge"]
            self.assertEqual(übernommen["empfangen_um"], fahrzeug["empfangen_um"])
            self.assertEqual(übernommen["status"], "veraltet")
            self.assertEqual(dienst.lade()["fahrzeuge"], [])
            self._empfange(dienst, latitude=51.5)
            self.assertEqual(dienst.übernehme_positionen([fahrzeug]), 0)
            self.assertEqual(dienst.lade(300)["fahrzeuge"][0]["lat"], 51.5)
            self.assertEqual(dienst.übernehme_positionen([fahrzeug | {"archiviert": "false"}]), 0)
            dienst.stop()
            neu = self._dienst()
            self.assertEqual(neu.lade(300)["fahrzeuge"][0]["lat"], 51.5)

    def test_dateifehler_stoppt_liveempfang_nicht_und_wird_im_status_gemeldet(self):
        with uhr(0):
            dienst = self._dienst(Path(self.verzeichnis.name))
            self._verbinde(dienst)
            self._empfange(dienst)
            daten = dienst.lade()
            self.assertEqual(daten["fahrzeuge"][0]["status"], "aktuell")
            self.assertIn("Fahrzeugspeicher", daten["status"]["speicherfehler"])

    def test_erfolgreiche_speicherung_löscht_warnung_und_neuer_fehler_erscheint(self):
        with uhr(0):
            dienst = self._dienst()
            self._verbinde(dienst)
            self._empfange(dienst)
        with uhr(1), mock.patch.object(dienst._speicher, "speichere", side_effect=sqlite3.OperationalError("Datenträger voll")):
            self._empfange(dienst, latitude=51.5)
            self.assertEqual(dienst.lade()["fahrzeuge"][0]["lat"], 51.5)
            self.assertIn("Datenträger voll", dienst.lade()["status"]["speicherfehler"])
        with uhr(2):
            self._empfange(dienst)
            self.assertEqual(dienst.lade()["status"]["speicherfehler"], "")
        with uhr(21602), mock.patch.object(dienst._speicher, "entferne", side_effect=sqlite3.OperationalError("Schreibschutz")):
            self.assertEqual(dienst.lade(21600)["fahrzeuge"], [])
            self.assertIn("Schreibschutz", dienst.lade()["status"]["speicherfehler"])

    def test_parallele_empfänger_und_abfragen_erhalten_einen_neustartfähigen_stand(self):
        with uhr(0):
            dienst = self._dienst()

            def empfange(kennung):
                topic = STANDARD_TOPIC[:-1] + str(kennung)
                for nummer in range(10):
                    daten = AUFZEICHNUNG | {"vehicleId": kennung, "line": str(140 + nummer)}
                    dienst.verarbeite_nachricht(topic, json.dumps(daten).encode())
                    self.assertEqual(dienst.lade(300)["status"]["speicherfehler"], "")

            with ThreadPoolExecutor(max_workers=4) as empfänger:
                list(empfänger.map(empfange, range(1127, 1131)))
            dienst.stop()
            neu = self._dienst()
            fahrzeuge = neu.lade(300)["fahrzeuge"]
            self.assertEqual({fahrzeug["fahrzeug_id"] for fahrzeug in fahrzeuge},
                             {str(kennung) for kennung in range(1127, 1131)})
            self.assertTrue(all(fahrzeug["linie"] == "149" for fahrzeug in fahrzeuge))
            self.assertTrue(all(fahrzeug["status"] == "veraltet" for fahrzeug in fahrzeuge))

    def test_normalisierung_darf_über_die_mqtt_größe_wachsen_ohne_neustartverlust(self):
        for nummer, änderung in enumerate((
            {"line": "L" * 32700, "direction": "Z" * 32500},
            {"fillLevels": [0] * 32000},
        )):
            with self.subTest(fall=nummer), uhr(0):
                datei = Path(self.verzeichnis.name) / f"großer-datensatz-{nummer}.sqlite3"
                dienst = self._dienst(datei)
                nutzlast = json.dumps(AUFZEICHNUNG | änderung, separators=(",", ":")).encode()
                self.assertLessEqual(len(nutzlast), MAXIMALE_NUTZLAST)
                dienst.verarbeite_nachricht(TOPIC, nutzlast)
                vorher, = dienst.lade(300)["fahrzeuge"]
                self.assertEqual(dienst.lade()["status"]["speicherfehler"], "")
                dienst.stop()
                with sqlite3.connect(datei) as verbindung:
                    größe, = verbindung.execute("SELECT length(CAST(nutzlast AS BLOB)) FROM fahrzeugpositionen").fetchone()
                self.assertGreater(größe, MAXIMALE_NUTZLAST)
                neu = self._dienst(datei)
                nachher, = neu.lade(300)["fahrzeuge"]
                self.assertEqual(nachher, vorher)
                self.assertEqual(neu.lade()["status"]["anzahl_ungueltige_meldungen"], 0)


if __name__ == "__main__":
    unittest.main()


# © 2026 Erik Schauer, do1ffe@darc.de
