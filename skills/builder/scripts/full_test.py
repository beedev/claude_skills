#!/usr/bin/env python3
"""Run every test of the project against the running app, and send the result to Elixa as one check record.

Why (Elixa tasks/todo.md 5c item 25 fix 11, Bharath 2026-11-28): a sprint test runs only that sprint's acceptance
tests and a small regression. On 2026-11-28 the CRM App's full run (every sprint's acceptance tests and the
regression, after scripts/reset_test_data.py) was done by hand outside Elixa, so nothing recorded it. This is that
run, started by `/builder check tests` or the Build tab's "Run every test", and kept like a sprint round.

    python3 full_test.py [SPRINT]     SPRINT: the sprint the record goes under (default: the latest one in .elixa/sprints;
                                      with none, CHECK: the project's own checks, for a project built without sprints)
    python3 full_test.py start [SPRINT]   the same run, detached from the caller (its own process group, output in
                                      .elixa/full-test.log, pid in .elixa/full-test.pid); returns at once
    python3 full_test.py wait [SECONDS]   waits up to SECONDS (default 540) for a started run; exit 3 while it still
                                      runs (call wait again), else the run's own exit code and its summary line

Why start/wait (CRM App, 2026-12-03): a full run of 17 sprint folders takes about 2.5 hours, and a claude -p
session cannot hold one command that long (killed at 10 minutes, then at the 2-hour background limit, twice, with no
record). A session starts the run, then calls wait until it ends; each call stays under the tool's limit.

Run from the code folder. What runs, in order, each with its exit code, seconds and the last 60 lines of its log:
  refresh     builder.json "refreshData" (e.g. reset the test data and sign in again), when it is set
  start       sprintTest.start: the stack is up; a failure is a blocker and nothing else runs
  <sprint>    sprintTest.acceptance once per folder in tests/acceptance (SPRINT set to the folder's name, as the
              sprint test does), sprints in order, then any other folder ("regression" only when there is no
              regression command, so it never runs twice)
  regression  sprintTest.regression, with REGRESSION_LIST unset (the project's whole regression)
"fullTest": {"suites": [{"name", "command"}]} in builder.json replaces the suites after start, for a project whose
tests are laid out otherwise. Nothing is rebuilt and no test is changed.
Writes `.elixa/sprints/<SPRINT>/full-run-N.json` (N counts every full run of the project) and
`evidence/full-run-N-<suite>.log`, then sends it (elixa_send.py, name full-run-N). Exit 0 every suite passed,
1 a failure, 2 a usage error.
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
sys.path.insert(0, str(HERE))
from elixa_send import send_check  # noqa: E402

KEY = re.compile(r"^(SL|S)-(\d+)$")
PROJECT_KEY = "CHECK"
COUNTS = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)")


def order(name: str):
    m = KEY.match(name)
    return (0 if m else 1, (0 if m.group(1) == "SL" else 1, int(m.group(2))) if m else (9, 0), name)


def latest_sprint(code: Path) -> str | None:
    sprints = [p.name for p in (code / ".elixa" / "sprints").glob("*") if p.is_dir() and KEY.match(p.name)]
    return sorted(sprints, key=order)[-1] if sprints else None


def counts(out: str) -> dict:
    """pytest's summary line ("212 passed, 3 failed, 1 skipped"); None for a runner that prints none."""
    found = {"passed": None, "failed": None, "errors": None, "skipped": None}
    for line in reversed(out.splitlines()):
        hits = COUNTS.findall(line)
        if hits:
            for n, word in hits:
                k = "errors" if word.startswith("error") else word if word in found else None
                if k:
                    found[k] = int(n)
            break
    return found


def run(name: str, cmd: str, sdir: Path, n: int, env: dict, timeout: int) -> dict:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    log = sdir / "evidence" / f"full-run-{n}-{safe}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout, env=env)
        out, code = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        out, code = f"{e.stdout or ''}{e.stderr or ''}\nTIMED OUT after {timeout}s", 124
    log.write_text(out)
    return {"name": name, "command": cmd, "status": "pass" if code == 0 else "fail", "exit": code,
            "seconds": round(time.time() - t0, 1), "log": str(log), "tail": "\n".join(out.splitlines()[-60:]),
            **counts(out)}


def suites(code: Path, profile: dict) -> list:
    """The suites after start: builder.json fullTest.suites, else one acceptance run per tests/acceptance folder
    and the regression."""
    own = (profile.get("fullTest") or {}).get("suites")
    if own:
        return [(s["name"], s["command"], {}) for s in own]
    st = profile.get("sprintTest") or {}
    out = []
    acc = code / "tests" / "acceptance"
    if st.get("acceptance") and acc.is_dir():
        for d in sorted((p.name for p in acc.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))), key=order):
            if d == "regression" and st.get("regression"):
                continue        # the regression command runs it, once
            out.append((d, st["acceptance"], {"SPRINT": d}))
    if st.get("regression"):
        out.append(("regression", st["regression"], {}))
    return out


