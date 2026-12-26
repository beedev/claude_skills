"""The handoff record (scripts/handoff.py; Elixa docs/elixa/HANDOFF-RECORD-DESIGN-2026-12-26.md): the real build script on
a real git repository, with a fault planted for each row of the design's section 5. Every run must end by itself, exit 0,
nothing flagged. Stand-ins: the model (a story session) and Elixa (a small MCP server that reads a file).
Run: python3 -m pytest tests/test_handoff.py"""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_build_run import CONDUCTOR, SCRIPTS, make_project, sh  # noqa: E402

SESSION = textwrap.dedent('''
    import json, os, subprocess, sys, time
    from pathlib import Path
    mode, key = sys.argv[1], sys.argv[2]
    spec = json.loads(os.environ["STUB_SPEC"]).get(key, {})
    tries = Path(os.environ["STUB_LOG"]).parent / f"{key}.tries"
    n = int(tries.read_text()) + 1 if tries.exists() and mode == "row" else 1
    if mode == "row": tries.write_text(str(n))
    left = Path(".elixa/build/left-for-you.json")
    given = json.loads(left.read_text()) if left.exists() else None
    open(os.environ["STUB_LOG"], "a").write(json.dumps({"mode": mode, "key": key, "try": n, "given": given}) + "\\n")
    do = spec.get("fix", {}) if mode == "fix" else {**spec, **(spec.get("again", {}) if n > 1 else {})}
    if do.get("dies"): sys.exit(1)
    changed = os.environ.get("CHANGE_AFTER") == key and mode == "row"
    if changed: Path(os.environ["ELIXA_FILE"]).write_text(os.environ["ELIXA_NEXT"])
    time.sleep(do.get("sleep", 0.1))
    files = {f"src/{key}-{mode}.txt": key + str(n), **do.get("files", {})}
    for f, text in files.items():
        Path(f).parent.mkdir(parents=True, exist_ok=True); Path(f).write_text(text)
    settled = [{"id": i["id"], "file": f"src/{key}-{mode}.txt", "test": do.get("test", f"src/{key}-{mode}.txt") + "::t"}
               for i in (given or {}).get("items", [])] if do.get("settles") else []
    Path(".elixa/rows").mkdir(parents=True, exist_ok=True)
    Path(f".elixa/rows/{key}.json").write_text(json.dumps({"status": do.get("status", "done"), "settled": settled, "reason": "r",
        "asBuilt": {"criteria": [{"criterion": "c", "files": [f"src/{key}-{mode}.txt"], "tests": ["t.py::t"]}], "departures": do.get("leaves", [])}}))
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "commit", "-qm", f"{key}: {mode}"], check=True)
''')
ELIXA = textwrap.dedent('''
    import json, os, sys
    from pathlib import Path
    for line in sys.stdin:
        m = json.loads(line)
        if "id" not in m: continue
        out = {}
        if m["method"] == "tools/call":
            d, a = json.loads(Path(os.environ["ELIXA_FILE"]).read_text()), m["params"]["arguments"]
            if m["params"]["name"] == "codeloom_builder_plan_documents": out = {"documents": d["documents"]}
            elif m["params"]["name"] == "codeloom_builder_story_pack": out = {"takes": d["takes"].get(a["story"], {})}
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": json.dumps(out)}]}}), flush=True)
''')


def doc(path, sha):
    return {"path": path, "sha256": sha, "run": "run-1", "approved_by": "ann", "approved_at": "2026-12-26T09:00:00Z"}


PLAN = {"documents": [doc("docs/a.md", "1"), doc("docs/b.md", "1")], "takes": {"A": {"docs/a.md": "x"}, "B": {"docs/b.md": "x"}, "C": {"docs/a.md": "x"}}}
A_LEAVES = {"leaves": [{"what": "B must call the gate", "why": "B is not built yet", "settledBy": "B"}]}
A_THEN_B = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": ["A"], "area": "Y"}]


