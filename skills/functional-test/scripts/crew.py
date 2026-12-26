#!/usr/bin/env python3
"""One lead, several workers, one piece in at a time: how the acceptance tests are written and how failures are fixed. The same
shape as the build itself (builder/scripts/build_run.py, whose worktrees, checks and merge this uses).

    crew.py start write|fix [SPRINT]    run it detached (it is longer than one command of a session may be)
    crew.py wait [SECONDS]              wait for it; exit 3 while it still runs
    crew.py write|fix [SPRINT]          the same, in the foreground

write   the testers' lead (blind) sets the shared ground and the groups -> one blind tester per group, at the same time, each in its
        own git worktree -> each group's files are taken in one at a time, only the files that are its own -> the lead checks the whole.
        12 requirements or fewer: one tester writes them all, a lead would cost more than it saves.
fix     the lead reads every failure together and names the causes -> one worker per cause, at the same time, each in its own worktree
        -> merged one at a time by the build's own merge (rebase, unit tests, standards, the lead when flagged). A test said to be
        wrong goes to the blind tester, never to a worker.

Writes .elixa/sprints/<SPRINT>/crew-<what>-N.json. Exit 0 all in, 1 something was left out (named), 2 bad use.
Test hook: BUILDER_HELPER_CMD replaces every session.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDER = HERE.parents[1] / "builder" / "scripts"
sys.path[:0] = [str(HERE), str(BUILDER), str(HERE.parents[1] / "reports" / "scripts")]
import build_run  # noqa: E402
import detach  # noqa: E402
import increment  # noqa: E402
import proof  # noqa: E402
import reports  # noqa: E402
import fix_list  # noqa: E402 - every cause, who acts, and what came of it
import run_session  # noqa: E402
import titles  # noqa: E402 - which requirement and criterion a test is for

GROUP = 12              # requirements one tester holds (builder.json "testerRows" changes it)
MINUTES = 60            # a worker silent past this is stopped as stuck


def load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def git(code: Path, *a: str) -> subprocess.CompletedProcess:
    return build_run.git(code, *a)


def session(args: list, cwd: Path, log: Path, env: dict = None) -> subprocess.Popen:
    stub = os.environ.get("BUILDER_HELPER_CMD")
    cmd = [*shlex.split(stub), *args] if stub else [sys.executable, str(BUILDER / "run_session.py"), *args]
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as fh:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})})
    p.log = str(log)
    return p


BROKEN: list = []       # sessions that ended with an error, and their last words: said in the summary, never only in a log


def ended(name: str, p: subprocess.Popen, log: Path) -> None:
    if p.returncode:
        last = [l for l in log.read_text(errors="replace").splitlines() if l.strip()][-1:] or ["no output"]
        BROKEN.append(f"{name} ended with an error (exit {p.returncode}): {last[0][:200]}")


def alone(code: Path, sdir: Path, *args: str) -> None:
    """One session by itself, to its end."""
    build_run.journal(code, f"crew: {' '.join(args)}")
    log = sdir / "sessions" / f"crew-{'-'.join(args)}.log"
    p = session(list(args), code, log)
    p.wait()
    ended(" ".join(args), p, log)


def crew(jobs: list, n: int, start, done) -> None:
    """At most n workers at once; `done` takes a finished one's work in, one at a time. A job it returns goes back in the queue."""
    queue, live, free = list(jobs), {}, [f"t{i + 1}" for i in range(n)]
    while queue or live:
        while queue and free:
            w, job = free.pop(0), queue.pop(0)
            live[w] = (start(w, job), job, time.time())
        for w, (p, job, since) in list(live.items()):
            if p.poll() is None and time.time() - since > MINUTES * 60:
                p.kill()
                p.wait()
            if p.poll() is not None:
                del live[w]
                ended(f"the worker on {job['id'] if isinstance(job, dict) else job}", p, Path(p.log))
                free.append(w)
                again = done(w, job)
                if again is not None:
                    queue.append(again)
        time.sleep(1)


# ── writing the tests ───────────────────────────────────────────────────────────────────────────────────────────────
def scope_rows(code: Path, sdir: Path) -> list:
    rows = [r for r in load(sdir / "board.json", {}).get("rows") or [] if r.get("criteria") and r.get("status") not in ("parked", "dropped")]
    only = load(sdir / increment.SCOPE, {}).get("rows")
    return [r for r in rows if only is None or r["key"] in only]