PID, OUT = Path(".elixa") / "full-test.pid", Path(".elixa") / "full-test.log"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def start(argv: list) -> int:
    if PID.exists() and _alive(int(PID.read_text().split()[0])):
        print(f"A full run is already going (pid {PID.read_text().split()[0]}); use: full_test.py wait")
        return 2
    with open(OUT, "w") as out:
        proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *argv], stdout=out,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    PID.write_text(f"{proc.pid} {time.time():.0f}")
    print(f"Full run started (pid {proc.pid}); output in {OUT}. Next: full_test.py wait")
    return 0


def wait(argv: list) -> int:
    if not PID.exists():
        print("No started full run (full_test.py start).")
        return 2
    pid, since = (int(x) for x in PID.read_text().split())
    limit = time.time() + (int(argv[0]) if argv else 540)
    while _alive(pid) and time.time() < limit:
        time.sleep(10)
    text = OUT.read_text() if OUT.exists() else ""
    if _alive(pid):
        done = sorted(OUT.parent.glob("sprints/*/evidence/full-run-*.log"), key=lambda q: q.stat().st_mtime)
        done = [q.stem for q in done if q.stat().st_mtime >= since]
        print(f"Still running ({(time.time() - since) / 60:.0f} min); suites finished so far: {len(done)}"
              + (f", latest {done[-1]}" if done else "") + ". Call wait again.")
        return 3
    PID.unlink()
    records = [q for q in OUT.parent.glob("sprints/*/full-run-*.json") if q.stat().st_mtime >= since]
    if not records:
        print(f"The run ended without writing its record; the last lines of {OUT}:\n" + "\n".join(text.splitlines()[-20:]))
        return 1
    rec = max(records, key=lambda q: q.stat().st_mtime)
    print(f"{rec.stem}: {json.loads(rec.read_text()).get('summary')}. Record: {rec}")
    return 0 if json.loads(rec.read_text()).get("ok") else 1


def main(argv: list) -> int:
    if argv and argv[0] in ("start", "wait"):
        return (start if argv[0] == "start" else wait)(argv[1:])
    if len(argv) > 1:
        print(__doc__)
        return 2
    code = Path.cwd()
    try:
        profile = json.loads((code / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError) as e:
        print(f"Cannot read .elixa/builder.json: {e}")
        return 2
    # no sprint yet (a direct build, or before the first sprint): the record is the project's own, under CHECK
    # (Elixa tasks/todo.md 5e item 11; it used to refuse with "No sprint to keep the record under")
    sprint = (argv[0] if argv else latest_sprint(code)) or PROJECT_KEY
    if sprint != PROJECT_KEY and not KEY.match(sprint):
        print(f"Not a sprint key: {sprint} (SL-01 …, S-1 …, or {PROJECT_KEY}).")
        return 2
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    n = len(list((code / ".elixa" / "sprints").glob("*/full-run-*.json"))) + 1
    st = profile.get("sprintTest") or {}
    timeout = int((profile.get("fullTest") or {}).get("timeoutSec") or st.get("timeoutSec") or 1800)
    env = {k: v for k, v in os.environ.items() if k not in ("SPRINT", "REGRESSION_LIST")}
    env["SPRINT_DIR"] = str(sdir)
    results, blocker = [], False
    if profile.get("refreshData"):
        results.append(run("refresh", profile["refreshData"], sdir, n, env, timeout))
        blocker = results[-1]["status"] != "pass"
    if not blocker and st.get("start"):
        results.append(run("start", st["start"], sdir, n, env, timeout))
        blocker = results[-1]["status"] != "pass"
    if not blocker:
        for name, cmd, extra in suites(code, profile):
            results.append(run(name, cmd, sdir, n, {**env, **extra}, timeout))
    tested = [r for r in results if r["name"] not in ("refresh", "start")]
    passed = sum(r["passed"] or 0 for r in tested)
    failed = sum((r["failed"] or 0) + (r["errors"] or 0) for r in tested)
    bad = [r["name"] for r in results if r["status"] != "pass"]
    ok = not bad and bool(tested)
    if blocker:
        summary = f"Stopped before the tests: {bad[0]} failed"
    elif not tested:
        summary = "No test suite found (builder.json sprintTest.acceptance / regression, or fullTest.suites)"
    else:
        summary = f"{passed} passed, {failed} failed in {len(tested)} suites" + (f"; not passing: {', '.join(bad)}" if bad else "")
    data = {"kind": "tests", "sprint": sprint, "at": datetime.now().isoformat(timespec="seconds"), "ok": ok,
            "blocker": blocker, "summary": summary, "suites": results}
    path = sdir / f"full-run-{n}.json"
    path.write_text(json.dumps(data, indent=2))
    print(f"full-run-{n} ({sprint}): {summary}. Written to {path}")
    send_check(code, sprint, f"full-run-{n}", data)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
