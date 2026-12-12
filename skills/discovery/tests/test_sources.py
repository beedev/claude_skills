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
    work = root / ".discovery"
    (work / "digests").mkdir(parents=True)
    (work / "digests" / "B09.json").write_text("{}")                   # an earlier run's digest
    os.utime(work / "digests" / "B09.json", (1, 1))
    _scan(root, src)
    (work / "digests" / "B01.json").write_text("{}")
    (work / "skeleton.json").write_text(json.dumps({"features": [{"id": "ENR", "title": "Enrolment", "sections": []}]}))
    (work / "features").mkdir()
    (work / "features" / "ENR.json").write_text("{}")
    r = subprocess.run([sys.executable, str(SCRIPT), "progress", "--root", str(root)], capture_output=True, text=True)
    p = json.loads(r.stdout)
    assert p["digests"] == ["B01"] and p["features"] == ["ENR"] and p["skeleton"][0]["id"] == "ENR"
