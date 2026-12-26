"""Scenario tests of a second increment on a code folder whose whole build has finished, and of the real-AI tests
(Bharath approved both fixes on 15 Dec 2026; the decision agent's corrections are the spec).

Where a person starts: a code folder whose Cowork build finished (every story merged or parked, the end check
passed, three rounds spent), and a planner that added one story to the build waves. The real scripts run in a real git
repository: process_check.py start, run_session.py blind, build_run.py plan and run, sprint_test.py, process_check.py
end. Stand-ins only for what is outside the machine or costs money: Elixa (a stdio MCP server that answers the board
from a file), the model (a `claude` on PATH that answers the Context7 probe and plays the blind tester; the helper
through BUILDER_HELPER_CMD, as tests/test_build_run.py does), and the project's test commands (shell lines that
record what they were given). Run: python3 -m pytest tests/test_increment.py"""
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parents[1] / "planner" / "scripts"))      # elixa_compat: the tools Elixa must offer

# ── stand-ins ───────────────────────────────────────────────────────────────────────────────────────────────────────
ELIXA = textwrap.dedent('''
    # Elixa's MCP tools, as far as the builder's scripts call them: the board from a file the test controls
    import json, os, sys
    def board():
        return json.loads(open(os.environ["STUB_BOARD"]).read())
    def answer(i, result):
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": i, "result": result}) + "\\n"); sys.stdout.flush()
    for line in sys.stdin:
        m = json.loads(line)
        if "id" not in m:
            continue
        if m["method"] == "initialize":
            answer(m["id"], {"protocolVersion": "2025-03-26", "capabilities": {}, "serverInfo": {"name": "stub"}})
        elif m["method"] == "tools/list":
            answer(m["id"], {"tools": [{"name": t} for t in json.loads(os.environ["STUB_TOOLS"])]})
        elif m["method"] == "tools/call":
            name, args = m["params"]["name"], m["params"].get("arguments") or {}
            with open(os.environ["STUB_CALLS"], "a") as fh:
                fh.write(name + " " + json.dumps(args.get("keys") or []) + "\\n")
            if name == "codeloom_contract":
                out = {"contract": 1, "version": "stub"}
            elif name == "codeloom_board_get":
                b = board()
                keys = args.get("keys")
                out = {"rows": [r for r in b["rows"] if not keys or r["key"] in keys], "retired_tests": []}
            elif name == "codeloom_builder_test_changes":
                out = {"changes": []}
            else:
                out = {"ok": True}
            answer(m["id"], {"content": [{"type": "text", "text": json.dumps(out)}]})
''')

CLAUDE = textwrap.dedent('''\
    #!/usr/bin/env python3
    # the model: answers the Context7 probe, plays the blind tester (only the rows in its scope, unless told to stray)
    import json, os, subprocess, sys
    from pathlib import Path
    args = sys.argv[1:]
    prompt = args[args.index("-p") + 1] if "-p" in args else ""
    if "--settings" in args:
        Path(os.environ["STUB_SETTINGS"]).write_text(Path(args[args.index("--settings") + 1]).read_text())
    if "Context7" in prompt:
        print("OK"); sys.exit(0)
    if "blind acceptance tester" in prompt:
        scope = json.loads(Path(".elixa/sprints/BUILD/blind-scope.json").read_text())["rows"]
        exp = []
        for k in scope:
            Path(f"tests/acceptance/BUILD/{k}.spec.ts").write_text(
                f"test('{k} AC-1 the new thing works', async () => {{ expect(1).toBe(1); }});\\n")
            exp.append({"row": k, "criterion": "AC-1", "given": "g", "when": "w", "expected": "e"})
        if os.environ.get("STUB_STRAY"):
            with open("tests/acceptance/BUILD/DR-001.spec.ts", "a") as fh:
                fh.write("// the tester touched an earlier row's test\\n")
        Path(".elixa/sprints/BUILD/expected.json").write_text(json.dumps(exp, indent=1))
        subprocess.run(["git", "add", "tests/acceptance", ".elixa/sprints/BUILD/expected.json"], check=True)
        subprocess.run(["git", "commit", "-qm", "BUILD: acceptance tests (blind)"], check=True)
    print(json.dumps({"type": "result", "result": "done"}))
''')

