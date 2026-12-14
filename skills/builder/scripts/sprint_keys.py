"""The sprint keys, defined once for every builder script (process_check, quality_check, full_test, sprint_test).

A key is a slice (SL-01 ...), a sprint (S-1 ...) or BUILD (a whole build in the Cowork shape: build_run.py). CHECK is
the project's own record, for checks that belong to no sprint. Until 14 Dec 2026 quality_check.py and full_test.py
each kept their own pattern without BUILD, so a whole build's quality check answered "Not a sprint key: BUILD" and its
full runs were filed under CHECK (CRM rerun 6).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

BUILD = "BUILD"
PROJECT_KEY = "CHECK"
_SPRINT = re.compile(r"^(SL|S)-(\d+)$")


def is_key(name: str) -> bool:
    """True for SL-nn, S-n and BUILD."""
    return name == BUILD or bool(_SPRINT.match(name))


def order(name: str) -> tuple:
    """Sort keys: slices by number, then sprints by number, then BUILD, then any other name (alphabetically)."""
    m = _SPRINT.match(name)
    if m:
        return (0, 0 if m.group(1) == "SL" else 1, int(m.group(2)), name)
    return (1 if name == BUILD else 2, 0, 0, name)


def latest(code: Path) -> Optional[str]:
    """The latest sprint folder's key under .elixa/sprints (BUILD when a whole build has one), or None."""
    keys = [p.name for p in (code / ".elixa" / "sprints").glob("*") if p.is_dir() and is_key(p.name)]
    return sorted(keys, key=order)[-1] if keys else None
