#!/usr/bin/env python3
"""The counting and the refusals of /functional-test, so that no session decides them (SKILL.md beside this folder).

    functional.py ready [--fix]   may the functional test run? Reads the requirements from Elixa, names those that have
                                  no test, and notes where this test starts. Exit 0 run it, 2 not possible, 4 some
                                  requirements have no test yet: the blind tester first, then `ready` again
    functional.py next            after a full run: what now? Exit 0 finished, 5 fix the stories it names and run again,
                                  6 stop, the fix cycles are used up

Run from the code folder. The test itself is the builder's full_test.py; a build is tested once, after its last wave.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BUILDER = Path(__file__).resolve().parents[2] / "builder" / "scripts"
REPORTS = Path(__file__).resolve().parents[2] / "reports" / "scripts"
sys.path[:0] = [str(BUILDER), str(REPORTS)]
import increment  # noqa: E402 - the blind tester's scope file
import titles  # noqa: E402 - which requirement a test file is for
import sprint_test  # noqa: E402 - unmerged stories, the number of fix cycles
from sprint_keys import BUILD, latest  # noqa: E402

MARK = Path(".elixa") / "functional-test.json"


def _load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def full_runs(code: Path) -> list:
    """[(number, record)] of every full run, oldest first (the numbers count over the whole project)."""
    got = [(int(p.stem.split("-")[-1]), _load(p, {})) for p in (code / ".elixa/sprints").glob("*/full-run-*.json")
           if re.fullmatch(r"full-run-\d+", p.stem)]
    return sorted(got, key=lambda x: (str(x[1].get("at")), x[0]))


def board(code: Path, key: str) -> tuple:
    """(the board, where it came from): from Elixa, written to the sprint's folder; the kept copy when Elixa is not reachable."""
    import process_check
    sdir = code / ".elixa" / "sprints" / key
    kept = _load(sdir / "board.json", {})
    from elixa_send import read_tool
    prof = _load(code / ".elixa" / "builder.json", {})
    got, _ = process_check.fetch_board(sdir, key, lambda tool, args: read_tool(code, tool, args),
                                       Path(prof.get("planningRoot") or "."), code)
    return (got, "Elixa") if got.get("rows") else (kept, "the copy the build kept (Elixa did not answer)")


def ready(code: Path, fix: bool) -> int:
    prof = _load(code / ".elixa" / "builder.json", None)
    if prof is None:
        print("Not possible: this folder has no .elixa/builder.json. Functional tests need an app Elixa builds; for an app that only "
              "exists as code, use /test.")
        return 2
    st = prof.get("sprintTest") or {}
    lacking = [k for k in ("start", "acceptance") if not st.get(k)]
    if lacking:
        print(f"Not possible: builder.json sprintTest does not say how to {' or '.join('start the app' if k == 'start' else 'run the tests' for k in lacking)}.")
        return 2
    left = sprint_test.unmerged(code)
    if left:
        print(f"Not yet: {len(left)} stories are not built and merged ({', '.join(left)}). The functional test runs once, after the last wave.")
        return 2
    key = latest(code) or BUILD
    b, source = board(code, key)
    rows = [r for r in b.get("rows") or [] if r.get("key") and r.get("criteria")]
    if not rows:
        print("Not possible: no approved requirement with criteria was found for this build.")
        return 2
    have = {titles.row_of(p.name) for p in (code / "tests" / "acceptance").rglob("*") if not {"node_modules", "__pycache__"} & set(p.parts)}
    # a parked story was not built: its missing test is no work for the tester, and the report shows it as not proven
    missing = [r["key"] for r in rows if r["key"] not in have and r.get("status") not in ("parked", "dropped")]
    print(f"{len(rows)} requirements, from {source}; {len(rows) - len([r for r in rows if r['key'] not in have])} have tests.")
    if missing:
        f = code / ".elixa" / "sprints" / key / increment.SCOPE
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"sprint": key, "at": datetime.now().isoformat(timespec="seconds"), "rows": missing,
                                 "why": "these requirements have no test; every other row's tests stay as they are"}, indent=1) + "\n")
        print(f"{len(missing)} have none: {', '.join(missing)}.\nNow: python3 {Path(__file__).resolve().parent / 'crew.py'} start write {key}")
        return 4
    (code / MARK).write_text(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "sprint": key, "after": len(full_runs(code)),
                                         "cycles": sprint_test.rounds_limit(prof) - 1 if fix else 0}) + "\n")
    print(f"Ready. Now: python3 {BUILDER / 'full_test.py'} start {key}")
    return 0


def after(code: Path) -> int:
    mark = _load(code / MARK, None)
    mine = full_runs(code)[mark["after"]:] if mark else []
    if not mine:
        print("No full run since `ready`: run the test first.")
        return 2
    n, last = mine[-1]
    if last.get("ok"):
        print(f"Finished: every test passed in full-run-{n}, after {len(mine) - 1} fix cycle(s).")
        return 0
    if last.get("blocker"):
        print(f"full-run-{n} stopped before the tests: {last.get('summary')}")
    used, cycles = len(mine) - 1, mark["cycles"]
    if not cycles:
        print(f"Finished: full-run-{n} has failures. This run only reports; nothing is fixed.")
        return 0
    if used >= cycles:
        print(f"Stop: the {cycles} fix cycles are used. What still fails goes into the report, not into another fix.")
        return 6
    import reports
    failing = sorted({f"{m[1] if (m := reports.ROW.match(Path(t['file']).name)) else 'key journey'}: {t['title']}"
                      for t in reports.newest_results(code)[0] if t["status"] == "failed"})
    print(f"Fix cycle {used + 1} of {cycles}. Now: python3 {Path(__file__).resolve().parent / 'crew.py'} start fix {mark['sprint']}\nFailing ({len(failing)}):\n" + "\n".join(f"  {x}" for x in failing))
    return 5


def main(argv: list) -> int:
    if argv[:1] == ["ready"] and set(argv[1:]) <= {"--fix"}:
        return ready(Path.cwd(), "--fix" in argv)
    if argv == ["next"]:
        return after(Path.cwd())
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