@pytest.fixture
def go(tmp_path):
    code = tmp_path / "code"

    def run(stories, spec, elixa=PLAN, plan=True, before=None, **env):
        if plan:
            make_project(tmp_path, stories, {"elixaProjectId": "p"})
            for name, text in (("session.py", SESSION), ("elixa.py", ELIXA)):
                (tmp_path / name).write_text(text)
            (code / ".git/info/exclude").write_text(".mcp.json\n")
        server = {"command": sys.executable, "args": [str(tmp_path / "elixa.py")]} if elixa else {"command": "/bin/false"}
        (code / ".mcp.json").write_text(json.dumps({"mcpServers": {"codeloom": server}}))
        (tmp_path / "elixa.json").write_text(json.dumps(elixa or {}))
        e = {**os.environ, "BUILDER_HELPER_CMD": f"{sys.executable} {tmp_path / 'session.py'}", "STUB_SPEC": json.dumps(spec), "BUILDER_TICK": "0.1",
             "STUB_LOG": str(tmp_path / "log"), "ELIXA_FILE": str(tmp_path / "elixa.json"), "ELIXA_MCP_CONFIG": str(code / ".mcp.json"),
             **{f"GIT_{w}_{x}": "t@t" for w in ("AUTHOR", "COMMITTER") for x in ("NAME", "EMAIL")}, **env}
        if plan:
            sys.path.insert(0, str(SCRIPTS))
            import build_run
            build_run.plan(code, rows=[{"key": s["id"], "ready": True, "status": "todo"} for s in stories])
        if before:
            before(code)
        r = subprocess.run([sys.executable, str(CONDUCTOR), "run", "--helpers", "2"], cwd=code, env=e, capture_output=True, text=True, timeout=120)
        st = json.loads((code / ".elixa/build/state.json").read_text())
        f = code / ".elixa/build/handoff.json"
        try:
            rec = json.loads(f.read_text()) if f.exists() else None
        except ValueError:
            rec = None
        return r, st, rec, [json.loads(x) for x in (tmp_path / "log").read_text().splitlines()], code
    return run


def ended_by_itself(r, st):
    assert r.returncode == 0, r.stdout + r.stderr
    assert {v["status"] for v in st["stories"].values()} <= {"merged", "parked"}
    assert not [k for k, v in st["stories"].items() if v["status"] == "flagged"]


def states(rec):
    return [(i["from"], i["for"], i["state"]) for i in rec["items"]]


def test_the_story_it_was_left_for_gets_it_and_settles_it(go):
    r, st, rec, log, _ = go(A_THEN_B, {"A": A_LEAVES, "B": {"settles": True}})
    ended_by_itself(r, st)
    assert log[1]["given"]["items"][0]["what"] == "B must call the gate"
    assert states(rec) == [("A", "B", "settled")] and rec["items"][0]["file"] == "src/B-row.txt"
    assert rec["documents"][0]["approved_by"] == "ann" and rec["outputs"]["A"]["files"] == ["src/A-row.txt"]
    assert [x["mode"] for x in log] == ["row", "row"]                   # no fix story for nothing


def test_not_settled_is_sent_back_once_then_merged_then_a_fix_story_does_it(go):
    r, st, rec, log, code = go(A_THEN_B, {"A": A_LEAVES, "B": {"fix": {"settles": True}}})
    ended_by_itself(r, st)
    assert [(x["mode"], x["key"]) for x in log] == [("row", "A"), ("row", "B"), ("row", "B"), ("fix", "B")]
    assert log[3]["given"]["only"] and states(rec) == [("A", "B", "settled")]
    assert (code / "src/B-fix.txt").exists()


def test_being_sent_back_uses_none_of_its_tries(go):
    """Sent back once, then a conflict with main: it must still be built again, not flagged with everything behind it."""
    stories = A_THEN_B + [{"id": "C", "needs": ["A"], "area": "Z"}, {"id": "D", "needs": ["B"], "area": "Z"}]
    spec = {"A": A_LEAVES, "B": {"files": {"shared.txt": "B"}, "again": {"sleep": 2, "settles": True}}, "C": {"files": {"shared.txt": "C"}, "sleep": 1.2}, "D": {}}
    r, st, rec, log, code = go(stories, spec)
    ended_by_itself(r, st)
    assert st["stories"]["D"]["status"] == "merged" and [x["key"] for x in log].count("B") == 3
    assert "B: conflicts with the new main; built again" in (code / ".elixa/build/lead-journal.md").read_text()


