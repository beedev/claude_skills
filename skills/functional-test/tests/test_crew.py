"""Scenarios of the crew (crew.py) and the counting (functional.py), run for real in a git folder; only the Claude sessions are stood in for,
by a small script that does what a lead or a worker would do. Run: python3 -m pytest tests"""
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
AREAS = {"RQ-1": "01-orders", "RQ-2": "01-orders", "RQ-3": "02-users", "RQ-4": "02-users", "RQ-5": "03-reports"}
FAKE = r'''
import json, os, subprocess, sys, time
from pathlib import Path
mode, args, here = sys.argv[1], sys.argv[2:], Path.cwd()
main = Path(os.environ["MAIN"]); how = os.environ.get("HOW", "")
S = Path(".elixa/sprints/BUILD")
def commit(m): subprocess.run(["git", "add", "-A", "tests", "src", ".elixa/sprints"]); subprocess.run(["git", "commit", "-qm", m])
def log(x): open(main / "calls.txt", "a").write(x + "\n")
log(" ".join([mode, *args, os.environ.get("TEST_GROUP", "")]).strip())
if how == "lead breaks" and mode in ("testlead", "causes"): print("the allowance is used up"); sys.exit(1)
if mode == "testlead" and args[1] == "plan":
    p = json.loads((S / "test-plan.json").read_text()); p["shared"] = "sign in as test user"
    p["journeys"] = [{"id": "KF-1", "title": "order", "group": p["groups"][0]["id"]}]
    if how == "lead loses a row": p["groups"][0]["rows"].pop()
    (S / "test-plan.json").write_text(json.dumps(p)); (here / "tests/support").mkdir(exist_ok=True)
    (here / "tests/support/signin.ts").write_text("// shared"); commit("shared")
elif mode == "blind":
    g = next(x for x in json.loads((S / "test-plan.json").read_text())["groups"] if x["id"] == os.environ["TEST_GROUP"])
    assert (here / "tests/support/signin.ts").exists() or how
    open(main / "live.txt", "a").write("+"); time.sleep(1.5); open(main / "live.txt", "a").write("-")
    (here / "tests/acceptance/BUILD").mkdir(parents=True, exist_ok=True); (S / "expected").mkdir(exist_ok=True)
    for k in g["rows"]: (here / f"tests/acceptance/BUILD/{k}.spec.ts").write_text("test('AC-1 a')\ntest('AC-2 b')")
    (S / f"expected/{g['id']}.json").write_text(json.dumps([{"row": k} for k in g["rows"]]))
    (here / "src/app.txt").write_text("a tester changed the app"); (here / "tests/support/signin.ts").write_text("// mine now")
    commit("tests")
    if how == "tester breaks" and "RQ-5" in g["rows"]: print("the allowance is used up"); sys.exit(1)
elif mode == "causes":
    f = json.loads((S / "failures.json").read_text()); ids = [x["id"] for x in f]
    a = [i for i in ids if i.startswith(("RQ-1", "RQ-3"))]; b = [i for i in ids if i.startswith("RQ-4")]
    (S / "causes.json").write_text(json.dumps({"causes": [
        {"id": "C1", "kind": "app", "row": "RQ-1", "tests": a, "cause": "the sign-in button answers nothing", "do": "bring it back"},
        {"id": "C2", "kind": "test", "row": "RQ-4", "tests": b, "cause": "wrong word", "requirement": "says Close"}] + ([{"id": "C3", "kind": "setup", "row": "RQ-5",
        "tests": [i for i in ids if i.startswith("RQ-5")], "cause": "no test user is given", "do": "give the run a test user"}] if how == "setup" else [])}))
elif mode == "review":
    t = here / "tests/acceptance/BUILD/RQ-4.spec.ts"; ids = [i for c in json.loads((S / "causes.json").read_text())["causes"] if c["kind"] == "test" for i in c["tests"]]
    if how not in ("tester blocked", "test is right"): t.write_text(t.read_text() + "\n// put right")
    (S / "verdicts.json").write_text(json.dumps({"verdicts": [{"test": i, "verdict": "kept" if how == "test is right" else "blocked" if how == "tester blocked" else "fixed",
        "why": "change Shut to Close"} for i in ids]})); commit("reviewed")
elif mode == "fix":
    brief = Path(".elixa/build/previous-try.md").read_text(); log("BRIEF " + args[0] + (" retry" if "did not go in" in brief else ""))
    n = (here / "src/shared.txt").read_text()
    time.sleep(1)
    (here / "src/shared.txt").write_text(n + args[0] + "\n" if how != "clash" else f"{args[0]} after {n.strip()}\n")
    commit("fix " + args[0]); Path(".elixa/row.json").write_text(args[0])     # a record touched after the last commit
'''


