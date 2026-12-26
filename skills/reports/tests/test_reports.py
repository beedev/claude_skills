"""Scenarios of the reports: the script runs for real in a git folder with records as the test scripts write them.
Run: python3 -m pytest tests"""
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reports.py"
PIXEL = base64.b64decode("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q==")


def sh(code, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=code, capture_output=True, text=True, check=True).stdout.strip()


def folder(tmp_path):
    code = tmp_path / "code"
    s = code / ".elixa/sprints/BUILD"
    s.mkdir(parents=True)
    (code / "app").mkdir()
    (code / "app/a.txt").write_text("1")
    acc = code / "tests/acceptance/BUILD"
    acc.mkdir(parents=True)
    for k, n in (("RQ-1", 2), ("RQ-2", 2), ("RQ-3", 1), ("RQ-4", 1)):
        (acc / f"{k}.spec.ts").write_text("".join(f"test('AC-{i} check {i}')\n" for i in range(1, n + 1)))
    (code / ".elixa/builder.json").write_text(json.dumps({"title": "Shop", "sourceDirs": ["app"]}))
    (s / "board.json").write_text(json.dumps({"rows": [
        {"key": "RQ-1", "title": "One", "criteria": ["a", "b"]}, {"key": "RQ-2", "title": "Two", "criteria": ["a", "b"]},
        {"key": "RQ-3", "title": "Three", "criteria": ["a"]}, {"key": "RQ-4", "title": "Four", "criteria": ["a"]}, {"key": "RQ-5", "title": "Five", "criteria": ["a"]}]}))
    sh(code, "init", "-q", "-b", "main")
    sh(code, "add", "-A")
    sh(code, "commit", "-qm", "start")
    return code


def round_(code, n, lines, scope="full", proof=(), **more):
    """lines: [(mark, key, criterion)]. proof: the ones the helper kept a record for."""
    s = code / ".elixa/sprints/BUILD"
    e = s / "evidence"
    e.mkdir(exist_ok=True)
    log = e / f"round-{n}-acceptance.log"
    log.write_text("".join(f"  {m}  {i} acceptance/BUILD/{k}.spec.ts:{c}:1 › AC-{c} check {c} (1.0m)\n" for i, (m, k, c) in enumerate(lines, 1)))
    for m, k, c, checks in proof:
        d = e / "proof" / f"round-{n}" / "acceptance" / f"{k}-{c}"
        d.mkdir(parents=True)
        (d / "1.jpg").write_bytes(PIXEL)
        (d / "proof.json").write_text(json.dumps({"file": f"acceptance/BUILD/{k}.spec.ts", "title": f"AC-{c} check {c}", "titlePath": [f"AC-{c} check {c}"],
                                                  "status": "passed" if m == "✓" else "failed", "expectedStatus": "passed", "errors": [], "checks": checks,
                                                  "pictures": [{"file": "1.jpg", "caption": "the total <b>", "auto": False}]}))
    (s / f"round-{n}.json").write_text(json.dumps({"round": n, "at": f"2026-12-26T10:0{n}:00", "scope": scope, "commit": sh(code, "rev-parse", "HEAD"),
                                                   "results": [{"kind": "acceptance", "status": "fail", "log": str(log)}], **more}))


def report(code, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=code, capture_output=True, text=True, timeout=60, env={**os.environ, "ELIXA_SEND": "off"})
    f = code / "docs/reports/reports.json"
    return r.returncode, r.stdout + r.stderr, json.loads(f.read_text()) if f.is_file() else {}


ALL = [("✓", "RQ-1", 1), ("✓", "RQ-1", 2), ("✓", "RQ-2", 1), ("✘", "RQ-2", 2), ("✘", "RQ-3", 1)]


