"""Scenario tests of the builder's test scripts (full_test.py, sprint_test.py) and the end check's board read
(process_check.py), from what CRM rerun 6 showed on 14 Dec 2026: a full run recorded "314 passed, 0 failed" while 36
had failed; the helper folder ran as a suite; the round limit was spent before every story merged; one call for a
whole build's board was refused as too large. The scripts run for real in a code folder; the project's test commands
are stand-ins that print what Playwright prints. Run: python3 -m pytest tests/test_test_scripts.py"""
import json
import os
import re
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


def test_the_app_is_healthy_again_after_a_reset_between_two_suites(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"start": "touch up; echo start >> order.txt",
                                                 "acceptance": "test -n \"$SPRINT\" && test -f up && echo tests >> order.txt && echo '  1 passed (1s)'"},
                                  "refreshData": "touch up; rm -f up; echo reset >> order.txt"}, folders=("SL-01", "SL-02", "support"))
    r = run("full_test.py", ["SL-02"], code)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (code / "order.txt").read_text().split() == ["reset", "start", "tests"] * 2


def test_only_named_requirements_can_run_again_and_it_is_never_a_green_full_test(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "regression": "echo flows >> order.txt",
                                                 "acceptance": "printf '%s' \"$RETIRED_GREP\" > grep.txt; echo '  1 passed (1s)'"}}, folders=("BUILD",))
    r = run("full_test.py", ["BUILD", "--only", "RQ-020,RQ-021"], code)
    assert r.returncode == 0, r.stdout + r.stderr
    skip = re.compile((code / "grep.txt").read_text())
    assert skip.search("acceptance/BUILD/RQ-022.spec.ts AC-1 other") and not skip.search("acceptance/BUILD/RQ-021.spec.ts AC-1 this")
    rec = json.loads((code / ".elixa/sprints/BUILD/full-run-1.json").read_text())
    assert rec["only"] == ["RQ-020", "RQ-021"] and rec["ok"] is False and not (code / "order.txt").exists()
    assert run("full_test.py", ["BUILD", "--only", "nothing"], code).returncode == 2


def test_a_parked_requirement_is_not_run_and_is_named_with_its_reason(tmp_path):
    code = code_folder(tmp_path, {"parkedTests": {"DN-003": "the speed test comes later", "DN-002 AC-3": "no Safari here"}, "sprintTest": {
        "start": "true", "acceptance": "printf '%s' \"$RETIRED_GREP\" > grep.txt; echo '  1 passed (1s)'"}}, folders=("BUILD",))
    r = run("full_test.py", ["BUILD"], code)
    skip = re.compile((code / "grep.txt").read_text())
    assert skip.search("acceptance/BUILD/DN-003.spec.ts AC-1 fast") and not skip.search("acceptance/BUILD/DN-004.spec.ts AC-1 up")
    assert skip.search("acceptance/BUILD/DN-002.spec.ts AC-3 opens in Safari") and not skip.search("acceptance/BUILD/DN-002.spec.ts AC-1 installs")
    rec = json.loads((code / ".elixa/sprints/BUILD/full-run-1.json").read_text())
    assert rec["parked_tests"]["DN-003"] == "the speed test comes later" and "parked, not run: DN-002 AC-3, DN-003" in r.stdout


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


# ---- the layout check and the screen map (Bharath 14 Dec 2026: "final design should match the prototype") --------

