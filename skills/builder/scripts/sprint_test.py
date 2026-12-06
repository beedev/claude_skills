#!/usr/bin/env python3
"""One round of the sprint test, against the stack that stays up. At most 3 rounds per sprint.

Why (Elixa tasks/todo.md 5a items 1 and 2, Bharath 2026-11-24): "Our testing should be once per sprint ... max of 3
rounds ... a little bit of regression and full feature of the current sprint". v3 ran 72 verify rounds, each
rebuilding the stack from zero (221 `compose up --build`), 42 of them after round 3, chasing one to four items.

    python3 sprint_test.py S-n            run the next round (refuses a fourth: carry the failures over instead)

Run from the code folder. The commands are the project's own, in `.elixa/builder.json` "sprintTest":
  start         the stack is up and answers (a health call); a failure here is a blocker and stops the round
  architecture  the architecture rules as tests (item 20: ArchUnit, dependency-cruiser or the stack's equivalent)
  acceptance    the blind tester's tests for this sprint's rows (SPRINT is set in the environment)
  regression    the project's critical flows plus the earlier rows blast_radius reaches (from regression.txt)
  unit          the developers' own tests
and, with "screens" in builder.json, the prototype comparison (screen_check.py). Optional "refreshData" runs first.
Retired tests (Elixa design 2026-12-06 section 9.6): an approved change story retires the acceptance tests of the
criteria it supersedes; Elixa writes that list (codeloom_board_get `retired_tests`, kept in the sprint's board.json by
process_check.py start). They are skipped, never edited: every command gets RETIRED_GREP (a regular expression that
matches a retired test's title, "<row key> ... <AC-n>", for `--grep-invert` in Playwright or a filter in the
project's runner; it matches nothing when none is retired) and RETIRED_TESTS (the list as a JSON file), and the round
reports them apart ("2 retired, superseded by RQ-120").
Nothing is rebuilt from zero here. Each result keeps its exit code, seconds and the last 60 lines of its log; the
failures are listed worst harm first (start, architecture, acceptance, regression, screens, unit).
Writes `.elixa/sprints/<S-n>/round-N.json` and `evidence/round-N-<kind>.log`. Exit 0 all pass, 1 a failure,
3 the round limit is reached, 4 a person asked in Elixa to stop (no round is run). Before the round it sends Elixa a
heartbeat whose note is the step ("sprint test, round 2"): the Build tab's Now line (Elixa 5c items 20 and 25).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_ROUNDS = 3
ORDER = ["start", "architecture", "acceptance", "regression", "screens", "unit"]


def run(kind: str, cmd: str, sdir: Path, n: int, env: dict, timeout: int) -> dict:
    log = sdir / "evidence" / f"round-{n}-{kind}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout, env=env)
        out, code = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        out, code = f"{e.stdout or ''}{e.stderr or ''}\nTIMED OUT after {timeout}s", 124
    log.write_text(out)
    return {"kind": kind, "command": cmd, "status": "pass" if code == 0 else "fail", "exit": code,
            "seconds": round(time.time() - t0, 1), "log": str(log), "tail": "\n".join(out.splitlines()[-60:])}


def retired(sdir: Path) -> list:
    """The retired tests Elixa listed: board.json's `retired_tests` [{story, criterion, retired_by}] ([] when none)."""
    try:
        board = json.loads((sdir / "board.json").read_text())
    except (OSError, ValueError):
        return []
    return [t for t in board.get("retired_tests") or []
            if isinstance(t, dict) and re.fullmatch(r"[A-Z]{2,3}-\d{1,4}", str(t.get("story") or ""))
            and re.fullmatch(r"AC-\d+", str(t.get("criterion") or ""))]


NOTHING = r"\b\B"     # a pattern that matches no title: an empty --grep-invert would skip every test


def retired_grep(items: list) -> str:
    """One pattern matching each retired test's title: the row key, then its criterion id (AC-2 never matches AC-21)."""
    # keys and criterion ids are letters, digits and one hyphen (checked in `retired`): no escaping, so the same
    # pattern reads alike in Python, JavaScript (Playwright) and grep -E
    pats = [rf"\b{t['story']}\b.*\b{t['criterion']}\b" for t in items]
    return "|".join(pats) or NOTHING


def retired_env(sdir: Path) -> tuple:
    """(env additions, items): RETIRED_GREP and RETIRED_TESTS for the project's commands; writes retired.json."""
    items = retired(sdir)
    f = sdir / "retired.json"
    f.write_text(json.dumps(items, indent=2) + "\n")
    return {"RETIRED_GREP": retired_grep(items), "RETIRED_TESTS": str(f)}, items


