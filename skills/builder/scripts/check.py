#!/usr/bin/env python3
"""Run every check of a slice's definition of done and record the evidence. A script, not an agent, decides
"done" (lesson L3 in Elixa's docs/planner/BUILDER-DESIGN.md: an agent's claim is not evidence).

    check.py <slice-dir> [--no-regression] [--fresh]     e.g. check.py epics/SL-02   (run from the code repository root)

A round starts from a clean stack: the DoD's teardown runs before its setup. When nothing that decides the outcome
changed since the last round and that round passed in full (see fingerprint()), the round is not run again: check.py
prints the last counts with `reused_round` and exits 0. --fresh runs every check anyway.

Reads <slice-dir>/dod.json and <slice-dir>/frozen.json. Writes <slice-dir>/results.json (latest), a numbered copy
results-<n>.json (the history the report counts rounds from) and one evidence log per item in <slice-dir>/evidence/.
Prints one JSON line with the counts; exits 0 only when every automated item passes.

Regression (sprint mode): every automated item of every APPROVED earlier slice (epics/*/gates.json, last `slice`
decision approved) runs again after this slice's own items, under its own frozen tests. A slice is done only when its
own items pass AND nothing earlier broke. Results go to `regression` in results.json; --no-regression skips them.

Frozen tests: a test file whose sha256 differs from frozen.json fails every item that names it, as "tampered".
Only a person-approved DoD amendment may change a frozen test (the amendment refreezes it).
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

TAIL = 60


def sha(path: Path) -> str:
    """Return the sha256 of a file as hex, or "missing" when it does not exist.

    path: the file to fingerprint (a frozen test, compared with frozen.json to catch an edited test).
    """
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def run(cmd: str, cwd: Path, timeout: int, log: Path) -> tuple[int, float, str]:
    """Run one check command and return (exit code, seconds taken, the last lines of its output).

    cmd: the shell command from dod.json. cwd: the folder it runs in. timeout: seconds before the whole process
    group is killed (the code is then 124). log: the evidence file; the command and all its output are written there.
    """
    start = time.monotonic()
    with open(log, "w") as out:
        out.write(f"$ {cmd}\n(cwd {cwd})\n\n")
        out.flush()
        try:
            # own process group + output to a file: a stuck child cannot hang the check (lesson L6)
            p = subprocess.Popen(cmd, shell=True, cwd=cwd, stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
            code = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, 9)
            code = 124
            out.write(f"\n[check.py] timed out after {timeout}s\n")
    took = time.monotonic() - start
    tail = "\n".join(log.read_text(errors="replace").splitlines()[-TAIL:])
    return code, round(took, 1), tail


def approved_slices(root: Path, current: Path) -> list:
    """Return the folders of the slices approved before this one (last `slice` gate approved), in name order.

    root: the code folder. current: this slice's folder (never included).
    """
    out = []
    for g in sorted((root / "epics").glob("*/gates.json")):
        sdir = g.parent.resolve()
        if sdir == current:
            continue
        try:
            gates = json.loads(g.read_text())
        except ValueError:
            continue
        last = next((x for x in reversed(gates) if x.get("gate") == "slice"), None)
        if last and last.get("decision") in ("approved", "auto-approved") and (sdir / "dod.json").is_file():
            out.append(sdir)
    return out


def fingerprint(root: Path, sdir: Path) -> str:
    """Return one sha256 over everything that can change a round's outcome, so an unchanged green round is reused.

    It covers the content of every file git does not ignore (committed or not) outside `epics/`, every slice's
    dod.json and frozen.json (the checks and the frozen tests), and which earlier slices are approved (the regression
    set). It leaves out what a round or a person writes: results, evidence, gates, reports. Why: SL-01 round 9 and
    SL-02 round 7 re-ran 10-15 minutes of checks on code that had not changed (2026-11-18).

    root: the code folder (a git repository). sdir: this slice's folder.
    @return the hex digest, or "" when git cannot list the files (then nothing is reused)
    """
    try:
        names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, capture_output=True,
                               check=True).stdout.decode().split("\0")
    except (OSError, subprocess.CalledProcessError):
        return ""
    # a change log decides no check (SL-03: four log lines after round 4 forced a full re-run of a green round)
    log = re.compile(r"(^|/)CHANGES(-[\d-]+)?\.md$|(^|/)docs/changes/")
    keep = sorted(n for n in names if n and not log.search(n)
                  and (not n.startswith("epics/") or n.endswith(("/dod.json", "/frozen.json"))))
    h = hashlib.sha256()
    for n in keep:
        h.update(n.encode() + b"\0" + sha(root / n).encode() + b"\n")
    for prev in approved_slices(root, sdir):
        h.update(b"approved:" + prev.name.encode() + b"\n")
    return h.hexdigest()


def reusable(sdir: Path, fp: str) -> dict | None:
    """Return the last results when they can stand for a new round: every automated item and every regression item
    passed, setup did not fail, and the fingerprint is the same. Otherwise None (a failing round is never reused).

    sdir: this slice's folder. fp: the fingerprint of now.
    """
    try:
        last = json.loads((sdir / "results.json").read_text())
    except (OSError, ValueError):
        return None
    ok = all(r.get("status") in ("pass", "manual", "superseded") for r in (last.get("items") or []) + (last.get("regression") or []))
    return last if fp and last.get("fingerprint") == fp and ok and not last.get("setup_failed") and last.get("items") else None


def design_half(root: Path, item: dict, tampered: set, blocked, log: Path) -> dict:
    """Run an item's design half (BUILDER-DESIGN.md Part E.3) and return {status, note?, exit?, tail?}.

    root: the code folder. item: the DoD item. tampered: frozen files that changed. blocked: why setup failed, or None.
    log: where its evidence goes. An item without a design half returns {} (only its behaviour half counts).
    """
    d = item.get("design") or {}
    chk = d.get("check") or {}
    if not d:
        return {}
    names = set(chk.get("tests") or [])
    if chk.get("type") == "manual":
        return {"status": "manual", "note": chk.get("how") or "a person checks the design at the approval gate"}
    if names & tampered:
        return {"status": "tampered", "note": f"frozen design check changed: {sorted(names & tampered)}"}
    if blocked:
        return {"status": "blocked", "note": blocked}
    if not chk.get("run"):
        return {"status": "fail", "note": "the design half has no check"}
    code, took, tail = run(chk["run"], root / chk.get("cwd", "."), int(chk.get("timeoutSec", 600)), log)
    out = {"status": "pass" if code == 0 else "fail", "exit": code, "seconds": took}
    if code != 0:
        out["tail"] = tail[-1500:]
    return out


def combine(rec: dict, design: dict, log: Path, root: Path) -> None:
    """Fold the design half into an item's record: it passes only when both halves pass; a manual half makes it
    manual; the record keeps each half's status so the report shows which one failed."""
    if not design:
        return
    rec["behaviour"] = rec["status"]
    rec["design"] = design["status"]
    rec["design_evidence"] = str(log.relative_to(root))
    order = ["tampered", "fail", "blocked", "manual", "superseded", "pass"]
    worst = min((rec["status"], design["status"]), key=lambda x: order.index(x) if x in order else 0)
    if worst != rec["status"]:
        rec["status"] = worst
        rec["note"] = ("design half: " + (design.get("note") or "failed")) if design["status"] != "manual" else design.get("note")
        if design.get("tail"):
            rec["tail"] = design["tail"]