ICON = lambda d: f'<svg viewBox="0 0 24 24"><path d="{d}"/></svg>'
PROTO = """<!doctype html><html><body><div class="proto-bar">PROTOTYPE</div>
<nav>%s</nav><main id="m"></main><script>
window.ROLES = [{id: 'staff', device: 'desktop'}, {id: 'admin', device: 'desktop'}];
window.P = {screens: [{id: 'directory', route: '/directory', roles: ['staff']}, {id: 'tags', route: '/tags', roles: ['staff']},
  {id: '__menu', route: '/menu', roles: [], kit: true}], store: {reset() {}}, setRole(r) { localStorage.role = r; }};
const draw = () => { document.getElementById('m').innerHTML = location.hash === '#/directory' ?
  '<h1>Directory</h1><form><input type=search placeholder="Search"><div style="display:flex;gap:8px">' +
  '<select><option>All sectors</option></select><select><option>All states</option></select>' +
  '<select><option>All activities</option></select></div></form><table><tr><td>Anand Rao</td></tr></table>' :
  '<h1>Topic tags</h1>'; };
window.addEventListener('hashchange', draw); draw();
</script></body></html>""" % "".join(f'<a href="#/{n}">{ICON(d)}<span>{n}</span><br><small>{t}</small></a><br>'
                                     for n, d, t in (("Directory", "M1 1", "Search and filter contacts"),
                                                     ("Ask", "M2 2", "Who do we know for"),
                                                     ("Tags", "M3 3", "Subjects people are found by")))

APP_BAD = """<!doctype html><html><body><main><div style="position:absolute;left:10px;width:200px">%s</div>
<div style="margin-left:260px"><h2>Directory</h2><p>Signed in as ADMINISTER, VIEW_DIRECTORY</p>
<label>Search<input type=search style="display:block;width:90%%"></label>
<label>Sector<select style="display:block;width:90%%"><option>All</option></select></label>
<label>State<select style="display:block;width:90%%"><option>All</option></select></label>
<label>Activity<select style="display:block;width:90%%"><option>All</option></select></label>
<table><tr><td>Anand Rao</td></tr></table></div></main></body></html>""" % "".join(
    f'<a href="#" style="display:block">{ICON("M9 9")}{n}</a>' for n in ("Home", "Directory", "Ask", "Tags"))

APP_GOOD = """<!doctype html><html><body><nav>%s</nav><main><h1>Directory</h1>
<form><input type=search placeholder="Search"><div style="display:flex;gap:8px"><select><option>All</option></select>
<select><option>All</option></select><select><option>All</option></select></div></form>
<table><tr><td>Priya Nair</td></tr></table></main></body></html>""" % "".join(
    f'<a href="#">{ICON(d)}<span>{n}</span><br><small>{t}</small></a><br>'
    for n, d, t in (("Directory", "M1 1", "Search and filter contacts"), ("Ask", "M2 2", "Who do we know for"),
                    ("Tags", "M3 3", "Subjects people are found by")))


def proto_project(tmp_path, screens, **extra):
    planning = tmp_path / "planning"
    (planning / "prototype-generated").mkdir(parents=True)
    (planning / "prototype-generated" / "index.html").write_text(PROTO)
    return code_folder(tmp_path, {"planningRoot": str(planning), "frontend": True, "screens": screens, **extra},
                       folders=())


def test_rerun_6s_directory_fails_the_layout_check_by_name_and_a_faithful_one_passes(tmp_path):
    """CRM rerun 6 (14 Dec): filters stacked full width, one icon for every menu item, no descriptions, raw grant
    codes; it passed because the only check was colours. Different sample data (Anand Rao, Priya Nair) moves
    nothing. Real browser, the prototype served by the script."""
    bad, good = tmp_path / "bad.html", tmp_path / "good.html"
    bad.write_text(APP_BAD)
    good.write_text(APP_GOOD)
    entry = {"check": "layout", "prototypeScreen": "directory", "prototypeRole": "staff", "prototypeRoute": "/directory"}
    code = proto_project(tmp_path, [{"name": "dir-bad", "app": bad.as_uri(), **entry},
                                    {"name": "dir-good", "app": good.as_uri(), **entry}])
    r = run("screen_check.py", ["BUILD", "1"], code)
    assert r.returncode == 1, r.stdout + r.stderr
    res = {x["screen"]: x for x in json.loads((code / ".elixa/sprints/BUILD/screens/r1-results.json").read_text())}
    assert res["dir-good"]["ok"] is True, res["dir-good"]
    probs = " | ".join(res["dir-bad"]["problems"])
    for want in ("stacked one per row", "share 1 icon", "no one-line description", "ADMINISTER", "VIEW_DIRECTORY"):
        assert want in probs, (want, probs)
    assert "PROTOTYPE" not in probs                  # the prototype's own bar is not part of the design


