from __future__ import annotations

import csv
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from threading import Lock
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from zipfile import BadZipFile, ZipFile
from zlib import error as Kompressionsfehler

import requests


GTFS_NAHVERKEHR_URL = "https://download.gtfs.de/germany/nv_free/latest.zip"

# Süd, West, Nord, Ost. Der Zuschnitt ist bewusst etwas großzügig und wird nur
# genutzt, wenn keine gecachte Stadtgrenze vorhanden ist.
ESSEN_BBOX = (51.3470, 6.8420, 51.5530, 7.1610)
MÜLHEIM_BBOX = (51.3500, 6.8060, 51.4720, 6.9600)
RUHRBAHN_BEREICHE = (ESSEN_BBOX, MÜLHEIM_BBOX)


def sekunden_aus_gtfs_zeit(wert: str | None) -> Optional[int]:
    if not wert:
        return None
    teile = wert.split(":")
    if len(teile) != 3:
        return None
    try:
        stunden, minuten, sekunden = (int(teil) for teil in teile)
    except ValueError:
        return None
    return stunden * 3600 + minuten * 60 + sekunden


def _csv_zeilen(zipdatei: ZipFile, name: str) -> Iterable[Dict[str, str]]:
    with zipdatei.open(name) as datei:
        text = (zeile.decode("utf-8-sig") for zeile in datei)
        yield from csv.DictReader(text)


def _zahl(wert: str | None) -> Optional[float]:
    if wert in (None, ""):
        return None
    try:
        return float(wert)
    except ValueError:
        return None


def _ganzzahl(wert: str | None, standard: int = 0) -> int:
    if wert in (None, ""):
        return standard
    try:
        return int(wert)
    except ValueError:
        return standard


def _bbox_aus_polygonen(
    polygone: Sequence[Sequence[Sequence[Sequence[float]]]],
) -> Tuple[float, float, float, float]:
    lat_werte: List[float] = []
    lon_werte: List[float] = []
    for polygon in polygone:
        for ring in polygon:
            for punkt in ring:
                if len(punkt) < 2:
                    continue
                try:
                    lon = float(punkt[0])
                    lat = float(punkt[1])
                except (TypeError, ValueError):
                    continue
                lat_werte.append(lat)
                lon_werte.append(lon)
    if not lat_werte or not lon_werte:
        return ESSEN_BBOX
    return min(lat_werte), min(lon_werte), max(lat_werte), max(lon_werte)


