"""Scenario test of the Cowork build conductor (build_run.py): a real git repository, real worktrees, rebases and
merges; only the model is a stand-in (a helper that writes its story's file and commits, a lead that writes a
verdict). Run: python3 -m pytest tests/test_build_run.py"""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CONDUCTOR = SCRIPTS / "build_run.py"

STUB = textwrap.dedent('''
    import json, os, subprocess, sys, time
    from pathlib import Path
    mode, key = sys.argv[1], sys.argv[2]
    spec = json.loads(os.environ["STUB_SPEC"]).get(key, {})
    log = Path(os.environ["STUB_LOG"])
    def say(w): open(log, "a").write(f"{time.time():.3f} {w} {key}\\n")
    if mode == "lead":
        d = Path(".elixa/build/decisions"); d.mkdir(parents=True, exist_ok=True)
        (d / f"{key}.json").write_text(json.dumps({"verdict": spec.get("lead", "merge"), "why": "stand-in lead"}))
        say("lead"); sys.exit(0)
    say("start")
    for n in spec.get("needs_files", []):          # what it needs must already be in main when it starts
        if not Path(n).exists():
            say("MISSING-NEED"); sys.exit(1)
    time.sleep(spec.get("sleep", 0.6))
    for f, text in spec.get("files", {}).items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_text(text)
    Path(".elixa/rows").mkdir(parents=True, exist_ok=True)
    Path(f".elixa/rows/{key}.json").write_text(json.dumps({"status": spec.get("status", "done"), "note": "stub"}))
    Path(".elixa/row.json").write_text(json.dumps({"key": key}))
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "commit", "-qm", f"{key}: stub"], check=True)
    say("end")
''')


def sh(cwd, *a):
    return subprocess.run(list(a), cwd=cwd, check=True, capture_output=True, text=True).stdout


def make_project(tmp, stories):
    code, planning = tmp / "code", tmp / "planning"
    (planning / "docs/deliverables").mkdir(parents=True)
    (planning / "docs/deliverables/build-waves.json").write_text(json.dumps({"stories": stories, "waves": [],
                                                                              "longest_chain": []}))
    (code / ".elixa").mkdir(parents=True)
    (code / ".elixa/builder.json").write_text(json.dumps({"planningRoot": str(planning)}))
    (code / ".elixa/row.json").write_text("{}")
    (code / "shared.txt").write_text("line one\n")
    (code / "api").mkdir()
    (code / "api/openapi.yaml").write_text("openapi: 3.1.0\n")
    sh(code, "git", "init", "-qb", "main")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "start")
    return code