def propose(rows: list, size: int = GROUP) -> list:
    """Groups by area, filled up to `size` rows: small areas together, a large one cut."""
    areas, groups = {}, []
    for r in rows:
        areas.setdefault(reports.area_of(r), []).append(r["key"])
    for a, keys in areas.items():
        for i in range(0, len(keys), size):
            part = keys[i:i + size]
            if groups and len(groups[-1]["rows"]) + len(part) <= size:
                groups[-1]["rows"] += part
                groups[-1]["area"] += f", {a}"
            else:
                groups.append({"id": f"g{len(groups) + 1}", "area": a, "rows": list(part)})
    return groups


def plan_ok(plan: dict, keys: set) -> bool:
    got = [k for g in plan.get("groups") or [] for k in g.get("rows") or []]
    return (sorted(got) == sorted(keys) and all(re.fullmatch(r"[a-z0-9-]{1,20}", str(g.get("id"))) and g["rows"] for g in plan["groups"])
            and len({g["id"] for g in plan["groups"]}) == len(plan["groups"]))


def own_files(sprint: str, g: dict, files: list) -> tuple:
    """(the files a tester may add, the ones that are not its own)."""
    rows = "|".join(map(re.escape, g["rows"]))
    ok = re.compile(rf"tests/acceptance/{sprint}/({rows})\b[^/]*$|\.elixa/sprints/{sprint}/expected/{g['id']}\.json$|tests/support/{g['id']}\.ts$"
                    + (r"|tests/acceptance/regression/[^/]+$" if g.get("journeys") else ""))
    return [f for f in files if ok.match(f)], [f for f in files if not ok.match(f)]


def test_check(code: Path, sprint: str, rows: list) -> dict:
    """What a script can see in the new tests: a criterion with no test, a file that does not keep the proof."""
    acc, none, bare = code / "tests" / "acceptance" / sprint, [], []
    keeps = (code / proof.HELPER).is_file()
    for r in rows:
        files = [p for p in sorted(acc.glob("*")) if p.is_file() and titles.row_of(p.name) == r["key"]]
        s = "\n".join(p.read_text(errors="replace") for p in files)
        named = {int(n) for n in titles.CRITERION.findall(s)}          # AC-1, or test_AC_1_... in Python
        none += [f"{r['key']} AC-{i}" for i in range(1, len(r["criteria"]) + 1) if i not in named]
        bare += [str(p.relative_to(code)) for p in files if keeps and "support/proof" not in p.read_text(errors="replace")]
    return {"criteria_without_a_test": none, "tests_that_keep_no_proof": bare}


