from __future__ import annotations

import os
import threading
import atexit
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from flask import Flask, Response, jsonify, render_template, request

from bahnverkehr import Bahnverkehr
from fahrtziele import (fasse_abfahrtsziele_zusammen, ist_neues_fahrtziel,
                       ist_einmalig_markiertes_fahrtziel, lade_einmalige_zielmarkierung)
from gtfs_cache import (
    GTFS_NAHVERKEHR_URL,
    RUHRBAHN_BEREICHE,
    GTFSSpeicher,
    StadtFilter,
    baue_gtfs_cache,
    lade_zip_bei_bedarf,
)
from zaepp_daten import ANZEIGEZEITRÄUME, Anzeigezeitraumfehler, ZaeppDienst


PROJEKTORDNER = Path(__file__).resolve().parent
DATENORDNER = PROJEKTORDNER / "data"
STANDARD_GTFS_DB = DATENORDNER / "gtfs_cache.sqlite3"
STANDARD_GTFS_ZIP = DATENORDNER / "gtfs_de_nv_latest.zip"
STANDARD_GRENZE = DATENORDNER / "ruhrbahn_gebiet.geojson"
STANDARD_ZÄPP_SPEICHER = DATENORDNER / "zaepp_positionen.sqlite3"
STANDARD_ZIELMARKIERUNGEN = DATENORDNER / "zielmarkierungen-einmalig.json"


def formatiere_empfangszeit(wert: str | None) -> str | None:
    """Zeigt belegte Empfangszeiten in deutscher Ortszeit, einschließlich Sommerzeit."""
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        if zeit.tzinfo is None:
            return None
        return zeit.astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M:%S Uhr")
    except (ValueError, OverflowError):
        return None


class DatenbasisManager:
    def __init__(
        self,
        speicher: GTFSSpeicher,
        stadt_filter: StadtFilter,
        zip_url: str,
        zip_pfad: str,
        auto_import: bool = True,
    ) -> None:
        self.speicher = speicher
        self.stadt_filter = stadt_filter
        self.zip_url = zip_url
        self.zip_pfad = zip_pfad
        self.auto_import = auto_import
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._fehler = ""

    def bereit(self) -> bool:
        # Für die Karte werden ausschließlich Haltestellen aus GTFS verwendet.
        # Deren Tabelle umfasst bereits den gesamten Feed, auch bei einem alten
        # auf Essen beschränkten Fahrtenimport.
        return self.speicher.haltestellen_bereit()

    def status(self) -> Dict[str, Any]:
        meta = self.speicher.meta() if self.speicher.bereit() else {}
        return {
            "bereit": self.bereit(),
            "laeuft": self._thread is not None and self._thread.is_alive(),
            "fehler": self._fehler,
            "filter_erwartet": self.stadt_filter.quelle,
            "meta": meta,
        }

    def vorbereiten_im_hintergrund(self) -> None:
        if self.bereit() or not self.auto_import:
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._vorbereiten, daemon=True)
            self._thread.start()

    def _vorbereiten(self) -> None:
        try:
            zip_pfad = lade_zip_bei_bedarf(self.zip_url, self.zip_pfad)
            baue_gtfs_cache(zip_pfad, self.speicher.datenbank_pfad, self.stadt_filter)
            self.speicher.zuruecksetzen()
            self._fehler = ""
        except Exception as exc:
            self._fehler = str(exc)


