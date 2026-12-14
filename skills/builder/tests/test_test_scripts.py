"""Scenario tests of the builder's test scripts (full_test.py, sprint_test.py) and the end check's board read
(process_check.py), from what CRM rerun 6 showed on 14 Dec 2026: a full run recorded "314 passed, 0 failed" while 36
had failed; the helper folder ran as a suite; the round limit was spent before every story merged; one call for a
whole build's board was refused as too large. The scripts run for real in a code folder; the project's test commands
are stand-ins that print what Playwright prints. Run: python3 -m pytest tests/test_test_scripts.py"""
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

PLAYWRIGHT_FAIL = r"""printf 'Running 192 tests using 1 worker\n  1) [chromium] > BUILD/DR-001.spec.ts:3:1 > AC-1\n\n  36 failed\n    [chromium] > BUILD/DR-001.spec.ts:3:1 > AC-1\n  156 passed (5.5m)\n'; echo run >> runs.txt; exit 1"""


def code_folder(tmp_path, profile, folders=("BUILD", "support")):
    code = tmp_path / "code"
    (code / ".elixa").mkdir(parents=True)
    for d in folders:
        (code / "tests" / "acceptance" / d).mkdir(parents=True)
    (code / ".elixa" / "builder.json").write_text(json.dumps(profile))
    return code


def run(script, args, code):
    env = {**os.environ, "ELIXA_SEND": "off", "ELIXA_RUN": "off"}
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=code, env=env,
                          capture_output=True, text=True, timeout=120)


def test_a_full_run_counts_playwrights_failures_and_runs_a_sprint_blind_command_once(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"acceptance": PLAYWRIGHT_FAIL},
                                  "refreshData": "echo refresh >> refreshes.txt"})
    r = run("full_test.py", ["BUILD"], code)
    assert r.returncode == 1, r.stdout + r.stderr
    rec = json.loads((code / ".elixa" / "sprints" / "BUILD" / "full-run-1.json").read_text())
    assert rec["sprint"] == "BUILD"                       # filed under the whole build, not CHECK
    assert [s["name"] for s in rec["suites"] if s["name"] != "refresh"] == ["acceptance"]   # "support" is no suite
    assert rec["summary"].startswith("156 passed, 36 failed")
    assert (code / "runs.txt").read_text().count("\n") == 1


def test_each_sprint_suite_gets_fresh_data_and_a_failure_is_never_written_as_zero(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"acceptance": 'echo "$SPRINT" >> runs.txt; echo boom; exit 1'},
                                  "refreshData": "echo refresh >> refreshes.txt"}, folders=("SL-01", "SL-02", "support"))
    run("full_test.py", ["SL-02"], code)
    rec = json.loads((code / ".elixa" / "sprints" / "SL-02" / "full-run-1.json").read_text())
    assert (code / "runs.txt").read_text().split() == ["SL-01", "SL-02"]
    assert (code / "refreshes.txt").read_text().count("refresh") == 2        # once at the start, once before SL-02
    assert "0 passed, 0 failed (and an unknown number in SL-01, SL-02)" in rec["summary"]


def _state(code, stories):
    (code / ".elixa" / "build").mkdir(parents=True, exist_ok=True)
    (code / ".elixa" / "build" / "state.json").write_text(json.dumps({"stories": stories}))