def test_a_requirement_is_met_partly_not_met_or_not_proven_and_none_is_left_out(tmp_path):
    code = folder(tmp_path)
    round_(code, 1, ALL, needs=[{"test": "tests/acceptance/BUILD/RQ-4.spec.ts::AC-1 check 1 @needs-production", "needs": "production"}])
    rc, out, rec = report(code)
    f = rec["reports"]["functional"]
    assert rc == 0 and f["results"] == {"met": 1, "partly": 1, "not met": 1, "not proven": 2, "replaced": 0}, out
    assert f["tests"] == {"passed": 3, "failed": 2, "passed_before_last_change": 0} and not f["ok"]
    page = (code / f["file"]).read_text()
    assert "needs the real production setup" in page and page.count("Values not recorded") == 5
    assert rec["reports"]["coverage"]["ok"] is None and not (code / "docs/reports/code-coverage-report.html").exists()


def test_a_rerun_replaces_only_what_ran_again_and_older_passes_are_marked(tmp_path):
    code = folder(tmp_path)
    round_(code, 1, ALL)
    (code / "app/a.txt").write_text("2")
    sh(code, "commit", "-qam", "fix")
    round_(code, 2, [("✓", "RQ-2", 2), ("✘", "RQ-3", 1)], scope="failed-only")
    _, out, rec = report(code)
    f = rec["reports"]["functional"]
    assert f["results"]["met"] == 2 and f["tests"] == {"passed": 4, "failed": 1, "passed_before_last_change": 3}, out
    assert "3 passed tests ran before the last change" in (code / f["file"]).read_text()
    # a commit that touches only the tests or the documents ages nothing
    (code / "tests/note.md").write_text("x")
    sh(code, "add", "tests")
    sh(code, "commit", "-qm", "tests")
    assert report(code)[2]["reports"]["functional"]["tests"]["passed_before_last_change"] == 3


def test_the_proof_shows_expected_and_seen_values_with_the_picture_and_escapes_them(tmp_path):
    code = folder(tmp_path)
    bad = {"what": "Total <script>", "how": "toBe", "expected": "$70.00", "seen": "$65.00", "ok": False}
    round_(code, 1, ALL, proof=[("✘", "RQ-3", 1, [bad])])
    _, out, rec = report(code)
    page = (code / rec["reports"]["functional"]["file"]).read_text()
    assert "$70.00</td><td>$65.00" in page and "Total &lt;script&gt;" in page and "data:image/jpeg;base64," in page
    assert rec["reports"]["functional"]["pictures"] == 1


def test_the_scan_says_first_that_it_is_not_complete(tmp_path):
    code = folder(tmp_path)
    s = code / ".elixa/sprints/BUILD"
    scan = {"kind": "scan", "at": "2026-12-26T11:00:00", "commit": sh(code, "rev-parse", "HEAD"), "images_from": "round-1", "counts": {"MEDIUM": 1}, "secrets": [],
            "findings": [{"id": "CVE-1", "package": "p", "installed": "1", "fixed": "2", "severity": "MEDIUM", "title": "p: bad"}],
            "targets": [{"target": "repository", "scanned": True}, {"target": "web", "scanned": False, "why": "gone", "services": ["web"], "built": True}]}
    (s / "scan-1.json").write_text(json.dumps(scan))
    rc, out, rec = report(code, "vulnerability")
    page = (code / "docs/reports/vulnerability-report.html").read_text()
    assert rc == 0 and rec["reports"]["vulnerability"]["complete"] is False and "This scan is not complete" in page and "CVE-1" in page
    # names taken from the settings are never shown as confirmed; a complete scan has no such line
    (s / "scan-1.json").write_text(json.dumps({**scan, "targets": [{"target": "repository", "scanned": True}, {"target": "x", "scanned": True}], "images_from": "settings"}))
    assert report(code, "vulnerability")[2]["reports"]["vulnerability"]["complete"] is False
    (s / "scan-1.json").write_text(json.dumps({**scan, "targets": [{"target": "repository", "scanned": True}]}))
    assert report(code, "vulnerability")[2]["reports"]["vulnerability"]["complete"] is True


