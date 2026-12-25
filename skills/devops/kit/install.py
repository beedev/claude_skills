#!/usr/bin/env python3
"""Put a release kit into an app's repository: python3 install.py aws|kubernetes|amplify <the app's folder>

amplify is for the web app alone and goes to release/web/, beside whichever kit releases the backend.

It writes release/ there and never replaces what a person made: settings.json, accepted-risks.yaml and results stay as they are.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
SHARED = ("common.py", "migrations.py", "accepted-risks.yaml")
SKIP = shutil.ignore_patterns("__pycache__", ".terraform", ".terraform-*", "results", "settings.json", "settings.example.json")


def install(kind: str, app: Path) -> Path:
    to = app / "release" / ("web" if kind == "amplify" else "")
    mine = {f: (to / f).read_bytes() for f in ("accepted-risks.yaml",) if (to / f).is_file()}
    shutil.copytree(KIT / {"aws": "release", "kubernetes": "kubernetes", "amplify": "amplify"}[kind], to, ignore=SKIP, dirs_exist_ok=True)
    for f in SHARED[::2] if kind == "amplify" else SHARED:                 # a web app changes no database
        shutil.copy2(KIT / "release" / f, to / f)
    for f, was in mine.items():
        (to / f).write_bytes(was)
    return to


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("aws", "kubernetes", "amplify") or not Path(sys.argv[2]).is_dir():
        sys.exit(__doc__)
    print(f"written: {install(sys.argv[1], Path(sys.argv[2]))}")
