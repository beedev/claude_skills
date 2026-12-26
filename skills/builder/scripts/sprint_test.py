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
With an enabler in builder.json "services", `services` runs right after start: service_check.py real, each enabler's
real call where the test stack has a real key; it fails the round only on "real call failed".
Tests tagged @needs-real-ai run only when every AI enabler has a real key (service_check.real_ai_ready); in an
increment the rows an earlier build left parked are not run (scripts/increment.py parked_before).
Retired tests (Elixa design 2026-12-06 section 9.6): an approved change story retires the acceptance tests of the
criteria it supersedes; Elixa writes that list (codeloom_board_get `retired_tests`, kept in the sprint's board.json by
process_check.py start). They are skipped, never edited: every command gets RETIRED_GREP (a regular expression that
matches a retired test's title, "<row key> ... <AC-n>", for `--grep-invert` in Playwright, the plugin elixa_retired in
$ELIXA_PYTEST for pytest, or a filter in the project's runner; it matches nothing when none is retired) and RETIRED_TESTS (the list as a JSON file), and the round
reports them apart ("2 retired, superseded by RQ-120").
Nothing is rebuilt from zero here. Each result keeps its exit code, seconds and the last 60 lines of its log; the
failures are listed worst harm first (start, architecture, acceptance, regression, screens, accessibility, unit).
**Round 2 and later rerun only what failed** (Elixa LEAN-REMAINDER-DESIGN-2026-12-13 B2; the CRM baseline: rounds 2
and 3 took 247 of 443 test minutes, rerunning everything). The round after a failure runs `start` and only the kinds
that failed, with RERUN_FAILED=1 in the environment (the project's commands pass it to the runner as its "last
failed" option: pytest `--lf`, Playwright `--last-failed`); every other kind is recorded "passed-earlier" with the
round it passed in, never "pass". When such a round passes, one **confirming full round** runs (exit 5 says so); it
may be one over the limit. No round runs after a full pass while the code is the same; when it changed since (a fix of
the quality check), one full round runs on the new code and does not count towards the limit. A sprint is green only when its last round is a full
round that passed.
Writes `.elixa/sprints/<S-n>/round-N.json` and `evidence/round-N-<kind>.log`. Exit 0 all pass, 1 a failure,
3 the fix cycles are used up, 4 a person asked in Elixa to stop (no round is run), 5 the failures are fixed: run the
confirming full round next, 6 (BUILD) stories are not merged yet, 7 a row questions a test the blind tester has not
reviewed (run_session.py review first): in both no round is run or counted.
A failed-only round reruns only the failed tests when builder.json sprintTest.lastFailedFile names the runner's list
(each round keeps its own copy); without it the kinds that failed run whole. Before the round it sends Elixa a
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
FIX_CYCLES = 3        # after the first test: fix and test again, at most this often (Bharath 26 Dec 2026; it was 3 rounds, 2 fixes)
NOT_MERGED = 6        # exit code: a whole build still has stories to merge; no round is run or counted
UNREVIEWED = 7        # exit code: a row questions a test the blind tester has not reviewed; no round is run
# services: right after start, each enabler's real call where its key is set (service_check.py real); it fails the
# round only on "real call failed" (no key is "not proven", never a failure)
ORDER = ["start", "services", "architecture", "acceptance", "regression", "screens", "accessibility", "unit"]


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


PYTEST_KIT = HERE.parent / "kit" / "pytest"          # elixa_retired.py: pytest's reading of RETIRED_GREP
NOTHING = r"\b\B"     # a pattern that matches no title: an empty --grep-invert would skip every test
# a test whose criterion holds only in production mode or needs a real AI model's judgment, which the test stack
# (demo mode, an AI stand-in) cannot give: the blind tester tags its title, and it is not run, never a pass or a
# failure (Bharath 2026-12-14; CRM rerun 6: 7 of 36 failures were this kind)
NEEDS = r"@needs-(production|real-ai)\b"
NEEDS_PRODUCTION = r"@needs-production\b"
NEEDS_REAL_AI = r"@needs-real-ai\b"
NEEDS_TAG = re.compile(r"""['"`]([^'"`]*@needs-(production|real-ai)\b[^'"`]*)['"`]""")


def needs(code: Path, real_ai: bool = False) -> list:
    """The tagged tests in tests/acceptance that are not run: [{"test": file::title, "needs": "production" |
    "real-ai"}]. With real_ai (every AI enabler has a real key for the test stack) the @needs-real-ai ones run and are
    left out of the list."""
    out = []
    root = code / "tests" / "acceptance"
    for f in sorted(root.rglob("*")) if root.is_dir() else []:
        if f.suffix not in (".ts", ".js", ".mjs", ".py") or "node_modules" in f.parts:
            continue
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        for m in NEEDS_TAG.finditer(text):
            if real_ai and m.group(2) == "real-ai":
                continue
            out.append({"test": f"{f.relative_to(code)}::{m.group(1).strip()}", "needs": m.group(2)})
    return out


def needs_line(items: list) -> str:
    if not items:
        return ""
    by = {}
    for t in items:
        by[t["needs"]] = by.get(t["needs"], 0) + 1
    return "not run, the test stack cannot give it: " + ", ".join(
        f"{n} need {'production mode' if k == 'production' else 'a real AI'}" for k, n in sorted(by.items()))


def retired_grep(items: list, real_ai: bool = False, parked: list = ()) -> str:
    """One pattern matching each retired test's title: the row key, then its criterion id (AC-2 never matches AC-21);
    every test of a row an earlier build left parked (`parked`, its key alone: in an increment its tests are known to
    fail and are not run); the tests tagged @needs-production always, and @needs-real-ai unless real_ai (every AI
    enabler has a real key for the test stack: then they run, Bharath 15 Dec 2026)."""
    # keys and criterion ids are letters, digits and one hyphen (checked in `retired`): no escaping, so the same
    # pattern reads alike in Python, JavaScript (Playwright) and grep -E
    pats = [rf"\b{t['story']}\b.*\b{t['criterion']}\b" for t in items]
    pats += [rf"\b{k}\b" for k in parked if re.fullmatch(r"[A-Z]{2,3}-\d{1,4}", str(k))]
    return "|".join(pats + [NEEDS_PRODUCTION] + ([] if real_ai else [NEEDS_REAL_AI]))


def retired_env(sdir: Path, real_ai: bool = False, parked: list = ()) -> tuple:
    """(env additions, items): RETIRED_GREP and RETIRED_TESTS for the project's commands; writes retired.json."""
    items = retired(sdir)
    f = sdir / "retired.json"
    f.write_text(json.dumps(items, indent=2) + "\n")
    return {"RETIRED_GREP": retired_grep(items, real_ai, parked), "RETIRED_TESTS": str(f),
            "ELIXA_PYTEST": str(PYTEST_KIT)}, items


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
    """How many test rounds may run: the first test, and one after each fix cycle. builder.json "testing":
    {"sprintRounds": 1 to 3} is the number of fix cycles (Elixa's Automation panel writes it), else FIX_CYCLES."""
    try:
        n = int((profile.get("testing") or {}).get("sprintRounds") or FIX_CYCLES)
    except (TypeError, ValueError):
        n = FIX_CYCLES
    return 1 + max(1, min(FIX_CYCLES, n))


def unmerged(code: Path) -> list:
    """A whole build's stories that are neither merged nor parked (waiting, building, built, flagged), outside
    services excepted (they are connected after the full test). The full test is "one full test, once every story is
    merged" (SKILL.md); in CRM rerun 6 its three rounds ran with 34 and 35 of 43 merged, and the round limit was spent
    before the last stories merged."""
    try:
        st = json.loads((code / ".elixa" / "build" / "state.json").read_text())
    except (OSError, ValueError):
        return []
    return sorted(k for k, v in (st.get("stories") or {}).items()
                  if v.get("status") not in ("merged", "parked") and not v.get("outside"))


def keep_last_failed(code: Path, st: dict, sdir: Path, n: int, restore: bool) -> bool:
    """The runner's "last failed" list (builder.json sprintTest.lastFailedFile: Playwright's
    test-results/.last-run.json, pytest's .pytest_cache/v/cache/lastfailed) is one file for the whole project, and any
    later run overwrites it: the screens check, a fixer's own run, a full test (CRM rerun 6: round 2 reran 6 of 124
    failing tests). So each round keeps its own copy (round-N-lastfailed), and a failed-only round puts its previous
    round's copy back first. Returns False when there is no such list: the caller then reruns the failed kinds whole."""
    name = st.get("lastFailedFile")
    if not name:
        return False
    live, kept = code / name, sdir / "evidence" / f"round-{n}-lastfailed"
    try:
        if restore:
            if not kept.is_file():
                return False
            live.parent.mkdir(parents=True, exist_ok=True)
            live.write_bytes(kept.read_bytes())
        elif live.is_file():
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(live.read_bytes())
        return True
    except OSError:
        return False


NO_TESTS = re.compile(r"No tests found|no tests ran|collected 0 items", re.I)


def keep_kind_list(code: Path, st: dict, sdir: Path, n: int, kind: str, restore: bool) -> bool:
    """One "last failed" list per kind (CRM rerun 7, 15 Dec: Playwright keeps one list for the project, the round kept
    it after regression had run, so round 2's acceptance restored regression's 3 failures and found none of its 128:
    "No tests found", a round spent on nothing). Kept right after the kind runs, restored right before it runs."""
    name = st.get("lastFailedFile")
    if not name:
        return False
    live, kept = code / name, sdir / "evidence" / f"round-{n}-{kind}-lastfailed"
    try:
        if restore:
            if not kept.is_file():
                return False
            live.parent.mkdir(parents=True, exist_ok=True)
            live.write_bytes(kept.read_bytes())
        elif live.is_file():
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(live.read_bytes())
        return True
    except OSError:
        return False


def main(argv: list) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    sprint = argv[0]
    code = Path.cwd()
    if sprint == "BUILD":
        left = unmerged(code)
        if left:
            print(f"No round: {len(left)} stories are not merged or parked yet ({', '.join(left)}). The full test runs "
                  f"once every story is merged; finish the build first. No round was used.")
            return NOT_MERGED
    import questioned as qmod
    open_q = qmod.unreviewed(code)
    if open_q:
        print(f"No round: {len(open_q)} questioned test(s) the blind tester has not reviewed: "
              + "; ".join(f"{q['test']} ({q['row']})" for q in open_q)
              + f". Run `python3 {HERE / 'run_session.py'} review {sprint}` first. No round was used.")
        return UNREVIEWED
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    st = profile.get("sprintTest") or {}
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    limit = rounds_limit(profile)
    n = len(list(sdir.glob("round-*.json"))) + 1
    prev = _load(sdir / f"round-{n - 1}.json") if n > 1 else {}
    scope, after_change = scope_of(prev), []
    if scope == "done":
        after_change = changed_since(code, prev.get("commit"))
        if not after_change:
            print(f"Round {n - 1} passed in full and the code is the same: no round runs after a pass.")
            return 0
        scope = "confirm"       # the quality check's fixes came after the pass: one full round on the new code
        print(f"The code changed since round {n - 1} passed ({', '.join(after_change[:5])}): one full round confirms it.")
    turn = len(counted([_load(sdir / f"round-{i}.json") for i in range(1, n)])) + 1
    if not after_change and turn > limit and not (scope == "confirm" and turn == limit + 1):
        print(f"The {limit - 1} fix cycles are used ({limit} rounds). What still fails becomes rows at the top of the next sprint "
              f"(codeloom_board_update carry_over, with the evidence of round-{limit}.json); a blocker means the "
              f"sprint is not approved.")
        return 3
    import fix_list
    held = fix_list.refusal(sdir)
    if held:
        print(held)
        return UNREVIEWED
    if stop_asked(code, f"sprint test, round {n}"):
        print(f"Round {n} not run: a person asked this run to stop in Elixa. Finish as stopped.")
        return 4
    import increment
    import proof
    import service_check
    proof.install(code)                              # the test helper as the kit has it, whatever changed it
    commit = proof.head(code)
    images = []
    real_ai = service_check.real_ai_ready(code, profile)
    parked = increment.parked_before(code)          # an increment: rows an earlier build left parked, not run
    extra, gone = retired_env(sdir, real_ai, sorted(parked))
    env = {**os.environ, "SPRINT": sprint, "SPRINT_DIR": str(sdir), **extra}
    rerun = set(prev.get("failures_worst_first") or []) if scope == "failed-only" else None
    # a failed-only round reruns each kind's own failures (keep_kind_list); a kind without its list runs whole
    reg = sdir / "regression.txt"
    if reg.is_file():
        env["REGRESSION_LIST"] = str(reg)
    timeout = int(st.get("timeoutSec", 1800))
    results = []
    if profile.get("refreshData") and (rerun is None or "refresh" in rerun):
        results += reset_data(lambda name, cmd: run(name, cmd, sdir, n, env, timeout), profile["refreshData"], st.get("start"))
    for kind in ORDER:
        if rerun is not None and kind != "start" and kind not in rerun:
            earlier = _passed_in(prev, kind, n - 1)
            if earlier is not None:
                results.append({"kind": kind, "status": "passed-earlier", "command": None, "round": earlier})
            continue
        if kind == "accessibility":
            # every control on the app's screens has a name (a11y_check.py); off only by builder.json "accessibility"
            if profile.get("screens") and profile.get("accessibility") is not False:
                results.append(run("accessibility", f"{sys.executable} {HERE / 'a11y_check.py'} {sprint} {n}", sdir, n,
                                   env, timeout))
            continue
        if kind == "services":
            # the outside services' real calls, where a key is set; only when the project has an enabler
            if service_check.enablers(profile):
                results.append(run("services", f"{sys.executable} {HERE / 'service_check.py'} {'stubs ' if profile.get('serviceRule') else ''}real", sdir, n, env,
                                   timeout))
            continue
        if kind == "screens":
            if profile.get("screens"):
                results.append(run("screens", f"{sys.executable} {HERE / 'screen_check.py'} {sprint} {n}", sdir, n, env, timeout))
            continue
        if not st.get(kind):
            if kind in ("start", "acceptance", "architecture"):
                results.append({"kind": kind, "status": "not-configured", "command": None})
            continue
        kenv = env if kind == "start" else {**env, "PROOF_DIR": proof.folder(sdir, f"round-{n}", kind)}
        plain = kenv
        if rerun is not None and kind != "start" and keep_kind_list(code, st, sdir, n - 1, kind, restore=True):
            kenv = {**kenv, "RERUN_FAILED": "1"}
        results.append(run(kind, st[kind], sdir, n, kenv, timeout))
        if kenv is not plain and NO_TESTS.search(results[-1].get("tail") or ""):
            results[-1] = run(kind, st[kind], sdir, n, plain, timeout)        # the list matched nothing: run it whole
            results[-1]["note"] = "the failed-only list matched no test, so the whole kind ran"
        if kind != "start":
            keep_kind_list(code, st, sdir, n, kind, restore=False)
        if kind == "start" and results[-1]["status"] != "pass":
            results[-1]["blocker"] = True
            break
        if kind == "start":
            images = proof.images(code, st["start"])       # what the app under test really runs from
    fails = [r for r in results if r["status"] not in ("pass", "passed-earlier")]
    out = {"sprint": sprint, "round": n, "at": datetime.now().isoformat(timespec="seconds"),
           "scope": scope, **({"after_change": after_change[:50]} if after_change else {}), "commit": commit, "images": images, "ok": not fails, "blocker": any(r.get("blocker") for r in results), "results": results,
           # skipped on purpose, reported apart: never a pass and never a failure (design 9.6)
           "retired": gone, "retired_note": retired_line(gone),
           "needs": needs(code, real_ai), "needs_note": needs_line(needs(code, real_ai)), "real_ai": real_ai,
           "parked_before": sorted(parked), "parked_note": increment.parked_line(parked),
           "failures_worst_first": [r["kind"] for r in sorted(fails, key=lambda r: ORDER.index(r["kind"])
                                                             if r["kind"] in ORDER else 99)]}
    (sdir / f"round-{n}.json").write_text(json.dumps(out, indent=2) + "\n")
    keep_last_failed(code, st, sdir, n, restore=False)
    proof.show_results(code)
    for r in results:
        print(f"{r['status'].upper():15s}{r['kind']:14s}{r.get('seconds', '-')}s")
    if gone:
        print(f"\n{retired_line(gone)}: " + ", ".join(f"{t['story']} {t['criterion']}" for t in gone))
    if out["needs"]:
        print(f"\n{out['needs_note']}: " + "; ".join(t["test"] for t in out["needs"]))
    if parked:
        print(f"\n{out['parked_note']}: " + ", ".join(sorted(parked)))
    verdict = ("PASS" if not fails else "FAIL: " + ", ".join(out["failures_worst_first"]))
    print(f"\nround {n} (after a change of the code; full): {verdict}" if after_change else
          f"\nround {turn} of at most {limit} (the first test and {limit - 1} fix cycles; {scope}): {verdict}")
    if not fails and scope == "failed-only":
        print("The failures are fixed. Run the confirming full round next (sprint_test.py again): it may be one over "
              "the limit, and the sprint is green only when it passes.")
    # Elixa's Build tab shows the round (tasks/todo.md 5c item 1); sending never changes the round's result
    try:
        sys.path.insert(0, str(HERE))
        from elixa_send import screens_of, send_check  # noqa: E402
        send_check(code, sprint, f"round-{n}", out, screens_of(sdir, n))
    except Exception as e:  # noqa: BLE001
        print(f"Elixa: round-{n} not sent ({e}); it is kept in the code folder.")
    if fails:
        return 1
    return 5 if scope == "failed-only" else 0


def reset_data(step, refresh: str, start) -> list:
    """Reset the test data before the app is started, as always: `start` then waits until the app is healthy again.
    A reset that fails because the app never ran on this computer (a fresh copy, a new colleague) gets it started once
    and is tried again; only that second try counts. step(name, command) runs one command and returns its record."""
    r = step("refresh", refresh)
    if r["status"] == "pass" or not start:
        return [r]
    up = step("start", start)
    if up["status"] != "pass":
        return [r]                      # the caller's own start reports why the app does not come up
    return [{**step("refresh", refresh), "note": "the app was not running yet: started it first, then reset the data"}]


def _load(f: Path) -> dict:
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return {}


def counted(rounds: list) -> list:
    """The rounds that count towards the limit: all but the full rounds run because the code changed after a pass."""
    return [r for r in rounds if not r.get("after_change")]


def changed_since(code: Path, commit) -> list:
    """The code and test files that differ from the commit a round ran on; [] when nothing does or git cannot say.
    Elixa's own records, documents and the test helper it puts in place are not the app."""
    if not commit:
        return []
    r = subprocess.run(["git", "diff", "--name-only", str(commit), "--", ".", ":(exclude).elixa", ":(exclude)docs",
                        ":(exclude)*.md", ":(exclude)tests/support/proof.ts"], cwd=code, capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else []


def scope_of(prev: dict) -> str:
    """What the next round runs, from the round before it: "full" (none yet, or a blocker), "failed-only" (it
    failed: rerun what failed), "confirm" (a failed-only round passed: one full round confirms), "done" (a full or
    confirming round passed: no round after a pass)."""
    if not prev or prev.get("blocker"):
        return "full"
    if not prev.get("ok"):
        return "failed-only"
    return "confirm" if prev.get("scope") == "failed-only" else "done"


def _passed_in(prev: dict, kind: str, n: int):
    """The round a kind last passed in, read through the previous round ("passed-earlier" carries its round), or
    None when the previous round did not have it (not configured)."""
    for r in prev.get("results") or []:
        if r.get("kind") == kind:
            if r.get("status") == "pass":
                return n
            if r.get("status") == "passed-earlier":
                return r.get("round")
            return None
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