def test_coverage_lists_the_least_tested_folder_first(tmp_path):
    code = folder(tmp_path)
    (code / ".elixa/sprints/BUILD/quality-1.json").write_text(json.dumps({"kind": "quality", "at": "2026-12-26T11:00:00", "ok": True, "commit": sh(code, "rev-parse", "HEAD"),
        "coverage": [{"part": "backend", "measured": True, "covered": 9, "lines": 20, "folders": [{"folder": "good", "covered": 8, "lines": 10}, {"folder": "poor", "covered": 1, "lines": 10}]}]}))
    _, out, rec = report(code, "coverage")
    page = (code / "docs/reports/code-coverage-report.html").read_text()
    assert rec["reports"]["coverage"]["summary"] == "backend 45.0%" and re.search(r"poor.*good", page, re.S), out


def test_nothing_to_report_on_leaves_no_old_report_standing(tmp_path):
    code = folder(tmp_path)
    d = code / "docs/reports"
    d.mkdir(parents=True)
    (d / "functional-test-report.html").write_text("an earlier build's")
    assert report(code)[0] == 2 and not (d / "functional-test-report.html").exists()


def test_elixas_screen_gets_the_reports_own_count_after_every_test_with_the_picture_of_what_failed(tmp_path):
    code = folder(tmp_path)
    bad = {"what": "Total", "how": "toBe", "expected": "$70.00", "seen": "$65.00", "ok": False}
    round_(code, 1, ALL, proof=[("✘", "RQ-3", 1, [bad])])
    (code / "app/a.txt").write_text("2")
    sh(code, "commit", "-qam", "fix")
    round_(code, 2, [("✓", "RQ-2", 2), ("✘", "RQ-3", 1)], scope="failed-only", proof=[("✘", "RQ-3", 1, [bad])])
    assert report(code, "results")[0] == 0
    got = json.loads((code / ".elixa/results/results.json").read_text())
    assert [h["counts"].get("met", 0) for h in got["history"]] == [1, 2] and got["final"] is False
    p = next(r for r in got["requirements"] if r["key"] == "RQ-3")["problems"][0]
    assert (p["expected"], p["seen"]) == ("$70.00", "$65.00") and (code / f".elixa/results/{p['picture']}.jpg").read_bytes() == PIXEL
    assert "results" not in sh(code, "status", "--porcelain", "-uall")          # pictures of test data never enter git
    count = report(code, "functional")[2]["reports"]["functional"]["results"]
    assert {k: v for k, v in count.items() if v} == got["counts"]
    # the last fix cycle, then nothing failing: both are final
    round_(code, 3, [("✘", "RQ-3", 1)], scope="failed-only")
    round_(code, 4, [("✘", "RQ-3", 1)], scope="failed-only")
    report(code, "results")
    assert json.loads((code / ".elixa/results/results.json").read_text())["final"] is True