def write(code: Path, sprint: str, sdir: Path) -> dict:
    rows, started = scope_rows(code, sdir), datetime.now()
    if not rows:
        return {"ok": True, "summary": "no requirement needs a test"}
    proof.install(code, commit=True)
    size = int(build_run.profile(code).get("testerRows") or GROUP)
    if len(rows) <= size:
        alone(code, sdir, "blind", sprint)
        c = test_check(code, sprint, rows)
        return {"ok": not c["criteria_without_a_test"], "testers": 1, "left": c, "summary": f"{len(rows)} requirements, one tester; "
                f"{len(c['criteria_without_a_test'])} criteria without a test"}
    keys, plan_file = {r["key"] for r in rows}, sdir / "test-plan.json"
    plan_file.write_text(json.dumps({"groups": propose(rows, size), "journeys": [], "shared": ""}, indent=1) + "\n")
    alone(code, sdir, "testlead", sprint, "plan")
    if BROKEN:              # what stopped the lead (the allowance, a setting) would stop every tester too
        return {"ok": False, "summary": "no test was written: the lead could not work"}
    plan = load(plan_file, {})
    if not plan_ok(plan, keys):
        build_run.journal(code, "the testers' lead lost or doubled a requirement in its groups: the script's groups are used")
        plan = {**plan, "groups": propose(rows, size)}
    for g in plan["groups"]:
        g["journeys"] = [j for j in plan.get("journeys") or [] if j.get("group") == g["id"]]
    plan_file.write_text(json.dumps(plan, indent=1) + "\n")
    git(code, "add", "-f", str(plan_file.relative_to(code)), str((sdir / "board.json").relative_to(code)))
    git(code, "commit", "-qm", f"{sprint}: the testers' groups")
    base = git(code, "rev-parse", "HEAD").stdout.strip()
    build_run.ensure_merge_rule(code)
    left, dropped = [], []

    def start(w: str, g: dict):
        wt = build_run.prepare_tree(code, w, f"tests-{g['id']}", base)
        dep = code / "tests" / "node_modules"
        if dep.is_dir() and not (wt / "tests" / "node_modules").exists():
            (wt / "tests" / "node_modules").symlink_to(dep.resolve())
        build_run.journal(code, f"tester {w} writes group {g['id']} ({g['area']}, {len(g['rows'])} requirements)")
        return session(["blind", sprint], wt, sdir / "sessions" / f"crew-tester-{g['id']}.log", {"TEST_GROUP": g["id"]})

    def done(w: str, g: dict):
        wt = build_run.tree_of(code, w)
        changed = [f for f in git(wt, "diff", "--name-only", "--diff-filter=AM", base, "HEAD").stdout.splitlines()]
        mine, others = own_files(sprint, g, changed)
        others = [f for f in others if not f.endswith("node_modules")]
        dropped.extend(others)
        if not any(f.startswith("tests/acceptance/") for f in mine):
            if not g.get("again"):
                return {**g, "again": True}
            left.append(f"group {g['id']} ({', '.join(g['rows'])}): its tester wrote no test")
            return None
        before = git(code, "rev-parse", "HEAD").stdout.strip()
        git(code, "checkout", f"story/tests-{g['id']}", "--", *mine)
        git(code, "commit", "-qm", f"{sprint}: acceptance tests, {g['area']} (blind)", "--", *mine)
        run_session.record_blind(code, sprint, before, started, sdir / "sessions" / f"crew-tester-{g['id']}.log")
        build_run.journal(code, f"group {g['id']} is in ({len(mine)} files" + (f"; left out, not its own: {', '.join(others[:5])}" if others else "") + ")")
        return None
    n = min(int(build_run.profile(code).get("helpers") or 3), len(plan["groups"]))
    crew(plan["groups"], n, start, done)
    # one list of expected results, as every later step reads it
    exp = load(sdir / "expected.json", [])
    box = exp if isinstance(exp, list) else exp.setdefault("expected", [])
    for f in sorted((sdir / "expected").glob("*.json")):
        got = load(f, [])
        box += got if isinstance(got, list) else next((v for v in got.values() if isinstance(v, list)), [])
    (sdir / "expected.json").write_text(json.dumps(exp, indent=1) + "\n")
    (sdir / "test-check.json").write_text(json.dumps(test_check(code, sprint, rows), indent=1) + "\n")
    alone(code, sdir, "testlead", sprint, "check")
    c = test_check(code, sprint, rows)
    return {"ok": not left and not c["criteria_without_a_test"], "testers": n, "groups": [g["id"] for g in plan["groups"]], "left": {**c, "groups": left},
            "not_taken": dropped, "summary": f"{len(rows)} requirements in {len(plan['groups'])} groups, {n} testers at once; "
            f"{len(c['criteria_without_a_test'])} criteria without a test"}


# ── fixing the failures ─────────────────────────────────────────────────────────────────────────────────────────────
def failures(code: Path) -> list:
    out = []
    for t in reports.newest_results(code)[0]:
        if t["status"] != "failed":
            continue
        k = reports.ROW.match(Path(t["file"]).name)
        out.append({"id": f"{Path(t['file']).name}::{t['title']}", "row": k[1] if k else None, "file": t["file"], "error": (t.get("error") or "")[:1500],
                    "failed_checks": [c for c in t.get("checks") or [] if not c["ok"]], "pictures": [str(p["path"]) for p in t["pictures"]]})
    return out