class StadtFilter:
    def __init__(
        self,
        polygone: Sequence[Sequence[Sequence[Sequence[float]]]] | None = None,
        bbox: Tuple[float, float, float, float] = ESSEN_BBOX,
        quelle: str = "bbox",
        ersatzgebiete: Sequence[Tuple[float, float, float, float]] | None = None,
    ) -> None:
        self.polygone = list(polygone or [])
        self.ersatzgebiete = tuple(ersatzgebiete or (bbox,))
        self.bbox = bbox if self.polygone else (
            min(gebiet[0] for gebiet in self.ersatzgebiete),
            min(gebiet[1] for gebiet in self.ersatzgebiete),
            max(gebiet[2] for gebiet in self.ersatzgebiete),
            max(gebiet[3] for gebiet in self.ersatzgebiete),
        )
        self.quelle = quelle if self.polygone else "bbox"

    @classmethod
    def aus_geojson(cls, pfad: str | os.PathLike[str]) -> "StadtFilter":
        with open(pfad, encoding="utf-8") as datei:
            daten = json.load(datei)

        polygone: List[Sequence[Sequence[Sequence[float]]]] = []

        def fuege_geometrie_hinzu(geometrie: Dict[str, Any]) -> None:
            typ = geometrie.get("type")
            koordinaten = geometrie.get("coordinates") or []
            if typ == "Polygon":
                polygone.append(koordinaten)
            elif typ == "MultiPolygon":
                polygone.extend(koordinaten)

        if daten.get("type") == "FeatureCollection":
            for feature in daten.get("features", []):
                fuege_geometrie_hinzu(feature.get("geometry") or {})
        elif daten.get("type") == "Feature":
            fuege_geometrie_hinzu(daten.get("geometry") or {})
        else:
            fuege_geometrie_hinzu(daten)

        if not polygone:
            return cls()
        return cls(polygone=polygone, bbox=_bbox_aus_polygonen(polygone), quelle="stadtgrenze")

    @classmethod
    def aus_cache_oder_bbox(
        cls,
        pfad: str | os.PathLike[str],
        *,
        ersatzgebiete: Sequence[Tuple[float, float, float, float]] | None = None,
    ) -> "StadtFilter":
        try:
            stadt_filter = cls.aus_geojson(pfad)
            if stadt_filter.polygone:
                return stadt_filter
        except (json.JSONDecodeError, OSError, TypeError, ValueError, AttributeError):
            pass
        return cls(ersatzgebiete=ersatzgebiete)

    def enthaelt(self, lat: float, lon: float) -> bool:
        if self.polygone:
            return any(self._enthaelt_polygon(lat, lon, polygon) for polygon in self.polygone)
        return any(süd <= lat <= nord and west <= lon <= ost
                   for süd, west, nord, ost in self.ersatzgebiete)

    def _enthaelt_polygon(
        self, lat: float, lon: float, polygon: Sequence[Sequence[Sequence[float]]]
    ) -> bool:
        if not polygon:
            return False
        aussen = polygon[0]
        if not _punkt_in_ring(lon, lat, aussen):
            return False
        for loch in polygon[1:]:
            if _punkt_in_ring(lon, lat, loch):
                return False
        return True


def _punkt_in_ring(lon: float, lat: float, ring: Sequence[Sequence[float]]) -> bool:
    innen = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        schneidet = (yi > lat) != (yj > lat)
        if schneidet:
            x_schnitt = (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
            if lon < x_schnitt:
                innen = not innen
        j = i
    return innen


def prüfe_fahrplanarchiv(pfad: Path) -> None:
    with ZipFile(pfad) as archiv:
        erforderlich = {"stops.txt", "stop_times.txt", "trips.txt", "routes.txt"}
        if erforderlich.difference(archiv.namelist()) or archiv.testzip() is not None:
            raise BadZipFile("Das Fahrplanarchiv ist unvollständig oder beschädigt.")


def lade_zip_bei_bedarf(url: str, ziel: str | os.PathLike[str]) -> Path:
    zielpfad = Path(ziel)
    try:
        prüfe_fahrplanarchiv(zielpfad)
        return zielpfad
    except (FileNotFoundError, BadZipFile, EOFError, Kompressionsfehler):
        pass

    zielpfad.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=zielpfad.parent) as ordner:
        download = Path(ordner) / "fahrplan.zip"
        with requests.get(url, stream=True, timeout=60) as antwort:
            antwort.raise_for_status()
            with download.open("wb") as ausgabe:
                for block in antwort.iter_content(chunk_size=1024 * 1024):
                    ausgabe.write(block)
        prüfe_fahrplanarchiv(download)
        os.replace(download, zielpfad)
    return zielpfad


def baue_gtfs_cache(
    zip_pfad: str | os.PathLike[str],
    datenbank_pfad: str | os.PathLike[str],
    stadt_filter: StadtFilter,
) -> None:
    datenbank = Path(datenbank_pfad)
    datenbank.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=datenbank.parent) as ordner:
        tmp_pfad = Path(ordner) / datenbank.name
        verbindung = sqlite3.connect(tmp_pfad)
        try:
            _erstelle_schema(verbindung)
            with ZipFile(zip_pfad) as zipdatei:
                essen_haltestellen = _importiere_haltestellen(zipdatei, verbindung, stadt_filter)
                essen_fahrten = _sammle_essen_fahrten(zipdatei, essen_haltestellen)
                linien = _importiere_fahrten(zipdatei, verbindung, essen_fahrten)
                _importiere_linien(zipdatei, verbindung, linien)
                _importiere_unternehmen(zipdatei, verbindung)
                _importiere_haltezeiten(zipdatei, verbindung, essen_fahrten)
                _erstelle_indizes(verbindung)
                _schreibe_meta(verbindung, zipdatei, stadt_filter, essen_haltestellen, essen_fahrten)
            verbindung.commit()
        finally:
            verbindung.close()
        os.replace(tmp_pfad, datenbank)