def test_a_prototype_screen_left_out_of_the_screens_list_fails_sprint_zero(tmp_path):
    """Reruns 3 and 6 mapped 2 and 1 of 27 prototype screens and nothing complained. A screen is mapped by the layout
    check, or dropped with a reason; tokens for a prototype screen, or an empty reason, fail."""
    import screen_map
    code = proto_project(tmp_path, [{"name": "directory", "prototypeScreen": "directory", "app": "http://x/d"}])
    prof = json.loads((code / ".elixa" / "builder.json").read_text())
    screens, devices = screen_map.prototype_screens(prof)
    assert [s["id"] for s in screens] == ["directory", "tags"] and devices["staff"] == "desktop"   # kit left out
    probs = screen_map.problems(prof, screens)
    assert len(probs) == 1 and probs[0].startswith("tags (/tags)")
    assert screen_map.problems({**prof, "screensNotBuilt": [{"screen": "tags", "why": "ADR-4 drops tags"}]}, screens) == []
    assert "no reason" in screen_map.problems({**prof, "screensNotBuilt": [{"screen": "tags", "why": "not needed"}]}, screens)[0]
    tok = {**prof, "screens": prof["screens"] + [{"name": "t", "prototypeScreen": "tags", "check": "tokens", "app": "x"}]}
    assert "tokens check" in screen_map.problems(tok, screens)[0]
    r = run("screen_map.py", ["check"], code)
    assert r.returncode == 1 and "1 of 2 prototype screens mapped" in r.stdout, r.stdout + r.stderr


def test_a_sign_in_that_leaves_the_person_on_the_sign_in_page_fails(tmp_path):
    """CRM rerun 6: after "Sign in as this user" the sign-in card stayed on screen, and the saved state the screens
    used had expired, so every "signed-in" screen was the sign-in page."""
    stuck, ok = tmp_path / "stuck.html", tmp_path / "ok.html"
    stuck.write_text('<button onclick="1">Sign in as this user</button>')
    moved = tmp_path / "moved.html"      # the next page also says "sign in": a different element, so it passed
    moved.write_text('<button onclick="document.body.innerHTML=\'<p>Who can sign in as this user</p>\'">'
                     'Sign in as this user</button>')
    ok.write_text('<button onclick="this.remove()">Sign in as this user</button>')
    code = proto_project(tmp_path, [], signIn=[
        {"state": ".elixa/state/a.json", "url": stuck.as_uri(), "steps": [{"clickText": "Sign in as this user"}]},
        {"state": ".elixa/state/b.json", "url": ok.as_uri(), "steps": [{"clickText": "Sign in as this user"}]},
        {"state": ".elixa/state/c.json", "url": moved.as_uri(), "steps": [{"clickText": "Sign in as this user"}]}])
    r = run("screen_check.py", ["BUILD", "1"], code)
    assert r.returncode == 1
    res = json.loads((code / ".elixa/sprints/BUILD/screens/r1-results.json").read_text())
    assert [x["screen"] for x in res] == ["sign-in .elixa/state/a.json"]
    assert "still on screen" in res[0]["problems"][0]
    assert (code / ".elixa/state/b.json").is_file()  # saved afresh