HELPER = textwrap.dedent('''
    import json, os, subprocess, sys
    from pathlib import Path
    mode, key = sys.argv[1], sys.argv[2]
    with open(os.environ["STUB_LOG"], "a") as fh:
        fh.write(f"{mode} {key}\\n")
    Path(f"src/{key}.txt").parent.mkdir(parents=True, exist_ok=True)
    Path(f"src/{key}.txt").write_text(key)
    Path(".elixa/rows").mkdir(parents=True, exist_ok=True)
    Path(f".elixa/rows/{key}.json").write_text(json.dumps({"key": key, "status": "done", "note": "stub"}))
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "commit", "-qm", f"{key}: stub"], check=True)
''')

OLD = ["DR-001", "DR-002", "DR-003"]          # the finished build: all merged; DR-003 parked on the board after its test
NEW = "DR-004"
ACCEPTANCE = 'printf "%s" "$RETIRED_GREP" > grep.txt; ls tests/acceptance/BUILD > ran.txt'


def sh(cwd, *a, env=None):
    return subprocess.run(list(a), cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


def board_rows(new_slice="SL-03", d_status="todo"):
    rows = [{"key": "DR-001", "status": "done", "ready": True, "slice": "SL-01", "evidence": [{"kind": "test"}]},
            {"key": "DR-002", "status": "done", "ready": True, "slice": "SL-01", "evidence": [{"kind": "test"}]},
            {"key": "DR-003", "status": "parked", "ready": True, "slice": "SL-02"},
            {"key": NEW, "status": d_status, "ready": True, "slice": new_slice,
             **({"evidence": [{"kind": "test"}]} if d_status == "done" else {})}]
    return [{**r, "refs": {"operations": ["op"]}} for r in rows]


def finished_project(tmp, stories=None, end_ok=True, with_end=True, new_slice="SL-03", profile=None):
    """A code folder whose build finished as CRM rerun 7's did, and a planner that added DR-004 to the waves."""
    code, planning = tmp / "code", tmp / "planning"
    (planning / "docs/deliverables").mkdir(parents=True)
    waves = [{"id": k, "wave": 1, "area": "EP-1", "needs": []} for k in OLD] + \
            [{"id": NEW, "wave": 2, "area": "EP-2", "needs": ["DR-001"]}]
    (planning / "docs/deliverables/build-waves.json").write_text(json.dumps({"stories": waves, "waves": [],
                                                                              "longest_chain": []}))
    (code / ".elixa").mkdir(parents=True)
    (code / ".elixa/builder.json").write_text(json.dumps({
        "elixaProjectId": "p-1", "planningRoot": str(planning), "environment": "persistent", "helpers": 1,
        "sprintTest": {"start": "true", "architecture": "true", "acceptance": ACCEPTANCE}, "criticalFlows": [],
        **(profile or {})}))
    (code / "src").mkdir()
    (code / "src/app.txt").write_text("the app\n")
    sh(code, "git", "init", "-qb", "main")
    sh(code, "git", "add", "-A")
    sh(code, "git", "commit", "-qm", "foundation")
    # the blind tester's commit of the first build
    acc = code / "tests/acceptance"
    (acc / "BUILD").mkdir(parents=True)
    (acc / "regression").mkdir()
    for k in OLD:
        (acc / "BUILD" / f"{k}.spec.ts").write_text(f"test('{k} AC-1 works', async () => {{ expect(1).toBe(1); }});\n")
    (acc / "regression/sign-in.spec.ts").write_text("test('key flow: sign in', async () => { expect(1).toBe(1); });\n")
    sdir = code / ".elixa/sprints/BUILD"
    sdir.mkdir(parents=True)
    (sdir / "expected.json").write_text(json.dumps([{"row": k, "criterion": "AC-1"} for k in OLD]))
    sh(code, "git", "add", "-A")
    sh(code, "git", "commit", "-qm", "BUILD: acceptance tests (blind)")
    blind = sh(code, "git", "rev-parse", "HEAD").strip()
    (sdir / "blind.json").write_text(json.dumps({"sprint": "BUILD", "sessions": [{"commits": [blind]}]}))
    for n in (1, 2, 3):
        (sdir / f"round-{n}.json").write_text(json.dumps({"sprint": "BUILD", "round": n, "ok": n == 3,
                                                          "scope": "full", "results": []}))
    (sdir / "board.json").write_text(json.dumps({"sprint": "BUILD", "rows": board_rows()[:3]}))
    (sdir / "process-start.json").write_text(json.dumps({"phase": "start", "ok": True, "checks": []}))
    if with_end:
        (sdir / "process-end.json").write_text(json.dumps({"phase": "end", "ok": end_ok, "checks": []}))
    (sdir / "deploy-1.json").write_text(json.dumps({"ok": True}))
    if with_end:
        os.utime(sdir / "deploy-1.json", (os.path.getmtime(sdir / "process-end.json") + 5,) * 2)
    sh(code, "git", "add", "-A")
    sh(code, "git", "commit", "-qm", "BUILD: the build's records")
    # the conductor's own files (never in git)
    b = code / ".elixa/build"
    for d in ("decisions", "helpers", "checks"):
        (b / d).mkdir(parents=True)
        (b / d / "x.log").write_text("old")
    st = stories or {k: {"wave": 1, "area": "EP-1", "needs": [], "status": "merged", "merged": "2026-12-14T23:00:00",
                         "tries": 1, "files": [f"src/{k}.txt"]} for k in OLD}
    (b / "state.json").write_text(json.dumps({"started": "2026-12-14T22:00:00", "order": OLD, "stories": st,
                                              "helpers": {}, "merges": [], "foundation_ok": "x", "stack_ok": "x"}))
    (b / "lead-journal.md").write_text("# Lead journal\n\n- the first build's events\n")
    (b / "run.pid").write_text("999999")
    (b / "run.exit").write_text("0")
    (b / "services.json").write_text(json.dumps({"services": []}))
    (code / ".git/info/exclude").write_text(".elixa/build/\n.elixa-worktrees/\n")
    board = tmp / "board.json"
    board.write_text(json.dumps({"rows": board_rows(new_slice)}))
    return code, board


def env_for(tmp, board, **extra):
    from elixa_compat import needs_here
    tools = sorted({t for n in needs_here() for t in n.get("tools", [])} | {"codeloom_contract"})
    (tmp / "elixa_stub.py").write_text(ELIXA)
    (tmp / "mcp.json").write_text(json.dumps({"mcpServers": {"codeloom": {"command": sys.executable,
                                                                          "args": [str(tmp / "elixa_stub.py")]}}}))
    bin_ = tmp / "bin"
    bin_.mkdir(exist_ok=True)
    (bin_ / "claude").write_text(f"#!{sys.executable}\n" + CLAUDE.split("\n", 1)[1])
    (bin_ / "claude").chmod(0o755)
    (tmp / "helper.py").write_text(HELPER)
    env = {k: v for k, v in os.environ.items() if k not in ("ELIXA_RUN_ID", "FOO_KEY")}
    env.update(ELIXA_MCP_CONFIG=str(tmp / "mcp.json"), STUB_BOARD=str(board), STUB_TOOLS=json.dumps(tools),
               STUB_CALLS=str(tmp / "calls.log"), STUB_SETTINGS=str(tmp / "settings.json"), STUB_LOG=str(tmp / "helpers.log"),
               PATH=f"{bin_}:{os.environ['PATH']}", ELIXA_SEND="off", ELIXA_RUN="off", BUILDER_TICK="0.2",
               BUILDER_HELPER_CMD=f"{sys.executable} {tmp / 'helper.py'}",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
               **extra)
    return env


def script(name, args, code, env, timeout=180):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=code, env=env, capture_output=True,
                          text=True, timeout=timeout)