def fix(code: Path, sprint: str, sdir: Path) -> dict:
    dirty = [l for l in git(code, "status", "--porcelain", "--untracked-files=no").stdout.splitlines() if not l[3:].startswith(".elixa/")]
    if dirty:
        return {"ok": False, "summary": "the code folder has changes nobody committed: " + ", ".join(l[3:] for l in dirty[:5])}
    fails, known = failures(code), {r["key"] for r in load(sdir / "board.json", {}).get("rows") or []}
    if not fails:
        return {"ok": True, "summary": "nothing fails"}
    (sdir / "failures.json").write_text(json.dumps(fails, indent=1) + "\n")
    (sdir / "causes.json").unlink(missing_ok=True)
    alone(code, sdir, "causes", sprint)
    if BROKEN:
        return {"ok": False, "summary": f"{len(fails)} failures, none fixed: the lead could not work"}
    causes = [c for c in load(sdir / "causes.json", {}).get("causes") or [] if c.get("kind") in ("app", "test", "setup")]
    named = {t for c in causes for t in c.get("tests") or []}
    for f in fails:                         # a failure the lead passed over is still somebody's: its own story's
        if f["id"] not in named:            # (a key journey has no story: it stays open in the fix list until someone answers for it)
            causes.append({"id": f"X-{f['row'] or len(causes) + 1}", "kind": "app", "row": f["row"], "tests": [f["id"]], "cause": reports.plain_error(f["error"]), "do": "find the cause"})
    setup = [c for c in causes if c["kind"] == "setup"]     # nobody's story and no test: the session that runs the test does it
    left = []
    wrong = [c for c in causes if c["kind"] == "test"]
    if wrong:
        with open(sdir / "questioned-tests.md", "a") as fh:
            for c in wrong:
                fh.write(f"\n## {c.get('row')}: {', '.join(c['tests'])}\n\n{c.get('cause')}\n\nThe requirement: {c.get('requirement')}\n")
        (sdir / "verdicts.json").unlink(missing_ok=True)
        before = git(code, "rev-parse", "HEAD").stdout.strip()
        alone(code, sdir, "review", sprint)
        said = [v for v in load(sdir / "verdicts.json", {}).get("verdicts") or [] if isinstance(v, dict)]
        moved = {Path(f).name for f in git(code, "diff", "--name-only", before, "HEAD").stdout.splitlines()}
        for c in wrong:
            mine = [v for v in said if v.get("test") in c["tests"]]
            why = "; ".join(str(v.get("why") or "") for v in mine)[:300]
            if any(v.get("verdict") == "kept" for v in mine):
                # the requirement stands behind the test, so it is the app that must change: its story's worker gets it in this cycle
                c.update(kind="app", tester=why, do=f"The tester judged this test against the requirement and it is right: {why}. Make the app meet it.")
            elif {t.split("::")[0] for t in c["tests"]} <= moved:
                c.update(state="changed", note=why or "the tester put the test right")
            else:
                c.update(state="open", note=("the tester's correction did not go in: " + why) if mine else "the tester gave no verdict: read the last lines of .elixa/test-changes.md")
        wrong = [c for c in wrong if c["kind"] == "test"]
    todo = {}
    for c in causes:
        if c["kind"] == "app" and c.get("row") in known:
            todo.setdefault(c["row"], []).append(c)     # one worker per story: two on one story would undo each other
        elif c["kind"] == "app":
            left.append(f"{c['id']}: {c.get('cause')} (no story of this build owns it)")
    build_run.ensure_merge_rule(code)
    st = {"stories": {k: {"status": build_run.WAITING, "tries": 0, "area": "", "helper": None} for k in todo}, "merges": [], "helpers": {}, "order": list(todo)}

    def start(w: str, key: str):
        wt = build_run.prepare_tree(code, w, key, build_run.main_branch(code))
        v = st["stories"][key]
        brief = wt / ".elixa" / "build" / "previous-try.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text(f"# What the lead found for {key}: fix this, and only this\n" + "".join(
            f"\n## {c['id']}: {c.get('cause')}\n\nWhere: {', '.join(c.get('where') or []) or 'to be found'}\n\nDo: {c.get('do')}\n\nTests that fail by it:\n"
            + "".join(f"- {t}\n" for t in c["tests"]) for c in todo[key]) + (f"\n# Why your last fix did not go in\n\n{v['why']}\n" if v.get("why") else ""))
        v.update(helper=w, tries=v["tries"] + 1, merges_seen=len(st["merges"]))
        build_run.journal(code, f"worker {w} fixes {key} ({', '.join(c['id'] for c in todo[key])})")
        return session(["fix", key, sprint], wt, sdir / "sessions" / f"crew-fix-{key}-{v['tries']}.log")

    def done(w: str, key: str):
        v, wt = st["stories"][key], build_run.tree_of(code, w)
        if git(wt, "rev-parse", "HEAD").stdout == git(code, "rev-parse", build_run.main_branch(code)).stdout or \
                not build_run.changed_files(wt, build_run.main_branch(code)):
            v["why"] = "the worker committed no change"
        elif build_run.merge_story(code, st, key) != build_run.WAITING:
            return None
        return key if v["tries"] < 2 else None
    n = min(int(build_run.profile(code).get("helpers") or 3), max(1, len(todo)))
    crew(list(todo), n, start, done)
    merged = [m["key"] for m in st["merges"]]
    left += [f"{k}: {v.get('why') or 'not merged'}" for k, v in st["stories"].items() if k not in merged]
    for c in causes:
        if c["kind"] == "app" and c.get("row") in st["stories"]:
            c.update({"state": "changed", "note": "fixed in the code"} if c["row"] in merged else {"state": "left", "note": st["stories"][c["row"]].get("why") or "the fix was not merged"})
        c.setdefault("state", "open")
    fix_list.add(sdir, causes)
    hold = fix_list.holding(sdir)
    return {"ok": not left and not hold, "hold": fix_list.refusal(sdir), "causes": causes, "setup": setup, "fixed": merged, "left": left, "summary": f"{len(fails)} failures, {len(causes)} causes; "
            f"{len(merged)} of {len(todo)} fixes are in" + (f", {len(wrong)} sent to the tester to judge" if wrong else "") + (f", {len(setup)} in the test setup" if setup else "") + (f"; left: {'; '.join(left)}" if left else "")}