def sh(code, *a):
    return subprocess.run(["git", *a], cwd=code, capture_output=True, text=True, check=True).stdout


def folder(tmp_path):
    code = tmp_path / "code"
    s = code / ".elixa" / "sprints" / "BUILD"
    s.mkdir(parents=True)
    (code / "src").mkdir()
    (code / "tests").mkdir()
    (code / "src" / "shared.txt").write_text("start\n")
    (code / "src" / "app.txt").write_text("app\n")
    (code / ".elixa" / "builder.json").write_text(json.dumps({"testerRows": 2, "helpers": 3, "sourceDirs": ["src"], "sprintTest": {"start": "true", "acceptance": "true"}}))
    (s / "board.json").write_text(json.dumps({"rows": [{"key": k, "title": k, "status": "done", "criteria": ["a", "b"], "refs": {"design": f"SD-EP-{a}.md"}}
                                                       for k, a in AREAS.items()]}))
    (tmp_path / "fake.py").write_text(FAKE)
    (code / ".elixa" / "row.json").write_text("{}")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=code, check=True)
    sh(code, "config", "user.name", "t")
    sh(code, "config", "user.email", "t@t")
    sh(code, "add", "-A")
    sh(code, "commit", "-qm", "start")
    return code


def run(code, script, *args, how=""):
    env = {**os.environ, "ELIXA_SEND": "off", "ELIXA_RUN": "off", "MAIN": str(code), "HOW": how, "CODELOOM_URL": "http://127.0.0.1:9",
           "BUILDER_HELPER_CMD": f"{sys.executable} {code.parent / 'fake.py'}"}
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=code, env=env, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


def full_run(code, n, failing, at="2026-12-26T10:00:00"):
    e = code / ".elixa/sprints/BUILD/evidence"
    e.mkdir(exist_ok=True)
    keys = [f"{k}.spec.ts" for k in AREAS]
    (e / f"full-run-{n}-BUILD.log").write_text("".join(
        f"  {'✘' if f[:4] in failing else '✓'}  {i} acceptance/BUILD/{f}:1:1 › AC-1 a (1.0s)\n" for i, f in enumerate(keys, 1)))
    (e.parent / f"full-run-{n}.json").write_text(json.dumps({"at": f"{at[:-1]}{n}", "ok": not failing, "summary": "", "suites": [
        {"name": "BUILD", "status": "fail" if failing else "pass", "log": str(e / f"full-run-{n}-BUILD.log")}]}))


def write_tests(code):
    d = code / "tests/acceptance/BUILD"
    d.mkdir(parents=True, exist_ok=True)
    for k in AREAS:
        (d / f"{k}.spec.ts").write_text("test('AC-1 a')\ntest('AC-2 b')")
    sh(code, "add", "-A")
    sh(code, "commit", "-qm", "tests")


def test_a_lead_shares_the_ground_testers_write_at_the_same_time_and_only_their_own_files_come_in(tmp_path):
    code = folder(tmp_path)
    rc, out = run(code, "crew.py", "write")
    assert rc == 0, out
    calls = (code / "calls.txt").read_text().splitlines()
    assert calls[0] == "testlead BUILD plan" and calls[-1] == "testlead BUILD check" and len(calls) == 5     # three groups
    assert (code / "live.txt").read_text().startswith("++")                       # they ran together
    assert len(list((code / "tests/acceptance/BUILD").glob("*.spec.ts"))) == 5
    assert (code / "src/app.txt").read_text() == "app\n"                          # what a tester did to the app is not taken
    assert (code / "tests/support/signin.ts").read_text() == "// shared"
    assert len(json.loads((code / ".elixa/sprints/BUILD/expected.json").read_text())) == 5
    made = {c for s in json.loads((code / ".elixa/sprints/BUILD/blind.json").read_text())["sessions"] for c in s["commits"]}
    assert made == set(sh(code, "log", "--format=%H", "--", "tests/acceptance").split())     # every test commit is the testers' own