def snapshot(code):
    return {p.name: p.read_bytes() for p in (code / "tests/acceptance/BUILD").glob("DR-00[123].*")} | \
           {"regression": (code / "tests/acceptance/regression/sign-in.spec.ts").read_bytes()}


# ── 1. the increment, end to end ────────────────────────────────────────────────────────────────────────────────────
def test_a_second_increment_builds_and_tests_only_the_new_story_beside_the_archived_build(tmp_path):
    code, board = finished_project(tmp_path)
    env = env_for(tmp_path, board)
    before = snapshot(code)
    old_rounds = {n: (code / f".elixa/sprints/BUILD/round-{n}.json").read_bytes() for n in (1, 2, 3)}

    r = script("process_check.py", ["start", "BUILD"], code, env)
    assert "archived as BUILD-1" in r.stdout, r.stdout + r.stderr
    # the old build, whole, in its archive; the new build starts empty beside it
    a = code / ".elixa/sprints/BUILD-1"
    assert {n: (a / f"round-{n}.json").read_bytes() for n in (1, 2, 3)} == old_rounds
    assert (a / "process-end.json").is_file() and (a / "expected.json").is_file() and (a / "blind.json").is_file()
    assert sorted(p.name for p in (code / ".elixa/build/BUILD-1").iterdir()) == \
        ["checks", "decisions", "helpers", "lead-journal.md", "run.exit", "run.pid", "state.json"]
    assert (code / ".elixa/build/services.json").is_file()                  # the app's, kept
    assert "BUILD-1" in (code / ".elixa/build/lead-journal.md").read_text().splitlines()[0]
    new = code / ".elixa/sprints/BUILD"
    assert not list(new.glob("round-*.json")) and not (new / "process-end.json").exists()
    assert [x["key"] for x in json.loads((new / "board.json").read_text())["rows"]] == OLD + [NEW]
    assert json.loads((new / "blind-scope.json").read_text())["rows"] == [NEW]
    assert not sh(code, "git", "status", "--porcelain", "--untracked-files=no").strip()    # the move is committed
    start = {c["item"]: c for c in json.loads((new / "process-start.json").read_text())["checks"]}
    assert start["deploy"]["ok"], start["deploy"]           # BUILD-1's approved version counts as the last one
    assert start["compat"]["ok"] and start["22"]["ok"]

    # the blind tester writes D's tests only; the earlier rows' files are denied to it and stay byte-identical
    r = script("run_session.py", ["blind", "BUILD"], code, env)
    assert r.returncode == 0, r.stdout + r.stderr
    deny = json.loads((tmp_path / "settings.json").read_text())["permissions"]["deny"]
    root = str(code.resolve())
    for f in ("tests/acceptance/BUILD/DR-001.spec.ts", "tests/acceptance/BUILD/DR-003.spec.ts",
              "tests/acceptance/regression/sign-in.spec.ts"):
        assert f"Edit(/{root}/{f})" in deny
    assert not any("DR-004" in d for d in deny)
    assert snapshot(code) == before
    assert (code / "tests/acceptance/BUILD/DR-004.spec.ts").is_file()
    assert [e["row"] for e in json.loads((new / "expected.json").read_text())] == [NEW]

    # plan: the archived stories keep their status as it was there; only the new one waits
    r = script("build_run.py", ["plan"], code, env)
    assert r.returncode == 0, r.stdout + r.stderr
    st = json.loads((code / ".elixa/build/state.json").read_text())
    assert {k: v["status"] for k, v in st["stories"].items()} == {"DR-001": "merged", "DR-002": "merged",
                                                                   "DR-003": "merged", NEW: "waiting"}
    assert st["stories"]["DR-001"]["merged"] == "2026-12-14T23:00:00" and st["increment"]["archive"] == "BUILD-1"

    # the run: a helper for DR-004 only
    r = script("build_run.py", ["run", "--helpers", "1"], code, env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "helpers.log").read_text().split("\n")[:-1] == [f"row {NEW}"]
    assert json.loads((code / ".elixa/build/state.json").read_text())["stories"][NEW]["status"] == "merged"

    # the full test: round 1 of the new build; the row the old build left parked is not run, and says so
    r = script("sprint_test.py", ["BUILD"], code, env)
    assert r.returncode == 0, r.stdout + r.stderr
    rnd = json.loads((new / "round-1.json").read_text())
    assert rnd["round"] == 1 and rnd["parked_before"] == ["DR-003"] and rnd["parked_note"] == "1 parked in BUILD-1, not run"
    grep = (code / "grep.txt").read_text()
    assert re.search(grep, "DR-003 AC-1 works") and not re.search(grep, "DR-001 AC-1 works") \
        and not re.search(grep, f"{NEW} AC-1 the new thing works")
    assert "1 parked in BUILD-1, not run: DR-003" in r.stdout

    # a fix to one of its tests brings the row back into the next round; a cause left as it is does not
    fixes, look = new / "fix-list.json", "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import increment; print(sorted(increment.parked_before(pathlib.Path('.'))))"
    for state, parked in (("left", "['DR-003']"), ("changed", "[]")):
        fixes.write_text(json.dumps({"items": [{"id": "1-C1", "cycle": 1, "state": state, "tests": ["DR-003.spec.ts::AC-1 works"]}]}))
        got = subprocess.run([sys.executable, "-c", look, str(SCRIPTS)], cwd=code, capture_output=True, text=True)
        assert got.stdout.strip() == parked, got.stdout + got.stderr
    fixes.unlink()
    for run, parked in (({"only": ["DR-001"]}, "['DR-003']"), ({"only": ["DR-003"]}, "[]")):      # it was tested by name: it stays tested
        (new / "full-run-1.json").write_text(json.dumps(run))
        got = subprocess.run([sys.executable, "-c", look, str(SCRIPTS)], cwd=code, capture_output=True, text=True)
        assert got.stdout.strip() == parked, got.stdout + got.stderr
    (new / "full-run-1.json").unlink()

    # the end check: the blind tester's checks pass, the archive commit is no unrecorded test change
    board.write_text(json.dumps({"rows": board_rows(d_status="done")}))
    r = script("process_check.py", ["end", "BUILD"], code, env)
    end = {c["item"]: c for c in json.loads((new / "process-end.json").read_text())["checks"]}
    assert end["9"]["ok"], end["9"]
    assert end["9t"]["ok"], end["9t"]
    assert end["9r"]["ok"] and end["9/14"]["ok"], (end["9r"], end["9/14"])