SELECTOR = re.compile(r"^(?P<pre>.*\s)-Dtest=(?P<q>['\"]?)(?P<sel>[^\s'\"]+)(?P=q)(?P<post>(\s.*)?)$")


def batch_pass(root: Path, ev: Path, prev: Path, pdod: dict, ptampered: set, superseded: dict) -> dict:
    """Run an earlier slice's regression items in batches and return those that passed in one.

    Items whose check commands are the same except for the test selector (`-Dtest=...`), in the same folder, run as
    ONE command with the selectors joined by commas (Maven Surefire accepts a list). Most of an item's time was the
    build tool starting, once per item (SL-02: 76 items, 358 s, median 2.2 s). A batch that exits 0 means every
    item in it passed; a batch that fails proves nothing about any single item, so its items are left out of the
    answer and run one by one as before. A verdict is therefore never decided by a batch, only a pass made faster.

    root: the code folder. ev: the evidence folder. prev: the earlier slice's folder. pdod: its DoD. ptampered: its
    frozen files that changed. superseded: (slice, item) -> the replacement this slice's DoD lists.
    @return item id -> {"seconds": its share of the batch's time, "log": the batch's evidence file}
    """
    groups: dict = {}
    for item in pdod.get("items") or []:
        chk = item.get("check") or {}
        m = SELECTOR.match(chk.get("run") or "")
        if (not m or chk.get("type") == "manual" or (prev.name, item["id"]) in superseded
                or set(chk.get("tests") or []) & ptampered):
            continue
        key = (m["pre"], m["post"], chk.get("cwd", "."))
        groups.setdefault(key, []).append((item, m["sel"], int(chk.get("timeoutSec", 600))))
    passed = {}
    for n, ((pre, post, cwd), members) in enumerate(groups.items(), start=1):
        if len(members) < 2:
            continue
        selectors = ",".join(dict.fromkeys(sel for _, sel, _ in members))
        log = ev / f"regression-{prev.name}-batch-{n}.log"
        code, took, _ = run(f"{pre}-Dtest='{selectors}'{post}", root / cwd, sum(t for _, _, t in members), log)
        if code == 0:
            for item, _, _ in members:
                passed[item["id"]] = {"seconds": round(took / len(members), 1), "log": str(log.relative_to(root))}
    return passed