def test_faithful_screens_with_kit_capitals_no_data_or_a_record_page_are_not_failed(tmp_path):
    """The decision agent's review, 14 Dec: the HFN kit's badge writes "Pending" in capitals by CSS; a full-test
    database may have no duplicates, so the list shows its empty state, not a table; a record page's heading is the
    record's name, which differs with the data. None is a difference from the prototype."""
    import screen_check
    proto = {"maxPerRow": 1, "controls": 0, "table": True, "search": False, "tabs": False, "h1": "Dr. Kavitha R",
             "menu": 0, "menuIcons": 0, "menuIconsDistinct": 0, "menuDescribed": 0, "text": "Pending", "record": True}
    app = {"maxPerRow": 0, "controls": 0, "table": False, "search": False, "tabs": False, "h1": "", "menu": 0,
           "menuIcons": 0, "menuIconsDistinct": 0, "menuDescribed": 0, "heads": 1,
           "text": "Anand Rao Pending SCERT No possible duplicates yet."}
    assert screen_check.layout_problems(proto, app, {"SCERT"}) == []
    assert screen_check.layout_problems(proto, {**app, "heads": 0, "text": "ADMINISTER"}, {"SCERT"}) == [
        "the prototype shows a table here; the app does not",
        "the prototype's record page has a heading; the app's page has none",
        "the page shows codes, not words: ADMINISTER (the prototype never shows them)"]
    page = tmp_path / "badge.html"           # in a browser: a capitalised badge reads in its source case
    page.write_text('<main><h1>Directory</h1><span style="text-transform:uppercase">Pending</span></main>')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(page.as_uri())
        sk = pg.evaluate(screen_check.SKELETON_JS)
        b.close()
    assert "Pending" in sk["text"] and "PENDING" not in sk["text"]


def test_the_draft_gives_a_record_screen_a_real_id_from_the_prototypes_own_links(tmp_path):
    """The prototype's ids are C-001, not 1: "/contacts/1" opened a not-found page and compared nothing."""
    import screen_map
    planning = tmp_path / "planning"
    (planning / "prototype-generated").mkdir(parents=True)
    (planning / "prototype-generated" / "index.html").write_text("""<main id=m></main><script>
window.ROLES = [{id: 'staff', device: 'desktop'}];
window.P = {screens: [{id: 'list', route: '/contacts', roles: ['staff'], rx: /^\\/contacts$/, keys: []},
  {id: 'contact', route: '/contacts/:id', roles: ['staff'], rx: /^\\/contacts\\/([^/]+)$/, keys: ['id']}],
  store: {reset() {}}, setRole() {}};
const draw = () => { document.getElementById('m').innerHTML = '<a href="#/contacts/C-001">Anand</a>'; };
window.addEventListener('hashchange', draw); draw();</script>""")
    screens, _ = screen_map.prototype_screens({"planningRoot": str(planning)})
    d = {x["prototypeScreen"]: x for x in screen_map.draft(screens, {"staff": "desktop"})}
    assert d["contact"]["prototypeRoute"] == "/contacts/C-001"
    assert d["list"]["prototypeRoute"] == "/contacts"


def test_a_pill_is_a_pill_however_large_the_browser_reports_its_corner():
    """CRM rerun 7: Tailwind's rounded-full reads as 3.35544e+07px; the prototype's pill is 999px. Same shape."""
    import screen_check
    assert screen_check._radius_ok("3.35544e+07px", {"999px", "8px"})
    assert not screen_check._radius_ok("3.35544e+07px", {"8px"})       # no pill in the design: still a difference
    assert not screen_check._radius_ok("5px", {"999px", "8px"})