@pytest.mark.parametrize("fix", [{"dies": True}, {"status": "failed"}, {"files": {"bad.txt": "x"}, "settles": True}, {}, {"settles": True, "test": "no/such.txt"}],
                         ids=["dies", "gives up", "fails the unit tests", "does nothing about it", "names a test that is not there"])
def test_a_fix_story_that_fails_is_left_out_and_the_build_goes_on(go, fix):
    def unit(code):
        p = code / ".elixa/builder.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "unitTest": "test ! -f bad.txt"}))
        sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "unit")
    r, st, rec, log, code = go(A_THEN_B, {"A": A_LEAVES, "B": {"fix": fix}}, before=unit)
    ended_by_itself(r, st)
    assert states(rec) == [("A", "B", "unsettled")] and rec["items"][0]["note"]
    assert [x["mode"] for x in log].count("fix") == 1 and not (code / "bad.txt").exists()
    assert not sh(code, "git", "status", "--porcelain", "--untracked-files=no").strip()
    r, st, rec, log, _ = go(A_THEN_B, {}, plan=False)                   # the run again: the one try is not repeated
    assert r.returncode == 0 and [x["mode"] for x in log].count("fix") == 1


def test_a_fix_story_leaves_no_new_fix_story(go):
    more = {"leaves": [{"what": "now A must do it", "why": "w", "settledBy": "A"}], "settles": True}
    r, st, rec, log, _ = go(A_THEN_B, {"A": A_LEAVES, "B": {"fix": more}})
    ended_by_itself(r, st)
    assert states(rec) == [("A", "B", "settled"), ("B", "A", "unsettled")] and [x["mode"] for x in log].count("fix") == 1


def test_a_note_that_names_nobody_an_unknown_story_or_a_parked_one(go):
    stories = A_THEN_B + [{"id": "P", "needs": [], "area": "Z"}]
    leaves = [{"what": "one", "why": "w"}, {"what": "two", "why": "w", "settledBy": "ZZ-9"}, {"what": "three", "why": "w", "settledBy": "P"},
              {"what": "four", "why": "w", "settledBy": "nobody"}, {"what": "five", "why": "w", "settledBy": "release"}]
    r, st, rec, log, code = go(stories, {"A": {"leaves": leaves}, "P": {"status": "parked"}})
    ended_by_itself(r, st)
    assert [(i["owner"], i["state"]) for i in rec["items"]] == [("A", "unsettled")] * 3 + [("A", "lasting"), ("A", "release")]
    assert [x["key"] for x in log if x["mode"] == "fix"] == ["A"]
    shown = subprocess.run([sys.executable, str(SCRIPTS / "handoff.py"), "show"], cwd=code, capture_output=True, text=True).stdout
    assert "Not settled: H-3, left by A for P: three (P was not built)" in shown.replace("the fix story did not settle it", "P was not built")
    given = lambda: subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import handoff, pathlib; print(handoff.for_release(pathlib.Path('.')))", str(SCRIPTS)],
                                   cwd=code, capture_output=True, text=True).stdout
    assert "five (left by A)" in given()
    subprocess.run([sys.executable, str(SCRIPTS / "handoff.py"), "given", "H-5", "it is x"], cwd=code, check=True)
    assert given().strip() == "[]"


def test_a_changed_document_touches_only_the_stories_that_use_it(go):
    stories = [{"id": "A", "needs": [], "area": "X"}, {"id": "B", "needs": [], "area": "Y"}, {"id": "C", "needs": ["A", "B"], "area": "Z"}]
    new = {"documents": [doc("docs/a.md", "2"), doc("docs/b.md", "1")], "takes": {**PLAN["takes"], "A": {"docs/a.md": "y"}, "C": {"docs/a.md": "y"}}}
    r, st, rec, log, _ = go(stories, {"A": {"fix": {"settles": True}}, "B": {"sleep": 1.5}, "C": {}}, CHANGE_AFTER="B", ELIXA_NEXT=json.dumps(new), BUILDER_PLAN_EVERY="0.3")
    ended_by_itself(r, st)
    assert [x["key"] for x in log if x["mode"] == "fix"] == ["A"]        # B does not use it; C had not started
    assert rec["changes"][0]["documents"] == ["docs/a.md"] and rec["changes"][0]["stories"] == ["A"]
    assert states(rec) == [("the plan", "A", "settled")] and rec["takes"]["C"] == {"docs/a.md": "y"}
    assert {d["path"]: d["sha256"] for d in rec["documents"]}["docs/a.md"] == "2"


