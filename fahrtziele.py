"""Einheitliche Namen und Wörterbuchsortierung für die dauerhafte Zielsammlung."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


def normalisiere_fahrtziel(wert) -> str:
    if not isinstance(wert, str) or len(wert) > 32768:
        return ""
    ziel = " ".join(unicodedata.normalize("NFC", wert).split())
    return "" if ziel.casefold() == "unbekannt" else ziel


def sortiere_fahrtziele(ziele) -> list[str]:
    def sortierschlüssel(ziel: str) -> tuple[str, str]:
        # Wörterbuchreihenfolge: Umlaute bei ihrem Grundbuchstaben einordnen.
        grundbuchstaben = "".join(zeichen for zeichen in unicodedata.normalize("NFKD", ziel.casefold())
                                  if not unicodedata.combining(zeichen))
        return grundbuchstaben, ziel.casefold()

    return sorted(ziele, key=sortierschlüssel)


def normalisiere_linie(wert) -> str:
    """Bewahrt gemeldete Liniennamen, ohne aus einer technischen ID zu raten."""
    linie = normalisiere_fahrtziel(wert)
    return "" if linie.casefold() == "unknown" else linie


def sortiere_ziellinien(linien) -> list[str]:
    """Ordnet Zahlen natürlich: 2 vor 10 und NE2 vor NE11."""
    def sortierschlüssel(linie: str):
        teile = []
        for nummer, teil in enumerate(re.split(r"([0-9]+)", linie.casefold())):
            if nummer % 2:
                ziffern = teil.lstrip("0") or "0"
                # Keine Größenbegrenzung durch die Umwandlung langer Zahlentexte.
                teile.append((1, len(ziffern), ziffern))
            else:
                teile.append((0, teil))
        return teile, linie.casefold(), linie

    return sorted(linien, key=sortierschlüssel)


def ist_neues_fahrtziel(erster_empfang: str | None, serverzeit: str) -> bool:
    """Nur belegte Erstempfänge innerhalb der vergangenen 24 Stunden markieren."""
    if not isinstance(erster_empfang, str) or not isinstance(serverzeit, str):
        return False
    try:
        zuerst = datetime.fromisoformat(erster_empfang.replace("Z", "+00:00"))
        jetzt = datetime.fromisoformat(serverzeit.replace("Z", "+00:00"))
        return (zuerst.tzinfo is not None and jetzt.tzinfo is not None
                and 0 <= (jetzt - zuerst).total_seconds() < 86400)
    except (ValueError, OverflowError):
        return False


def lade_einmalige_zielmarkierung(pfad) -> dict | None:
    """Lädt eine feste 24-Stunden-Frist, ohne aus dem Neustart eine neue zu machen."""
    if not pfad:
        return None
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(daten, dict) or set(daten) != {"von", "bis", "ziele"}:
        raise ValueError("Die einmalige Zielmarkierung benötigt von, bis und ziele.")
    zeiten = {}
    for feld in ("von", "bis"):
        wert = daten[feld]
        if not isinstance(wert, str) or not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", wert):
            raise ValueError("Die einmalige Zielmarkierung benötigt vollständige UTC-Zeiten.")
        zeiten[feld] = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    if (zeiten["bis"] - zeiten["von"]).total_seconds() != 86400:
        raise ValueError("Die einmalige Zielmarkierung muss genau 24 Stunden dauern.")
    if not isinstance(daten["ziele"], list) or not daten["ziele"]:
        raise ValueError("Die einmalige Zielmarkierung enthält keine Zielliste.")
    ziele = [normalisiere_fahrtziel(ziel) for ziel in daten["ziele"]]
    if not all(ziele) or len({ziel.casefold() for ziel in ziele}) != len(ziele):
        raise ValueError("Die einmalige Zielmarkierung enthält ungültige oder doppelte Ziele.")
    return {**{feld: zeit.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
               for feld, zeit in zeiten.items()}, "ziele": ziele}


def ist_einmalig_markiertes_fahrtziel(markierung: dict | None, serverzeit: str) -> bool:
    """Die vereinbarte Ausnahme hat einen festen Anfang und ein festes Ende."""
    if not isinstance(markierung, dict) or not isinstance(serverzeit, str):
        return False
    try:
        von = datetime.fromisoformat(markierung["von"].replace("Z", "+00:00"))
        bis = datetime.fromisoformat(markierung["bis"].replace("Z", "+00:00"))
        jetzt = datetime.fromisoformat(serverzeit.replace("Z", "+00:00"))
        return (von.tzinfo is not None and bis.tzinfo is not None and jetzt.tzinfo is not None
                and (bis - von).total_seconds() == 86400 and von <= jetzt < bis)
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
        return False


def fasse_abfahrtsziele_zusammen(daten: dict, einmalige_markierung: dict | None = None) -> dict:
    """Fasst Minutenanzeigen nur für die Ansicht zusammen; Rohdaten bleiben erhalten."""
    gruppenname = "Abfahrt in … Minuten"
    ziele = []
    linien_je_ziel = {}
    empfang_je_ziellinie = {}
    erster_empfang_je_ziel = {}
    einmalige_markierung_je_ziel = {}
    einmalige_ziele = ({ziel.casefold() for ziel in einmalige_markierung["ziele"]}
                      if einmalige_markierung else set())
    markierungsfrist = ({feld: einmalige_markierung[feld] for feld in ("von", "bis")}
                       if einmalige_markierung else None)
    gruppe_einmalig_markiert = False
    erste_gruppenempfänge = []
    gruppenlinien = {}
    gruppenzeiten = {}
    gruppe_vorhanden = False
    höchste_abfahrtsminuten = None
    maximumzeiten = {}
    linienmaxima = {}
    for ziel in daten["ziele"]:
        vergleich = normalisiere_fahrtziel(ziel).casefold()
        linien = daten["linien_je_ziel"][ziel]
        zeiten = daten["letzter_empfang_je_ziellinie"][ziel]
        erster_empfang = daten.get("erster_empfang_je_ziel", {}).get(ziel)
        minutenanzeige = re.fullmatch(r"abfahrt in ([0-9]+) minuten?", vergleich)
        if minutenanzeige:
            minuten = minutenanzeige[1].lstrip("0") or "0"
            for linie in linien:
                kennung = linie.casefold()
                bisher = linienmaxima.get(kennung)
                empfang = zeiten[linie]
                # Der Zeitpunkt gehört immer zum eigenen Höchstwert dieser Linie.
                # Ein höherer Wert ersetzt deshalb auch eine bekannte ältere Zeit.
                if (bisher is None or bisher["minuten"] is None
                        or (len(minuten), minuten) > (len(bisher["minuten"]), bisher["minuten"])):
                    linienmaxima[kennung] = {"minuten": minuten, "empfangen_um": empfang}
                elif (minuten == bisher["minuten"] and empfang is not None
                        and (bisher["empfangen_um"] is None
                             or datetime.fromisoformat(empfang) > datetime.fromisoformat(bisher["empfangen_um"]))):
                    bisher["empfangen_um"] = empfang
            # Auch lange Zahlen bleiben ohne Ganzzahl- oder Rundungsgrenze vergleichbar.
            if (höchste_abfahrtsminuten is None
                    or (len(minuten), minuten) > (len(höchste_abfahrtsminuten), höchste_abfahrtsminuten)):
                höchste_abfahrtsminuten = minuten
                maximumzeiten.clear()
            if minuten == höchste_abfahrtsminuten:
                # Nur Linien zu genau diesem Zahlenwert gehören zum Höchstwert.
                for linie in linien:
                    kennung = linie.casefold()
                    bisher = maximumzeiten.get(kennung)
                    empfang = zeiten[linie]
                    if empfang is not None and (bisher is None
                            or datetime.fromisoformat(empfang) > datetime.fromisoformat(bisher)):
                        maximumzeiten[kennung] = empfang
                    else:
                        maximumzeiten.setdefault(kennung, None)
        if minutenanzeige or vergleich == gruppenname.casefold():
            gruppe_vorhanden = True
            gruppe_einmalig_markiert |= vergleich in einmalige_ziele
            erste_gruppenempfänge.append(erster_empfang)
            for linie in linien:
                kennung = linie.casefold()
                gruppenlinien.setdefault(kennung, linie)
                linienmaxima.setdefault(kennung, {"minuten": None, "empfangen_um": None})
                bisher = gruppenzeiten.get(kennung)
                empfang = zeiten[linie]
                if empfang is not None and (bisher is None
                        or datetime.fromisoformat(empfang) > datetime.fromisoformat(bisher)):
                    gruppenzeiten[kennung] = empfang
                else:
                    gruppenzeiten.setdefault(kennung, None)
        else:
            ziele.append(ziel)
            erster_empfang_je_ziel[ziel] = erster_empfang
            einmalige_markierung_je_ziel[ziel] = dict(markierungsfrist) if vergleich in einmalige_ziele else None
            linien_je_ziel[ziel] = list(linien)
            empfang_je_ziellinie[ziel] = dict(zeiten)
    if gruppe_vorhanden:
        ziele.append(gruppenname)
        # Die ausdrücklich gewünschte einmalige Nachmarkierung gilt auch für
        # ausgewählte Minutenvarianten, ohne die Gruppen-Erstzeit zu erfinden.
        einmalige_markierung_je_ziel[gruppenname] = dict(markierungsfrist) if gruppe_einmalig_markiert else None
        # Eine neue Minutenvariante macht eine bereits bekannte Gruppe nicht neu.
        # Bei Altbeständen ohne Erstzeit bleibt auch die Gruppenzeit unbekannt.
        erster_empfang_je_ziel[gruppenname] = (
            min(erste_gruppenempfänge, key=lambda zeit: datetime.fromisoformat(zeit).timestamp())
            if all(zeit is not None for zeit in erste_gruppenempfänge) else None)
        gruppenfolge = sortiere_ziellinien(gruppenlinien.values())
        gruppenfolge.sort(key=lambda linie: (
            datetime.fromisoformat(linienmaxima[linie.casefold()]["empfangen_um"]).timestamp()
            if linienmaxima[linie.casefold()]["empfangen_um"] is not None else float("-inf")), reverse=True)
        linien_je_ziel[gruppenname] = gruppenfolge
        empfang_je_ziellinie[gruppenname] = {
            linie: gruppenzeiten[linie.casefold()] for linie in gruppenfolge
        }
    maximumfolge = sortiere_ziellinien(gruppenlinien[kennung] for kennung in maximumzeiten)
    maximumfolge.sort(key=lambda linie: (
        datetime.fromisoformat(maximumzeiten[linie.casefold()]).timestamp()
        if maximumzeiten[linie.casefold()] is not None else float("-inf")), reverse=True)
    return {**daten, "ziele": sortiere_fahrtziele(ziele),
            "erster_empfang_je_ziel": erster_empfang_je_ziel,
            "einmalige_markierung_je_ziel": einmalige_markierung_je_ziel,
            "linien_je_ziel": linien_je_ziel,
            "letzter_empfang_je_ziellinie": empfang_je_ziellinie,
            "höchste_abfahrtsminuten": höchste_abfahrtsminuten,
            "linien_zum_abfahrtsmaximum": maximumfolge,
            "letzter_empfang_je_maximumlinie": {
                linie: maximumzeiten[linie.casefold()] for linie in maximumfolge},
            "abfahrtsmaximum_je_linie": {
                linie: dict(linienmaxima[linie.casefold()])
                for linie in linien_je_ziel.get(gruppenname, [])}}


# © 2026 Erik Schauer, do1ffe@darc.de
