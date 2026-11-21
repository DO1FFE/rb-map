"""Prüft belegte Erstempfänge neuer Zielanzeigen und unverfälschte Altbestände."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from positionsspeicher import Positionsspeicher
from tests.test_positionsspeicher import ANFANG, uhr
from tests.test_zaepp_app import AUFGEZEICHNETE_MELDUNG
from zaepp_daten import ZaeppDienst


class NeueFahrtzieleTest(unittest.TestCase):
    def setUp(self):
        verzeichnis = tempfile.TemporaryDirectory(prefix="neue-fahrtziele-prüfung-")
        self.addCleanup(verzeichnis.cleanup)
        self.pfad = Path(verzeichnis.name) / "positionen.sqlite3"
        self.filter = SimpleNamespace(quelle="prüfung", enthaelt=lambda lat, lon: 51.3 < lat < 51.6 and 6.8 < lon < 7.2)

    def _dienst(self, dauerhaft=True):
        dienst = ZaeppDienst(self.filter, automatisch_starten=False,
                            speicher_pfad=self.pfad if dauerhaft else None)
        self.addCleanup(dienst.stop)
        return dienst

    def _empfange(self, dienst, ziel="Mülheim Hbf", linie="101", kennung=1000, *, retained=False, **änderungen):
        meldung = {**AUFGEZEICHNETE_MELDUNG, "vehicleId": kennung, "direction": ziel, "line": linie, **änderungen}
        dienst.verarbeite_nachricht(f"ivanto/prod/evag/vehiclelivedata/{kennung}",
                                    json.dumps(meldung, ensure_ascii=False).encode(), retained=retained)

    @staticmethod
    def _zeit(sekunden):
        return (ANFANG + timedelta(seconds=sekunden)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _zeiten(self):
        with sqlite3.connect(self.pfad) as verbindung:
            return dict(verbindung.execute("SELECT ziel, zuerst_empfangen_utc FROM fahrtziele"))

    def test_wiederholung_anderer_linie_und_normalisierung_ändern_den_ersten_empfang_nicht(self):
        for dauerhaft in (True, False):
            with self.subTest(dauerhaft=dauerhaft), uhr(0):
                dienst = self._dienst(dauerhaft)
                self._empfange(dienst)
            with uhr(60):
                self._empfange(dienst, " MU\u0308LHEIM\tHBF ", "NE11")
                self._empfange(dienst, "Essen Hbf", "U11")
                self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {
                    "Mülheim Hbf": self._zeit(0), "Essen Hbf": self._zeit(60)})
                if dauerhaft:
                    self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp(), "Essen Hbf": ANFANG.timestamp() + 60})
                dienst.stop()

    def test_erstzeit_übersteht_neustart_positionsablauf_und_spätere_tage(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        for sekunden in (21600, 86400, 3 * 86400):
            with self.subTest(sekunden=sekunden), uhr(sekunden):
                neu = self._dienst()
                self.assertEqual(neu.lade(21600)["fahrzeuge"], [])
                self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(0)})
                self._empfange(neu)
                self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp()})
                neu.stop()

    def test_migration_und_wiederholte_meldungen_erfinden_keinen_ersten_empfang_für_altbestände(self):
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("CREATE TABLE fahrtziele (kennung TEXT PRIMARY KEY, ziel TEXT NOT NULL)")
            verbindung.execute("INSERT INTO fahrtziele VALUES ('mülheim hbf', 'Mülheim Hbf')")
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            self._empfange(dienst, "Essen Hbf")
            self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": None, "Essen Hbf": self._zeit(0)})
            dienst.stop()
        with uhr(20):
            neu = self._dienst()
            self._empfange(neu)
            self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": None, "Essen Hbf": self._zeit(0)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": None, "Essen Hbf": ANFANG.timestamp()})

    def test_altbestand_mit_cache_und_anfänglichem_lesefehler_bleibt_unbekannt(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("UPDATE fahrtziele SET zuerst_empfangen_utc=NULL")
        with uhr(30), mock.patch.object(Positionsspeicher, "lade_fahrtziele", side_effect=sqlite3.OperationalError("Lesefehler")):
            neu = self._dienst()
            self._empfange(neu)
            self._empfange(neu, "Essen Hbf")
            self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": None, "Essen Hbf": None})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": None, "Essen Hbf": ANFANG.timestamp() + 30})
        with uhr(60):
            self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": None, "Essen Hbf": self._zeit(30)})

    def test_fehlgeschlagener_erstempfang_wird_nicht_durch_spätere_erfolgreiche_position_ersetzt(self):
        with uhr(0):
            dienst = self._dienst()
        with mock.patch.object(dienst._speicher, "speichere_fahrtziele", side_effect=sqlite3.OperationalError("Schreibfehler")):
            with uhr(1), mock.patch.object(dienst._speicher, "speichere", side_effect=sqlite3.OperationalError("Schreibfehler")):
                self._empfange(dienst)
                self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(1)})
                self.assertEqual(self._zeiten(), {})
            with uhr(20):
                self._empfange(dienst)
                self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(1)})
                self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp() + 20})
        with uhr(30):
            self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(1)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp() + 1})
            dienst.stop()
        with uhr(86400):
            self.assertEqual(self._dienst().lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(1)})

    def test_späteres_lesen_und_nachholen_bewahrt_die_früheste_offene_erstzeit(self):
        with uhr(20):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with uhr(30), mock.patch.object(Positionsspeicher, "lade_fahrtziele", side_effect=sqlite3.OperationalError("Lesefehler")):
            neu = self._dienst()
        with mock.patch.object(neu._speicher, "speichere", side_effect=sqlite3.OperationalError("Schreibfehler")), \
                mock.patch.object(neu._speicher, "speichere_fahrtziele", side_effect=sqlite3.OperationalError("Schreibfehler")):
            with uhr(10):
                self._empfange(neu)
                self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(10)})
                self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp() + 20})
        with uhr(40):
            self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(10)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp() + 10})

    def test_erstzeit_und_position_werden_bei_fehlgeschlagener_linienzuordnung_zusammen_zurückgerollt(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            with sqlite3.connect(self.pfad) as verbindung:
                verbindung.execute("""CREATE TRIGGER prüfung_ablehnen BEFORE INSERT ON fahrtziel_linien
                    WHEN NEW.linienkennung='ne11' BEGIN SELECT RAISE(ABORT, 'Prüffehler'); END""")
        with uhr(20):
            self._empfange(dienst, "Essen Hbf", "NE11")
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp()})
            with sqlite3.connect(self.pfad) as verbindung:
                self.assertEqual(json.loads(verbindung.execute("SELECT nutzlast FROM fahrzeugpositionen").fetchone()[0])["ziel"], "Mülheim Hbf")
                verbindung.execute("DROP TRIGGER prüfung_ablehnen")
            self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(0), "Essen Hbf": self._zeit(20)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp(), "Essen Hbf": ANFANG.timestamp() + 20})

    def test_retained_offline_ungültige_und_fremde_meldungen_erzeugen_keine_erstzeiten(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
        with uhr(30):
            self._empfange(dienst, "Brokeraltstand", retained=True)
            self._empfange(dienst, "Nur Offline", offline=True)
            self._empfange(dienst, "Nur Offline neu", kennung=2000, offline=True)
            self._empfange(dienst, "Außerhalb", latitude=52)
            self._empfange(dienst, "Ungültig", longitude=200)
            self._empfange(dienst, "Unbekannt")
            self.assertEqual(dienst.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(0)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp()})

    def test_nachtragen_eines_fehlenden_ziels_aus_cache_verwendet_die_originalzeit(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("DELETE FROM fahrtziele")
        with uhr(3600):
            neu = self._dienst()
            self.assertEqual(neu.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(0)})
            self.assertEqual(self._zeiten(), {"Mülheim Hbf": ANFANG.timestamp()})

    def test_api_snapshot_behält_die_originalzeit_ohne_zeitstempel_zum_import(self):
        with uhr(0):
            quelle = self._dienst(False)
            self._empfange(quelle)
            fahrzeuge = quelle.lade()["fahrzeuge"]
        with uhr(60):
            ziel = self._dienst()
            self.assertEqual(ziel.übernehme_positionen(fahrzeuge), 1)
            self.assertEqual(ziel.lade_fahrtziele()["erster_empfang_je_ziel"], {"Mülheim Hbf": self._zeit(0)})

    def test_ältere_und_wiederholte_speicherversuche_lassen_unbekannte_altbestände_leer(self):
        speicher = Positionsspeicher(self.pfad)
        self.addCleanup(speicher.schließe)
        speicher.speichere_fahrtziele(["Altbestand", ("Neues Ziel", ANFANG.timestamp() + 20)])
        speicher.speichere_fahrtziele([("Altbestand", ANFANG.timestamp()), ("Neues Ziel", ANFANG.timestamp())])
        speicher.speichere_fahrtziele([("Neues Ziel", ANFANG.timestamp() + 30)])
        self.assertEqual(self._zeiten(), {"Altbestand": None, "Neues Ziel": ANFANG.timestamp()})
        self.assertEqual(set(speicher.lade_fahrtziele()), {"Altbestand", "Neues Ziel"})
        self.assertEqual(dict(speicher.lade_fahrtziele(mit_empfang=True)), self._zeiten())

    def test_ungültige_gespeicherte_erstzeit_wird_nicht_als_neu_ausgegeben(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("UPDATE fahrtziele SET zuerst_empfangen_utc='ungültig'")
        with uhr(60):
            neu = self._dienst()
            daten = neu.lade_fahrtziele()
            self.assertEqual(daten["erster_empfang_je_ziel"], {"Mülheim Hbf": None})
            self.assertTrue(daten["status"]["speicherfehler"])

    def test_fehlgeschlagenes_öffnen_der_erwarteten_datenbank_markiert_keine_ziele_als_neu(self):
        with uhr(0), mock.patch("zaepp_daten.Positionsspeicher", side_effect=sqlite3.OperationalError("Öffnen fehlgeschlagen")):
            dienst = self._dienst()
            self._empfange(dienst)
            daten = dienst.lade_fahrtziele()
            self.assertEqual(daten["ziele"], ["Mülheim Hbf"])
            self.assertEqual(daten["erster_empfang_je_ziel"], {"Mülheim Hbf": None})
            self.assertTrue(daten["status"]["speicherfehler"])
            self.assertFalse(daten["dauerhaft"])


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