def retired_line(items: list) -> str:
    by = sorted({t.get("retired_by") or "?" for t in items})
    return f"{len(items)} retired, superseded by {', '.join(by)}" if items else ""


def stop_asked(code: Path, note: str) -> bool:
    """Heartbeat with the step it is on; True when a person asked the run to stop (never when Elixa is unreachable)."""
    try:
        sys.path.insert(0, str(HERE.parent.parent / "planner" / "scripts"))
        import elixa_run
        return elixa_run.check(code, note) == elixa_run.STOP
    except Exception:  # noqa: BLE001 - reporting never stops a round
        return False


def rounds_limit(profile: dict) -> int:
    """The sprint test's round limit: builder.json "testing": {"sprintRounds": 1 to 3} (Elixa's Automation panel
    writes it, Bharath 2026-12-05), else MAX_ROUNDS. Never above MAX_ROUNDS."""
    try:
        n = int((profile.get("testing") or {}).get("sprintRounds") or MAX_ROUNDS)
    except (TypeError, ValueError):
        n = MAX_ROUNDS
    return max(1, min(MAX_ROUNDS, n))


def main(argv: list) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    sprint = argv[0]
    code = Path.cwd()
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    st = profile.get("sprintTest") or {}
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    limit = rounds_limit(profile)
    n = len(list(sdir.glob("round-*.json"))) + 1
    if n > limit:
        print(f"Round limit reached ({limit}). What still fails becomes rows at the top of the next sprint "
              f"(codeloom_board_update carry_over, with the evidence of round-{limit}.json); a blocker means the "
              f"sprint is not approved.")
        return 3
    if stop_asked(code, f"sprint test, round {n}"):
        print(f"Round {n} not run: a person asked this run to stop in Elixa. Finish as stopped.")
        return 4
    extra, gone = retired_env(sdir)
    env = {**os.environ, "SPRINT": sprint, "SPRINT_DIR": str(sdir), **extra}
    reg = sdir / "regression.txt"
    if reg.is_file():
        env["REGRESSION_LIST"] = str(reg)
    timeout = int(st.get("timeoutSec", 1800))
    results = []
    if profile.get("refreshData"):
        results.append(run("refresh", profile["refreshData"], sdir, n, env, timeout))
    for kind in ORDER:
        if kind == "screens":
            if profile.get("screens"):
                results.append(run("screens", f"{sys.executable} {HERE / 'screen_check.py'} {sprint} {n}", sdir, n, env, timeout))
            continue
        if not st.get(kind):
            if kind in ("start", "acceptance", "architecture"):
                results.append({"kind": kind, "status": "not-configured", "command": None})
            continue
        results.append(run(kind, st[kind], sdir, n, env, timeout))
        if kind == "start" and results[-1]["status"] != "pass":
            results[-1]["blocker"] = True
            break
    fails = [r for r in results if r["status"] != "pass"]
    out = {"sprint": sprint, "round": n, "at": datetime.now().isoformat(timespec="seconds"),
           "ok": not fails, "blocker": any(r.get("blocker") for r in results), "results": results,
           # skipped on purpose, reported apart: never a pass and never a failure (design 9.6)
           "retired": gone, "retired_note": retired_line(gone),
           "failures_worst_first": [r["kind"] for r in sorted(fails, key=lambda r: ORDER.index(r["kind"])
                                                             if r["kind"] in ORDER else 99)]}
    (sdir / f"round-{n}.json").write_text(json.dumps(out, indent=2) + "\n")
    for r in results:
        print(f"{r['status'].upper():15s}{r['kind']:14s}{r.get('seconds', '-')}s")
    if gone:
        print(f"\n{retired_line(gone)}: " + ", ".join(f"{t['story']} {t['criterion']}" for t in gone))
    print(f"\nround {n} of at most {limit}: {'PASS' if not fails else 'FAIL: ' + ', '.join(out['failures_worst_first'])}")
    # Elixa's Build tab shows the round (tasks/todo.md 5c item 1); sending never changes the round's result
    try:
        sys.path.insert(0, str(HERE))
        from elixa_send import screens_of, send_check  # noqa: E402
        send_check(code, sprint, f"round-{n}", out, screens_of(sdir, n))
    except Exception as e:  # noqa: BLE001
        print(f"Elixa: round-{n} not sent ({e}); it is kept in the code folder.")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
