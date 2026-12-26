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

    python3 full_test.py [start] SPRINT --only KEY,KEY   only the tests of these requirements, e.g. after a wrong test was put
                                      right; the reports then replace only their results. Never a green full test.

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
1 a failure, 2 a usage error,
7 a cause of the last failures has no result yet (fix_list.py): nothing is run.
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
import detach  # noqa: E402
import sprint_test  # noqa: E402 - the retired tests, one rule for both scripts
import fix_list  # noqa: E402 - no test starts while a cause of the last failures has no result
import proof  # noqa: E402 - the proof the tests keep, and the images they ran against
import increment  # noqa: E402 - an increment's rows left parked by an earlier build
import service_check  # noqa: E402 - whether the real-AI tests can run
from sprint_keys import PROJECT_KEY, is_key, latest as latest_sprint, order  # noqa: E402 - one definition

# one count: "36 failed", "156 passed (5.5m)", "3 flaky", "1 did not run", "2 errors", pytest's "1 xfailed"
COUNT = re.compile(r"(\d+) (passed|failed|errors?|skipped|flaky|did not run|interrupted|xfailed|xpassed)\b")
# a summary line holds counts and nothing else: pytest "=== 3 failed, 212 passed in 2.1s ===", Playwright "  36 failed"
SUMMARY = re.compile(r"^[=\s]*(\d+ [a-z ]+?(\s*\([^)]*\))?)(,\s*\d+ [a-z ]+?(\s*\([^)]*\))?)*(\s+in [\d.]+m?s.*)?[=\s]*$")


def counts(out: str, exit_code: int = 0) -> dict:
    """The run's counts: pytest's one summary line, or Playwright's summary block, whose lines come apart ("36 failed",
    then the list of failures, then "156 passed"). Until 14 Dec 2026 only the last line was read, so the failures were
    lost and full-run-3 of CRM rerun 6 was recorded "314 passed, 0 failed" while 36 had failed. Only lines that are
    nothing but counts are read, from the last run's start ("Running N tests") on. A run that failed (exit code not 0)
    with no failure counted says "unknown", never 0."""
    found = {"passed": None, "failed": None, "errors": None, "skipped": None, "flaky": None, "did_not_run": None}
    lines = out.splitlines()
    start = max((i for i, l in enumerate(lines) if re.match(r"\s*Running \d+ tests?\b", l)), default=0)
    for line in lines[start:]:
        if not SUMMARY.match(line):
            continue
        for n, word in COUNT.findall(line):
            k = ("errors" if word.startswith("error") else "did_not_run" if word == "did not run"
                 else "failed" if word == "interrupted" else word)
            if k in found:
                found[k] = int(n)
    if exit_code != 0 and not (found["failed"] or found["errors"]):
        found["failed"] = "unknown"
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
            **counts(out, code)}


def suites(code: Path, profile: dict) -> list:
    """The suites after start: builder.json fullTest.suites, else one acceptance run per sprint folder in
    tests/acceptance and the regression. Only sprint folders (SL-nn, S-n, BUILD) and "regression" are suites: a
    helper folder (support, fixtures) is not. An acceptance command that does not name $SPRINT runs every test at
    once, so it runs once, as "acceptance" (CRM rerun 6: "BUILD" and "support" each ran the whole suite, and the key
    flows a third time, on the same data)."""
    own = (profile.get("fullTest") or {}).get("suites")
    if own:
        return [(s["name"], s["command"], {}) for s in own]
    st = profile.get("sprintTest") or {}
    out = []
    acc = code / "tests" / "acceptance"
    if st.get("acceptance") and acc.is_dir():
        if "SPRINT" not in st["acceptance"]:
            out.append(("acceptance", st["acceptance"], {}))
        else:
            for d in sorted((p.name for p in acc.iterdir() if p.is_dir() and (is_key(p.name) or p.name == "regression")),
                            key=order):
                if d == "regression" and st.get("regression"):
                    continue        # the regression command runs it, once
                out.append((d, st["acceptance"], {"SPRINT": d}))
    if st.get("regression"):
        out.append(("regression", st["regression"], {}))
    return out