PERSISTENT = False   # set in main() from the code folder's .elixa/builder.json "environment": "persistent"
REFRESH = None       # set in main(): .elixa/builder.json "refreshData", a command bringing the data to a clean state
SPRINT_NO_REGRESSION = False   # set in main(): BUILDER_REGRESSION=off (not the last slice of its sprint)
DEFERRED = False     # set in main(): .elixa/builder.json "regression": "deferred" (regression put off by the person)
AFTER_ROUND = None   # set in main(): .elixa/builder.json "afterRound", a command run at the end of every round


def after_round(root: Path, log: Path) -> dict | None:
    """Run the build's afterRound command at the end of a round, in persistent mode too (Bharath, 2026-11-20, Promo
    Engine v3 F-37: the frozen demo scripts leave engine-only test promotions live; a cleanup after each round removes
    them without editing a frozen file). Its output goes to the round's evidence log; a failure is recorded, never
    fatal: the round's result is the checks', not the cleanup's.

    root: the code folder (the command runs there). log: the evidence file.
    @return {exit, log} for results.json, or None when no afterRound is configured
    """
    if not AFTER_ROUND:
        return None
    code, took, _ = run(AFTER_ROUND, root, 900, log)
    return {"exit": code, "seconds": took, "log": str(log.relative_to(root))}


def refresh_data(root: Path, log: Path) -> str | None:
    """With a persistent environment, run the build's refreshData command (Bharath, 2026-11-19: the data back to a
    clean state before testing, never wiped out), retried once like a setup step.

    root: the code folder. log: the evidence file.
    @return why it failed, or None (also when no refresh is configured)
    """
    if not (PERSISTENT and REFRESH):
        return None
    code = run_setup_step({"run": REFRESH, "timeoutSec": 900}, root, log)
    return None if code == 0 else f"data refresh failed (exit {code}, after one retry): {REFRESH}"


def persistent_environment(root: Path) -> bool:
    """Whether the build keeps one environment live all the time (Bharath, 2026-11-19: "one single environment, live
    all the time"): then no round tears the stack down; each round's setup applies the current code to it.

    root: the code folder.
    @return True when .elixa/builder.json says "environment": "persistent"
    """
    try:
        return json.loads((root / ".elixa" / "builder.json").read_text()).get("environment") == "persistent"
    except (OSError, ValueError):
        return False