def test_a_tester_commit_that_touches_an_earlier_rows_test_is_reverted(tmp_path):
    """The harness denies it; the guard is the backstop when it happens anyway (Bash, a mistake)."""
    code, board = finished_project(tmp_path)
    env = env_for(tmp_path, board, STUB_STRAY="1")
    before = snapshot(code)
    script("process_check.py", ["start", "BUILD"], code, env)
    r = script("run_session.py", ["blind", "BUILD"], code, env)
    assert "changed tests outside its scope and was reverted" in r.stdout, r.stdout + r.stderr
    assert snapshot(code) == before
    assert "out of scope: tests/acceptance/BUILD/DR-001.spec.ts" in (code / ".elixa/test-changes.md").read_text()


def test_a_questioned_test_of_an_earlier_row_may_be_corrected_but_never_weakened(tmp_path):
    """CRM, 26 Dec: twelve corrections the tester had been asked for were thrown out as "out of scope", and lost."""
    import run_session
    code, board = finished_project(tmp_path)
    script("process_check.py", ["start", "BUILD"], code, env_for(tmp_path, board))
    t = code / "tests/acceptance/BUILD/DR-001.spec.ts"
    sdir = code / ".elixa/sprints/BUILD"

    def commit(text):
        t.write_text(text)
        (sdir / "verdicts.json").write_text('{"verdicts": [{"why": "the box is called Search"}]}')
        subprocess.run(["git", "add", "-A"], cwd=code, check=True)
        subprocess.run(["git", "commit", "-qm", "judged"], cwd=code, check=True)
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=code, capture_output=True, text=True).stdout.strip()
        run_session.guard_session(code, "BUILD", "review", [sha])
    before = t.read_text()
    right = before + "\n// the box is called Search\n"
    commit(right)
    assert t.read_text() == before                      # nobody asked for it: the scope holds
    assert "called Search" in (sdir / "verdicts.json").read_text()       # its reasons are kept
    (sdir / "questioned-tests.md").write_text("- `tests/acceptance/BUILD/DR-001.spec.ts::AC-1` looks for a wrong name\n")
    commit(right)
    assert t.read_text() == right
    commit("// no test any more\n")                     # asked for or not: a test that is taken away comes back
    assert t.read_text() == right and "weakened the tests" in (code / ".elixa/test-changes.md").read_text()


