"""Prüft die Überbrückung kurzer Ausfälle mit weiterhin frischen Daten."""

import unittest
from unittest.mock import Mock, patch

import requests

from bahnverkehr import Bahnverkehr


class BahnverkehrTest(unittest.TestCase):
    def test_fehlabruf_verlängert_die_gültigkeit_nicht(self):
        dienst = Bahnverkehr(Mock())
        antwort = Mock()
        antwort.json.return_value = {"updatedAt": 1000000, "stale": False, "vehicles": []}
        with patch("bahnverkehr.requests.get", side_effect=[antwort, requests.Timeout(), requests.Timeout(), antwort]), \
                patch("bahnverkehr.time.monotonic") as monoton, patch("bahnverkehr.time.time") as uhr:
            for zeit, erwartet in [(1000, []), (1020, []), (1059, []), (1060, None)]:
                monoton.return_value = uhr.return_value = zeit
                self.assertEqual(dienst.lade(), erwartet)
            monoton.return_value = uhr.return_value = 1070
            antwort.json.return_value["updatedAt"] = 1070000
            self.assertEqual(dienst.lade(), [])


# © 2026 Erik Schauer, do1ffe@darc.de