def test_a_failed_requirement_shows_what_failed_first_and_never_a_token_or_raw_data(tmp_path):
    code = folder(tmp_path)
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyIjoiYSJ9.c2lnbmF0dXJl"
    prepared = [{"what": '{"token":"%s"}' % jwt, "expected": "yes", "seen": "true", "ok": True},
                {"what": '{"id":"1","status":"ACTIVE"}', "expected": "201", "seen": "201", "ok": True}]
    differs = [*prepared, {"what": "the total", "expected": "3", "seen": "3", "ok": True},
               {"what": "found /Users/someone/x/y.sh", "expected": "contains 17601a80-7057-4077-aec6-b05431dd5abc", "seen": "[]", "ok": False},
               {"what": 'ask "who": {"title":"Question refused","status":422}', "expected": "200", "seen": "422", "ok": False}]
    round_(code, 1, ALL, proof=[("x", "RQ-2", 2, differs), ("x", "RQ-3", 1, prepared)])
    d = code / ".elixa/sprints/BUILD/evidence/proof/round-1/acceptance"
    for name, err in (("RQ-2-2", "Error: x\n\nExpected: 200\nReceived: 422"), ("RQ-3-1", "TypeError: Cannot read properties of undefined (reading 'a') " + jwt)):
        rec = json.loads((d / name / "proof.json").read_text())
        (d / name / "proof.json").write_text(json.dumps({**rec, "errors": [err]}))
    report(code)
    page = (code / "docs/reports/functional-test-report.html").read_text()
    assert "eyJ" not in page and "&quot;status&quot;" not in page
    two = page[page.index('id="RQ-2"'):page.index('id="RQ-3"')]
    assert two.index("AC-2" if "AC-2" in two else "check 2") < two.index("check 1")
    assert two.index("Differs") < two.index("<details>") < two.index("the total")
    assert "the app answered &quot;Question refused&quot;" in two and "422 (not accepted)" in two and "2 steps that prepared the data" in two
    assert "contains the record" in two and ">nothing<" in two and "found y.sh" in two and "someone" not in page
    assert "What did not pass (2)" in page and "For 1 of them the test itself stopped" in page
    report(code, "results")
    kept = (code / ".elixa/results/results.json").read_text()
    assert "eyJ" not in kept and "The test itself stopped" in kept


def test_our_own_code_comes_first_and_packages_are_a_list(tmp_path):
    code = folder(tmp_path)
    s = code / ".elixa/sprints/BUILD"
    head = sh(code, "rev-parse", "HEAD")
    lib = {"id": "CVE-9", "package": "lib", "installed": "1", "fixed": "2", "severity": "CRITICAL", "title": "x", "target": "repository"}
    base = {**lib, "id": "CVE-8", "package": "os", "fixed": "", "target": "db:1"}
    scan = {"kind": "scan", "at": "2026-12-26T11:00:00", "commit": head, "images_from": "round-1", "counts": {"CRITICAL": 2}, "secrets": [], "setup": [], "findings": [lib, base],
            "targets": [{"target": "repository", "scanned": True}, {"target": "db:1", "scanned": True, "services": ["db"], "built": False, "ran": head}]}
    quality = {"kind": "quality", "at": "2026-12-26T11:00:00", "ok": True, "commit": head, "coverage": [], "static": [{"name": "Guard", "status": "pass", "security": True}]}
    (s / "scan-1.json").write_text(json.dumps(scan))
    (s / "quality-1.json").write_text(json.dumps(quality))
    got = report(code, "vulnerability")[2]["reports"]["vulnerability"]
    page = (code / "docs/reports/vulnerability-report.html").read_text()
    assert got["summary"] == "our own code: no finding; packages: 1 to upgrade" and not got["ok"]
    assert page.index("Our own code") < page.index("Upgrade these") < page.index("listed only") < page.index("CVE-8")
    # a weakness nobody has repaired yet is listed, and does not make the app's result red
    (s / "scan-1.json").write_text(json.dumps({**scan, "findings": [base]}))
    assert report(code, "vulnerability")[2]["reports"]["vulnerability"]["ok"]
    # never "no finding" for code that no security check looked at
    (s / "quality-1.json").write_text(json.dumps({**quality, "static": [{"name": "Style", "status": "pass"}]}))
    got = report(code, "vulnerability")[2]["reports"]["vulnerability"]
    assert not got["ok"] and "not all of it checked" in got["summary"]
    # one check that reads all of the code: the style check beside it is no gap; a helper script's finding is listed, and is no fault of the app
    f = {"rule": "r1", "file": "scripts/x.py", "line": 3, "weight": "ERROR", "what": "Helper trouble. More words", "helper": True}
    every = {"name": "Opengrep", "status": "pass", "security": True, "whole": True, "unread": [], "partly": [], "findings": [f]}
    both = lambda x: (s / "quality-1.json").write_text(json.dumps({**quality, "static": [{"name": "Style", "status": "pass"}, x]}))
    both(every)
    got, page = report(code, "vulnerability")[2]["reports"]["vulnerability"], (code / "docs/reports/vulnerability-report.html").read_text()
    assert got["ok"] and "not all of it" not in got["summary"] and "Not checked for security" not in page and "not in the app" in page and "Helper trouble" in page
    both({**every, "unread": [".swift"]})
    assert "not all of it checked" in report(code, "vulnerability")[2]["reports"]["vulnerability"]["summary"]
    both({**every, "status": "fail", "findings": [{**f, "file": "src/a.tsx", "helper": False}]})
    got = report(code, "vulnerability")[2]["reports"]["vulnerability"]
    assert not got["ok"] and "security findings" in got["summary"]
    both({**every, "status": "notrun", "findings": []})
    assert "not all of it checked" in report(code, "vulnerability")[2]["reports"]["vulnerability"]["summary"]
    (s / "quality-1.json").write_text(json.dumps(quality))
    # a serious finding in our own setup files is ours
    bad = {"file": "Dockerfile", "line": 1, "rule": "DS-1", "title": "runs as root", "fix": "add a user", "severity": "HIGH"}
    (s / "scan-1.json").write_text(json.dumps({**scan, "setup": [bad]}))
    assert "1 serious setup findings" in report(code, "vulnerability")[2]["reports"]["vulnerability"]["summary"]