# ── 2. nothing is archived unless the build is finished; a new story with no slice is refused ─────────────────────
def _nothing_moved(code):
    assert (code / ".elixa/sprints/BUILD/round-3.json").is_file() and not (code / ".elixa/sprints/BUILD-1").exists()
    assert (code / ".elixa/build/state.json").is_file() and not (code / ".elixa/build/BUILD-1").exists()


def test_a_story_still_building_keeps_the_build_and_the_new_story_waits_for_its_end(tmp_path):
    stories = {k: {"wave": 1, "needs": [], "status": "merged"} for k in OLD}
    stories["DR-003"]["status"] = "building"
    code, board = finished_project(tmp_path, stories=stories)
    env = env_for(tmp_path, board)
    script("process_check.py", ["start", "BUILD"], code, env)
    _nothing_moved(code)
    rows = json.loads((code / ".elixa/sprints/BUILD/board.json").read_text())["rows"]
    assert NEW not in [x["key"] for x in rows]               # not on this build's board: its end check would fail
    assert not (code / ".elixa/sprints/BUILD/blind-scope.json").exists()
    assert script("build_run.py", ["plan"], code, env).returncode == 0
    assert f"1 stories not in this build; they are built after it ends: {NEW}" in \
        (code / ".elixa/build/lead-journal.md").read_text()
    assert NEW not in json.loads((code / ".elixa/build/state.json").read_text())["stories"]