def test_each_kind_reruns_its_own_failures_when_two_kinds_share_the_runners_list(tmp_path):
    """CRM rerun 7, 15 Dec: acceptance and regression are both Playwright, so they write one list. Round 1 kept it
    after regression had run; round 2's acceptance restored regression's list and Playwright found "No tests found":
    a round of three spent on nothing, 128 failures unchecked."""
    acc = ('if [ -n "$RERUN_FAILED" ]; then cat last.json >> acc-seen.txt; grep -q ACC last.json && exit 0; '
           'echo "Error: No tests found."; exit 1; fi; echo whole >> acc-whole.txt; '
           'echo \'{"failedTests":["ACC-1"]}\' > last.json; exit 1')
    reg = ('if [ -n "$RERUN_FAILED" ]; then cat last.json >> reg-seen.txt; exit 0; fi; '
           'echo \'{"failedTests":["REG-1"]}\' > last.json; exit 1')
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": acc,
                                                 "regression": reg, "lastFailedFile": "last.json"}})
    _state(code, {"A": {"status": "merged"}})
    assert run("sprint_test.py", ["BUILD"], code).returncode == 1
    run("sprint_test.py", ["BUILD"], code)
    assert "ACC-1" in (code / "acc-seen.txt").read_text() and "REG" not in (code / "acc-seen.txt").read_text()
    assert "REG-1" in (code / "reg-seen.txt").read_text()
    # a list that matches nothing ("No tests found") runs the kind whole, never a round spent on nothing
    (code / ".elixa" / "sprints" / "BUILD" / "evidence" / "round-2-acceptance-lastfailed").write_text('{"failedTests":[]}')
    rec = json.loads((code / ".elixa" / "sprints" / "BUILD" / "round-2.json").read_text())
    rec["ok"] = False
    rec["failures_worst_first"] = ["acceptance"]
    (code / ".elixa" / "sprints" / "BUILD" / "round-2.json").write_text(json.dumps(rec))
    run("sprint_test.py", ["BUILD"], code)
    assert (code / "acc-whole.txt").read_text().count("whole") == 2      # round 1, and round 3 after "No tests found"


def test_the_mandated_kits_own_colours_are_allowed_and_an_off_brand_one_still_fails(tmp_path):
    """CRM rerun 7, round 2: 0 of 27 screens passed, almost all on colours of the HFN kit the standards require
    (#f5f5f5 its table header); the check never read the kit's CSS. An off-brand colour still fails."""
    import screen_check
    planning = tmp_path / "planning"
    (planning / "inputs" / "standards" / "org" / "assets").mkdir(parents=True)
    (planning / "inputs" / "standards" / "org" / "assets" / "kit.css").write_text(
        "thead{background:#f5f5f5;font-size:1.5rem;border-radius:calc(infinity*1px)}")
    (planning / "prototype-generated").mkdir()
    (planning / "prototype-generated" / "index.html").write_text("<p>x</p>")
    (planning / "prototype-generated" / "app.css").write_text(":root{--color-primary-500:#003a3a}")
    v = screen_check.design_css_values({"planningRoot": str(planning)})
    assert (245, 245, 245) in v["palette"] and (0, 58, 58) in v["palette"] and 24.0 in v["sizes"]
    assert screen_check._radius_ok("3.35544e+07px", v["radii"])
    page = {"elements": [{"el": "th", "text": True, "color": "rgb(0, 58, 58)", "bg": "rgb(245, 245, 245)",
                          "outline": "", "fill": "", "stroke": "", "borders": [], "bgImage": "", "shadow": "",
                          "size": "24px", "font": "x", "radius": "0px", "pad": "0px", "roles": []},
                         {"el": "b", "text": True, "color": "rgb(255, 0, 170)", "bg": "", "outline": "", "fill": "",
                          "stroke": "", "borders": [], "bgImage": "", "shadow": "", "size": "24px", "font": "x",
                          "radius": "0px", "pad": "0px", "roles": []}], "text": "x", "password": False}
    ds = {**v, "fonts": set(), "pads": {}}
    probs = screen_check.tokens_problems(page, ds, False)
    assert probs == ["colour not in the palette: #ff00aa (1 elements, e.g. b)"], probs


