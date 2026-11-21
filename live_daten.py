from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from threading import Lock, Thread
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import requests
from google.transit import gtfs_realtime_pb2

from gtfs_cache import GTFSSpeicher, StadtFilter, verkehrsmittel_name


BERLIN = ZoneInfo("Europe/Berlin")
CACHE_SEKUNDEN = 5
VERALTET_NACH_SEKUNDEN = 120
START_VORLAUF_SEKUNDEN = 20 * 60
HALT_RADIUS_SEKUNDEN = 45


def iso_aus_timestamp(timestamp: int | float | None) -> str:
    if not timestamp:
        return ""
    return datetime.fromtimestamp(float(timestamp), tz=timezone.utc).isoformat()


class RealtimeDienst:
    def __init__(
        self,
        speicher: GTFSSpeicher,
        stadt_filter: StadtFilter,
        realtime_url: str,
        vehicle_positions_url: str | None = None,
    ) -> None:
        self.speicher = speicher
        self.stadt_filter = stadt_filter
        self.realtime_url = realtime_url
        self.vehicle_positions_url = vehicle_positions_url
        self._lock = Lock()
        self._aktualisierungs_lock = Lock()
        self._cache: Dict[str, Any] = {"zeit": 0.0, "daten": None}
        self._aktualisierung_laeuft = False

    def lade(self) -> Dict[str, Any]:
        jetzt = time.time()
        with self._lock:
            daten = self._cache["daten"]
            cache_zeit = self._cache["zeit"]
            aktualisierung_laeuft = self._aktualisierung_laeuft

        if daten is not None:
            if jetzt - cache_zeit >= CACHE_SEKUNDEN:
                self._starte_hintergrundaktualisierung()
                with self._lock:
                    aktualisierung_laeuft = self._aktualisierung_laeuft
            return self._daten_mit_aktualisierungsstatus(daten, aktualisierung_laeuft)

        self._aktualisierungs_lock.acquire()
        try:
            with self._lock:
                daten = self._cache["daten"]
                if daten is not None:
                    return self._daten_mit_aktualisierungsstatus(daten, self._aktualisierung_laeuft)
                self._aktualisierung_laeuft = True

            daten = self._aktualisieren()
            with self._lock:
                self._cache = {"zeit": time.time(), "daten": daten}
            return self._daten_mit_aktualisierungsstatus(daten, False)
        finally:
            with self._lock:
                self._aktualisierung_laeuft = False
            self._aktualisierungs_lock.release()

    def _starte_hintergrundaktualisierung(self) -> None:
        with self._lock:
            if self._aktualisierung_laeuft:
                return
            self._aktualisierung_laeuft = True
        Thread(target=self._aktualisieren_im_hintergrund, daemon=True).start()

    def _aktualisieren_im_hintergrund(self) -> None:
        lock_erworben = self._aktualisierungs_lock.acquire(blocking=False)
        if not lock_erworben:
            with self._lock:
                self._aktualisierung_laeuft = False
            return
        try:
            daten = self._aktualisieren()
            with self._lock:
                self._cache = {"zeit": time.time(), "daten": daten}
        finally:
            self._aktualisierungs_lock.release()
            with self._lock:
                self._aktualisierung_laeuft = False

    def _aktualisieren(self) -> Dict[str, Any]:
        if not self.speicher.bereit():
            return self._leeres_ergebnis("Die statische GTFS-Datenbasis ist noch nicht bereit.")

        try:
            feed = self._lade_feed(self.realtime_url)
            gps_feed = self._lade_feed(self.vehicle_positions_url) if self.vehicle_positions_url else None
            return self._verarbeite(feed, gps_feed)
        except Exception as exc:
            return self._leeres_ergebnis(f"Echtzeitdaten konnten nicht geladen werden: {exc}")

    def _daten_mit_aktualisierungsstatus(
        self, daten: Dict[str, Any], aktualisierung_laeuft: bool
    ) -> Dict[str, Any]:
        ergebnis = dict(daten)
        status = dict(ergebnis.get("status") or {})
        status["aktualisierung_laeuft"] = bool(aktualisierung_laeuft)
        ergebnis["status"] = status
        return ergebnis

    def _lade_feed(self, url: str | None) -> gtfs_realtime_pb2.FeedMessage:
        if not url:
            raise ValueError("Keine Feed-URL angegeben")
        antwort = requests.get(url, timeout=20)
        antwort.raise_for_status()
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.ParseFromString(antwort.content)
        return feed

    def _verarbeite(
        self,
        feed: gtfs_realtime_pb2.FeedMessage,
        gps_feed: Optional[gtfs_realtime_pb2.FeedMessage],
    ) -> Dict[str, Any]:
        jetzt = int(time.time())
        feed_zeit = int(feed.header.timestamp or jetzt)
        gps_fahrzeuge = self._gps_fahrzeuge(gps_feed, feed_zeit) if gps_feed else {}

        fahrzeuge: Dict[str, Dict[str, Any]] = {}
        trip_updates = 0
        unbekannte_fahrten = 0
        ohne_position = 0

        for entity in feed.entity:
            if not entity.HasField("trip_update"):
                continue
            trip_updates += 1
            trip_update = entity.trip_update
            trip_id = trip_update.trip.trip_id
            if not self.speicher.hat_fahrt(trip_id):
                unbekannte_fahrten += 1
                continue
            if trip_id in gps_fahrzeuge:
                fahrzeuge[trip_id] = gps_fahrzeuge[trip_id]
                continue
            fahrt = self.speicher.lade_fahrt(trip_id)
            geschaetzt = self._schaetze_fahrzeug(trip_update, fahrt, feed_zeit, jetzt)
            if geschaetzt is None:
                ohne_position += 1
                continue
            fahrzeuge[trip_id] = geschaetzt

        for schluessel, fahrzeug in gps_fahrzeuge.items():
            fahrzeuge.setdefault(schluessel, fahrzeug)

        liste = sorted(
            fahrzeuge.values(),
            key=lambda eintrag: (self._sortierwert(eintrag.get("linie", "")), eintrag.get("ziel", "")),
        )
        linien = self._linien_aus_fahrzeugen(liste)
        gps_anzahl = sum(1 for fahrzeug in liste if fahrzeug["quelle"] == "gps")
        geschaetzt_anzahl = sum(1 for fahrzeug in liste if fahrzeug["quelle"] == "geschaetzt")
        status = {
            "cache_bereit": True,
            "feed_zeit": iso_aus_timestamp(feed_zeit),
            "letzte_aktualisierung": iso_aus_timestamp(jetzt),
            "anzahl_trip_updates": trip_updates,
            "anzahl_unbekannte_fahrten": unbekannte_fahrten,
            "anzahl_ohne_position": ohne_position,
            "anzahl_fahrzeuge": len(liste),
            "anzahl_gps": gps_anzahl,
            "anzahl_geschaetzt": geschaetzt_anzahl,
            "stadtfilter": self.stadt_filter.quelle,
            "aktualisierung_laeuft": False,
            "hinweis": "GPS wird bevorzugt. Ohne GPS-Feed werden Positionen aus Echtzeitprognosen geschätzt.",
        }
        return {"fahrzeuge": liste, "linien": linien, "status": status}

    def _gps_fahrzeuge(
        self, feed: Optional[gtfs_realtime_pb2.FeedMessage], feed_zeit: int
    ) -> Dict[str, Dict[str, Any]]:
        if feed is None:
            return {}
        ergebnis: Dict[str, Dict[str, Any]] = {}
        for entity in feed.entity:
            if not entity.HasField("vehicle"):
                continue
            vehicle = entity.vehicle
            if not vehicle.HasField("position"):
                continue
            pos = vehicle.position
            if not self.stadt_filter.enthaelt(pos.latitude, pos.longitude):
                continue
            trip_id = vehicle.trip.trip_id
            fahrt = self.speicher.lade_fahrt(trip_id) if trip_id else None
            linie = fahrt["nummer"] if fahrt else vehicle.trip.route_id or "?"
            ziel = self._ziel_aus_fahrt(fahrt) if fahrt else ""
            schluessel = trip_id or vehicle.vehicle.id or vehicle.vehicle.label or entity.id
            ergebnis[schluessel] = {
                "id": schluessel,
                "trip_id": trip_id,
                "fahrzeug_id": vehicle.vehicle.id or vehicle.vehicle.label or "",
                "kursnummer": self._kursnummer(
                    vehicle.vehicle.id or "", vehicle.vehicle.label or "", trip_id
                ),
                "linie": linie,
                "verkehrsmittel": verkehrsmittel_name(int(fahrt["typ"])) if fahrt else "ÖPNV",
                "ziel": ziel,
                "betreiber": fahrt.get("betreiber", "") if fahrt else "",
                "lat": pos.latitude,
                "lon": pos.longitude,
                "richtung": getattr(pos, "bearing", 0.0),
                "quelle": "gps",
                "genauigkeit": "gps",
                "status": "faehrt",
                "naechster_halt": "",
                "verspaetung_s": None,
                "aktualisiert_um": iso_aus_timestamp(vehicle.timestamp or feed_zeit),
            }
        return ergebnis

    def _schaetze_fahrzeug(
        self,
        trip_update: Any,
        fahrt: Optional[Dict[str, Any]],
        feed_zeit: int,
        jetzt: int,
    ) -> Optional[Dict[str, Any]]:
        if not fahrt or not fahrt.get("halte"):
            return None

        halte = fahrt["halte"]
        start = self._service_start(trip_update.trip.start_date, feed_zeit)
        zeiten = self._geschaetzte_zeiten(trip_update, halte, start)
        punkt = self._positionspunkt(halte, zeiten, jetzt)
        if punkt is None:
            return None

        lat, lon, richtung, status, vorher, naechster = punkt
        if not self.stadt_filter.enthaelt(lat, lon):
            return None

        if jetzt - feed_zeit > VERALTET_NACH_SEKUNDEN:
            status = "veraltet"
        genauigkeit = "geschaetzt" if status in {"faehrt", "am_halt"} else "ungenau"
        naechster_halt = halte[naechster]["name"] if naechster is not None else ""
        verspaetung = self._verspaetung(halte, zeiten, naechster, start)
        return {
            "id": trip_update.trip.trip_id,
            "trip_id": trip_update.trip.trip_id,
            "fahrzeug_id": trip_update.vehicle.id or trip_update.vehicle.label or "",
            "kursnummer": self._kursnummer(
                trip_update.vehicle.id or "",
                trip_update.vehicle.label or "",
                trip_update.trip.trip_id,
            ),
            "linie": fahrt["nummer"],
            "verkehrsmittel": verkehrsmittel_name(int(fahrt["typ"])),
            "ziel": self._ziel_aus_fahrt(fahrt),
            "betreiber": fahrt.get("betreiber", ""),
            "lat": round(lat, 7),
            "lon": round(lon, 7),
            "richtung": round(richtung, 1),
            "quelle": "geschaetzt",
            "genauigkeit": genauigkeit,
            "status": status,
            "naechster_halt": naechster_halt,
            "verspaetung_s": verspaetung,
            "aktualisiert_um": iso_aus_timestamp(feed_zeit),
        }

    def _geschaetzte_zeiten(
        self, trip_update: Any, halte: List[Dict[str, Any]], start: int
    ) -> List[Optional[int]]:
        sequenz_index = {int(halt["sequenz"]): index for index, halt in enumerate(halte)}
        stop_index: Dict[str, int] = {}
        for index, halt in enumerate(halte):
            stop_index.setdefault(str(halt["stop_id"]), index)

        bekannte_zeiten: Dict[int, int] = {}
        bekannte_delays: Dict[int, int] = {}
        for stop_update in trip_update.stop_time_update:
            index = self._index_fuer_stop_update(stop_update, sequenz_index, stop_index)
            if index is None:
                continue
            geplant = self._geplante_zeit(halte[index], start)
            zeit, delay = self._zeit_aus_event(stop_update, geplant)
            if zeit is not None:
                bekannte_zeiten[index] = zeit
            if delay is not None:
                bekannte_delays[index] = delay

        zeiten: List[Optional[int]] = []
        aktueller_delay: Optional[int] = None
        for index, halt in enumerate(halte):
            geplant = self._geplante_zeit(halt, start)
            if index in bekannte_delays:
                aktueller_delay = bekannte_delays[index]
            if index in bekannte_zeiten:
                zeiten.append(bekannte_zeiten[index])
            elif geplant is not None and aktueller_delay is not None:
                zeiten.append(geplant + aktueller_delay)
            else:
                zeiten.append(geplant)
        return zeiten

    def _index_fuer_stop_update(
        self, stop_update: Any, sequenz_index: Dict[int, int], stop_index: Dict[str, int]
    ) -> Optional[int]:
        try:
            hat_sequenz = stop_update.HasField("stop_sequence")
        except ValueError:
            hat_sequenz = stop_update.stop_sequence != 0
        if hat_sequenz and int(stop_update.stop_sequence) in sequenz_index:
            return sequenz_index[int(stop_update.stop_sequence)]
        stop_id = str(stop_update.stop_id or "")
        return stop_index.get(stop_id)

    def _zeit_aus_event(self, stop_update: Any, geplant: Optional[int]) -> Tuple[Optional[int], Optional[int]]:
        for feld in ("departure", "arrival"):
            if not stop_update.HasField(feld):
                continue
            event = getattr(stop_update, feld)
            if event.HasField("time"):
                zeit = int(event.time)
                delay = zeit - geplant if geplant is not None else None
                return zeit, delay
            if event.HasField("delay") and geplant is not None:
                delay = int(event.delay)
                return geplant + delay, delay
        return None, None

    def _positionspunkt(
        self, halte: List[Dict[str, Any]], zeiten: List[Optional[int]], jetzt: int
    ) -> Optional[Tuple[float, float, float, str, Optional[int], Optional[int]]]:
        gueltige = [
            (index, zeit)
            for index, zeit in enumerate(zeiten)
            if zeit is not None and halte[index].get("lat") is not None and halte[index].get("lon") is not None
        ]
        if not gueltige:
            return None

        naechster_index = None
        for index, zeit in gueltige:
            if zeit >= jetzt:
                naechster_index = index
                break

        if naechster_index is None:
            letzter_index, letzte_zeit = gueltige[-1]
            if jetzt - letzte_zeit > START_VORLAUF_SEKUNDEN:
                return None
            halt = halte[letzter_index]
            return float(halt["lat"]), float(halt["lon"]), 0.0, "am_halt", letzter_index, None

        naechste_zeit = zeiten[naechster_index] or jetzt
        if naechster_index == 0:
            if naechste_zeit - jetzt > START_VORLAUF_SEKUNDEN:
                return None
            halt = halte[naechster_index]
            return float(halt["lat"]), float(halt["lon"]), 0.0, "am_halt", None, naechster_index

        vorheriger_index = naechster_index - 1
        vorherige_zeit = zeiten[vorheriger_index]
        if vorherige_zeit is None:
            halt = halte[naechster_index]
            return float(halt["lat"]), float(halt["lon"]), 0.0, "ungenau", None, naechster_index

        vorheriger_halt = halte[vorheriger_index]
        naechster_halt = halte[naechster_index]
        if jetzt <= vorherige_zeit + HALT_RADIUS_SEKUNDEN:
            return (
                float(vorheriger_halt["lat"]),
                float(vorheriger_halt["lon"]),
                self._bearing(vorheriger_halt, naechster_halt),
                "am_halt",
                vorheriger_index,
                naechster_index,
            )
        if jetzt >= naechste_zeit - HALT_RADIUS_SEKUNDEN:
            return (
                float(naechster_halt["lat"]),
                float(naechster_halt["lon"]),
                self._bearing(vorheriger_halt, naechster_halt),
                "am_halt",
                vorheriger_index,
                naechster_index,
            )
        dauer = max(naechste_zeit - vorherige_zeit, 1)
        anteil = min(max((jetzt - vorherige_zeit) / dauer, 0.0), 1.0)
        lat = float(vorheriger_halt["lat"]) + (float(naechster_halt["lat"]) - float(vorheriger_halt["lat"])) * anteil
        lon = float(vorheriger_halt["lon"]) + (float(naechster_halt["lon"]) - float(vorheriger_halt["lon"])) * anteil
        return lat, lon, self._bearing(vorheriger_halt, naechster_halt), "faehrt", vorheriger_index, naechster_index

    def _verspaetung(
        self,
        halte: List[Dict[str, Any]],
        zeiten: List[Optional[int]],
        naechster: Optional[int],
        start: int,
    ) -> Optional[int]:
        if naechster is None or naechster >= len(halte):
            return None
        geplant = self._geplante_zeit(halte[naechster], start)
        geschaetzt = zeiten[naechster]
        if geplant is None or geschaetzt is None:
            return None
        return int(geschaetzt - geplant)

    def _geplante_zeit(self, halt: Dict[str, Any], start: int) -> Optional[int]:
        sekunden = halt.get("abfahrt")
        if sekunden is None:
            sekunden = halt.get("ankunft")
        if sekunden is None:
            return None
        return start + int(sekunden)

    def _service_start(self, start_date: str, feed_zeit: int) -> int:
        if start_date and len(start_date) == 8:
            jahr = int(start_date[0:4])
            monat = int(start_date[4:6])
            tag = int(start_date[6:8])
            return int(datetime(jahr, monat, tag, tzinfo=BERLIN).timestamp())
        zeit = datetime.fromtimestamp(feed_zeit, tz=BERLIN)
        return int(datetime(zeit.year, zeit.month, zeit.day, tzinfo=BERLIN).timestamp())

    def _ziel_aus_fahrt(self, fahrt: Optional[Dict[str, Any]]) -> str:
        if not fahrt:
            return ""
        for halt in reversed(fahrt.get("halte", [])):
            if halt.get("stop_headsign"):
                return str(halt["stop_headsign"])
        if fahrt.get("halte"):
            return str(fahrt["halte"][-1].get("name") or "")
        return str(fahrt.get("linienname") or "")

    def _kursnummer(self, fahrzeug_id: str, fahrzeug_label: str, trip_id: str) -> str:
        return fahrzeug_label or fahrzeug_id or trip_id

    def _bearing(self, von: Dict[str, Any], nach: Dict[str, Any]) -> float:
        lat1 = math.radians(float(von["lat"]))
        lat2 = math.radians(float(nach["lat"]))
        diff_lon = math.radians(float(nach["lon"]) - float(von["lon"]))
        y = math.sin(diff_lon) * math.cos(lat2)
        x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(diff_lon)
        return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0

    def _linien_aus_fahrzeugen(self, fahrzeuge: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        gesehen: Dict[Tuple[str, str], Dict[str, str]] = {}
        for fahrzeug in fahrzeuge:
            schluessel = (fahrzeug["linie"], fahrzeug["verkehrsmittel"])
            gesehen.setdefault(
                schluessel,
                {"linie": fahrzeug["linie"], "verkehrsmittel": fahrzeug["verkehrsmittel"]},
            )
        return sorted(
            gesehen.values(),
            key=lambda eintrag: (self._sortierwert(eintrag["linie"]), eintrag["verkehrsmittel"]),
        )

    def _sortierwert(self, linie: str) -> Tuple[int, str]:
        ziffern = "".join(zeichen for zeichen in str(linie) if zeichen.isdigit())
        return (int(ziffern) if ziffern else 99999, str(linie))

    def _leeres_ergebnis(self, hinweis: str) -> Dict[str, Any]:
        return {
            "fahrzeuge": [],
            "linien": [],
            "status": {
                "cache_bereit": self.speicher.bereit(),
                "feed_zeit": "",
                "letzte_aktualisierung": iso_aus_timestamp(time.time()),
                "anzahl_trip_updates": 0,
                "anzahl_unbekannte_fahrten": 0,
                "anzahl_ohne_position": 0,
                "anzahl_fahrzeuge": 0,
                "anzahl_gps": 0,
                "anzahl_geschaetzt": 0,
                "stadtfilter": self.stadt_filter.quelle,
                "aktualisierung_laeuft": False,
                "hinweis": hinweis,
            },
        }
