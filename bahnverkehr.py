"""Nahverkehr aus der Transitous-Fahrzeugansicht von InfraMap."""

import re
import threading
import time
from datetime import datetime, timezone

import requests


class Bahnverkehr:
    def __init__(self, stadtfilter):
        self.stadtfilter = stadtfilter
        self.sperre = threading.Lock()
        self.nächster_abruf = 0
        self.gültig_bis = 0
        self.bestand = None

    def lade(self):
        with self.sperre:
            if time.monotonic() >= self.nächster_abruf:
                pause = 15
                try:
                    antwort = requests.get(
                        "https://www.inframap.live/api/vehicles",
                        params={"bbox": "51.32,6.74,51.57,7.19", "limit": 2000},
                        headers={"User-Agent": "rb-map/1.0 (https://rb.do1ffe.de)"}, timeout=(2, 8),
                    )
                    antwort.raise_for_status()
                    daten = antwort.json()
                    self.bestand = self._lese(daten)
                    self.gültig_bis = daten["updatedAt"] / 1000 + 60
                except (requests.RequestException, ValueError, KeyError, TypeError, IndexError, OverflowError):
                    pause = 8
                self.nächster_abruf = time.monotonic() + pause
            return self.bestand if time.time() < self.gültig_bis else None

    def _lese(self, daten):
        stand = daten["updatedAt"] / 1000
        if daten.get("error") or daten["stale"] or not -5 <= time.time() - stand < 60:
            raise ValueError("Keine aktuelle Fahrzeugansicht")
        zeit = datetime.fromtimestamp(stand, timezone.utc).isoformat()
        fahrzeuge = {}
        for fahrt in daten["vehicles"]:
            kennung, lat, lon, _, linienindex, ziel = fahrt[:6]
            linie, produkt = daten["lines"][linienindex][:2]
            treffer = re.fullmatch(r"(S|RE|RB)\s*(\d+[a-zA-Z]?)(?:\s*\([^)]*\))?", linie)
            if (daten["networks"][fahrt[11]] != "de" or fahrt[9] != 1
                    or fahrt[10] not in (0, 1) or not self.stadtfilter.enthaelt(lat, lon)):
                continue
            if treffer and produkt in ("subway", "suburban", "regional"):
                linie = "".join(treffer.groups())
                art = "S-Bahn" if treffer[1] == "S" else "Regionalzug"
            elif produkt == "bus" and not linie.startswith("FlixBus"):
                art = "Bus"
            elif produkt == "tram":
                art = "Straßenbahn"
            elif produkt == "subway" and re.fullmatch(r"U\s*\d+", linie):
                art = "U-Bahn"
            else:
                continue
            fahrzeuge[kennung] = {
                "id": "transitous:" + kennung, "linie": linie,
                "verkehrsmittel": art,
                "ziel": ziel, "lat": lat, "lon": lon, "quelle": "transitous",
                "schätzung": "Nur aus Fahrplan geschätzt" if fahrt[10] else "Aus Echtzeitmeldungen geschätzt",
                "empfangen_um": zeit, "status": "aktuell", "auslastungen": [],
            }
        return list(fahrzeuge.values())


# © 2026 Erik Schauer, do1ffe@darc.de
