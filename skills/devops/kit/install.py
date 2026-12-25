#!/usr/bin/env python3
"""Put a release kit into an app's repository: python3 install.py aws|kubernetes <the app's folder>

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
    to = app / "release"
    mine = {f: (to / f).read_bytes() for f in ("accepted-risks.yaml",) if (to / f).is_file()}
    shutil.copytree(KIT / {"aws": "release", "kubernetes": "kubernetes"}[kind], to, ignore=SKIP, dirs_exist_ok=True)
    for f in SHARED:
        shutil.copy2(KIT / "release" / f, to / f)
    for f, was in mine.items():
        (to / f).write_bytes(was)
    return to


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("aws", "kubernetes") or not Path(sys.argv[2]).is_dir():
        sys.exit(__doc__)
    print(f"written: {install(sys.argv[1], Path(sys.argv[2]))}")