def erstelle_app(config: Dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.jinja_env.filters["empfangszeit"] = formatiere_empfangszeit
    config = config or {}

    datenbank_pfad = config.get("GTFS_CACHE_DB") or os.environ.get("GTFS_CACHE_DB") or str(STANDARD_GTFS_DB)
    zip_pfad = config.get("GTFS_STATIC_ZIP") or os.environ.get("GTFS_STATIC_ZIP") or str(STANDARD_GTFS_ZIP)
    zip_url = config.get("GTFS_STATIC_URL") or os.environ.get("GTFS_STATIC_URL") or GTFS_NAHVERKEHR_URL
    grenze_pfad, anzeigegebiet, ersatzgebiete = _anzeigegebiet(config)
    auto_import = bool(config.get("GTFS_AUTO_IMPORT", os.environ.get("GTFS_AUTO_IMPORT", "1") != "0"))
    automatisch_starten = config.get("ZAEPP_AUTO_START", os.environ.get("ZAEPP_AUTO_START", "1"))
    automatisch_starten = automatisch_starten not in (False, 0, "0", "false", "False")
    positionsspeicher_pfad = config.get(
        "ZAEPP_CACHE_DB", os.environ.get("ZAEPP_CACHE_DB", str(STANDARD_ZÄPP_SPEICHER))
    )
    try:
        einmalige_markierung = lade_einmalige_zielmarkierung(
            config.get("ZAEPP_ZIELMARKIERUNGEN", STANDARD_ZIELMARKIERUNGEN))
    except (OSError, ValueError) as fehler:
        # Eine beschädigte Zusatzdatei darf die Echtzeitkarte nicht abschalten.
        app.logger.warning("Einmalige Zielmarkierung wird nicht angewendet: %s", fehler)
        einmalige_markierung = None

    stadt_filter = StadtFilter.aus_cache_oder_bbox(grenze_pfad, ersatzgebiete=ersatzgebiete)
    bahnverkehr = Bahnverkehr(stadt_filter)
    speicher = GTFSSpeicher(datenbank_pfad)
    manager = DatenbasisManager(speicher, stadt_filter, zip_url, zip_pfad, auto_import=auto_import)
    realtime = ZaeppDienst(stadt_filter, automatisch_starten=automatisch_starten,
                          speicher_pfad=positionsspeicher_pfad or None)
    atexit.register(realtime.stop)

    @app.after_request
    def verhindere_veraltete_apiantworten(antwort):
        if request.path.startswith("/api/") or request.path in {
            "/vehicles", "/lines", "/essen_lines", "/courses", "/missing_courses", "/liste", "/liste/"
        }:
            antwort.headers["Cache-Control"] = ("no-store, no-transform"
                                                if request.path == "/api/live" else "no-store")
        return antwort

    @app.route("/")
    def index() -> str:
        jahr = datetime.now(ZoneInfo("Europe/Berlin")).year
        return render_template("index.html", copyright_jahre=f"2025 - {jahr}" if jahr > 2025 else "2025")

    @app.route("/liste", strict_slashes=False)
    def fahrtzielliste() -> str:
        daten = fasse_abfahrtsziele_zusammen(realtime.lade_fahrtziele(), einmalige_markierung)
        aktive_einmalige_markierungen = {ziel for ziel in daten["ziele"] if ist_einmalig_markiertes_fahrtziel(
            daten["einmalige_markierung_je_ziel"][ziel], daten["status"]["serverzeit"])}
        jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
        return render_template(
            "liste.html", fahrtziele=daten["ziele"], dauerhaft=daten["dauerhaft"],
            erster_empfang_je_ziel=daten["erster_empfang_je_ziel"],
            einmalige_markierung_je_ziel=daten["einmalige_markierung_je_ziel"],
            aktive_einmalige_markierungen=aktive_einmalige_markierungen,
            neue_fahrtziele={ziel for ziel in daten["ziele"] if ist_neues_fahrtziel(
                daten["erster_empfang_je_ziel"][ziel], daten["status"]["serverzeit"])} | aktive_einmalige_markierungen,
            linien_je_ziel=daten["linien_je_ziel"],
            letzter_empfang_je_ziellinie=daten["letzter_empfang_je_ziellinie"],
            höchste_abfahrtsminuten=daten["höchste_abfahrtsminuten"],
            linien_zum_abfahrtsmaximum=daten["linien_zum_abfahrtsmaximum"],
            letzter_empfang_je_maximumlinie=daten["letzter_empfang_je_maximumlinie"],
            abfahrtsmaximum_je_linie=daten["abfahrtsmaximum_je_linie"],
            stand=jetzt, status=daten["status"], anzeigegebiet=anzeigegebiet,
            copyright_jahre=f"2025 - {jetzt.year}" if jetzt.year > 2025 else "2025",
        )

    @app.route("/api/fahrtziele")
    def api_fahrtziele() -> Any:
        return jsonify(fasse_abfahrtsziele_zusammen(realtime.lade_fahrtziele(), einmalige_markierung))

    @app.route("/api/bahnverkehr")
    def api_bahnverkehr():
        bestand = bahnverkehr.lade()
        if bestand is None:
            return jsonify({"fehler": "Zugdaten derzeit nicht verfügbar"}), 503
        if request.args.get("nahverkehr") != "1":
            bestand = [fahrt for fahrt in bestand if fahrt["verkehrsmittel"] in ("Regionalzug", "S-Bahn")]
        return jsonify(bestand)

    @app.route("/api/ausfallpositionen")
    def api_ausfallpositionen():
        return jsonify(realtime.lade_ausfallanzeige())

    @app.route("/api/fahrzeuge")
    def api_fahrzeuge() -> Any:
        daten = realtime.lade(_anzeigezeitraum(request.args))
        fahrzeuge = _filtere_fahrzeuge(daten["fahrzeuge"], request.args)
        return jsonify(fahrzeuge)

    @app.route("/api/linien")
    def api_linien() -> Any:
        daten = realtime.lade(_anzeigezeitraum(request.args))
        return jsonify(daten["linien"])

    @app.route("/api/live")
    def api_live() -> Response:
        zeitraum = _anzeigezeitraum(request.args)

        def übertrage_ereignisse():
            ereignisse = realtime.live_ereignisse(zeitraum)
            try:
                for art, daten in ereignisse:
                    # Die Dienstobjekte können mehrere Browser teilen; nicht verändern.
                    nachricht = {**daten, "status": {**daten["status"], "anzeigegebiet": anzeigegebiet}}
                    nutzlast = json.dumps(nachricht, ensure_ascii=False, allow_nan=False,
                                         separators=(",", ":"))
                    yield f"event: {art}\ndata: {nutzlast}\n\n"
            finally:
                ereignisse.close()

        return Response(übertrage_ereignisse(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no",
        })

    @app.route("/api/haltestellen")
    def api_haltestellen() -> Any:
        manager.vorbereiten_im_hintergrund()
        if not manager.bereit():
            return jsonify([])
        return jsonify(speicher.haltestellen(stadt_filter))

    @app.route("/api/status")
    def api_status() -> Any:
        daten = realtime.lade(_anzeigezeitraum(request.args))
        status = dict(daten["status"])
        status["anzeigegebiet"] = anzeigegebiet
        status["datenbasis"] = manager.status()
        return jsonify(status)

    @app.errorhandler(Anzeigezeitraumfehler)
    def ungültiger_anzeigezeitraum(fehler: Anzeigezeitraumfehler) -> Any:
        return jsonify({"fehler": str(fehler)}), 400

    # Alte Endpunkte bleiben als Kompatibilitätsschicht erhalten.
    @app.route("/vehicles")
    def alte_fahrzeuge() -> Any:
        daten = realtime.lade()
        fahrzeuge = _filtere_fahrzeuge(daten["fahrzeuge"], request.args)
        return jsonify(
            [
                {
                    "line": fahrzeug["linie"],
                    "course": None,
                    "vehicle_id": fahrzeug["fahrzeug_id"],
                    "lat": fahrzeug["lat"],
                    "lon": fahrzeug["lon"],
                    "direction": fahrzeug.get("richtung"),
                    "destination": fahrzeug["ziel"],
                    "source": fahrzeug["quelle"],
                    "status": fahrzeug["status"],
                    "received_at": fahrzeug["empfangen_um"],
                }
                for fahrzeug in fahrzeuge
            ]
        )

    @app.route("/lines")
    def alte_linien() -> Any:
        daten = realtime.lade()
        return jsonify([zeile["linie"] for zeile in daten["linien"]])

    @app.route("/essen_lines")
    def alte_essen_linien() -> Any:
        return alte_linien()

    @app.route("/courses")
    def alte_kurse() -> Any:
        return jsonify([])

    @app.route("/missing_courses")
    def alte_fehlende_kurse() -> Any:
        return jsonify([])

    app.config["datenbasis_manager"] = manager
    app.config["realtime_dienst"] = realtime
    # Die Sammlung wächst auch dann, wenn gerade niemand die Karte geöffnet hat.
    if automatisch_starten:
        realtime.starte()
    return app


def _anzeigegebiet(config: Dict[str, Any]) -> tuple[str, str, Any]:
    """Beachtet explizite Konfiguration und erhält den bisherigen Essen-Schalter."""
    for quelle in (config, os.environ):
        if quelle.get("RUHRBAHN_GRENZE_GEOJSON"):
            pfad = str(quelle["RUHRBAHN_GRENZE_GEOJSON"])
            name = ("Essen und Mülheim an der Ruhr" if Path(pfad).resolve() == STANDARD_GRENZE.resolve()
                    else "Konfiguriertes Anzeigegebiet")
            return pfad, name, RUHRBAHN_BEREICHE
        if quelle.get("ESSEN_GRENZE_GEOJSON"):
            return str(quelle["ESSEN_GRENZE_GEOJSON"]), "Essen", None
    return str(STANDARD_GRENZE), "Essen und Mülheim an der Ruhr", RUHRBAHN_BEREICHE


def _anzeigezeitraum(argumente: Any) -> int:
    werte = argumente.getlist("zeitraum")
    if not werte:
        return 60
    erlaubte_werte = {str(sekunden): sekunden for sekunden in ANZEIGEZEITRÄUME}
    if len(werte) != 1 or werte[0] not in erlaubte_werte:
        raise Anzeigezeitraumfehler(
            "Der Zeitraum muss einmalig als 60, 120, 300, 1800, 3600 oder 21600 Sekunden angegeben werden."
        )
    return erlaubte_werte[werte[0]]


def _filtere_fahrzeuge(fahrzeuge: List[Dict[str, Any]], argumente: Any) -> List[Dict[str, Any]]:
    linie = argumente.get("linie") or argumente.get("line")
    verkehrsmittel = argumente.get("verkehrsmittel")
    genauigkeit = argumente.get("genauigkeit")
    status = argumente.get("status")
    ergebnis = fahrzeuge
    if linie:
        ergebnis = [fahrzeug for fahrzeug in ergebnis if fahrzeug.get("linie") == linie]
    if verkehrsmittel:
        ergebnis = [fahrzeug for fahrzeug in ergebnis if fahrzeug.get("verkehrsmittel") == verkehrsmittel]
    if genauigkeit:
        ergebnis = [fahrzeug for fahrzeug in ergebnis if fahrzeug.get("genauigkeit") == genauigkeit]
    if status:
        ergebnis = [fahrzeug for fahrzeug in ergebnis if fahrzeug.get("status") == status]
    return ergebnis


app = erstelle_app()


if __name__ == "__main__":
    try:
        app.run(host="0.0.0.0", port=8021)
    finally:
        app.config["realtime_dienst"].stop()

# © 2025 - 2026 Erik Schauer, do1ffe@darc.de
