#!/usr/bin/env python3
"""Freeze a slice's tests: record the sha256 of every test file its definition of done names.

    freeze.py <slice-dir> [--reason "<why>"]      (run from the code repository root)

Writes <slice-dir>/frozen.json {"files": {path: sha256}, "frozenAt", "reason"}. check.py then fails any item whose
test file changed ("tampered"). Run it once after the tests are written, and again only when a person approves a
DoD amendment (the reason names the amendment). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path


def main() -> None:
    """Record the sha256 of every test file the slice's DoD names (plus extra paths given) in frozen.json.

    Reads the command line: the slice folder, then optional extra files. Keeps the history of earlier freezes, so a
    refreeze after an approved amendment is visible.
    """
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = Path.cwd()
    sdir = root / sys.argv[1]
    reason = sys.argv[sys.argv.index("--reason") + 1] if "--reason" in sys.argv else "tests written"
    dod = json.loads((sdir / "dod.json").read_text())
    files = sorted({t for it in dod["items"] for t in ((it.get("check") or {}).get("tests") or [])})
    missing = [f for f in files if not (root / f).is_file()]
    if missing:
        print(json.dumps({"ok": False, "missing": missing}))
        sys.exit(1)
    frozen = {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in files}
    prev = json.loads((sdir / "frozen.json").read_text()) if (sdir / "frozen.json").is_file() else {}
    history = prev.get("history", []) + ([{"at": prev.get("frozenAt"), "reason": prev.get("reason")}] if prev else [])
    (sdir / "frozen.json").write_text(json.dumps({"files": frozen, "frozenAt": datetime.now().isoformat(timespec="seconds"),
                                                  "reason": reason, "history": history}, indent=1))
    print(json.dumps({"ok": True, "frozen": len(frozen)}))


if __name__ == "__main__":
    main()
