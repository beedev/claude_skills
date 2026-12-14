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
    if Path(".elixa/build/previous-try.md").exists():
        say("PREV")
    for n in spec.get("needs_files", []):          # what it needs must already be in main when it starts
        if not Path(n).exists():
            say("MISSING-NEED"); sys.exit(1)
    time.sleep(spec.get("sleep", 0.6))
    for f, text in spec.get("files", {}).items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_text(text)
    for f, text in spec.get("append", {}).items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a") as fh:
            fh.write(text)
    Path(".elixa/rows").mkdir(parents=True, exist_ok=True)
    Path(f".elixa/rows/{key}.json").write_text(json.dumps({"status": spec.get("status", "done"), "note": "stub"}))
    Path(".elixa/row.json").write_text(json.dumps({"key": key}))
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "commit", "-qm", f"{key}: stub"], check=True)
    say("end")
''')


def sh(cwd, *a):
    return subprocess.run(list(a), cwd=cwd, check=True, capture_output=True, text=True).stdout


def make_project(tmp, stories, profile=None):
    code, planning = tmp / "code", tmp / "planning"
    (planning / "docs/deliverables").mkdir(parents=True)
    (planning / "docs/deliverables/build-waves.json").write_text(json.dumps({"stories": stories, "waves": [],
                                                                              "longest_chain": []}))
    (code / ".elixa").mkdir(parents=True)
    (code / ".elixa/builder.json").write_text(json.dumps({"planningRoot": str(planning), **(profile or {})}))
    (code / ".elixa/row.json").write_text("{}")
    (code / "shared.txt").write_text("line one\n")
    (code / "api").mkdir()
    (code / "api/openapi.yaml").write_text("openapi: 3.1.0\n")
    (code / "docs/changes").mkdir(parents=True)
    (code / "docs/changes/CHANGES-today.md").write_text("# Changes\n")
    (code / "db/migration").mkdir(parents=True)
    (code / "db/migration/V1.1__start.sql").write_text("select 1;\n")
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
    log = tmp / "events.log"
    events = [l.split() for l in log.read_text().splitlines()] if log.exists() else []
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


PACK = textwrap.dedent('''
    import argparse, json
    from pathlib import Path
    ap = argparse.ArgumentParser(); ap.add_argument("--code"); ap.add_argument("--pack"); ap.add_argument("--json")
    a = ap.parse_args()
    ok = (Path(a.code) / "src" / "dto").is_dir()
    Path(a.json).write_text(json.dumps({"counts": {}, "results": [{"id": "skeleton", "rule": "a dto package folder",
        "status": "PASS" if ok else "FAIL", "findings": [] if ok else ["src:1 no dto/ package folder"]}]}))