def retired_newest(code: Path) -> list:
    """The retired tests of the newest board.json in .elixa/sprints (the list is the whole project's)."""
    boards = sorted((code / ".elixa" / "sprints").glob("*/board.json"), key=lambda p: p.stat().st_mtime)
    return sprint_test.retired(boards[-1].parent) if boards else []


def hold(argv: list) -> str:
    key = (argv[0] if argv else latest_sprint(Path.cwd())) or PROJECT_KEY
    return fix_list.refusal(Path.cwd() / ".elixa" / "sprints" / key)


def main(argv: list) -> int:
    if argv and argv[0] == "start":
        held = "" if "--only" in argv else hold(argv[1:])
        if held:
            print(held)
            return 7
        return detach.start(Path(__file__).resolve(), "full-test", argv[1:])
    if argv and argv[0] == "wait":
        return detach.wait(Path(__file__).resolve(), "full-test", argv[1:], "sprints/*/full-run-*.json")
    only = []
    if "--only" in argv:
        i = argv.index("--only")
        only = [k for k in (argv[i + 1] if i + 1 < len(argv) else "").split(",") if re.fullmatch(r"[A-Z]{2,3}-\d+", k)]
        argv = argv[:i] + argv[i + 2:]
        if not only:
            print("--only needs requirement keys, for example --only RQ-020,RQ-021")
            return 2
    if len(argv) > 1:
        print(__doc__)
        return 2
    held = "" if only else hold(argv)
    if held:
        print(held)
        return 7
    code = Path.cwd()
    try:
        profile = json.loads((code / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError) as e:
        print(f"Cannot read .elixa/builder.json: {e}")
        return 2
    # no sprint yet (a direct build, or before the first sprint): the record is the project's own, under CHECK
    # (Elixa tasks/todo.md 5e item 11; it used to refuse with "No sprint to keep the record under")
    sprint = (argv[0] if argv else latest_sprint(code)) or PROJECT_KEY
    if sprint != PROJECT_KEY and not is_key(sprint):
        print(f"Not a sprint key: {sprint} (SL-01 …, S-1 …, BUILD, or {PROJECT_KEY}).")
        return 2
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    n = len(list((code / ".elixa" / "sprints").glob("*/full-run-*.json"))) + 1
    st = profile.get("sprintTest") or {}
    timeout = int((profile.get("fullTest") or {}).get("timeoutSec") or st.get("timeoutSec") or 1800)
    env = {k: v for k, v in os.environ.items() if k not in ("SPRINT", "REGRESSION_LIST")}
    env["SPRINT_DIR"] = str(sdir)
    # retired tests are skipped here too (Elixa design 2026-12-06 section 9.6): the list is the project's, read from
    # the newest board.json Elixa wrote (process_check.py), and the same RETIRED_GREP / RETIRED_TESTS as a sprint round
    gone = retired_newest(code)
    (sdir / "retired.json").write_text(json.dumps(gone, indent=2) + "\n")
    # the tests tagged @needs-real-ai run when every AI enabler has a real key for the test stack; an increment's
    # rows that an earlier build left parked are not run (one rule with the sprint test: sprint_test.retired_grep)
    real_ai = service_check.real_ai_ready(code, profile)
    # ... unless --only names the row: who asks for a row by its key gets it tested
    parked = {k: v for k, v in increment.parked_before(code).items() if k not in (only or [])}
    # builder.json "parkedTests" {KEY or "KEY AC-n": why}: what is put aside (it depends on something outside our control, such as a browser
    # this computer does not have, or a load test whose data would disturb every other test): never run,
    # never counted as met, and named with its reason in the summary and the report
    aside = {k: str(v) for k, v in (profile.get("parkedTests") or {}).items()}
    env["RETIRED_GREP"] = sprint_test.retired_grep(gone, real_ai, sorted({*parked, *aside}))
    env["RETIRED_GREP"] += "".join(rf"|\b{m[1]}\b.*\b{m[2]}\b" for k in sorted(aside) if (m := re.fullmatch(r"([A-Z]{2,3}-\d{1,4}) (AC-\d+)", k)))
    env["RETIRED_TESTS"] = str(sdir / "retired.json")
    env["ELIXA_PYTEST"] = str(sprint_test.PYTEST_KIT)
    if only:        # the same lever as for retired tests: skip every title (it starts with the file) that names none of the keys
        env["RETIRED_GREP"] += f"|^(?!.*\\b({'|'.join(only)})\\b)"
    proof.install(code)
    commit, images = proof.head(code), []
    results, blocker = [], False
    if profile.get("refreshData"):
        results += sprint_test.reset_data(lambda name, cmd: run(name, cmd, sdir, n, env, timeout), profile["refreshData"], st.get("start"))
        blocker = results[-1]["status"] != "pass"
    if not blocker and st.get("start"):
        results.append(run("start", st["start"], sdir, n, env, timeout))
        blocker = results[-1]["status"] != "pass"
        images = [] if blocker else proof.images(code, st["start"])
    if not blocker:
        for i, (name, cmd, extra) in enumerate(s for s in suites(code, profile) if not only or s[0] != "regression"):
            if i and profile.get("refreshData"):
                # fresh data before every suite, as a sprint round has: one suite's data never fails the next one
                results.append(run(f"refresh before {name}", profile["refreshData"], sdir, n, env, timeout))
                if st.get("start"):
                    # a reset may restart the app; only the start waits until it is healthy (CRM, 26 Dec: four key journeys failed
                    # against an app that was still starting)
                    results.append(run(f"start before {name}", st["start"], sdir, n, env, timeout))
            results.append(run(name, cmd, sdir, n, {**env, **extra, "PROOF_DIR": proof.folder(sdir, f"full-run-{n}", name)},
                               timeout))
    if not blocker and not only and any(isinstance(v, dict) and v.get("kind") == "enabler" for v in profile.get("services") or []):
        # the outside services, last: each enabler's real call where its key is set, and the stack with every
        # enabler key empty (design section 4.2: an enabler never becomes a gate); not a test suite, not counted
        services = run("services", f"{sys.executable} {Path(__file__).resolve().parent / 'service_check.py'} {'all' if profile.get('serviceRule') else 'real degraded'}",
                       sdir, n, env, timeout)
        services["passed"], services["failed"], services["errors"] = None, 0, 0
        results.append(services)
    tested = [r for r in results if not r["name"].startswith(("refresh", "start before ")) and r["name"] not in ("start", "services")]
    passed = sum(r["passed"] or 0 for r in tested)
    unknown = [r["name"] for r in tested if r["failed"] == "unknown"]
    failed = sum((r["failed"] if isinstance(r["failed"], int) else 0) + (r["errors"] or 0) for r in tested)
    bad = [r["name"] for r in results if r["status"] != "pass"]
    ok = not bad and bool(tested) and not only
    if blocker:
        summary = f"Stopped before the tests: {bad[0]} failed"
    elif not tested:
        summary = "No test suite found (builder.json sprintTest.acceptance / regression, or fullTest.suites)"
    else:
        summary = (f"{passed} passed, {failed} failed" + (f" (and an unknown number in {', '.join(unknown)})" if unknown else "")
                   + f" in {len(tested)} suites" + (f"; not passing: {', '.join(bad)}" if bad else ""))
    if only:
        summary += f"; only the tests of {', '.join(only)}"
    if gone:
        summary += f"; {sprint_test.retired_line(gone)}"
    tagged = sprint_test.needs(code, real_ai)
    if tagged:
        summary += f"; {len(tagged)} {sprint_test.needs_line(tagged)}"
    if parked:
        summary += f"; {increment.parked_line(parked)}"
    if aside:
        summary += f"; parked, not run: {', '.join(sorted(aside))}"
    data = {"kind": "tests", "sprint": sprint, "at": datetime.now().isoformat(timespec="seconds"), "ok": ok,
            "commit": commit, "images": images, "blocker": blocker, "summary": summary, "suites": results, "retired": gone, "needs": tagged,
            **({"only": only} if only else {}), "real_ai": real_ai, "parked_before": sorted(parked), "parked_tests": aside}
    path = sdir / f"full-run-{n}.json"
    path.write_text(json.dumps(data, indent=2))
    print(f"full-run-{n} ({sprint}): {summary}. Written to {path}")
    proof.show_results(code)
    send_check(code, sprint, f"full-run-{n}", data)
    return 0 if ok or (only and not bad) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