def test_every_story_merged_but_no_end_check_archives_nothing(tmp_path):
    code, board = finished_project(tmp_path, with_end=False)
    script("process_check.py", ["start", "BUILD"], code, env_for(tmp_path, board))
    _nothing_moved(code)


def test_an_end_check_that_failed_archives_nothing(tmp_path):
    code, board = finished_project(tmp_path, end_ok=False)
    script("process_check.py", ["start", "BUILD"], code, env_for(tmp_path, board))
    _nothing_moved(code)


def test_a_new_story_with_no_slice_is_refused_and_nothing_is_moved_or_written(tmp_path):
    code, board = finished_project(tmp_path, new_slice=None)
    before = (code / ".elixa/sprints/BUILD/process-start.json").read_bytes()
    r = script("process_check.py", ["start", "BUILD"], code, env_for(tmp_path, board))
    assert r.returncode == 1 and f"1 new stories have no slice on the board ({NEW})" in r.stdout, r.stdout
    _nothing_moved(code)
    assert (code / ".elixa/sprints/BUILD/process-start.json").read_bytes() == before


def test_plan_refuses_new_stories_on_a_finished_build_that_was_not_archived(tmp_path):
    code, board = finished_project(tmp_path)
    r = script("build_run.py", ["plan"], code, env_for(tmp_path, board))
    assert r.returncode == 2 and "Run `process_check.py start BUILD` first" in r.stdout, r.stdout + r.stderr
    _nothing_moved(code)


# ── 4. the real-AI tests run only with a real key for the test stack ────────────────────────────────────────────────
FOO = {"name": "Foo AI", "kind": "enabler", "keyEnv": ["FOO_KEY"], "status": "wired", "degradedCheck": "true",
       "realCheck": "echo call >> marker.txt"}
REAL_AI_TITLE = "DR-001 AC-2 the summary reads well @needs-real-ai"


def ai_folder(tmp, real_check=None, acceptance='printf "%s" "$RETIRED_GREP" > grep.txt'):
    code = tmp / "code"
    (code / ".elixa/build").mkdir(parents=True)
    (code / "tests/acceptance/BUILD").mkdir(parents=True)
    (code / "tests/acceptance/BUILD/DR-001.spec.ts").write_text(f"test('{REAL_AI_TITLE}', async () => {{}});\n")
    (code / ".elixa/build/state.json").write_text(json.dumps({"stories": {"DR-001": {"status": "merged"}}}))
    (code / ".elixa/builder.json").write_text(json.dumps({
        "services": [{**FOO, **({"realCheck": real_check} if real_check else {})}],
        "sprintTest": {"start": "true", "architecture": "true", "acceptance": acceptance, "envFile": ".env.test"}}))
    return code