def test_elixa_silent(go):
    r, st, rec, log, code = go(A_THEN_B, {"A": A_LEAVES, "B": {"settles": True}}, elixa=None)
    ended_by_itself(r, st)
    assert rec["documents"] == [] and rec["why"] and states(rec) == [("A", "B", "settled")]      # what is left still travels


def test_a_broken_record_and_a_build_already_going_work_as_before(go):
    broken = lambda code: (code / ".elixa/build/handoff.json").write_text("{broken")
    r, st, rec, log, code = go(A_THEN_B, {"A": A_LEAVES}, before=broken)
    ended_by_itself(r, st)
    assert rec is None and [x["mode"] for x in log] == ["row", "row"] and log[1]["given"] is None
    assert "was not recorded" in subprocess.run([sys.executable, str(SCRIPTS / "handoff.py"), "show"], cwd=code, capture_output=True, text=True).stdout

    def going(code):
        (code / ".elixa/build/handoff.json").unlink()
        f = code / ".elixa/build/state.json"
        s = json.loads(f.read_text())
        s["stories"]["B"].update(status="waiting", tries=0)
        f.write_text(json.dumps(s))
    r, st, rec, log, _ = go(A_THEN_B, {}, plan=False, before=going)
    ended_by_itself(r, st)
    assert rec is None


def hook(code, again=False):
    return subprocess.run([sys.executable, str(SCRIPTS.parent / "hooks/row_guard.py")], input=json.dumps({"cwd": str(code), "stop_hook_active": again}),
                          capture_output=True, text=True, check=True).stdout


def test_the_session_is_asked_once_who_settles_it_and_never_failed_for_it(tmp_path):
    for d in (".elixa/rows", ".elixa/build"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "a.py").write_text("")
    (tmp_path / ".elixa/row.json").write_text(json.dumps({"key": "A", "started": 0, "criteria": 1}))
    row = {"key": "A", "status": "done", "commit": "c", "evidence": [{"kind": "as-built", "ref": "r", "note": "n"}], "quickCheck": {"command": "c", "exit": 0},
           "asBuilt": {"design": "d", "criteria": [{"criterion": "c", "files": ["a.py"], "tests": ["a.py::t"]}], "departures": [{"what": "x", "why": "y"}]}}
    f = tmp_path / ".elixa/rows/A.json"
    f.write_text(json.dumps(row))
    assert hook(tmp_path) == ""                                         # no record: as before
    (tmp_path / ".elixa/build/left-for-you.json").write_text(json.dumps({"story": "A", "items": [{"id": "H-1", "what": "call it"}]}))
    said = hook(tmp_path)
    assert "settledBy" in said and "H-1" in said
    assert hook(tmp_path, again=True) == "" and not list((tmp_path / ".elixa/rows").glob("*.guard-failed"))   # that file would fail the end check
    row["asBuilt"]["departures"][0]["settledBy"], row["settled"] = "nobody", [{"id": "H-1", "file": "a.py", "test": "a.py::t"}]
    f.write_text(json.dumps(row))
    assert hook(tmp_path) == ""


HANGS = '''
import subprocess
real = subprocess.run
def run(cmd, *a, **k):
    from pathlib import Path
    if k.get("shell") and "UNIT" in str(cmd) and (Path(k["cwd"]) / "src/B-fix.txt").exists() and not (Path(k["cwd"]) / "src/C-fix.txt").exists():
        raise subprocess.TimeoutExpired(cmd, 1800)
    return real(cmd, *a, **k)
subprocess.run = run
'''
WHOLE_STEP = '''
import sys
sys.path.insert(0, {scripts!r})
import build_run
def broken(*a, **k): raise OSError("disk full")
build_run.{what} = broken
sys.argv = ["build_run.py", "run", "--helpers", "2"]
sys.exit(build_run.main(sys.argv[1:]))
'''