def test_the_prototype_update_record_never_counts_as_words_the_prototype_shows(tmp_path):
    """Prototype updates (Elixa PROTOTYPE-UPDATE-DESIGN-2026-12-16) add changes.js, the hidden footer's record, also
    inlined into the bundled prototype.html. Its ids and words are not screen text: they must not widen what the
    built app may show."""
    import screen_check
    (tmp_path / "data.js").write_text("window.SEED = {org: 'SCERT'};")
    (tmp_path / "changes.js").write_text('window.CHANGES = [{"n": 1, "items": [{"id": "REQ-77", "what": "ZZTOP added"}]}];\n')
    (tmp_path / "prototype.html").write_text('<script>window.CHANGES = [{"n": 1, "items": [{"id": "REQ-77"}]}];\n</script>')
    words = screen_check.source_words(tmp_path)
    assert "SCERT" in words and "REQ-77" not in words and "ZZTOP" not in words


def test_a_reset_that_needs_the_running_app_works_on_a_computer_where_it_never_ran(tmp_path):
    """The CRM's reset empties tables of the running database: on a fresh copy it failed before the app was ever started, and no test ran."""
    for script, args, rec in (("full_test.py", ["BUILD"], "full-run-1.json"), ("sprint_test.py", ["BUILD"], "round-1.json")):
        code = code_folder(tmp_path / script, {"sprintTest": {"start": "echo start >> order.txt; touch up", "acceptance": "test -f up && echo tests >> order.txt && echo '  1 passed (1s)'"},
                                               "refreshData": "test -f up && echo reset >> order.txt"})
        r = run(script, args, code)
        assert (code / "order.txt").read_text().split()[:4] == ["start", "reset", "start", "tests"], r.stdout + r.stderr
        data = json.loads((code / ".elixa/sprints/BUILD" / rec).read_text())
        got = data.get("suites") or data["results"]
        assert "not running yet" in got[0]["note"] and got[0]["status"] == "pass" and not data["blocker"]
        if script == "full_test.py":     # the next full test on the same computer resets once, before the start, as always
            (code / "order.txt").unlink()
            run(script, args, code)
            assert (code / "order.txt").read_text().split()[:3] == ["reset", "start", "tests"]


def test_a_reset_that_is_broken_still_stops_the_full_test(tmp_path):
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "acceptance": "echo tests >> ran.txt"}, "refreshData": "false"})
    assert run("full_test.py", ["BUILD"], code).returncode == 1 and not (code / "ran.txt").exists()


def git(code, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=code, capture_output=True, text=True, check=True).stdout


def test_after_a_pass_a_round_runs_only_when_the_code_changed_and_uses_no_fix_cycle(tmp_path):
    """The loans desk, 26 Dec 2026: the skill said to test again after a quality fix, and the script refused."""
    code = code_folder(tmp_path, {"testing": {"sprintRounds": 1}, "sprintTest": {k: "test ! -f broken" for k in ("start", "acceptance", "architecture")}})
    (code / "app.py").write_text("one")
    (code / ".gitignore").write_text(".elixa/sprints\n")
    git(code, "init", "-q")
    save = lambda: (git(code, "add", "-A"), git(code, "commit", "-qm", "x"))
    rounds = lambda: [json.loads(p.read_text()) for p in sorted((code / ".elixa/sprints/BUILD").glob("round-*.json"))]
    save()
    assert run("sprint_test.py", ["BUILD"], code).returncode == 0
    r = run("sprint_test.py", ["BUILD"], code)
    assert r.returncode == 0 and "no round runs after a pass" in r.stdout and len(rounds()) == 1
    (code / "notes.md").write_text("words")                              # a document is not the app
    (code / ".elixa" / "note.json").write_text("{}")
    save()
    assert "no round runs after a pass" in run("sprint_test.py", ["BUILD"], code).stdout and len(rounds()) == 1
    for text in ("two", "three", "four"):                                # more often than the limit of rounds
        (code / "app.py").write_text(text)
        save()
        assert run("sprint_test.py", ["BUILD"], code).returncode == 0
    assert [(x["scope"], x.get("after_change")) for x in rounds()] == [("full", None)] + [("confirm", ["app.py"])] * 3
    import sprint_test
    assert len(sprint_test.counted(rounds())) == 1
    (code / "app.py").write_text("five")
    (code / "broken").write_text("")
    save()
    assert run("sprint_test.py", ["BUILD"], code).returncode == 1        # the change broke it: said, and the one fix cycle is still there
    (code / "broken").unlink()
    save()
    assert run("sprint_test.py", ["BUILD"], code).returncode in (0, 5)