def _erstelle_schema(verbindung: sqlite3.Connection) -> None:
    verbindung.execute("PRAGMA journal_mode=OFF")
    verbindung.execute("PRAGMA synchronous=OFF")
    verbindung.executescript(
        """
        CREATE TABLE meta (
            schluessel TEXT PRIMARY KEY,
            wert TEXT NOT NULL
        );
        CREATE TABLE haltestellen (
            stop_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            lat REAL,
            lon REAL,
            parent_station TEXT,
            location_type TEXT,
            platform_code TEXT
        );
        CREATE TABLE unternehmen (
            agency_id TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE linien (
            route_id TEXT PRIMARY KEY,
            nummer TEXT NOT NULL,
            name TEXT NOT NULL,
            typ INTEGER NOT NULL,
            farbe TEXT,
            textfarbe TEXT,
            agency_id TEXT
        );
        CREATE TABLE fahrten (
            trip_id TEXT PRIMARY KEY,
            route_id TEXT NOT NULL,
            service_id TEXT
        );
        CREATE TABLE haltezeiten (
            trip_id TEXT NOT NULL,
            sequenz INTEGER NOT NULL,
            stop_id TEXT NOT NULL,
            ankunft INTEGER,
            abfahrt INTEGER,
            stop_headsign TEXT,
            PRIMARY KEY (trip_id, sequenz)
        );
        """
    )


def _erstelle_indizes(verbindung: sqlite3.Connection) -> None:
    verbindung.executescript(
        """
        CREATE INDEX idx_haltezeiten_trip ON haltezeiten(trip_id, sequenz);
        CREATE INDEX idx_fahrten_route ON fahrten(route_id);
        CREATE INDEX idx_linien_nummer ON linien(nummer);
        CREATE INDEX idx_haltestellen_koordinaten ON haltestellen(lat, lon);
        """
    )


def _importiere_haltestellen(
    zipdatei: ZipFile, verbindung: sqlite3.Connection, stadt_filter: StadtFilter
) -> set[str]:
    essen_haltestellen: set[str] = set()
    stapel: List[Tuple[Any, ...]] = []
    for zeile in _csv_zeilen(zipdatei, "stops.txt"):
        stop_id = zeile.get("stop_id") or ""
        lat = _zahl(zeile.get("stop_lat"))
        lon = _zahl(zeile.get("stop_lon"))
        name = zeile.get("stop_name") or stop_id
        if stop_id and lat is not None and lon is not None and stadt_filter.enthaelt(lat, lon):
            essen_haltestellen.add(stop_id)
        stapel.append(
            (
                stop_id,
                name,
                lat,
                lon,
                zeile.get("parent_station") or "",
                zeile.get("location_type") or "",
                zeile.get("platform_code") or "",
            )
        )
        if len(stapel) >= 20000:
            verbindung.executemany(
                "INSERT INTO haltestellen VALUES (?, ?, ?, ?, ?, ?, ?)", stapel
            )
            stapel.clear()
    if stapel:
        verbindung.executemany("INSERT INTO haltestellen VALUES (?, ?, ?, ?, ?, ?, ?)", stapel)
    return essen_haltestellen


