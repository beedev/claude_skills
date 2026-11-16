#!/usr/bin/env python3
"""Freeze a slice's tests: record the sha256 of every test file its definition of done names.

    freeze.py <slice-dir> [--reason "<why>"]      (run from the code repository root)

Writes <slice-dir>/frozen.json {"files": {path: sha256}, "frozenAt", "reason"}. check.py then fails any item whose
test file changed ("tampered"). Run it once after the tests are written, and again only when a person approves a
DoD amendment (the reason names the amendment). Two refusals (design section 17):
- **only test files are frozen.** A configuration file a later slice legitimately extends (.gitignore, a realm
  template, pom.xml) is protected by a frozen test of its promise instead ("`.local/` is ignored"); freezing it by hash
  made SL-02's A-6. `--allow-config` lets an amendment refreeze a slice frozen before this rule.
- **a new test may not share its name with another slice's frozen test** (same class or spec name in another folder:
  SL-02's A-2, found only in verify round 2). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path


TEST_PATH = re.compile(r"(^|/)(src/test|tests?|__tests__|e2e(-tests)?|spec)/|(Tests?|IT)\.(java|kt|cs)$|"
                       r"\.(spec|test)\.[cm]?[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.(py|go)$")


def is_test(path: str) -> bool:
    """Is this file a test (by its folder or name), as opposed to code or configuration?"""
    return bool(TEST_PATH.search(path))


def stem(path: str) -> str:
    """A test's identity across folders: its file name without extensions (a Java class, a spec, a test module)."""
    name = Path(path).name
    return re.sub(r"(\.(spec|test))?\.[A-Za-z0-9]+$", "", name)


def name_clashes(root: Path, sdir: Path, files: list) -> list:
    """New test files whose name equals another slice's frozen test at a different path."""
    others = {}
    for fz in (root / "epics").glob("*/frozen.json"):
        if fz.parent.resolve() == sdir.resolve():
            continue
        try:
            for f in json.loads(fz.read_text()).get("files", {}):
                others.setdefault(stem(f), []).append((fz.parent.name, f))
        except ValueError:
            continue
    out = []
    for f in files:
        for sl, g in others.get(stem(f), []):
            if g != f:
                out.append(f"{f} has the same name as {sl}'s frozen test {g}: rename the new one")
    return out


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
    # the behaviour tests and the design (conformance) checks alike (BUILDER-DESIGN.md Part E.3)
    files = sorted({t for it in dod["items"] for c in (it.get("check") or {}, (it.get("design") or {}).get("check") or {})
                    for t in (c.get("tests") or [])})
    missing = [f for f in files if not (root / f).is_file()]
    if missing:
        print(json.dumps({"ok": False, "missing": missing}))
        sys.exit(1)
    config = [f for f in files if not is_test(f)]
    if config and "--allow-config" not in sys.argv:
        print(json.dumps({"ok": False, "not_tests": config,
                          "fix": "freeze tests only: protect a configuration file with a test of its promise, and name that test in check.tests"}))
        sys.exit(1)
    clashes = name_clashes(root, sdir, files)
    if clashes:
        print(json.dumps({"ok": False, "name_clashes": clashes}))
        sys.exit(1)
    frozen = {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in files}
    prev = json.loads((sdir / "frozen.json").read_text()) if (sdir / "frozen.json").is_file() else {}
    history = prev.get("history", []) + ([{"at": prev.get("frozenAt"), "reason": prev.get("reason")}] if prev else [])
    (sdir / "frozen.json").write_text(json.dumps({"files": frozen, "frozenAt": datetime.now().isoformat(timespec="seconds"),
                                                  "reason": reason, "history": history}, indent=1))
    print(json.dumps({"ok": True, "frozen": len(frozen)}))


if __name__ == "__main__":
    main()