def ai_env():
    return {**{k: v for k, v in os.environ.items() if k != "FOO_KEY"}, "ELIXA_SEND": "off", "ELIXA_RUN": "off"}


def test_a_stand_in_value_or_a_key_only_in_dot_env_does_not_run_the_real_ai_tests(tmp_path):
    for case, files in (("standin", {".env.test": "FOO_KEY=standin-key\n"}),
                        ("dotenv", {".env.test": "FOO_KEY=standin-key\n", ".env": "FOO_KEY=a-real-looking-key\n"})):
        code = ai_folder(tmp_path / case)
        for f, text in files.items():
            (code / f).write_text(text)
        for script_name, args in (("sprint_test.py", ["BUILD"]), ("full_test.py", ["BUILD"])):
            r = script(script_name, args, code, ai_env())
            assert r.returncode == 0, (case, script_name, r.stdout + r.stderr)
            assert re.search((code / "grep.txt").read_text(), REAL_AI_TITLE), (case, script_name)
            assert not (code / "marker.txt").exists(), (case, script_name)
        rnd = json.loads((code / ".elixa/sprints/BUILD/round-1.json").read_text())
        assert rnd["real_ai"] is False and [t["needs"] for t in rnd["needs"]] == ["real-ai"]
        assert {x["kind"]: x["status"] for x in rnd["results"]}["services"] == "pass"     # not proven is no failure


def test_a_real_key_in_the_test_stacks_env_file_runs_them_and_proves_the_service_every_full_round(tmp_path):
    # round 1 fails on acceptance; round 2 reruns only that; round 3 confirms in full
    acc = ('printf "%s" "$RETIRED_GREP" > grep.txt; '
           'if [ -n "$RERUN_FAILED" ]; then exit 0; fi; test -f second || { touch second; exit 1; }')
    code = ai_folder(tmp_path, acceptance=acc)
    (code / ".env.test").write_text("FOO_KEY=a-real-key\n")
    results = [script("sprint_test.py", ["BUILD"], code, ai_env()).returncode for _ in range(3)]
    assert results == [1, 5, 0], results
    assert not re.search((code / "grep.txt").read_text(), REAL_AI_TITLE)
    assert (code / "marker.txt").read_text().count("call") == 2          # round 1 and the confirming round 3
    r2 = json.loads((code / ".elixa/sprints/BUILD/round-2.json").read_text())
    assert {x["kind"]: x["status"] for x in r2["results"]}["services"] == "passed-earlier"
    r1 = json.loads((code / ".elixa/sprints/BUILD/round-1.json").read_text())
    assert r1["real_ai"] is True and r1["needs"] == [] and [x["kind"] for x in r1["results"]][:2] == ["start", "services"]
    # the same through the full test
    r = script("full_test.py", ["BUILD"], code, ai_env())
    assert not re.search((code / "grep.txt").read_text(), REAL_AI_TITLE)
    assert (code / "marker.txt").read_text().count("call") == 3, r.stdout


def test_a_real_call_that_fails_fails_the_round_on_services(tmp_path):
    code = ai_folder(tmp_path, real_check="echo call >> marker.txt; exit 1")
    (code / ".env.test").write_text("FOO_KEY=a-real-key\n")
    r = script("sprint_test.py", ["BUILD"], code, ai_env())
    rnd = json.loads((code / ".elixa/sprints/BUILD/round-1.json").read_text())
    assert r.returncode == 1 and rnd["ok"] is False and rnd["failures_worst_first"] == ["services"]
    r = script("full_test.py", ["BUILD"], code, ai_env())
    assert r.returncode == 1 and "not passing: services" in r.stdout


def test_the_key_decision_reads_only_the_test_stacks_env_file():
    import service_check
    prof = {"sprintTest": {"start": "python3 scripts/make-env && docker compose --env-file .env.test up -d"}}
    assert service_check.env_file_of(prof) == ".env.test"
    assert service_check.env_file_of({"sprintTest": {"envFile": ".env.ci", "start": "x --env-file .env.test"}}) == ".env.ci"
    assert service_check.env_file_of({"sprintTest": {"start": "docker compose up"}}) is None