def run_setup_step(step: dict, root: Path, log: Path) -> int:
    """Run one setup step; when it fails, run it once more before the round counts as blocked. A failed start of
    the stack or of the local run blocked whole rounds in SL-05 (rounds 4 and 6) and SL-09 (round 3), and each next
    round started fine. The first attempt's output is kept next to the log as <log>.first.

    step: {run, cwd?, timeoutSec?} from dod.json. root: the code folder. log: the evidence file.
    @return the exit code of the last attempt
    """
    code, _, _ = run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 900)), log)
    if code != 0:
        log.rename(log.with_name(log.name + ".first"))
        time.sleep(10)
        code, _, _ = run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 900)), log)
    return code


def run_regression(root: Path, sdir: Path, ev: Path, dod: dict, setup_failed) -> list:
    """Run every automated item of every approved earlier slice again and return their results.

    root: the code folder. sdir: this slice's folder. ev: this slice's evidence folder. dod: this slice's DoD (its
    setup has already run). setup_failed: the reason this slice's setup failed, if it did (then the earlier items are
    reported blocked). Rules (design section 17):
    - each earlier slice's setup runs again before its block, so its items start from the state it expects, and the
      current slice's teardown runs before that setup (a clean stack: the reset SL-02's A-5 and SL-03's A-6c needed
      is the runner's job, never a DoD's);
    - an earlier item this slice's DoD lists under `supersedes` (approved with the DoD at gate 2) is not run: it is
      reported "superseded", with what replaces it and why; an approved slice's own files are never edited;
    - a failing item runs once more alone, after its slice's setup again: `alone` is "pass" (it fails only in company:
      the environment or the order) or "fail" (a real break, or an earlier assumption no longer true);
    - each passing item's time is compared with that slice's own last round: `drift` when it is more than 25% slower
      and at least 2 seconds slower (a check's time, not an operation's p95).
    Each earlier slice is judged under its own frozen.json, so a test it froze cannot be changed silently either.
    """
    out = []
    # What an approved slice superseded stays superseded for every later slice (its gate approved the replacement);
    # only reading this slice's own list made SL-04 copy SL-03's entries by amendment (A-3, 2026-11-18). This slice's
    # own entries come last, so they win for the same item.
    superseded = {}
    for prev in approved_slices(root, sdir):
        try:
            for x in json.loads((prev / "dod.json").read_text()).get("supersedes") or []:
                superseded[(x.get("slice"), x.get("item"))] = {**x, "_from": prev.name}
        except (OSError, ValueError):
            continue
    for x in dod.get("supersedes") or []:
        superseded[(x.get("slice"), x.get("item"))] = {**x, "_from": dod.get("slice") or sdir.name}

    def setup_of(prev: Path, pdod: dict, tag: str):
        # Reset first (SL-03 A-6c, 2026-11-18): the current slice's own teardown, so an earlier slice's items never
        # start on promotions or rows this slice's items left behind. Failures are ignored: there may be nothing to stop.
        # Not with a persistent environment (Bharath, 2026-11-19): the one environment stays up; setups only apply.
        if not PERSISTENT:
            for i, step in enumerate(dod.get("teardown") or []):
                run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 300)),
                    ev / f"regression-{prev.name}-{tag}reset-{i + 1}.log")
        for i, step in enumerate(pdod.get("setup") or []):
            code = run_setup_step(step, root, ev / f"regression-{prev.name}-{tag}setup-{i + 1}.log")
            if code != 0:
                return f"{prev.name} setup step {i + 1} failed (exit {code}, after one retry)"
        return None

    for prev in approved_slices(root, sdir):
        pdod = json.loads((prev / "dod.json").read_text())
        pfrozen_file = prev / "frozen.json"
        pfrozen = json.loads(pfrozen_file.read_text()).get("files", {}) if pfrozen_file.is_file() else {}
        ptampered = {f for f, h in pfrozen.items() if sha(root / f) != h}
        own_times = {}
        last_own = prev / "results.json"
        if last_own.is_file():
            try:
                own_times = {i["id"]: i.get("seconds") for i in json.loads(last_own.read_text()).get("items") or []}
            except ValueError:
                own_times = {}
        blocked = setup_failed or setup_of(prev, pdod, "")
        batched = {} if blocked else batch_pass(root, ev, prev, pdod, ptampered, superseded)
        for item in pdod.get("items") or []:
            chk = item.get("check") or {}
            if chk.get("type") == "manual":
                continue                     # a person accepted it when that slice was approved
            rec = {"slice": prev.name, "id": item["id"], "statement": item.get("statement"),
                   "evidence": str((ev / f"regression-{prev.name}-{item['id']}.log").relative_to(root))}
            names = set(chk.get("tests") or [])
            sup = superseded.get((prev.name, item["id"]))
            if sup:
                rec.update(status="superseded", note=f"superseded by {sup.get('_from')} {sup.get('by')}: {sup.get('reason')}")
            elif names & ptampered:
                rec.update(status="tampered", note=f"frozen test of {prev.name} changed: {sorted(names & ptampered)}")
            elif blocked:
                rec.update(status="blocked", note=blocked)
            elif not chk.get("run"):
                rec.update(status="fail", note="no check command")
            elif item["id"] in batched:
                rec.update(status="pass", exit=0, seconds=batched[item["id"]]["seconds"],
                           batch=batched[item["id"]]["log"])
            else:
                code, took, tail = run(chk["run"], root / chk.get("cwd", "."), int(chk.get("timeoutSec", 600)),
                                       ev / f"regression-{prev.name}-{item['id']}.log")
                rec.update(status="pass" if code == 0 else "fail", exit=code, seconds=took)
                if code != 0:
                    rec["tail"] = tail[-1500:]
                    again = setup_of(prev, pdod, f"{item['id']}-alone-")
                    if again is None:
                        c2, _, _ = run(chk["run"], root / chk.get("cwd", "."), int(chk.get("timeoutSec", 600)),
                                       ev / f"regression-{prev.name}-{item['id']}-alone.log")
                        rec["alone"] = "pass" if c2 == 0 else "fail"
                else:
                    before = own_times.get(item["id"])
                    if before and took > before * 1.25 and took - before >= 2:
                        rec["drift"] = {"before": round(before, 1), "now": round(took, 1),
                                        "slower_pct": round((took / before - 1) * 100)}
            if rec["status"] != "superseded":
                dlog = ev / f"regression-{prev.name}-{item['id']}.design.log"
                combine(rec, design_half(root, item, ptampered, blocked, dlog), dlog, root)
            out.append(rec)
    return out