def build(tmp, code, spec, helpers=2):
    stub = tmp / "stub.py"
    stub.write_text(STUB)
    env = dict(os.environ, BUILDER_HELPER_CMD=f"{sys.executable} {stub}", STUB_SPEC=json.dumps(spec),
               STUB_LOG=str(tmp / "events.log"), BUILDER_TICK="0.2",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    rows = [{"key": k, "ready": True, "status": "todo"} for k in spec]
    sys.path.insert(0, str(SCRIPTS))
    import build_run
    cwd = os.getcwd()
    try:
        os.chdir(code)
        build_run.plan(code, rows=rows)
    finally:
        os.chdir(cwd)
    r = subprocess.run([sys.executable, str(CONDUCTOR), "run", "--helpers", str(helpers)], cwd=code, env=env,
                       capture_output=True, text=True, timeout=120)
    events = [l.split() for l in (tmp / "events.log").read_text().splitlines()]
    return r, json.loads((code / ".elixa/build/state.json").read_text()), events


STORIES = [
    {"id": "A", "needs": [], "area": "EP-1"},
    {"id": "B", "needs": [], "area": "EP-2"},
    {"id": "C", "needs": ["A"], "area": "EP-1"},
    {"id": "D", "needs": ["A", "B"], "area": "EP-2"},
    {"id": "L", "needs": [], "area": "EP-9", "outside": True},       # the enterprise sign-in: last
]
SPEC = {"A": {"files": {"src/a.txt": "a"}}, "B": {"files": {"src/b.txt": "b"}},
        "C": {"files": {"src/c.txt": "c"}, "needs_files": ["src/a.txt"]},
        "D": {"files": {"src/d.txt": "d"}, "needs_files": ["src/a.txt", "src/b.txt"]},
        "L": {"files": {"src/login.txt": "real"}}}


def test_stories_build_at_the_same_time_needs_first_and_the_outside_story_last(tmp_path):
    code = make_project(tmp_path, STORIES)
    r, st, ev = build(tmp_path, code, SPEC)
    assert r.returncode == 0, r.stdout + r.stderr
    assert {k: v["status"] for k, v in st["stories"].items()} == {k: "merged" for k in "ABCDL"}
    assert not any(e[1] == "MISSING-NEED" for e in ev)                 # every need was in main when it started
    starts = {e[2]: float(e[0]) for e in ev if e[1] == "start"}
    ends = {e[2]: float(e[0]) for e in ev if e[1] == "end"}
    assert starts["B"] < ends["A"] and starts["A"] < ends["B"]          # A and B ran at the same time
    assert starts["L"] > max(ends[k] for k in "ABCD")                   # the outside story after every other
    log = sh(code, "git", "log", "--format=%s", "main")
    assert all(f"{k}: stub" in log for k in "ABCDL")                    # one commit per story, kept on main
    assert sorted(p.name for p in (code / "src").iterdir()) == ["a.txt", "b.txt", "c.txt", "d.txt", "login.txt"]
    assert not sh(code, "git", "status", "--porcelain", "--untracked-files=no").strip()


def test_a_conflict_is_built_again_from_the_new_main(tmp_path):
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": [], "area": "Y"}]
    spec = {"A": {"files": {"shared.txt": "from A\n"}, "sleep": 0.3},
            "B": {"files": {"shared.txt": "from B\n"}, "sleep": 1.2}}      # B started before A merged: conflicts
    code = make_project(tmp_path, stories)
    r, st, ev = build(tmp_path, code, spec)
    assert st["stories"]["A"]["status"] == "merged"
    assert st["stories"]["B"]["status"] == "merged" and st["stories"]["B"]["tries"] == 2
    assert [e[2] for e in ev if e[1] == "start"].count("B") == 2
    journal = (code / ".elixa/build/lead-journal.md").read_text()
    assert "B: conflicts with the new main; built again from it" in journal


def test_a_contract_change_goes_to_the_lead_and_its_verdict_is_applied(tmp_path):
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": [], "area": "Y"}]
    spec = {"A": {"files": {"api/openapi.yaml": "openapi: 3.1.0\npaths: {}\n"}, "lead": "park"},
            "B": {"files": {"src/b.txt": "b"}}}
    code = make_project(tmp_path, stories)
    r, st, ev = build(tmp_path, code, spec)
    assert st["stories"]["A"]["status"] == "parked" and "stand-in lead" in st["stories"]["A"]["why"]
    assert st["stories"]["B"]["status"] == "merged"
    assert "openapi" not in sh(code, "git", "diff", "HEAD~1", "--name-only")   # the contract change never landed
    assert any(e[1] == "lead" and e[2] == "A" for e in ev)


def test_resume_puts_a_story_with_no_live_helper_back_in_the_queue(tmp_path):
    code = make_project(tmp_path, STORIES)
    sys.path.insert(0, str(SCRIPTS))
    import build_run
    st = build_run.plan(code, rows=[{"key": k, "ready": True} for k in SPEC])
    st["stories"]["A"].update(status="building", helper="h1", tries=1)
    st["helpers"] = {"h1": {"story": "A", "pid": 999999}}
    build_run.save(code, st)
    build_run.recover(code, st)
    assert st["stories"]["A"]["status"] == "waiting" and st["helpers"] == {}


def test_a_stuck_helper_is_stopped_and_its_story_built_again(tmp_path, monkeypatch):
    stories = [{"id": "A", "needs": [], "area": "X"}]
    spec = {"A": {"files": {"src/a.txt": "a"}, "sleep": 30}}       # never finishes inside the limit
    code = make_project(tmp_path, stories)
    monkeypatch.setenv("BUILDER_STORY_MINUTES", "0.02")             # about one second
    r, st, ev = build(tmp_path, code, spec, helpers=1)
    journal = (code / ".elixa/build/lead-journal.md").read_text()
    assert "stopped as stuck" in journal
    assert st["stories"]["A"]["status"] == "flagged" and st["stories"]["A"]["tries"] == 2
    assert r.returncode == 1 and "NEEDS A PERSON A" in r.stdout