def _sammle_essen_fahrten(zipdatei: ZipFile, essen_haltestellen: set[str]) -> set[str]:
    fahrten: set[str] = set()
    for zeile in _csv_zeilen(zipdatei, "stop_times.txt"):
        if zeile.get("stop_id") in essen_haltestellen:
            trip_id = zeile.get("trip_id")
            if trip_id:
                fahrten.add(trip_id)
    return fahrten


def _importiere_fahrten(
    zipdatei: ZipFile, verbindung: sqlite3.Connection, essen_fahrten: set[str]
) -> set[str]:
    linien: set[str] = set()
    stapel: List[Tuple[str, str, str]] = []
    for zeile in _csv_zeilen(zipdatei, "trips.txt"):
        trip_id = zeile.get("trip_id") or ""
        if trip_id not in essen_fahrten:
            continue
        route_id = zeile.get("route_id") or ""
        linien.add(route_id)
        stapel.append((trip_id, route_id, zeile.get("service_id") or ""))
        if len(stapel) >= 20000:
            verbindung.executemany("INSERT INTO fahrten VALUES (?, ?, ?)", stapel)
            stapel.clear()
    if stapel:
        verbindung.executemany("INSERT INTO fahrten VALUES (?, ?, ?)", stapel)
    return linien


def _importiere_linien(
    zipdatei: ZipFile, verbindung: sqlite3.Connection, linien: set[str]
) -> None:
    stapel: List[Tuple[str, str, str, int, str, str, str]] = []
    for zeile in _csv_zeilen(zipdatei, "routes.txt"):
        route_id = zeile.get("route_id") or ""
        if route_id not in linien:
            continue
        nummer = zeile.get("route_short_name") or zeile.get("route_long_name") or route_id
        name = zeile.get("route_long_name") or nummer
        stapel.append(
            (
                route_id,
                nummer,
                name,
                _ganzzahl(zeile.get("route_type")),
                zeile.get("route_color") or "",
                zeile.get("route_text_color") or "",
                zeile.get("agency_id") or "",
            )
        )
    verbindung.executemany("INSERT INTO linien VALUES (?, ?, ?, ?, ?, ?, ?)", stapel)


def _importiere_unternehmen(zipdatei: ZipFile, verbindung: sqlite3.Connection) -> None:
    if "agency.txt" not in zipdatei.namelist():
        return
    stapel: List[Tuple[str, str]] = []
    for zeile in _csv_zeilen(zipdatei, "agency.txt"):
        agency_id = zeile.get("agency_id") or ""
        name = zeile.get("agency_name") or agency_id
        if agency_id:
            stapel.append((agency_id, name))
    verbindung.executemany("INSERT OR REPLACE INTO unternehmen VALUES (?, ?)", stapel)


def _importiere_haltezeiten(
    zipdatei: ZipFile, verbindung: sqlite3.Connection, essen_fahrten: set[str]
) -> None:
    stapel: List[Tuple[Any, ...]] = []
    for zeile in _csv_zeilen(zipdatei, "stop_times.txt"):
        trip_id = zeile.get("trip_id") or ""
        if trip_id not in essen_fahrten:
            continue
        stapel.append(
            (
                trip_id,
                _ganzzahl(zeile.get("stop_sequence")),
                zeile.get("stop_id") or "",
                sekunden_aus_gtfs_zeit(zeile.get("arrival_time")),
                sekunden_aus_gtfs_zeit(zeile.get("departure_time")),
                zeile.get("stop_headsign") or "",
            )
        )
        if len(stapel) >= 50000:
            verbindung.executemany("INSERT INTO haltezeiten VALUES (?, ?, ?, ?, ?, ?)", stapel)
            stapel.clear()
    if stapel:
        verbindung.executemany("INSERT INTO haltezeiten VALUES (?, ?, ?, ?, ?, ?)", stapel)