def judge_is_clean() -> str | None:
    """Return why the builder skill folder this script lives in has uncommitted changes, or None when it is clean.

    The judge must not be changed by what it judges: on 2026-11-18 the SL-03 build of Promo Engine v3 edited this
    file through an amendment. A run whose judge differs from the committed one is refused, so a change to the
    builder reaches a run only after a person commits it. BUILDER_ALLOW_DIRTY=1 lets a person test an edit first.
    When the folder is not a git repository nothing can be told, and the run goes on.
    """
    if os.environ.get("BUILDER_ALLOW_DIRTY") == "1":
        return None
    skill = Path(__file__).resolve().parent.parent
    try:
        out = subprocess.run(["git", "-C", str(skill), "status", "--porcelain", "--", "."], capture_output=True,
                             text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"the builder skill has uncommitted changes ({skill}):\n{out}" if out else None


def main() -> None:
    """Run every item of one slice's DoD, write results.json, results-NN.json and the evidence logs.

    Takes the slice folder from the command line. Exits 0 only when every automated item passes; prints the counts
    as one JSON line. Setup steps run first and teardown steps always run last. Refuses (exit 3) when the builder
    skill itself has uncommitted changes (judge_is_clean).
    """
    dirty = judge_is_clean()
    if dirty:
        print(json.dumps({"refused": "the judge changed", "detail": dirty,
                          "what_to_do": "a build never edits the builder skill; a person reviews and commits the "
                                        "change, or reverts it, then the check runs"}))
        raise SystemExit(3)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    root = Path.cwd()
    sdir = (root / args[0]).resolve()
    regression_on = "--no-regression" not in sys.argv
    global PERSISTENT, REFRESH, DEFERRED, AFTER_ROUND
    PERSISTENT = persistent_environment(root)
    try:
        profile = json.loads((root / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError):
        profile = {}
    REFRESH = profile.get("refreshData") or None
    AFTER_ROUND = profile.get("afterRound") or None
    # "regression": "deferred": the person put the regression of earlier slices off to one later full run (Bharath,
    # 2026-11-19, Promo Engine v3 ADR-021); the results say so, so no report can read it as "nothing broke"
    DEFERRED = profile.get("regression") == "deferred"
    # a sprint of several slices runs the regression once, on its last slice; the loop says so per launch
    # (BUILDER_REGRESSION=off, Elixa scripts/build_slices.py, 2026-11-19)
    global SPRINT_NO_REGRESSION
    SPRINT_NO_REGRESSION = os.environ.get("BUILDER_REGRESSION") == "off"
    if DEFERRED or SPRINT_NO_REGRESSION:
        regression_on = False
    fp = fingerprint(root, sdir)
    fp = fp and (fp if regression_on else fp + "-no-regression")   # a round without regression never stands for one with it
    last = None if "--fresh" in sys.argv else reusable(sdir, fp)
    if last is not None:
        # Nothing that decides the outcome changed since a fully green round: running it again proves nothing new.
        print(json.dumps({"round": last["round"], "reused_round": last["round"], "counts": last["counts"],
                          "regression_counts": last.get("regression_counts", {}), "setup_failed": None,
                          "all_automated_pass": True,
                          "note": f"nothing changed since round {last['round']} at {last['at']}; its results stand "
                                  "(run with --fresh to run every check again)"}))
        return
    dod = json.loads((sdir / "dod.json").read_text())
    frozen_file = sdir / "frozen.json"
    frozen = json.loads(frozen_file.read_text()).get("files", {}) if frozen_file.is_file() else {}
    tampered = {f for f, h in frozen.items() if sha(root / f) != h}
    ev = sdir / "evidence"
    ev.mkdir(exist_ok=True)
    # Mark the round as running, so Elixa can hold "Approve the slice" while the report on screen is being replaced
    # (SL-02, 15:20). The marker is removed when the round ends, whatever happens.
    running = sdir / "running.json"
    running.write_text(json.dumps({"round": len(sorted(sdir.glob("results-*.json"))) + 1,
                                   "since": datetime.now().isoformat(timespec="seconds")}))
    tell_elixa(sdir)
    try:
        run_round(root, sdir, dod, tampered, ev, regression_on, fp)
    finally:
        running.unlink(missing_ok=True)


def tell_elixa(sdir: Path) -> None:
    """Send the slice to Elixa now (best effort, never fatal): the elixa_sync.py next to this script, when the
    folder is tied to an Elixa project. ELIXA_SYNC_ON_ROUND=0 switches it off.

    sdir: the slice folder.
    """
    sync = Path(__file__).resolve().parent / "elixa_sync.py"
    if os.environ.get("ELIXA_SYNC_ON_ROUND", "1") == "0" or not sync.is_file() or not Path(".elixa/builder.json").is_file():
        return
    try:
        subprocess.run([sys.executable, str(sync), str(sdir.relative_to(Path.cwd()))], capture_output=True, timeout=120)
    except (subprocess.SubprocessError, OSError, ValueError):
        pass


def run_round(root: Path, sdir: Path, dod: dict, tampered: set, ev: Path, regression_on: bool, fp: str = "") -> None:
    """Run one verify round: teardown first (a clean stack), setup, every item, regression of earlier slices, teardown;
    write the results files and exit 0 only when every automated item passes.

    root: the code folder. sdir: the slice folder. dod: its dod.json. tampered: frozen test files whose fingerprint
    changed. ev: the evidence folder. regression_on: run earlier slices' items too. fp: the fingerprint of the code
    this round checks, stored so the next call can reuse a green round.
    """
    # Start from nothing: the slice's own teardown, before setup. A stack left running by an agent's manual
    # reproduction carried a live promotion into SL-02 round 5 (42 false failures, 2026-11-18). Failures are
    # ignored here: there may be nothing to stop. Not with a persistent environment: it stays up, and the setup
    # applies this round's code to it (only changed services rebuild).
    if not PERSISTENT:
        for i, step in enumerate(dod.get("teardown") or []):
            run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 300)), ev / f"_pre-teardown-{i + 1}.log")
    results, setup_failed = [], refresh_data(root, ev / "_refresh.log")
    for i, step in enumerate([] if setup_failed else (dod.get("setup") or [])):
        code = run_setup_step(step, root, ev / f"_setup-{i + 1}.log")
        if code != 0:
            setup_failed = f"setup step {i + 1} failed (exit {code}, after one retry): {step['run']}"
            break

    for item in dod["items"]:
        chk = item.get("check") or {}
        rec = {"id": item["id"], "kind": item.get("kind"), "statement": item.get("statement"),
               "evidence": str((ev / f"{item['id']}.log").relative_to(root))}
        names = set(chk.get("tests") or [])
        if chk.get("type") == "manual":
            rec.update(status="manual", note=chk.get("how") or "a person checks this at the approval gate")
        elif names & tampered:
            rec.update(status="tampered", note=f"frozen test changed without an approved amendment: {sorted(names & tampered)}")
        elif setup_failed:
            rec.update(status="blocked", note=setup_failed)
        elif not chk.get("run"):
            rec.update(status="fail", note="no check command: an item without a check cannot be done")
        else:
            code, took, tail = run(chk["run"], root / chk.get("cwd", "."), int(chk.get("timeoutSec", 600)),
                                   ev / f"{item['id']}.log")
            rec.update(status="pass" if code == 0 else "fail", exit=code, seconds=took)
            if code != 0:
                rec["tail"] = tail[-1500:]
        dlog = ev / f"{item['id']}.design.log"
        combine(rec, design_half(root, item, tampered, setup_failed, dlog), dlog, root)
        results.append(rec)

    # Earlier slices run only when this slice's own items are all green: a round with own failures will be followed
    # by another, and no slice is approved without a green round, which always includes the full regression. Running
    # it in every fix round (and in the red run before the code) cost the most time of any step (process review
    # 2026-11-18, section 5.4).
    own_green = all(r["status"] in ("pass", "manual", "superseded") for r in results)
    if regression_on and own_green and approved_slices(root, sdir):
        # the earlier slices start from the clean data too, not from what this slice's items left behind
        setup_failed = refresh_data(root, ev / "_refresh-regression.log") or setup_failed
    regression = run_regression(root, sdir, ev, dod, setup_failed) if regression_on and own_green else []
    skipped = (("deferred by the person to one later full run (.elixa/builder.json \"regression\": \"deferred\")"
                if DEFERRED else "the sprint runs the regression once, on its last slice" if SPRINT_NO_REGRESSION
                else None) if not regression_on else
               (None if own_green else "this slice's own items are not all green yet"))

    if not PERSISTENT:                 # the one environment stays live after the round (Bharath, 2026-11-19)
        for i, step in enumerate(dod.get("teardown") or []):
            run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 300)), ev / f"_teardown-{i + 1}.log")
    # the build's own end-of-round step (afterRound), persistent or not; never changes the round's result
    ended = after_round(root, ev / "_after-round.log")

    counts: dict = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    history = sorted(sdir.glob("results-*.json"))
    reg_counts: dict = {}
    for r in regression:
        reg_counts[r["status"]] = reg_counts.get(r["status"], 0) + 1
    out = {"slice": dod.get("slice"), "round": len(history) + 1, "at": datetime.now().isoformat(timespec="seconds"),
           "counts": counts, "setup_failed": setup_failed, "tampered": sorted(tampered), "items": results,
           "regression": regression, "regression_counts": reg_counts, "regression_skipped": skipped,
           "fingerprint": fp}
    if ended is not None:
        out["after_round"] = ended
    (sdir / "results.json").write_text(json.dumps(out, indent=1))
    (sdir / f"results-{out['round']:02d}.json").write_text(json.dumps(out, indent=1))
    automated_ok = all(r["status"] in ("pass", "manual", "superseded") for r in results + regression)
    print(json.dumps({"round": out["round"], "counts": counts, "regression_counts": reg_counts,
                      **({"regression_skipped": skipped} if skipped else {}),
                      **({"after_round_failed": ended} if ended and ended["exit"] != 0 else {}),
                      "setup_failed": setup_failed, "all_automated_pass": automated_ok}))
    if not automated_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
