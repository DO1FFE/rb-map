"""Prüft dauerhafte Linienzuordnungen und deren letzten belegten Empfang."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fahrtziele import normalisiere_linie, sortiere_ziellinien
from positionsspeicher import Positionsspeicher
from tests.test_positionsspeicher import ANFANG, uhr
from tests.test_zaepp_app import AUFGEZEICHNETE_MELDUNG
from zaepp_daten import ZaeppDienst


class FahrtziellinienTest(unittest.TestCase):
    def setUp(self):
        self.verzeichnis = tempfile.TemporaryDirectory(prefix="ziellinien-prüfung-")
        self.addCleanup(self.verzeichnis.cleanup)
        self.pfad = Path(self.verzeichnis.name) / "positionen.sqlite3"
        self.filter = SimpleNamespace(quelle="prüfung", enthaelt=lambda lat, lon: 51.3 < lat < 51.6 and 6.8 < lon < 7.2)

    def _dienst(self, dauerhaft=True):
        dienst = ZaeppDienst(self.filter, automatisch_starten=False,
                            speicher_pfad=self.pfad if dauerhaft else None)
        self.addCleanup(dienst.stop)
        return dienst

    def _empfange(self, dienst, ziel="Bautzen", linie="101", kennung=1000, *, retained=False, **änderungen):
        meldung = {**AUFGEZEICHNETE_MELDUNG, "vehicleId": kennung, "direction": ziel,
                   "line": linie, "lineId": "Keine geratene Linie", **änderungen}
        dienst.verarbeite_nachricht(f"ivanto/prod/evag/vehiclelivedata/{kennung}",
                                    json.dumps(meldung, ensure_ascii=False).encode(), retained=retained)

    def _paare(self):
        with sqlite3.connect(self.pfad) as verbindung:
            return verbindung.execute("SELECT zielkennung, linienkennung, linie FROM fahrtziel_linien ORDER BY zielkennung, linienkennung").fetchall()

    @staticmethod
    def _zeit(sekunden):
        return (ANFANG + timedelta(seconds=sekunden)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _gespeicherte_zeiten(self):
        with sqlite3.connect(self.pfad) as verbindung:
            return {(ziel, linie): empfang for ziel, linie, empfang in verbindung.execute(
                "SELECT zielkennung, linienkennung, zuletzt_empfangen_utc FROM fahrtziel_linien")}

    def test_mehrere_linien_und_zielwechsel_desselben_fahrzeugs_bleiben_dauerhaft_zugeordnet(self):
        for dauerhaft in (False, True):
            with self.subTest(dauerhaft=dauerhaft), uhr(0):
                dienst = self._dienst(dauerhaft)
                self._empfange(dienst, linie="NE11")
                self._empfange(dienst, linie="101")
                self._empfange(dienst, ziel="Essen Hbf", linie="U11")
                self._empfange(dienst, linie="101")
                daten = dienst.lade_fahrtziele()
                self.assertEqual(daten["ziele"], ["Bautzen", "Essen Hbf"])
                self.assertEqual(daten["linien_je_ziel"], {"Bautzen": ["101", "NE11"], "Essen Hbf": ["U11"]})
                self.assertEqual(set(daten), {"ziele", "erster_empfang_je_ziel", "linien_je_ziel", "letzter_empfang_je_ziellinie", "dauerhaft", "status"})
                self.assertEqual(daten["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": self._zeit(0), "NE11": self._zeit(0)},
                    "Essen Hbf": {"U11": self._zeit(0)},
                })
                dienst.stop()

    def test_normalisierung_verhindert_doppelte_ziele_und_linien(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst, "Mülheim Hbf", "NE11")
            for _ in range(20):
                self._empfange(dienst, " MU\u0308LHEIM\tHBF ", " ne11 ")
            self._empfange(dienst, "Mülheim Hbf", "Linie Ä")
            self._empfange(dienst, "Mülheim Hbf", "  LINIE\tA\u0308  ")
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Mülheim Hbf": ["Linie Ä", "NE11"]})
            self.assertEqual(len(self._paare()), 2)

    def test_linien_werden_numerisch_und_nach_nummern_im_namen_sortiert(self):
        with uhr(0):
            dienst = self._dienst()
            for linie in ("U11", "NE11", "101", "10", "NE2", "2"):
                self._empfange(dienst, linie=linie)
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"]["Bautzen"], ["2", "10", "101", "NE2", "NE11", "U11"])
        self.assertEqual(sortiere_ziellinien(["9" * 5000, "10"]), ["10", "9" * 5000])

    def test_fehlende_unbekannte_und_ungültige_linien_erfinden_keine_zuordnung(self):
        with uhr(0):
            dienst = self._dienst()
            for linie in ("", " \t", "Unbekannt", " UNKNOWN "):
                self._empfange(dienst, linie=linie)
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": []})
            self.assertEqual(self._paare(), [])
        for linie in (None, {}, 23, "a" * 32769):
            self.assertEqual(normalisiere_linie(linie), "")

    def test_zuordnungen_überstehen_neustart_und_ablauf_aller_fahrzeugpositionen(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst, linie="101")
            self._empfange(dienst, linie="NE11")
            dienst.stop()
        with uhr(3 * 86400):
            neu = self._dienst()
            self.assertEqual(neu.lade(21600)["fahrzeuge"], [])
            self.assertEqual(neu.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101", "NE11"]})
            for _ in range(3):
                self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": self._zeit(0), "NE11": self._zeit(0)},
                })
            self._empfange(neu, ziel="Essen Hbf", linie="U11")
            self.assertEqual(neu.lade_fahrtziele()["linien_je_ziel"]["Bautzen"], ["101", "NE11"])
            self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"]["Bautzen"], {
                "101": self._zeit(0), "NE11": self._zeit(0),
            })

    def test_startbestand_nutzt_nur_gültige_cachepositionen_einschließlich_archivierter_meldungen(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst, "Abgelaufen", "1", 1001)
        with uhr(7200):
            self._empfange(dienst, "Gültiger Altbestand", "101", 1002)
            self._empfange(dienst, "Archivierter Altbestand", "102", 1003)
            self._empfange(dienst, "Unbelegtes Offlineziel", "999", 1003, offline=True)
            self._empfange(dienst, "Ungültiger Altbestand", "103", 1004)
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("DROP TABLE fahrtziel_linien")
            nutzlast, = verbindung.execute("SELECT nutzlast FROM fahrzeugpositionen WHERE kennung='1004'").fetchone()
            verbindung.execute("UPDATE fahrzeugpositionen SET nutzlast=? WHERE kennung='1004'",
                               (json.dumps({**json.loads(nutzlast), "lat": 52}),))
        with uhr(21601):
            neu = self._dienst()
            self.assertEqual(neu.lade_fahrtziele()["linien_je_ziel"], {
                "Abgelaufen": [], "Archivierter Altbestand": ["102"],
                "Gültiger Altbestand": ["101"], "Ungültiger Altbestand": [],
            })
            self.assertEqual(len(self._paare()), 2)
            self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Abgelaufen": {}, "Archivierter Altbestand": {"102": self._zeit(7200)},
                "Gültiger Altbestand": {"101": self._zeit(7200)}, "Ungültiger Altbestand": {},
            })

    def test_migration_bewahrt_unbekannte_zeiten_und_ist_wiederholbar(self):
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.executescript("""
                CREATE TABLE fahrtziele (kennung TEXT PRIMARY KEY, ziel TEXT NOT NULL);
                CREATE TABLE fahrtziel_linien (zielkennung TEXT NOT NULL, linienkennung TEXT NOT NULL,
                    linie TEXT NOT NULL, PRIMARY KEY (zielkennung, linienkennung));
                INSERT INTO fahrtziele VALUES ('bautzen', 'Bautzen');
                INSERT INTO fahrtziel_linien VALUES ('bautzen', '101', '101');
                INSERT INTO fahrtziel_linien VALUES ('bautzen', 'ne11', 'NE11');
            """)
        for sekunden in (0, 10):
            with uhr(sekunden):
                dienst = self._dienst()
                self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": None, "NE11": None},
                })
                dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            spalten = verbindung.execute("PRAGMA table_info(fahrtziel_linien)").fetchall()
            zeitspalte, = [spalte for spalte in spalten if spalte[1] == "zuletzt_empfangen_utc"]
            self.assertEqual((zeitspalte[2], zeitspalte[3], zeitspalte[4]), ("REAL", 0, None))
        with uhr(30):
            dienst = self._dienst()
            self._empfange(dienst)
            self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(30), "NE11": None},
            })

    def test_wiederholungen_und_wechsel_aktualisieren_nur_das_betroffene_paar(self):
        for dauerhaft in (False, True):
            with self.subTest(dauerhaft=dauerhaft), uhr(0):
                dienst = self._dienst(dauerhaft)
                self._empfange(dienst)
            for sekunden, ziel, linie in (
                (10, "Bautzen", "101"), (20, "Bautzen", "NE11"),
                (30, "Essen Hbf", "NE11"), (40, " BAUTZEN ", "101"),
            ):
                with uhr(sekunden):
                    self._empfange(dienst, ziel, linie)
            with uhr(50):
                self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": self._zeit(40), "NE11": self._zeit(20)},
                    "Essen Hbf": {"NE11": self._zeit(30)},
                })
                dienst.stop()

    def test_ältere_fahrzeuge_und_null_nachträge_setzen_den_letzten_empfang_nicht_zurück(self):
        with uhr(30):
            dienst = self._dienst()
            self._empfange(dienst)
        with uhr(10):
            self._empfange(dienst, kennung=1001)
            dienst._speicher.speichere_fahrtziellinien([("Bautzen", "101"), ("Bautzen", "NE11")])
        with uhr(40):
            dienst.stop()
            neu = self._dienst()
            self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(30), "NE11": None},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {
                ("bautzen", "101"): ANFANG.timestamp() + 30, ("bautzen", "ne11"): None,
            })

    def test_cache_backfill_vergleicht_originalzeiten_mehrerer_fahrzeuge_mit_zeitzonen(self):
        with uhr(0):
            dienst = self._dienst()
        # Die lexikografisch größere Zeit mit +02:00 liegt vor 08:00:30 UTC.
        for sekunden, kennung, zeit in (
            (30, 1001, "2026-10-25T08:00:30.000Z"),
            (10, 1002, "2026-10-25T10:00:10.000+02:00"),
            (20, 1003, "2026-10-25T09:00:20.000+01:00"),
            (5, 1004, "2026-10-25T08:00:05.000Z"),
        ):
            with uhr(sekunden), mock.patch("zaepp_daten._utc_jetzt", return_value=zeit):
                self._empfange(dienst, kennung=kennung)
        with uhr(50):
            self._empfange(dienst, "Unbelegtes Offlineziel", "999", 1004, offline=True)
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            verbindung.execute("DROP TABLE fahrtziel_linien")
        with uhr(60):
            neu = self._dienst()
            self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(30)},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp() + 30})

    def test_offline_retained_ungültig_und_fremd_schreiben_keine_neue_empfangszeit(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
        with uhr(10):
            self._empfange(dienst, retained=True)
            self._empfange(dienst, latitude=52)
            self._empfange(dienst, longitude=200)
            self._empfange(dienst, "Unbelegtes Offlineziel", "999", offline=True)
            self._empfange(dienst, "Unbelegtes Offlineziel", "999", 1001, offline=True)
            self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(0)},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp()})
            dienst.stop()
        with uhr(20):
            self.assertEqual(self._dienst().lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(0)},
            })

    def test_fehlgeschlagene_neuere_zeit_bleibt_bei_erfolgreicher_älterer_position_zum_nachholen_erhalten(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
        with mock.patch.object(dienst._speicher, "speichere_fahrtziellinien", side_effect=sqlite3.OperationalError("Prüffehler")):
            with mock.patch.object(dienst._speicher, "speichere", side_effect=sqlite3.OperationalError("Prüffehler")):
                for sekunden in (30, 35, 30):
                    with uhr(sekunden):
                        self._empfange(dienst)
            with uhr(10):
                self._empfange(dienst, kennung=1001)
                self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": self._zeit(35)},
                })
                self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp() + 10})
        with uhr(40):
            self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(35)},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp() + 35})
            dienst.stop()
        with uhr(86400):
            self.assertEqual(self._dienst().lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(35)},
            })

    def test_späteres_erfolgreiches_lesen_überschreibt_keine_neuere_offene_empfangszeit(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with uhr(10), mock.patch.object(Positionsspeicher, "lade_fahrtziellinien", side_effect=sqlite3.OperationalError("Lesefehler")):
            neu = self._dienst()
        with mock.patch.object(neu._speicher, "speichere", side_effect=sqlite3.OperationalError("Schreibfehler")), \
                mock.patch.object(neu._speicher, "speichere_fahrtziellinien", side_effect=sqlite3.OperationalError("Schreibfehler")):
            with uhr(25):
                self._empfange(neu)
                self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                    "Bautzen": {"101": self._zeit(25)},
                })
                self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp()})
        with uhr(30):
            self.assertEqual(neu.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(25)},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp() + 25})

    def test_fehlgeschlagene_zeitaktualisierung_rollt_auch_die_position_zurück(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            with sqlite3.connect(self.pfad) as verbindung:
                verbindung.execute("""CREATE TRIGGER prüfung_zeit_ablehnen BEFORE UPDATE ON fahrtziel_linien
                    BEGIN SELECT RAISE(ABORT, 'Prüffehler'); END""")
        with uhr(10):
            self._empfange(dienst, latitude=51.48)
            with sqlite3.connect(self.pfad) as verbindung:
                nutzlast, = verbindung.execute("SELECT nutzlast FROM fahrzeugpositionen").fetchone()
                self.assertEqual(json.loads(nutzlast)["empfangen_um"], self._zeit(0))
                self.assertEqual(verbindung.execute("SELECT zuletzt_empfangen_utc FROM fahrtziel_linien").fetchone(),
                                 (ANFANG.timestamp(),))
                verbindung.execute("DROP TRIGGER prüfung_zeit_ablehnen")
            self.assertEqual(dienst.lade_fahrtziele()["letzter_empfang_je_ziellinie"], {
                "Bautzen": {"101": self._zeit(10)},
            })
            self.assertEqual(self._gespeicherte_zeiten(), {("bautzen", "101"): ANFANG.timestamp() + 10})

    def test_retained_offline_fremde_und_ungültige_meldungen_erzeugen_keine_linienpaare(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            self._empfange(dienst, linie="999", retained=True)
            self._empfange(dienst, linie="998", offline=True)
            self._empfange(dienst, linie="997", latitude=52)
            self._empfange(dienst, linie="996", longitude=200)
            self._empfange(dienst, ziel="Unbekannt", linie="995")
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101"]})
            self.assertEqual(self._paare(), [("bautzen", "101", "101")])

    def test_position_ziel_und_linienpaar_werden_atomar_gespeichert(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst, "Essen Hbf", "101")
            with sqlite3.connect(self.pfad) as verbindung:
                verbindung.execute("""CREATE TRIGGER prüfung_linie_ablehnen BEFORE INSERT ON fahrtziel_linien
                    WHEN NEW.linienkennung='ne11' BEGIN SELECT RAISE(ABORT, 'Prüffehler'); END""")
            self._empfange(dienst, "Bautzen", "NE11")
            with sqlite3.connect(self.pfad) as verbindung:
                nutzlast, = verbindung.execute("SELECT nutzlast FROM fahrzeugpositionen").fetchone()
                self.assertEqual(json.loads(nutzlast)["ziel"], "Essen Hbf")
                self.assertEqual(verbindung.execute("SELECT ziel FROM fahrtziele").fetchall(), [("Essen Hbf",)])
                self.assertEqual(verbindung.execute("SELECT linie FROM fahrtziel_linien").fetchall(), [("101",)])
                verbindung.execute("DROP TRIGGER prüfung_linie_ablehnen")
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["NE11"], "Essen Hbf": ["101"]})
            self.assertEqual(len(self._paare()), 2)

    def test_fehlgeschlagene_schreibvorgänge_werden_ohne_doppelte_paare_nachgeholt(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            with mock.patch.object(dienst._speicher, "speichere", side_effect=sqlite3.OperationalError("Prüffehler")), \
                    mock.patch.object(dienst._speicher, "speichere_fahrtziellinien", side_effect=sqlite3.OperationalError("Prüffehler")):
                for _ in range(5):
                    self._empfange(dienst, linie="NE11")
                self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101", "NE11"]})
                self.assertEqual(self._paare(), [("bautzen", "101", "101")])
            for _ in range(3):
                self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101", "NE11"]})
            self.assertEqual(len(self._paare()), 2)
            dienst.stop()
        with uhr(86400):
            self.assertEqual(self._dienst().lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101", "NE11"]})

    def test_linienlesefehler_blockiert_keine_positionen_oder_ziele_und_wird_nachgeholt(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst, linie="NE11")
            self._empfange(dienst, linie="101")
            dienst.stop()
        with uhr(10), mock.patch.object(Positionsspeicher, "lade_fahrtziellinien", side_effect=sqlite3.OperationalError("Lesefehler")):
            neu = self._dienst()
            self.assertEqual(neu.lade()["fahrzeuge"][0]["ziel"], "Bautzen")
            self.assertEqual(neu.lade_fahrtziele()["ziele"], ["Bautzen"])
            self.assertTrue(neu.lade_fahrtziele()["status"]["speicherfehler"])
        with uhr(20):
            self.assertEqual(neu.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101", "NE11"]})

    def test_lesefehler_der_namen_blockiert_keine_gespeicherten_linien(self):
        with uhr(0):
            dienst = self._dienst()
            self._empfange(dienst)
            dienst.stop()
        with uhr(86400), mock.patch.object(Positionsspeicher, "lade_fahrtziele", side_effect=sqlite3.OperationalError("Lesefehler")):
            neu = self._dienst()
            self.assertEqual(neu.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101"]})

    def test_alte_statistiktabellen_werden_weder_gelesen_noch_weitergeführt(self):
        with uhr(0):
            dienst = self._dienst()
            with sqlite3.connect(self.pfad) as verbindung:
                verbindung.execute("CREATE TABLE fahrtziel_meldungen (zielkennung TEXT, tag TEXT, anzahl INTEGER)")
                verbindung.execute("INSERT INTO fahrtziel_meldungen VALUES ('bautzen','2026-10-24',50)")
                verbindung.execute("CREATE TABLE fahrtziel_sichtungen (zielkennung TEXT, fahrzeugkennung TEXT, tag TEXT)")
                verbindung.execute("INSERT INTO fahrtziel_sichtungen VALUES ('bautzen','1000','2026-10-24')")
            def erlaube(aktion, tabelle, spalte, datenbank, quelle):
                if tabelle in {"fahrtziel_meldungen", "fahrtziel_sichtungen"}:
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            dienst._speicher._verbindung.set_authorizer(erlaube)
            for _ in range(60):
                self._empfange(dienst)
            self.assertEqual(dienst.lade_fahrtziele()["linien_je_ziel"], {"Bautzen": ["101"]})
            self.assertFalse(dienst.lade_fahrtziele()["status"]["speicherfehler"])
            dienst.stop()
        with sqlite3.connect(self.pfad) as verbindung:
            self.assertEqual(verbindung.execute("SELECT * FROM fahrtziel_meldungen").fetchall(), [("bautzen", "2026-10-24", 50)])
            self.assertEqual(verbindung.execute("SELECT * FROM fahrtziel_sichtungen").fetchall(), [("bautzen", "1000", "2026-10-24")])


if __name__ == "__main__":
    unittest.main()

# © 2026 Erik Schauer, do1ffe@darc.de