''')


def with_pack(code):
    planning = Path(json.loads((code / ".elixa/builder.json").read_text())["planningRoot"])
    (planning / "inputs/standards/checks").mkdir(parents=True)
    (planning / "inputs/standards/checks/run.py").write_text(PACK)
    (code / "src/dto").mkdir(parents=True)            # an empty folder: on disk, never in git
    return planning


def test_the_gate_judges_the_committed_code_not_the_disk(tmp_path):
    """CRM rerun 6: sprint zero's empty dto/ folder passed the gate on disk while the committed code broke the rule."""
    code = make_project(tmp_path, [])
    planning = with_pack(code)
    gate = [sys.executable, str(SCRIPTS / "standards_gate.py"), "--code", str(code), "--planning", str(planning)]
    assert subprocess.run(gate, capture_output=True, text=True).returncode == 0           # the disk has the folder
    r = subprocess.run(gate + ["--committed"], capture_output=True, text=True)
    assert r.returncode == 1 and "BREACH skeleton" in r.stdout                           # git does not
    (code / "src/dto/package-info.java").write_text("/** DTOs generated from the API definition. */\npackage dto;\n")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "dto package")
    assert subprocess.run(gate + ["--committed"], capture_output=True, text=True).returncode == 0


def test_a_foundation_that_fails_as_committed_stops_the_build_before_any_helper(tmp_path):
    stories = [{"id": "A", "needs": [], "area": "X"}]
    code = make_project(tmp_path, stories)
    with_pack(code)
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}}}, helpers=1)
    assert r.returncode == 5 and "FOUNDATION FAILS" in r.stdout
    assert ev == [] and st["stories"]["A"]["status"] == "waiting"                    # no helper started
    assert "fails the standards gate as committed" in (code / ".elixa/build/lead-journal.md").read_text()


def test_wait_reports_the_conductors_own_exit(tmp_path):
    """The skill sees the build only through `wait`: it must pass on the conductor's exit (5 here), not a count."""
    code = make_project(tmp_path, [{"id": "A", "needs": [], "area": "X"}])
    with_pack(code)
    sys.path.insert(0, str(SCRIPTS))
    import build_run
    cwd = os.getcwd()
    try:
        os.chdir(code)
        build_run.plan(code, rows=[{"key": "A", "ready": True, "status": "todo"}])
    finally:
        os.chdir(cwd)
    assert subprocess.run([sys.executable, str(CONDUCTOR), "start"], cwd=code).returncode == 0
    w = subprocess.run([sys.executable, str(CONDUCTOR), "wait"], cwd=code, capture_output=True, text=True, timeout=120)
    assert w.returncode == 5 and "FOUNDATION FAILS" in w.stdout


def test_retry_puts_a_parked_story_and_the_stories_waiting_on_it_back_in_the_queue(tmp_path):
    code = make_project(tmp_path, [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": ["A"], "area": "X"}])
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}, "status": "parked"}, "B": {"files": {"b.txt": "b"}}},
                      helpers=1)
    assert st["stories"]["A"]["status"] == "parked" and st["stories"]["B"]["status"] == "parked"
    assert subprocess.run([sys.executable, str(CONDUCTOR), "retry", "A"], cwd=code).returncode == 2   # no reason
    assert subprocess.run([sys.executable, str(CONDUCTOR), "retry", "A", "--why", "the seed is fixed in main"],
                          cwd=code).returncode == 0
    st = json.loads((code / ".elixa/build/state.json").read_text())
    assert st["stories"]["A"]["status"] == "waiting" and st["stories"]["B"]["status"] == "waiting"
    journal = (code / ".elixa/build/lead-journal.md").read_text()
    assert "A back to the queue by the build session (try 2 of 4): the seed is fixed in main" in journal
    assert "its cause is fixed" not in journal


def test_export_ignore_cannot_hide_a_file_from_the_committed_gate(tmp_path):
    code = make_project(tmp_path, [])
    planning = with_pack(code)
    (code / "src/dto/package-info.java").write_text("package dto;\n")
    (code / ".gitattributes").write_text("src/dto/** export-ignore\n")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "dto, hidden from git archive")
    gate = [sys.executable, str(SCRIPTS / "standards_gate.py"), "--code", str(code), "--planning", str(planning),
            "--committed"]
    assert subprocess.run(gate, capture_output=True, text=True).returncode == 0


def test_plan_again_on_resume_keeps_the_merged_stories(tmp_path):
    code = make_project(tmp_path, [{"id": "A", "needs": [], "area": "X"}])
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}}}, helpers=1)
    assert st["stories"]["A"]["status"] == "merged"
    board = code / ".elixa/sprints/BUILD/board.json"
    board.parent.mkdir(parents=True, exist_ok=True)
    board.write_text(json.dumps({"rows": [{"key": "A", "ready": True, "status": "todo"}]}))   # the start's snapshot
    assert subprocess.run([sys.executable, str(CONDUCTOR), "plan"], cwd=code).returncode == 0
    assert json.loads((code / ".elixa/build/state.json").read_text())["stories"]["A"]["status"] == "merged"


# ── CRM rerun 6 fixes (14 Dec) ──────────────────────────────────────────────────────────────────────────────────────
def test_retry_never_resets_the_builds_try_limit(tmp_path):
    """DR-024 went round seven times: retry set its tries to 0 every time."""
    code = make_project(tmp_path, [{"id": "A", "needs": [], "area": "X"}], {"maxTries": 2})
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}, "status": "parked"}}, helpers=1)
    assert st["stories"]["A"]["attempts"] == 1
    assert subprocess.run([sys.executable, str(CONDUCTOR), "retry", "A", "--why", "x"], cwd=code).returncode == 0
    st = json.loads((code / ".elixa/build/state.json").read_text())
    st["stories"]["A"].update(status="parked", attempts=2)
    (code / ".elixa/build/state.json").write_text(json.dumps(st))
    r = subprocess.run([sys.executable, str(CONDUCTOR), "retry", "A", "--why", "again"], cwd=code,
                       capture_output=True, text=True)
    assert r.returncode == 2 and "needs a person" in r.stdout
    assert json.loads((code / ".elixa/build/state.json").read_text())["stories"]["A"]["status"] == "parked"


FAILING_UNIT = ('echo "[ERROR] Tests run: 9, Failures: 1, Errors: 0"; '
                'echo "[ERROR]   ActivityCatalogTest.listStartsWithSeven:41 expected: <7> but was: <9>"; '
                'echo "OpenJDK 64-Bit Server VM warning: Sharing is only supported for boot loader classes"; exit 1')


def test_a_unit_test_failure_names_the_failing_test_and_the_helper_reads_it(tmp_path):
    """The reason was always the JVM warning, the output's last line; the retry learned nothing."""
    code = make_project(tmp_path, [{"id": "A", "needs": [], "area": "X"}], {"unitTest": FAILING_UNIT})
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}}}, helpers=1)
    why = st["stories"]["A"]["why"]
    reason = why.split("exit 1): ", 1)[1]                            # after the command line itself
    assert st["stories"]["A"]["status"] == "flagged"
    assert "ActivityCatalogTest.listStartsWithSeven" in reason and "OpenJDK" not in reason
    assert "full output .elixa/build/checks/" in why
    assert [e[1] for e in ev if e[2] == "A"].count("PREV") == 1     # the second try was told why the first failed
    prev = (code / ".elixa-worktrees/h1/.elixa/build/previous-try.md")
    assert prev.exists() and "listStartsWithSeven" in prev.read_text()


def test_two_stories_writing_the_days_change_log_both_merge_without_a_rebuild(tmp_path):
    """43% of first merge attempts conflicted, mostly on the shared change log."""
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": [], "area": "Y"}]
    spec = {"A": {"files": {"src/a.txt": "a"}, "append": {"docs/changes/CHANGES-today.md": "- A did a\n"},
                  "sleep": 0.3},
            "B": {"files": {"src/b.txt": "b"}, "append": {"docs/changes/CHANGES-today.md": "- B did b\n"},
                  "sleep": 1.2}}
    code = make_project(tmp_path, stories)
    r, st, ev = build(tmp_path, code, spec)
    assert st["stories"]["A"]["status"] == st["stories"]["B"]["status"] == "merged"
    assert st["stories"]["B"]["tries"] == 1                         # no conflict, no rebuild
    log = (code / "docs/changes/CHANGES-today.md").read_text()
    assert "- A did a" in log and "- B did b" in log
    assert ".gitattributes" not in sh(code, "git", "ls-files")      # the rule lives in .git/info, not the repo


def test_a_story_behind_a_story_behind_a_parked_one_is_parked_too(tmp_path):
    """blocked() looked one level deep: DR-021 and DR-022 kept waiting behind DR-020."""
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": ["A"], "area": "X"},
               {"id": "C", "needs": ["B"], "area": "X"}]
    code = make_project(tmp_path, stories)
    r, st, ev = build(tmp_path, code, {"A": {"status": "parked"}, "B": {}, "C": {}}, helpers=1)
    assert {k: v["status"] for k, v in st["stories"].items()} == {"A": "parked", "B": "parked", "C": "parked"}
    assert r.returncode == 0


def test_two_stories_adding_the_same_migration_version_both_land_in_order(tmp_path):
    """Built from the same main, A and B each add V1.2; Flyway refuses a version below one already applied."""
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": [], "area": "Y"}]
    spec = {"A": {"files": {"db/migration/V1.2__activities.sql": "select 2;\n"}, "sleep": 0.3},
            "B": {"files": {"db/migration/V1.2__contacts.sql": "select 3;\n"}, "sleep": 1.2}}
    code = make_project(tmp_path, stories)
    r, st, ev = build(tmp_path, code, spec)
    assert st["stories"]["A"]["status"] == st["stories"]["B"]["status"] == "merged"
    names = sorted(p.name for p in (code / "db/migration").iterdir())
    assert names == ["V1.1__start.sql", "V1.2__activities.sql", "V1.3__contacts.sql"]
    assert "migration renumbered" in (code / ".elixa/build/lead-journal.md").read_text()


def test_a_broken_test_stack_stops_the_build_before_any_helper(tmp_path):
    """The stack's faults surfaced only at the final full test, two of its three rounds lost."""
    stories = [{"id": "A", "needs": [], "area": "X"}]
    code = make_project(tmp_path, stories, {"sprintTest": {"start": "true"},
                                            "stackSmoke": "echo upload failed: file store unavailable; exit 1"})
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}}}, helpers=1)
    assert r.returncode == 6 and "TEST STACK FAILS" in r.stdout and "file store unavailable" in r.stdout
    assert ev == [] and st["stories"]["A"]["status"] == "waiting"


def test_a_working_test_stack_is_checked_once_and_the_build_goes_on(tmp_path):
    stories = [{"id": "A", "needs": [], "area": "X"}]
    code = make_project(tmp_path, stories, {"sprintTest": {"start": "true"}, "stackSmoke": "true"})
    r, st, ev = build(tmp_path, code, {"A": {"files": {"a.txt": "a"}}}, helpers=1)
    assert r.returncode == 0 and st["stories"]["A"]["status"] == "merged" and st.get("stack_ok")


N2 = {"answers": [{"id": "N2", "question": "How the code reaches the models", "status": "answered", "locked": True,
                   "value": "an LLM gateway in the application, speaking the OpenAI-compatible API",
                   "check": "every model call goes through the gateway module"}]}


def test_the_gate_fails_an_ai_client_that_breaks_locked_answer_n2(tmp_path):
    """CRM's AiProviderClient posted its own request shape to a bare address; nothing ran N2's check."""
    code = make_project(tmp_path, [])
    planning = Path(json.loads((code / ".elixa/builder.json").read_text())["planningRoot"])
    (planning / ".elixa").mkdir(parents=True, exist_ok=True)
    (planning / ".elixa/architecture.json").write_text(json.dumps(N2))
    src = code / "src/aigateway"
    src.mkdir(parents=True)
    (src / "AiProviderClient.java").write_text("class AiProviderClient { void ask() { http.post(url, body); } }\n")
    (code / ".env.example").write_text("AI_PROVIDER_URL=\n")
    gate = [sys.executable, str(SCRIPTS / "standards_gate.py"), "--code", str(code), "--planning", str(planning)]
    r = subprocess.run(gate, capture_output=True, text=True)
    assert r.returncode == 1 and "BREACH arch-N2" in r.stdout and "chat/completions" in r.stdout
    assert "src/aigateway/AiProviderClient.java" in r.stdout
    (src / "AiProviderClient.java").write_text(
        'class AiProviderClient { void ask() { http.post(baseUrl + "/chat/completions", body); } }\n')
    (code / ".env.example").write_text("AI_BASE_URL=\nOPENAI_API_KEY=\nAI_CARD_READ_MODEL=\n")
    r = subprocess.run(gate, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


# ── outside services: an enabler is wired by its first story and never becomes a gate (design section 4) ─────────
OPENAI = {"name": "OpenAI", "kind": "enabler", "keyEnv": ["AI_API_KEY"], "home": ["src/seam/*"],
          "markers": ["api.openai.com"], "degradedCheck": "true"}
# the stack starts only when no merged code demands the key, or the key is there: a demand is what makes it a gate
NEEDS_KEY_START = 'test ! -f src/requires_key || test -n "$AI_API_KEY"'


def test_a_story_that_makes_the_app_need_an_enablers_key_is_undone_and_flagged(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "set-for-the-test")
    stories = [{"id": "W", "needs": [], "area": "X", "wires": ["OpenAI"]}]
    code = make_project(tmp_path, stories, {"sprintTest": {"start": NEEDS_KEY_START}, "services": [OPENAI]})
    r, st, ev = build(tmp_path, code, {"W": {"files": {"src/seam/client.txt": "api.openai.com",
                                                       "src/requires_key": "the app refuses to start without it"}}},
                      helpers=1)
    w = st["stories"]["W"]
    assert w["status"] == "flagged" and "does not stay up" in w["why"] and "become a gate" in w["why"], w
    assert [e[1] for e in ev].count("start") == 2                        # built again once, then flagged
    assert not (code / "src/requires_key").exists()                      # main is back to before the merge
    assert "W: stub" not in sh(code, "git", "log", "--format=%s", "main")


def test_a_story_that_wires_an_enabler_that_degrades_merges_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "set-for-the-test")
    stories = [{"id": "W", "needs": [], "area": "X", "wires": ["OpenAI"]}]
    code = make_project(tmp_path, stories, {"sprintTest": {"start": NEEDS_KEY_START}, "services": [OPENAI]})
    r, st, ev = build(tmp_path, code, {"W": {"files": {"src/seam/client.txt": "api.openai.com"}}}, helpers=1)
    assert r.returncode == 0 and st["stories"]["W"]["status"] == "merged", r.stdout
    assert "the app stays up with the key empty" in (code / ".elixa/build/lead-journal.md").read_text()
    rec = json.loads((code / ".elixa/build/services.json").read_text())
    assert rec["degraded"]["ok"] is True and rec["degraded"]["blanked"] == ["AI_API_KEY"]


def test_an_empty_key_is_said_before_its_story_starts_never_a_stop(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_API_KEY", raising=False)
    stories = [{"id": "W", "needs": [], "area": "X", "wires": ["OpenAI"]}]
    code = make_project(tmp_path, stories, {"sprintTest": {"start": "true"}, "services": [OPENAI]})
    r, st, ev = build(tmp_path, code, {"W": {"files": {"src/seam/client.txt": "api.openai.com"}}}, helpers=1)
    assert st["stories"]["W"]["status"] == "merged", st["stories"]["W"]
    assert "W wires OpenAI now, and AI_API_KEY is empty: built against the stand-in" in \
        (code / ".elixa/build/lead-journal.md").read_text()


def test_a_second_client_for_an_enabler_goes_to_the_lead(tmp_path):
    stories = [{"id": "A", "needs": [], "area": "X"}]
    code = make_project(tmp_path, stories, {"services": [OPENAI]})
    r, st, ev = build(tmp_path, code, {"A": {"files": {"src/feature/own_client.txt": "post https://api.openai.com/v1"},
                                             "lead": "park"}}, helpers=1)
    assert any(e[1] == "lead" for e in ev)
    assert "a second client for OpenAI outside its seam (src/seam/*): src/feature/own_client.txt" in \
        (code / ".elixa/build/lead-journal.md").read_text()