def _schreibe_meta(
    verbindung: sqlite3.Connection,
    zipdatei: ZipFile,
    stadt_filter: StadtFilter,
    essen_haltestellen: set[str],
    essen_fahrten: set[str],
) -> None:
    meta = {
        "stadtfilter": stadt_filter.quelle,
        "haltestellen_umfang": "gesamter_feed",
        "essen_haltestellen": str(len(essen_haltestellen)),
        "essen_fahrten": str(len(essen_fahrten)),
    }
    if "feed_info.txt" in zipdatei.namelist():
        for zeile in _csv_zeilen(zipdatei, "feed_info.txt"):
            for schluessel, wert in zeile.items():
                if wert is not None:
                    meta[schluessel] = wert
            break
    verbindung.executemany("INSERT INTO meta VALUES (?, ?)", sorted(meta.items()))


class GTFSSpeicher:
    def __init__(self, datenbank_pfad: str | os.PathLike[str]) -> None:
        self.datenbank_pfad = Path(datenbank_pfad)
        self._lock = Lock()
        self._fahrt_cache: Dict[str, Optional[Dict[str, Any]]] = {}
        self._trip_ids: Optional[set[str]] = None
        self._haltestellen_cache: Optional[Tuple[StadtFilter, List[Dict[str, Any]]]] = None

    def bereit(self) -> bool:
        if not self.datenbank_pfad.exists():
            return False
        try:
            with self._verbinden() as verbindung:
                verbindung.execute("SELECT 1 FROM meta LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def zuruecksetzen(self) -> None:
        with self._lock:
            self._fahrt_cache.clear()
            self._trip_ids = None
            self._haltestellen_cache = None

    def haltestellen_bereit(self) -> bool:
        """Prüft den Haltestellenbestand unabhängig vom importierten Fahrtengebiet.

        Der Import übernimmt sämtliche Haltestellen des Feeds. Die historische
        Metadatenangabe ``stadtfilter`` betrifft die Auswahl der Fahrten und ist
        deshalb kein Nachweis für die geografische Abdeckung der Haltestellen.
        """
        if not self.datenbank_pfad.exists():
            return False
        try:
            with self._verbinden() as verbindung:
                zeile = verbindung.execute(
                    """SELECT stop_id, name, lat, lon, parent_station, location_type, platform_code
                       FROM haltestellen LIMIT 1"""
                ).fetchone()
            return zeile is not None
        except sqlite3.Error:
            return False

    def hat_fahrt(self, trip_id: str) -> bool:
        if not trip_id:
            return False
        trip_ids = self._lade_trip_ids()
        return trip_id in trip_ids

    def lade_fahrt(self, trip_id: str) -> Optional[Dict[str, Any]]:
        if not trip_id:
            return None
        with self._lock:
            if trip_id in self._fahrt_cache:
                return self._fahrt_cache[trip_id]

        with self._verbinden() as verbindung:
            verbindung.row_factory = sqlite3.Row
            kopf = verbindung.execute(
                """
                SELECT f.trip_id, f.service_id, l.route_id, l.nummer, l.name AS linienname,
                       l.typ, l.farbe, l.textfarbe, l.agency_id,
                       COALESCE(u.name, l.agency_id, '') AS betreiber
                FROM fahrten f
                JOIN linien l ON l.route_id = f.route_id
                LEFT JOIN unternehmen u ON u.agency_id = l.agency_id
                WHERE f.trip_id = ?
                """,
                (trip_id,),
            ).fetchone()
            if kopf is None:
                ergebnis = None
            else:
                halte = [
                    dict(zeile)
                    for zeile in verbindung.execute(
                        """
                        SELECT hz.sequenz, hz.stop_id, hz.ankunft, hz.abfahrt,
                               hz.stop_headsign, h.name, h.lat, h.lon
                        FROM haltezeiten hz
                        JOIN haltestellen h ON h.stop_id = hz.stop_id
                        WHERE hz.trip_id = ?
                        ORDER BY hz.sequenz
                        """,
                        (trip_id,),
                    )
                ]
                ergebnis = dict(kopf)
                ergebnis["halte"] = halte

        with self._lock:
            if len(self._fahrt_cache) > 5000:
                self._fahrt_cache.clear()
            self._fahrt_cache[trip_id] = ergebnis
        return ergebnis

    def linien(self) -> List[Dict[str, Any]]:
        with self._verbinden() as verbindung:
            verbindung.row_factory = sqlite3.Row
            return [
                dict(zeile)
                for zeile in verbindung.execute(
                    """
                    SELECT DISTINCT nummer, typ, name
                    FROM linien
                    ORDER BY CAST(nummer AS INTEGER), nummer
                    """
                )
            ]

    def haltestellen(self, stadt_filter: StadtFilter) -> List[Dict[str, Any]]:
        with self._lock:
            if self._haltestellen_cache is not None and self._haltestellen_cache[0] is stadt_filter:
                return list(self._haltestellen_cache[1])

        sued, west, nord, ost = stadt_filter.bbox
        with self._verbinden() as verbindung:
            verbindung.row_factory = sqlite3.Row
            zeilen = [
                dict(zeile)
                for zeile in verbindung.execute(
                    """
                    SELECT stop_id, name, lat, lon, parent_station, location_type, platform_code
                    FROM haltestellen
                    WHERE lat IS NOT NULL
                      AND lon IS NOT NULL
                      AND lat BETWEEN ? AND ?
                      AND lon BETWEEN ? AND ?
                    ORDER BY name, stop_id
                    """,
                    (sued, nord, west, ost),
                )
            ]

        zeilen = [
            zeile
            for zeile in zeilen
            if stadt_filter.enthaelt(float(zeile["lat"]), float(zeile["lon"]))
        ]
        station_ids = {zeile["stop_id"] for zeile in zeilen if str(zeile.get("location_type")) == "1"}
        ergebnis: List[Dict[str, Any]] = []
        gesehen: set[tuple[str, float, float]] = set()
        for zeile in zeilen:
            location_type = str(zeile.get("location_type") or "")
            parent_station = str(zeile.get("parent_station") or "")
            if location_type != "1" and parent_station in station_ids:
                continue

            lat = round(float(zeile["lat"]), 7)
            lon = round(float(zeile["lon"]), 7)
            schluessel = (str(zeile["name"]), round(lat, 5), round(lon, 5))
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            ergebnis.append(
                {
                    "stop_id": zeile["stop_id"],
                    "name": zeile["name"],
                    "lat": lat,
                    "lon": lon,
                    "parent_station": parent_station,
                    "location_type": location_type,
                    "platform_code": zeile.get("platform_code") or "",
                }
            )

        with self._lock:
            self._haltestellen_cache = (stadt_filter, ergebnis)
        return list(ergebnis)

    def meta(self) -> Dict[str, str]:
        if not self.bereit():
            return {}
        with self._verbinden() as verbindung:
            return {
                schluessel: wert
                for schluessel, wert in verbindung.execute("SELECT schluessel, wert FROM meta")
            }

    def _verbinden(self) -> sqlite3.Connection:
        return sqlite3.connect(f"file:{self.datenbank_pfad}?mode=ro", uri=True)

    def _lade_trip_ids(self) -> set[str]:
        with self._lock:
            if self._trip_ids is not None:
                return self._trip_ids
        with self._verbinden() as verbindung:
            trip_ids = {zeile[0] for zeile in verbindung.execute("SELECT trip_id FROM fahrten")}
        with self._lock:
            self._trip_ids = trip_ids
        return trip_ids


def verkehrsmittel_name(route_type: int) -> str:
    namen = {
        0: "Straßenbahn",
        1: "U-Bahn",
        2: "Zug",
        3: "Bus",
        4: "Fähre",
        5: "Seilbahn",
        6: "Schwebebahn",
        7: "Standseilbahn",
    }
    return namen.get(route_type, "ÖPNV")


# © 2025 - 2026 Erik Schauer, do1ffe@darc.de
