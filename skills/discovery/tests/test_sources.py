"""sources.py from where a run starts: a folder of customer material in, the inventory out. Real files, the real
script (subprocess), no stand-ins. Needs python-docx, openpyxl and Pillow (an Elixa install has them)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

docx = pytest.importorskip("docx")
openpyxl = pytest.importorskip("openpyxl")
Image = pytest.importorskip("PIL.Image")
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sources.py"


def _material(src: Path):
    src.mkdir()
    d = docx.Document()
    d.add_heading("Workshop 1: enrolment", 1)
    for i in range(40):
        d.add_paragraph(f"Line {i}: a learner enrols in a course and the manager approves it within two days.")
    d.save(src / "Workshop 1.docx")
    shutil.copy(src / "Workshop 1.docx", src / "Workshop 1 (copy).docx")      # an exact duplicate
    wb = openpyxl.Workbook()
    wb.active.append(["Course", "Owner"])
    wb.active.append(["Safety 101", "HR"])
    wb.save(src / "Courses.xlsx")
    shots = src / "Day1"
    shots.mkdir()
    for n, shade in (("a.png", 10), ("b.png", 12)):                             # near-identical screenshots
        img = Image.new("RGB", (200, 120), (shade, shade, shade))
        img.paste((250, 250, 250), (20, 20, 120, 60))
        img.save(shots / n)


def _scan(root, src, *extra):
    r = subprocess.run([sys.executable, str(SCRIPT), "scan", "--root", str(root), str(src), *extra],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads((root / ".discovery" / "sources.json").read_text())


def test_scan_reads_text_skips_duplicates_and_batches(tmp_path):
    src, root = tmp_path / "src", tmp_path / "plan"
    root.mkdir()
    _material(src)
    inv = _scan(root, src)
    files = {Path(f["path"]).name: f for f in inv["files"]}
    pair = [files["Workshop 1.docx"], files["Workshop 1 (copy).docx"]]
    kept, dup = sorted(pair, key=lambda f: bool(f.get("duplicate_of")))     # whichever sorts first is kept
    assert kept["sections"] >= 1 and kept["id"].startswith("F")
    assert dup["duplicate_of"] == kept["id"]
    assert files["Courses.xlsx"]["sections"] >= 1
    assert inv["counts"]["duplicates"] == 1
    assert list((root / ".discovery" / "sheets").glob("*.jpg"))                # contact sheets for the screenshots
    batched = " ".join(json.dumps(b) for b in inv["batches"])
    assert f'"{kept["id"]}' in batched and f'"{dup["id"]}' not in batched
    # `show` gives an agent one section by its address
    sec = f'{kept["id"]}-001'
    r = subprocess.run([sys.executable, str(SCRIPT), "show", "--root", str(root), sec], capture_output=True, text=True)
    assert "enrols in a course" in r.stdout


def test_update_batches_only_new_and_changed_files(tmp_path):
    src, root = tmp_path / "src", tmp_path / "plan"
    root.mkdir()
    _material(src)
    first = _scan(root, src)
    ids = {Path(f["path"]).name: f["id"] for f in first["files"]}
    d = docx.Document()
    d.add_paragraph("Workshop 2: a decline sends the request back one step.")
    d.save(src / "Workshop 2.docx")
    inv = _scan(root, src, "--update")
    files = {Path(f["path"]).name: f for f in inv["files"]}
    assert files["Workshop 2.docx"]["status"] == "new"
    assert files["Courses.xlsx"]["status"] == "same" and files["Courses.xlsx"]["id"] == ids["Courses.xlsx"]
    batched = " ".join(json.dumps(b) for b in inv["batches"])
    assert files["Workshop 2.docx"]["id"] in batched and ids["Courses.xlsx"] not in batched


def test_progress_reports_only_work_written_since_the_last_scan(tmp_path):
    """/discovery resume goes on from a stopped run's files; files from before the scan belong to an earlier run."""
    import os
    src, root = tmp_path / "src", tmp_path / "plan"
    root.mkdir()
    _material(src)
    work, out = root / ".discovery", root / "inputs" / "discovery"
    (work / "digests").mkdir(parents=True)
    (work / "digests" / "B09.json").write_text("{}")                   # an earlier run's digest
    os.utime(work / "digests" / "B09.json", (1, 1))
    _scan(root, src)
    (work / "digests" / "B01.json").write_text("{}")
    (work / "plan.json").write_text(json.dumps({"groups": [
        {"id": "A", "file": "A-foundation.md", "modules": [{"code": "ENR"}, {"code": "ROL"}]},
        {"id": "B", "file": "B-learning.md", "modules": [{"code": "CRS"}]}]}))
    (work / "evidence").mkdir()
    (work / "evidence" / "ENR.md").write_text("# ENR evidence")
    (work / "groups").mkdir()
    (out / "groups").mkdir(parents=True)
    (work / "groups" / "A.json").write_text("{}")
    (out / "groups" / "A-foundation.md").write_text("# A")
    (work / "groups" / "B.json").write_text("{}")                       # its markdown is missing: not done
    r = subprocess.run([sys.executable, str(SCRIPT), "progress", "--root", str(root)], capture_output=True, text=True)
    p = json.loads(r.stdout)
    assert p["digests"] == ["B01"] and p["plan"] is True and p["evidence"] == ["ENR"]
    assert p["groups"] == ["A"] and p["design"] == [] and p["front"] is False