def test_a_fix_story_that_crashes_costs_only_itself(go, tmp_path):
    """The review of 26 Dec 2026: a unit test that timed out ended the whole step and left its items open, which read as fine."""
    def unit(code):
        p = code / ".elixa/builder.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "unitTest": "true # UNIT"}))
        sh(code, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "unit")
    (tmp_path / "sitecustomize.py").write_text(HANGS)
    stories = A_THEN_B + [{"id": "C", "needs": ["A"], "area": "Z"}]
    both = {"leaves": A_LEAVES["leaves"] + [{"what": "C must call it", "why": "w", "settledBy": "C"}]}
    r, st, rec, log, code = go(stories, {"A": both, "B": {"fix": {"settles": True}}, "C": {"fix": {"settles": True, "sleep": 1.5}}}, before=unit, PYTHONPATH=str(tmp_path))
    ended_by_itself(r, st)
    assert states(rec) == [("A", "B", "unsettled"), ("A", "C", "settled")] and "TimeoutExpired" in rec["items"][0]["note"]
    assert not (code / "src/B-fix.txt").exists() and (code / "src/C-fix.txt").exists()


@pytest.mark.parametrize("what", ["settle", "settle_each", "prepare_tree_of_fix", "handoff.to_fix"])
def test_nothing_stays_open_when_the_step_that_settles_it_breaks(go, tmp_path, monkeypatch, what):
    if what == "prepare_tree_of_fix":           # only the fix story's own copy of the code cannot be made
        body = WHOLE_STEP.replace("build_run.{what} = broken", "real = build_run.settle_each\ndef each(*a, **k):\n    build_run.prepare_tree = broken\n    return real(*a, **k)\nbuild_run.settle_each = each")
    elif what == "handoff.to_fix":              # as its own guard leaves it: nothing to do
        body = WHOLE_STEP.replace("= broken", "= lambda *a, **k: []")
    else:
        body = WHOLE_STEP
    f = tmp_path / "conductor.py"
    f.write_text(body.format(scripts=str(SCRIPTS), what=what))
    monkeypatch.setitem(globals(), "CONDUCTOR", f)
    r, st, rec, log, _ = go(A_THEN_B, {"A": A_LEAVES})
    ended_by_itself(r, st)
    assert states(rec) == [("A", "B", "unsettled")] and rec["items"][0]["note"], rec["items"]


GOOD = {"id": "H-1", "from": "A", "for": "B", "owner": "B", "state": "open", "what": "w"}


@pytest.mark.parametrize("bad", [{"items": [{k: v for k, v in GOOD.items() if k != "state"}]}, {"items": ["junk"]}, {"items": [{**GOOD, "state": "odd"}]},
                                 {"items": [{**GOOD, "what": None}]}, {"items": [GOOD], "documents": ["junk"]}, {"items": [GOOD], "changes": [3]}],
                         ids=["no state", "a string", "an unknown state", "no words", "a broken document", "a broken change"])
def test_a_damaged_entry_never_stops_the_end_check_or_the_build(go, bad):
    r, st, rec, log, code = go(A_THEN_B, {"A": A_LEAVES}, before=lambda c: (c / ".elixa/build/handoff.json").write_text(json.dumps(bad)))
    ended_by_itself(r, st)
    end = subprocess.run([sys.executable, str(SCRIPTS / "process_check.py"), "end", "BUILD"], cwd=code, capture_output=True, text=True, timeout=100,
                         env={**os.environ, "ELIXA_SEND": "off", "ELIXA_RUN": "off", "ELIXA_MCP_CONFIG": str(code / ".mcp.json"), "ELIXA_FILE": str(code.parent / "elixa.json")})
    assert "Traceback" not in end.stderr and "NOTE  The handoff from the plan was not recorded" in end.stdout, end.stdout[-800:] + end.stderr[-800:]