PY_TESTS = '''
import pytest
def test_AC_1_the_book_is_lent(): pass
def test_AC_2_a_lent_book_is_refused(): assert False, "retired"
def test_AC_21_another(): pass
def test_AC_3_the_real_payment():
    """AC-3 the payment
    is taken @needs-production"""
    assert False
'''


def test_pytest_leaves_out_exactly_the_tests_that_are_not_to_run(tmp_path):
    """The loans desk, 26 Dec 2026: pytest's -k cannot read the pattern, so round 1 ran no acceptance test."""
    cmd = f'PYTHONPATH="$ELIXA_PYTEST" {sys.executable} -m pytest -v -p elixa_retired -p no:cacheprovider tests/acceptance/$SPRINT'
    code = code_folder(tmp_path, {"sprintTest": {"start": "true", "architecture": "true", "acceptance": cmd}, "parkedTests": {"DR-002": "needs a browser"}})
    acc = code / "tests/acceptance/BUILD"
    (acc / "test_DR-001.py").write_text(PY_TESTS)
    (acc / "test_DR_002.py").write_text("def test_AC_1_x(): pass\n")
    sdir = code / ".elixa/sprints/BUILD"
    sdir.mkdir(parents=True)
    (sdir / "board.json").write_text(json.dumps({"retired_tests": [{"story": "DR-001", "criterion": "AC-2", "retired_by": "RQ-9"}]}))
    assert run("sprint_test.py", ["BUILD"], code).returncode == 0
    said = (sdir / "evidence/round-1-acceptance.log").read_text()
    assert "3 passed, 2 deselected" in said and "AC_21" in said, said     # AC-21 is not AC-2
    run("full_test.py", ["BUILD"], code)
    log = "".join(p.read_text() for p in sdir.rglob("full-run-1*acceptance*.log")) or "".join(p.read_text() for p in sdir.rglob("*full*.log"))
    assert "2 passed, 3 deselected" in log, log                            # the parked requirement is left out as well


def test_a_python_test_switched_off_or_removed_is_seen_by_the_end_check(tmp_path):
    import process_check
    code = code_folder(tmp_path, {})
    f = code / "tests/acceptance/BUILD/test_DR-001.py"
    f.write_text("def test_AC_1_a(): pass\ndef test_AC_2_b(): pass\n")
    git(code, "init", "-q"), git(code, "add", "-A"), git(code, "commit", "-qm", "x")
    assert process_check.retired_problems(code, {}) == []
    f.write_text("import pytest\n@pytest.mark.skip\ndef test_AC_1_a(): pass\n")
    said = " ".join(process_check.retired_problems(code, {}))
    assert "skips DR-001 AC-1" in said and "no longer tests DR-001 AC-2" in said
    f.unlink()
    git(code, "add", "-A"), git(code, "commit", "-qm", "y")
    assert "was deleted" in " ".join(process_check.retired_problems(code, {}))


def test_a_rule_file_is_run_when_the_command_names_its_folder(tmp_path):
    import layer_check
    (tmp_path / "tests/architecture").mkdir(parents=True)
    (tmp_path / "frontend/tests").mkdir(parents=True)
    runs = lambda cmd, f="tests/architecture/test_rules.py": layer_check.in_a_folder_of(tmp_path, cmd, f)
    assert runs("python -m pytest -q tests/architecture") and runs("pytest ./tests/") and runs("pytest -q tests/architecture; true")
    assert not runs("pytest -q tests/unit") and not runs("ruff check .") and not runs("pytest")
    assert not runs("cd frontend && npx eslint .", "frontend/tests/rules.spec.ts") and not runs("npm --prefix frontend run lint", "frontend/tests/rules.spec.ts")