ASSEMBLE = SCRIPT.parent / "assemble.py"


def test_assemble_builds_the_brd_from_the_lead_and_the_writers(tmp_path):
    """A finished run's files in, the outputs Elixa reads out: the BRD is the front part then the functional groups,
    the technical group is its own document, and the completeness check sees what the evidence notes cite."""
    src, root = tmp_path / "src", tmp_path / "plan"
    root.mkdir()
    _material(src)
    inv = _scan(root, src)
    word = next(f for f in inv["files"] if f.get("sections") and not f.get("duplicate_of") and f["kind"] == "word")
    excel = next(f for f in inv["files"] if f["kind"] == "excel")
    work, out = root / ".discovery", root / "inputs" / "discovery"
    (work / "plan.json").write_text(json.dumps({"baseline": "the scope sheet", "groups": [
        {"id": "A", "title": "Learning", "file": "A-learning.md", "technical": False,
         "modules": [{"code": "ENR", "title": "Enrolment", "covers": "enrol and approve", "sections": []}]},
        {"id": "E", "title": "Technical", "file": "E-technical.md", "technical": True,
         "modules": [{"code": "NFR", "title": "Quality", "covers": "", "sections": []}]}]}))
    (work / "evidence").mkdir()
    cited = [f"{word['id']}-{n:03d}" for n in range(1, word["sections"] + 1)]
    (work / "evidence" / "ENR.md").write_text("# ENR evidence\n- WANTED: manager approves within two days — 1D 01:02 [" + "] [".join(cited) + "]")
    (out / "groups").mkdir(parents=True)
    (out / "00-front.md").write_text("# Requirements\n\nHow to read it.")
    (out / "groups" / "A-learning.md").write_text("# Learning\n\n## ENR. Enrolment\n| Id | Requirement | Priority | Sources |")
    (out / "groups" / "E-technical.md").write_text("# Technical\n\nNFR-01 page loads in 2 s.")
    (work / "groups").mkdir()
    (work / "groups" / "A.json").write_text(json.dumps({"requirements": [{"id": "ENR-01", "module": "ENR", "title": "Approve", "priority": "M"}],
                                                        "rules": [{"id": "ENR-BR-01", "text": "two days"}]}))
    (work / "groups" / "E.json").write_text(json.dumps({"requirements": [{"id": "NFR-01", "module": "NFR", "title": "Speed", "priority": "M"}]}))
    (work / "decisions.json").write_text(json.dumps([{"id": "D-01", "title": "Approval time", "sides": [{"says": "2 days", "source": "1D"}]}]))
    (work / "questions.json").write_text(json.dumps([{"id": "Q-01", "rank": 1, "text": "Who approves?", "blocks_signoff": True}]))
    r = subprocess.run([sys.executable, str(ASSEMBLE), "--root", str(root)], capture_output=True, text=True)
    assert r.stdout.startswith("OK 2 groups, 2 modules, 2 requirements, 1 rules, 1 decisions, 1 questions (1 block sign-off)"), r.stdout + r.stderr
    brd = (out / "brd.md").read_text()
    assert brd.index("How to read it") < brd.index("## Part 1. Learning") < brd.index("### 1.1 Enrolment (ENR)")
    assert brd.count("\n# ") == 0 and brd.startswith("# Requirements") and "NFR-01" not in brd   # one title
    import openpyxl
    wb = openpyxl.load_workbook(out / "brd.xlsx")
    assert wb.sheetnames == ["Overview", "Summary", "Modules", "Requirements", "Technical requirements", "Business rules",
                             "Decisions", "Settled conflicts", "Open questions", "Question disposition"]
    assert [c.value for c in wb["Technical requirements"][2]][0] == "NFR-01"          # technical on its own tab
    assert wb["Requirements"]["A2"].value == "ENR-01" and wb["Requirements"]["I2"].value == "Draft"
    assert wb["Requirements"].freeze_panes == "B2" and wb["Requirements"].auto_filter.ref
    assert "NFR-01" in (out / "technical-requirements.md").read_text()
    man = json.loads((out / "manifest.json").read_text())
    assert [o["input_type"] for o in man["outputs"]] == ["requirement-documents", "nfr"]   # no design.md yet
    assert man["scanned_at"] == inv["scanned_at"] and (out / "brd.xlsx").exists()
    rc = json.loads((work / "reverse-check.json").read_text())
    assert rc["used"] == len(cited) and all(s.startswith(excel["id"]) for s in rc["unmapped"])

    # linked to an Elixa project: the customer's workbook carries the project's name, the old one is gone, and the
    # manifest (what Elixa's Discovery tab lists) names the new file (Bharath, 13 Dec: "it stores as brd.xls")
    (root / ".elixa").mkdir(exist_ok=True)
    (root / ".elixa" / "planner.json").write_text(json.dumps({"projectName": "LMS Discovery"}))
    r = subprocess.run([sys.executable, str(ASSEMBLE), "--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (out / "LMS Discovery_BRD.xlsx").exists() and not (out / "brd.xlsx").exists()
    assert "inputs/discovery/LMS Discovery_BRD.xlsx" in json.loads((out / "manifest.json").read_text())["extras"]


def test_the_registers_are_the_one_copy_of_every_decision_and_question(tmp_path):
    """What Codex found in the LMS run (2026-12-12): an area document kept its own stale conflict section, a module
    range typed by hand was wrong, and an id was used for a decision that did not exist. The script now prints those
    sections from the registers and checks every reference."""
    root = tmp_path / "plan"
    work, out = root / ".discovery", root / "inputs" / "discovery"
    (work / "groups").mkdir(parents=True)
    (out / "groups").mkdir(parents=True)
    (work / "plan.json").write_text(json.dumps({"groups": [{"id": "A", "title": "Users", "file": "A.md", "technical": False,
        "modules": [{"code": "USR", "title": "User accounts", "covers": ""}]}]}))
    (out / "00-front.md").write_text("# Requirements\n\n## Module map\n<!-- module-map -->\n\n## Decisions\n<!-- decision-register -->\n\n"
                                     "## Top questions\n<!-- top-questions -->\n\n## Settled\n<!-- settled -->\n")
    (out / "groups" / "A.md").write_text("# Users\n\nUSR-16 waits on D-28 and D-99.\n\n| USR-02 | **Sign-in.** Crew sign in with MFA. | M | 2D 50:25 Gabriele [F057-020] |\n\n## Gaps, conflicts and open questions\n"
                                         "1. OLD: keep the DMS out (stale proposal)\n\n## Next area\ntext\n")
    (work / "groups" / "A.json").write_text(json.dumps({"requirements": [
        {"id": f"USR-{n:02d}", "module": "USR", "title": "t", "priority": "M"} for n in range(1, 17)]}))
    (work / "decisions.json").write_text(json.dumps([{"id": "D-28", "title": "DMS in scope", "baseline": "the scope sheet: MVP",
        "owner": "Jose", "affects": ["USR-16"], "sides": [{"says": "MVP", "source": "scope sheet"}]},
        {"id": "D-30", "title": "Password expiry", "status": "settled", "baseline": "60 days (workshop 2D)",
         "proposal": "our pre-sales said 90: corrected"}]))
    (work / "questions.json").write_text(json.dumps([{"id": "Q-01", "rank": 1, "group": "A", "text": "Who owns accounts?",
        "to": "Apollo IT", "blocks_signoff": True}]))
    r = subprocess.run([sys.executable, str(ASSEMBLE), "--root", str(root)], capture_output=True, text=True)
    assert "1 REFERENCE PROBLEMS" in r.stdout, r.stdout + r.stderr
    brd = (out / "brd.md").read_text()
    assert "OLD: keep the DMS out" not in brd and "## Next area" in brd           # the stale copy is gone, the rest kept
    assert "| D-28 | DMS in scope | the scope sheet: MVP | Jose |" in brd and "| Q-01 | 1 | Who owns accounts?" in brd
    assert "USR-01 to USR-16 (16)" in brd                                          # counted, not typed
    assert "OLD:" not in (out / "groups" / "A.md").read_text()                    # the group file agrees with the BRD
    man = json.loads((out / "manifest.json").read_text())
    assert man["reference_problems"] == ["D-99 is named in the documents but is in no register"]
    # a conflict the authority order settles is not a decision for the customer: its own table, not the register
    assert "| D-30 | Password expiry | 60 days (workshop 2D) |" in brd and man["counts"]["decisions"] == 1
    assert brd.count("D-30") == 1 and man["counts"]["settled"] == 1
    r2 = next(r for r in json.loads((out / "brd.json").read_text())["requirements"] if r["id"] == "USR-02")
    assert r2["text"].startswith("**Sign-in.**") and r2["sources"] == "2D 50:25 Gabriele [F057-020]"   # tracing kept
    assert "[F057-020]" not in brd and "<!--" not in brd
    sys.path.insert(0, str(SCRIPT.parent))
    import workbook as wbm
    assert wbm.plain("x [F005-009, F005-010]; **y**") == "x; y"            # a tag with several codes too                     # the customer's copy has no codes
    import openpyxl
    row = [c.value for c in openpyxl.load_workbook(out / "brd.xlsx")["Requirements"][3]]
    assert row[0] == "USR-02" and row[4] == "Sign-in. Crew sign in with MFA." and row[7] == "2D 50:25 Gabriele"
    assert not any("**" in str(v) for v in row)                              # clean text, no Markdown marks


def test_a_requirement_resting_only_on_our_own_material_must_be_an_assumption(tmp_path):
    """The authenticity check of the LMS BRD (2026-12-12) found details taken from our own pre-sales documents
    presented as the customer's. A whole requirement that only our material supports must be A: the assembly says so,
    from the section codes and the authority each source has in plan.json, whatever the project calls its sources."""
    root = tmp_path / "plan"
    work, out = root / ".discovery", root / "inputs" / "discovery"
    (work / "groups").mkdir(parents=True)
    (out / "groups").mkdir(parents=True)
    (work / "plan.json").write_text(json.dumps({
        "sources": [{"code": "MEET", "files": ["F001"], "authority": "workshop"},
                    {"code": "OURBRD", "files": ["F009", "F010"], "authority": "ours-presales"}],
        "groups": [{"id": "A", "title": "Orders", "file": "A.md", "technical": False,
                    "modules": [{"code": "ORD", "title": "Orders", "covers": ""}]}]}))
    (out / "00-front.md").write_text("# Requirements\n")
    (out / "groups" / "A.md").write_text(
        "# Orders\n\n| Id | Requirement | Priority | Sources |\n|---|---|---|---|\n"
        "| ORD-01 | **Cancel.** A buyer cancels. | M | MEET 4:10 Ana [F001-003]; OURBRD 2.1 [F009-004] |\n"
        "| ORD-02 | **Refund in 5 days.** | M | OURBRD 3.2 [F009-007]; OURBRD 1.1 [F010-002] |\n"
        "| ORD-03 | **Audit export.** | A | OURBRD 4.4 [F010-009] |\n")
    (work / "groups" / "A.json").write_text(json.dumps({"requirements": [
        {"id": f"ORD-0{n}", "module": "ORD", "title": "t", "priority": p} for n, p in ((1, "M"), (2, "M"), (3, "A"))]}))
    r = subprocess.run([sys.executable, str(ASSEMBLE), "--root", str(root)], capture_output=True, text=True)
    probs = json.loads((out / "manifest.json").read_text())["reference_problems"]
    assert len(probs) == 1 and probs[0].startswith("ORD-02 rests only on our own material (F009, F010)"), r.stdout + r.stderr
    assert "1 REFERENCE PROBLEMS" in r.stdout          # the lead sees it on the OK line and fixes it


def test_the_review_step_also_walks_the_customers_situations():
    """What falls between areas is found only by following whole situations; the walk runs beside the review."""
    root = Path(__file__).resolve().parent.parent
    js, walk = (root / "discovery.js").read_text(), (root / "prompts" / "walk.md").read_text()
    assert "step('walk.md'" in js and "step('review.md'" in js and "parallel(" in js
    for lens in ("Life of each main thing", "Hand-off", "Two places or two copies", "Absence", "Who sees it", "Time"):
        assert lens in walk
    assert "situations" in (root / "SKILL.md").read_text()