def main(argv: list) -> int:
    if argv[:1] == ["start"] and argv[1:2] and argv[1] in ("write", "fix"):
        return detach.start(Path(__file__).resolve(), "crew", argv[1:])
    if argv[:1] == ["wait"]:
        return detach.wait(Path(__file__).resolve(), "crew", argv[1:], "sprints/*/crew-*.json")
    if not argv or argv[0] not in ("write", "fix") or len(argv) > 2:
        print(__doc__)
        return 2
    code, sprint = Path.cwd(), argv[1] if len(argv) > 1 else "BUILD"
    # a worker's worktree is another folder: it uses the main folder's own connection to Elixa, never a user-wide one
    server = run_session.codeloom_server(code) if (code / ".elixa" / "builder.json").is_file() else None
    if server and not os.environ.get("ELIXA_MCP_CONFIG"):
        fd, os.environ["ELIXA_MCP_CONFIG"] = tempfile.mkstemp(suffix=".mcp.json")
        with os.fdopen(fd, "w") as fh:
            json.dump({"mcpServers": {"codeloom": server}}, fh)
        atexit.register(lambda f=os.environ["ELIXA_MCP_CONFIG"]: Path(f).unlink(missing_ok=True))
    if sprint != "BUILD":
        print("This project was built in sprints: use /builder check tests. The crew works on a whole build (BUILD).")
        return 2
    sdir = code / ".elixa" / "sprints" / sprint
    t0 = time.time()
    rec = {"write": write, "fix": fix}[argv[0]](code, sprint, sdir)
    if BROKEN:
        rec = {**rec, "errors": BROKEN, "summary": rec["summary"] + "; " + "; ".join(BROKEN)}
    n = len(list(sdir.glob(f"crew-{argv[0]}-*.json"))) + 1
    rec = {"what": argv[0], "at": datetime.now().isoformat(timespec="seconds"), "minutes": round((time.time() - t0) / 60, 1), **rec}
    (sdir / f"crew-{argv[0]}-{n}.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(f"crew {argv[0]}: {rec['summary']} ({rec['minutes']} min)")
    if rec.get("hold"):
        print("\nYours to do before the next test (SKILL.md step 4: settings and stand-ins only, no app code, no test made easier).\n" + rec["hold"])
    return 0 if rec["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