def test_the_fix_list_says_what_came_of_each_cause(tmp_path):
    code = folder(tmp_path)
    round_(code, 1, ALL)
    s = code / ".elixa/sprints/BUILD"
    item = lambda i, cycle, state, key, n, **more: {"id": i, "cycle": cycle, "at": "2026-12-26T10:01:30", "kind": "app", "row": key, "cause": f"cause {i}", "do": "x", "state": state,
                                                    "tests": [f"{key}.spec.ts::AC-{n} check {n}"], **more}
    (s / "fix-list.json").write_text(json.dumps({"items": [item("1-C1", 1, "changed", "RQ-2", 2), item("1-C2", 1, "changed", "RQ-3", 1), item("1-C3", 1, "left", "RQ-1", 1, note="too large")]}))
    outcomes = lambda: {f["id"]: f["outcome"] for f in json.loads((code / ".elixa/results/results.json").read_text())["fixes"]}
    report(code, "results")
    assert outcomes() == {"1-C1": "changed", "1-C2": "changed", "1-C3": "solved"}         # nothing ran since the change
    round_(code, 2, [("✓", "RQ-2", 2), ("✘", "RQ-3", 1)], scope="failed-only")
    report(code, "results")
    assert outcomes() == {"1-C1": "solved", "1-C2": "still", "1-C3": "solved"}
    # the next cycle takes the failure over: it is one entry, not two
    kept = json.loads((s / "fix-list.json").read_text())["items"]
    (s / "fix-list.json").write_text(json.dumps({"items": kept + [item("2-C1", 2, "open", "RQ-3", 1)]}))
    rc, out, rec = report(code, "fixes")
    page = (code / rec["reports"]["fixes"]["file"]).read_text()
    assert rc == 0 and "1-C2" not in page and page.index("2-C1") < page.index("1-C1") and "not for the customer" in page, out


def test_a_parked_requirement_is_not_proven_and_says_why(tmp_path):
    code = folder(tmp_path)
    round_(code, 1, [x for x in ALL if x[1] != "RQ-3"], parked_tests={"RQ-3": "the speed test comes later"})
    report(code, "results")
    q = next(x for x in json.loads((code / ".elixa/results/results.json").read_text())["requirements"] if x["key"] == "RQ-3")
    assert q["result"] == "not proven" and any("parked: the speed test comes later" in w for w in q["not_run"]), q
