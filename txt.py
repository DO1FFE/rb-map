#!/usr/bin/env python3
"""Exportiert die aktuellen ZÄPP-Fahrzeuge des laufenden Kartendienstes als JSON."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import requests


def main() -> None:
    argumente = argparse.ArgumentParser(description=__doc__)
    argumente.add_argument("--ziel", type=Path, default=Path(__file__).resolve().parent / "data/gtfs.txt")
    ziel = argumente.parse_args().ziel
    try:
        antwort = requests.get("http://127.0.0.1:8021/api/fahrzeuge", timeout=(5, 15))
        antwort.raise_for_status()
        fahrzeuge = antwort.json()
        if not isinstance(fahrzeuge, list):
            raise ValueError("Die Fahrzeugliste fehlt.")
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=ziel.parent) as ordner:
            datei = Path(ordner) / "fahrzeuge.json"
            datei.write_text(json.dumps(fahrzeuge, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            datei.replace(ziel)
    except (requests.RequestException, ValueError, OSError) as fehler:
        argumente.exit(1, f"Fahrzeugexport fehlgeschlagen: {fehler}\n")
    print(f"{len(fahrzeuge)} Fahrzeuge nach {ziel} geschrieben.")


if __name__ == "__main__":
    main()

# © 2026 Erik Schauer, do1ffe@darc.de