def test_a_requirement_the_lead_loses_is_still_tested(tmp_path):
    code = folder(tmp_path)
    rc, out = run(code, "crew.py", "write", how="lead loses a row")
    assert rc == 0 and len(list((code / "tests/acceptance/BUILD").glob("*.spec.ts"))) == 5, out


def test_one_cause_is_fixed_once_and_a_wrong_test_goes_to_the_tester_not_to_a_worker(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1", "RQ-3", "RQ-4", "RQ-5"))
    rc, out = run(code, "crew.py", "fix")
    calls = (code / "calls.txt").read_text().splitlines()
    assert calls[:2] == ["causes BUILD", "review BUILD"], out
    # RQ-1 and RQ-3 fail by one cause: one worker. The lead passed RQ-5 over: its own story's worker takes it. RQ-4 has none
    assert sorted({c for c in calls if c.startswith("fix")}) == ["fix RQ-1 BUILD", "fix RQ-5 BUILD"]
    assert "BRIEF RQ-1" in calls and "BRIEF RQ-1 retry" not in calls               # it went in the first time
    assert "says Close" in (code / ".elixa/sprints/BUILD/questioned-tests.md").read_text()
    assert set((code / "src/shared.txt").read_text().split()) >= {"RQ-1", "RQ-5"} and rc == 0, out


def test_a_cause_in_the_test_setup_is_handed_to_the_session_that_runs_the_test(tmp_path):
    """The shop trial, 26 Dec: the app got its sign-in, nobody gave the tests a user, and the next cycle was spent on nothing."""
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1", "RQ-5"))
    rc, out = run(code, "crew.py", "fix", how="setup")
    assert rc == 1 and "Yours to do before the next test" in out and "Do: give the run a test user" in out, out
    assert "fix RQ-5 BUILD" not in (code / "calls.txt").read_text()


def test_no_test_starts_while_a_cause_has_no_result(tmp_path):
    """The CRM, 15 Dec: a correction the tester had worked out was "not applied (blocked)", and the next round ran without it."""
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1", "RQ-4"))
    rc, out = run(code, "crew.py", "fix", how="tester blocked")
    assert rc == 1 and "did not go in: change Shut to Close" in out, out
    B = SCRIPTS.parents[1] / "builder" / "scripts"
    for args in (["BUILD"], ["start", "BUILD"]):
        rc, out = run(code, B / "full_test.py", *args)
        assert rc == 7 and "1-C2" in out and not (code / ".elixa/sprints/BUILD/full-run-2.json").exists(), out
    assert run(code, B / "fix_list.py", "leave", "1-C2", "no")[0] == 2            # a reason is a sentence
    assert run(code, B / "fix_list.py", "done", "1-C2", "put the tester's change in")[0] == 0
    assert run(code, B / "full_test.py", "BUILD")[0] != 7
    states = {i["id"]: i["state"] for i in json.loads((code / ".elixa/sprints/BUILD/fix-list.json").read_text())["items"]}
    assert states == {"1-C1": "changed", "1-C2": "changed"}


def test_a_test_the_tester_keeps_becomes_work_on_the_app(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-4",))
    rc, out = run(code, "crew.py", "fix", how="test is right")
    assert rc == 0 and "fix RQ-4 BUILD" in (code / "calls.txt").read_text(), out


def test_a_failing_key_journey_is_never_dropped(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1",))
    e = code / ".elixa/sprints/BUILD/evidence/full-run-1-BUILD.log"
    (code / "tests/acceptance/BUILD/flows.spec.ts").write_text("test('KF-1 order a tea')")
    e.write_text(e.read_text() + "  ✘  9 acceptance/BUILD/flows.spec.ts:1:1 › KF-1 order a tea (1.0s)\n")
    rc, out = run(code, "crew.py", "fix")
    assert rc == 1 and "KF-1" in (code / ".elixa/sprints/BUILD/fix-list.json").read_text() and "No test is started" in out, out


def test_two_fixes_that_clash_are_not_both_forced_in(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1", "RQ-5"))
    rc, out = run(code, "crew.py", "fix", how="clash")
    # the second conflicts and is done again from the new main, so it stands on the first and undoes nothing
    assert rc == 0 and (code / "src/shared.txt").read_text() in ("RQ-5 after RQ-1 after start\n", "RQ-1 after RQ-5 after start\n"), out
    assert "retry" in (code / "calls.txt").read_text()
    assert "<<<<" not in (code / "src/shared.txt").read_text()


def test_the_test_waits_for_every_story_then_allows_three_fix_cycles_and_no_more(tmp_path):
    code = folder(tmp_path)
    (code / ".elixa/build").mkdir()
    state = code / ".elixa/build/state.json"
    state.write_text(json.dumps({"stories": {"RQ-1": {"status": "merged"}, "RQ-5": {"status": "building"}}}))
    rc, out = run(code, "functional.py", "ready", "--fix")
    assert rc == 2 and "after the last wave" in out
    state.write_text(json.dumps({"stories": {"RQ-1": {"status": "merged"}, "RQ-5": {"status": "merged"}}}))
    rc, out = run(code, "functional.py", "ready", "--fix")
    assert rc == 4 and "start write BUILD" in out                    # no test yet: the crew first
    write_tests(code)
    assert run(code, "functional.py", "ready", "--fix")[0] == 0
    for n in (1, 2, 3):
        full_run(code, n, ("RQ-1",))
        rc, out = run(code, "functional.py", "next")
        assert rc == 5 and f"Fix cycle {n} of 3" in out, out
    full_run(code, 4, ("RQ-1",))
    rc, out = run(code, "functional.py", "next")
    assert rc == 6 and "3 fix cycles are used" in out


def test_a_run_without_fix_only_reports(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    assert run(code, "functional.py", "ready")[0] == 0
    full_run(code, 1, ("RQ-1",))
    rc, out = run(code, "functional.py", "next")
    assert rc == 0 and "nothing is fixed" in out


def test_why_a_session_broke_is_said_and_not_left_in_a_log(tmp_path):
    rc, out = run(folder(tmp_path), "crew.py", "write", how="tester breaks")
    assert "the allowance is used up" in out


def test_a_lead_that_cannot_work_starts_no_worker(tmp_path):
    code = folder(tmp_path)
    rc, out = run(code, "crew.py", "write", how="lead breaks")
    assert rc == 1 and "the allowance is used up" in out and (code / "calls.txt").read_text().splitlines() == ["testlead BUILD plan"]


def test_what_is_outside_our_control_is_parked_and_a_fault_of_the_app_never_is(tmp_path):
    code = folder(tmp_path)
    write_tests(code)
    full_run(code, 1, ("RQ-1", "RQ-5"))
    run(code, "crew.py", "fix", how="setup")
    fl = SCRIPTS.parents[1] / "builder" / "scripts" / "fix_list.py"
    assert run(code, fl, "park", "1-C1", "we would rather not fix it")[0] == 2
    rc, out = run(code, fl, "park", "1-C3", "the Safari test browser is not on this computer")
    assert rc == 0 and "RQ-5 AC-1" in out, out
    assert json.loads((code / ".elixa/builder.json").read_text())["parkedTests"] == {"RQ-5 AC-1": "the Safari test browser is not on this computer"}
    assert "Nothing holds" in run(code, fl)[1]


def test_python_tests_name_their_criterion_with_an_underscore(tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    import crew
    acc = tmp_path / "tests/acceptance/BUILD"
    acc.mkdir(parents=True)
    (acc / "test_DR-001.py").write_text("def test_AC_1_lent(): pass\ndef test_AC_21_other(): pass\n")
    (acc / "DR-002.spec.ts").write_text("test('AC-1 a')")
    (acc / "test_DR-0011.py").write_text("def test_AC_2_x(): pass\n")
    rows = [{"key": "DR-001", "criteria": ["a", "b"]}, {"key": "DR-002", "criteria": ["a"]}]
    assert crew.test_check(tmp_path, "BUILD", rows)["criteria_without_a_test"] == ["DR-001 AC-2"]