def test_the_whole_builds_test_waits_until_every_story_is_merged_without_spending_a_round(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": "true"}})
    _state(code, {"A": {"status": "merged"}, "B": {"status": "flagged"}, "C": {"status": "parked"},
                  "S": {"status": "waiting", "outside": True}})
    r = run("sprint_test.py", ["BUILD"], code)
    assert r.returncode == 6 and "B" in r.stdout and "S" not in r.stdout.split("(")[1]
    assert not list((code / ".elixa" / "sprints" / "BUILD").glob("round-*.json"))
    _state(code, {"A": {"status": "merged"}, "B": {"status": "merged"}, "C": {"status": "parked"}})
    assert run("sprint_test.py", ["BUILD"], code).returncode == 0


def test_a_failed_only_round_reruns_its_own_rounds_failures_even_after_another_run_overwrote_the_list(tmp_path):
    # the stand-in runner fails the first time; it records whether RERUN_FAILED was set and what the list said
    acc = ('if [ -n "$RERUN_FAILED" ]; then cat last.json >> seen.txt; exit 0; fi; '
           'echo \'{"failedTests":["DR-001"]}\' > last.json; exit 1')
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": acc, "lastFailedFile": "last.json"}})
    _state(code, {"A": {"status": "merged"}})
    assert run("sprint_test.py", ["BUILD"], code).returncode == 1
    (code / "last.json").write_text('{"failedTests":[]}')          # a fixer's own run overwrote the list
    assert run("sprint_test.py", ["BUILD"], code).returncode == 5
    assert "DR-001" in (code / "seen.txt").read_text()
    # without lastFailedFile there is no list to trust: the failed kind runs whole
    code2 = code_folder(tmp_path / "b", {"sprintTest": {"start": "true", "architecture": "true", "acceptance": acc}})
    _state(code2, {"A": {"status": "merged"}})
    run("sprint_test.py", ["BUILD"], code2)
    run("sprint_test.py", ["BUILD"], code2)
    assert not (code2 / "seen.txt").exists()


def test_the_quality_check_takes_a_whole_build():
    import quality_check
    from sprint_keys import is_key, order
    assert is_key("BUILD") and is_key("SL-07") and not is_key("support")
    assert sorted(["BUILD", "S-2", "SL-10", "SL-2"], key=order) == ["SL-2", "SL-10", "S-2", "BUILD"]
    assert quality_check.order("BUILD") == order("BUILD")


def test_a_whole_builds_board_is_read_in_batches_that_halve_when_too_large():
    import process_check
    asked = []

    def read(tool, args):
        asked.append(len(args["keys"]))
        if len(args["keys"]) > 3:
            raise RuntimeError("payload_too_large")
        return {"rows": [{"key": k, "status": "done"} for k in args["keys"]], "retired_tests": [{"story": "X"}]}
    board = process_check.read_rows(read, [f"K{i}" for i in range(43)])
    assert len(board["rows"]) == 43 and board["counts"] == {"done": 43} and board["retired_tests"] == [{"story": "X"}]
    assert max(asked) == 8 and all(n <= 3 for n in asked[1:] if n not in (8, 4))


def test_a_questioned_test_holds_the_next_round_until_the_blind_tester_reviewed_it(tmp_path):
    """CRM rerun 6: rows questioned tests in prose, no review ran, and three rounds fixed code only. A row names the
    test in its record; no round runs until a review session was given it."""
    import questioned
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": "true"}})
    _state(code, {"A": {"status": "merged"}})
    (code / ".elixa" / "rows").mkdir(parents=True)
    (code / ".elixa" / "rows" / "DN-008.json").write_text(json.dumps({"key": "DN-008", "questionedTests": [
        {"test": "BUILD/DN-008.spec.ts::AC-1", "why": "DELETE without the If-Match the contract requires"}]}))
    r = run("sprint_test.py", ["BUILD"], code)
    assert r.returncode == 7 and "DN-008.spec.ts::AC-1" in r.stdout and "review BUILD" in r.stdout
    assert not list((code / ".elixa" / "sprints" / "BUILD").glob("round-*.json"))
    assert questioned.write_for_review(code, "BUILD") == ["BUILD/DN-008.spec.ts::AC-1"]
    assert "If-Match" in (code / ".elixa" / "sprints" / "BUILD" / "questioned-tests.md").read_text()
    # what run_session.py records after the review session
    import run_session
    subprocess.run(["git", "init", "-q"], cwd=code)
    log = code / ".elixa" / "sprints" / "BUILD" / "sessions" / "review.log"
    log.parent.mkdir(parents=True)
    log.write_text("")
    from datetime import datetime
    run_session.record_blind(code, "BUILD", "", datetime.now(), log, reviewed=["BUILD/DN-008.spec.ts::AC-1"])
    assert questioned.unreviewed(code) == []
    assert run("sprint_test.py", ["BUILD"], code).returncode == 0


def test_the_accessibility_check_fails_a_dropdown_with_no_name_and_passes_a_labelled_one(tmp_path):
    """CRM rerun 6: the pack's select took no id, so `<label for>` pointed at nothing and the dropdowns had no name
    (10 acceptance tests failed late). Real browser, real pages."""
    bad = tmp_path / "bad.html"
    bad.write_text('<label for="sector">Primary sector</label><div role="combobox" tabindex="0"></div>'
                   '<button><svg></svg></button>')
    good = tmp_path / "good.html"
    good.write_text('<label for="sector">Primary sector</label><select id="sector"><option>A</option></select>'
                    '<div role="combobox" aria-label="Activity" tabindex="0"></div><button>Save contact</button>')
    code = code_folder(tmp_path, {"screens": [{"name": "intake", "app": bad.as_uri()},
                                              {"name": "contact", "app": good.as_uri()}]}, folders=())
    r = run("a11y_check.py", ["BUILD", "1"], code)
    assert r.returncode == 1, r.stdout + r.stderr
    rec = json.loads((code / ".elixa" / "sprints" / "BUILD" / "a11y-1.json").read_text())
    by = {s["name"]: s for s in rec["screens"]}
    assert by["contact"]["ok"] is True
    assert set(by["intake"]["problems"]) == {"1 button with no name", "1 combobox with no name",
                                             'label "Primary sector" points at no control (for="sector")'}


def test_a_test_the_stack_cannot_give_is_not_run_and_reported_apart(tmp_path):
    """CRM rerun 6: 7 failures needed production mode or a real AI, which a demo stack with an AI stand-in cannot
    give. The tester tags them; the round does not run them and says so, never a pass or a failure."""
    acc = ('printf "%s" "$RETIRED_GREP" > grep.txt; exit 0')
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": acc}},
                       folders=("BUILD",))
    _state(code, {"A": {"status": "merged"}})
    (code / "tests" / "acceptance" / "BUILD" / "DN-006.spec.ts").write_text(
        "test('AC-5 an unapproved model is refused @needs-production', async () => {});\n"
        "test('AC-1 the reading is shown', async () => {});\n")
    (code / "tests" / "acceptance" / "BUILD" / "DN-007.spec.ts").write_text(
        'test("AC-2 card reading is 95% accurate @needs-real-ai", async () => {});\n')
    r = run("sprint_test.py", ["BUILD"], code)
    assert r.returncode == 0, r.stdout
    import re
    pattern = (code / "grep.txt").read_text().strip()
    assert re.search(pattern, "AC-5 an unapproved model is refused @needs-production")
    assert not re.search(pattern, "AC-1 the reading is shown")
    rec = json.loads((code / ".elixa" / "sprints" / "BUILD" / "round-1.json").read_text())
    assert [t["needs"] for t in rec["needs"]] == ["production", "real-ai"]
    assert rec["needs_note"] == "not run, the test stack cannot give it: 1 need production mode, 1 need a real AI"
