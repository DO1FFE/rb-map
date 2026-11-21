#!/usr/bin/env python3
"""Erzeuge eine Linienliste aus der lokalen GTFS-Datenbank."""

from pathlib import Path

from gtfs_cache import GTFSSpeicher


def main() -> None:
    speicher = GTFSSpeicher(Path("data") / "gtfs_cache.sqlite3")
    if not speicher.bereit():
        print("Die GTFS-Datenbank ist noch nicht vorhanden. Starte zuerst die Webanwendung.")
        return

    linien = speicher.linien()
    ziel = Path("data") / "line.txt"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with ziel.open("w", encoding="utf-8") as datei:
        for eintrag in linien:
            datei.write(f"{eintrag['nummer']}\n")
    print(f"{len(linien)} Linien nach {ziel} geschrieben.")


if __name__ == "__main__":
    main()
