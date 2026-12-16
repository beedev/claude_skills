#!/usr/bin/env python3
"""Take stock of a customer's source material for /discovery. Uses no model, so the result is the same every time.

    python3 sources.py scan --root <planning folder> <source folder> [<source folder> ...] [--update]
    python3 sources.py show --root <planning folder> F003-012 [F003-013 ...]

`scan` writes .discovery/ in the planning folder:
  sources.json   every file: id, path, kind, sha256, size, date, folder, trust guess, sections, duplicate_of,
                 status (new | changed | same | removed, against the previous scan), unread reason
  text/<id>.txt  the file as text, split into numbered sections: a line "=== [F003-012] ===" opens section 12 of
                 file F003. Agents cite these ids, and the reverse check reads them.
  sheets/*.jpg   contact sheets: 9 kept screenshots to an image, each tile labelled with its file name
  sources.md     the same inventory for a person to read

Why sections: a 1.5-hour workshop transcript is about 25,000 tokens. A feature pass must read only the parts about
its feature, so every part needs an address. Why contact sheets: a folder of 2,000 screenshots cannot be looked at
one by one; near-duplicate frames are dropped (a 64-bit difference hash, Pillow only) and the rest are tiled, so one
look covers 9 screens.

Word, Excel, PowerPoint and PDF need python-docx, openpyxl, python-pptx and pypdf; old .xls needs xlrd. A file whose
reader is missing is listed as unread, with the reason, never skipped silently.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SECTION_CHARS = 2500          # about 600 tokens: small enough to cite precisely, big enough to keep a thought whole
NEAR_DUP_BITS = 6             # difference-hash distance at or below which two screenshots count as the same screen
TILES = 9                     # screenshots per contact sheet (3 x 3)
BATCH_SECTIONS = 70           # sections per digest agent (about 45,000 tokens of reading)
SHEETS_PER_AGENT = 6
SHEET_CAP = 54                # at most 6 sheets per folder; the rest are sampled out and counted
MAX_ROWS = 4000               # rows kept per spreadsheet sheet; more are counted and noted as not kept

TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".yaml", ".yml", ".html", ".htm", ".vtt", ".srt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}

# A first guess at how much to trust a file, from its name. A person corrects it on the Discovery tab
# (.discovery/trust.json wins). The guess only orders evidence; it never decides a conflict (conflicts are decisions).
TRUST_RULES = [
    ("our-notes", r"(proposal|estimat|\bkt\b|kt_|pre[- ]?sales|rfp|question[s _-]*log|htc)"),
    ("workshop", r"(requirement gathering|workshop|deep[- ]?dive|walkthrough|transcript|discussion|\bmom\b|minutes|meeting)"),
    ("customer", r"(brd|scope|permission|hierarchy|upload|example|policy|sow|contract|index)"),
]


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _trust(rel: str) -> str:
    low = rel.lower()
    for name, pat in TRUST_RULES:
        if re.search(pat, low):
            return name
    return "unknown"


def _kind(p: Path) -> str:
    ext = p.suffix.lower()
    if ext == ".docx":
        return "word"
    if ext in (".xlsx", ".xlsm"):
        return "excel"
    if ext == ".xls":
        return "excel-old"
    if ext == ".pptx":
        return "powerpoint"
    if ext == ".pdf":
        return "pdf"
    if ext in TEXT_EXT:
        return "text"
    if ext in IMAGE_EXT:
        return "image"
    return "other"


# ---------------------------------------------------------------- text extraction (each returns a list of blocks)

def _word(p: Path) -> List[str]:
    import docx  # python-docx
    d = docx.Document(str(p))
    out: List[str] = []
    body = d.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = "".join(n.text or "" for n in child.iter() if n.tag.endswith("}t")).strip()
            if t:
                out.append(t)
        elif tag == "tbl":
            rows = []
            for tr in child.iter():
                if not tr.tag.endswith("}tr"):
                    continue
                cells = []
                for tc in tr.iter():
                    if tc.tag.endswith("}tc"):
                        cells.append(" ".join("".join(n.text or "" for n in tc.iter() if n.tag.endswith("}t")).split()))
                rows.append("\t".join(cells))
            if rows:
                out.append("[table]\n" + "\n".join(rows))
    return out


def _rows_to_blocks(sheet: str, rows: List[List[Any]], total: int) -> List[str]:
    out = [f"## Sheet: {sheet} ({total} rows)"]
    for r in rows:
        vals = ["" if v is None else " ".join(str(v).split()) for v in r]
        while vals and not vals[-1]:
            vals.pop()
        if any(vals):
            out.append("\t".join(vals))
    if total > len(rows):
        out.append(f"[{total - len(rows)} more rows not kept]")
    return out


def _excel(p: Path) -> List[str]:
    import openpyxl
    wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
    out: List[str] = []
    for ws in wb.worksheets:
        rows, total = [], 0
        for r in ws.iter_rows(values_only=True):
            total += 1
            if len(rows) < MAX_ROWS:
                rows.append(list(r))
        out += _rows_to_blocks(ws.title, rows, total)
    return out


def _excel_old(p: Path) -> List[str]:
    import xlrd
    wb = xlrd.open_workbook(str(p))
    out: List[str] = []
    for ws in wb.sheets():
        rows = [ws.row_values(i) for i in range(min(ws.nrows, MAX_ROWS))]
        out += _rows_to_blocks(ws.name, rows, ws.nrows)
    return out


def _powerpoint(p: Path) -> List[str]:
    from pptx import Presentation
    out: List[str] = []
    for i, slide in enumerate(Presentation(str(p)).slides, 1):
        parts = []
        for sh in slide.shapes:
            if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
                parts.append(sh.text_frame.text.strip())
            if getattr(sh, "has_table", False):
                parts.append("\n".join("\t".join(c.text.strip() for c in row.cells) for row in sh.table.rows))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            parts.append("Notes: " + slide.notes_slide.notes_text_frame.text.strip())
        if parts:
            out.append(f"## Slide {i}\n" + "\n".join(parts))
    return out


def _pdf(p: Path) -> List[str]:
    from pypdf import PdfReader
    return [f"## Page {i}\n{(pg.extract_text() or '').strip()}" for i, pg in enumerate(PdfReader(str(p)).pages, 1)]


def _plain(p: Path) -> List[str]:
    return [b for b in re.split(r"\n\s*\n", p.read_text(errors="replace")) if b.strip()]


READERS = {"word": _word, "excel": _excel, "excel-old": _excel_old, "powerpoint": _powerpoint, "pdf": _pdf,
           "text": _plain}


def _sections(blocks: List[str]) -> List[str]:
    """Group blocks into sections of about SECTION_CHARS, never splitting a block unless it alone is too long."""
    secs: List[str] = []
    cur = ""
    for b in blocks:
        while len(b) > SECTION_CHARS * 2:              # a huge table or paragraph: cut it on line boundaries
            cut = b.rfind("\n", 0, SECTION_CHARS * 2)
            cut = cut if cut > SECTION_CHARS // 2 else SECTION_CHARS * 2
            if cur:
                secs.append(cur)
                cur = ""
            secs.append(b[:cut])
            b = b[cut:].lstrip("\n")
        if cur and len(cur) + len(b) > SECTION_CHARS:
            secs.append(cur)
            cur = ""
        cur = f"{cur}\n\n{b}" if cur else b
    if cur:
        secs.append(cur)
    return secs


# ---------------------------------------------------------------- screenshots

def _dhash(p: Path) -> Optional[int]:
    from PIL import Image
    try:
        with Image.open(p) as im:
            g = im.convert("L").resize((9, 8))
            px = list(g.getdata())
    except Exception:
        return None
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return bits


def _contact_sheets(images: List[Dict[str, Any]], root: Path, out_dir: Path) -> List[Dict[str, Any]]:
    """Tile kept screenshots, folder by folder, 9 to a sheet. Returns the sheets with the image ids on each."""
    from PIL import Image, ImageDraw
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.jpg"):
        old.unlink()
    sheets: List[Dict[str, Any]] = []
    by_folder: Dict[str, List[Dict[str, Any]]] = {}
    for im in images:
        if im.get("near_duplicate_of") or im.get("duplicate_of"):
            continue
        by_folder.setdefault(im["folder"], []).append(im)
    tile_w, tile_h, label = 500, 320, 22
    for folder, ims in sorted(by_folder.items()):
        slug = re.sub(r"[^A-Za-z0-9]+", "-", folder).strip("-") or "top"
        for n in range(0, len(ims), TILES):
            group = ims[n:n + TILES]
            sheet = Image.new("RGB", (tile_w * 3, (tile_h + label) * 3), "white")
            draw = ImageDraw.Draw(sheet)
            for i, im in enumerate(group):
                x, y = (i % 3) * tile_w, (i // 3) * (tile_h + label)
                try:
                    with Image.open(root / im["path"]) as src:
                        src = src.convert("RGB")
                        src.thumbnail((tile_w - 6, tile_h - 6))
                        sheet.paste(src, (x + 3, y + label))
                except Exception:
                    pass
                draw.text((x + 4, y + 4), f'{im["id"]} {Path(im["path"]).name}'[:70], fill="black")
            sid = f"{slug}-{n // TILES + 1:02d}"
            sheet.save(out_dir / f"{sid}.jpg", quality=80)
            sheets.append({"id": sid, "folder": folder, "images": [im["id"] for im in group],
                           "file": f".discovery/sheets/{sid}.jpg"})
    return sheets


# ---------------------------------------------------------------- scan

def scan(root: Path, sources: List[Path], update: bool) -> Dict[str, Any]:
    work = root / ".discovery"
    text_dir = work / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    prev_path = work / "sources.json"
    prev = json.loads(prev_path.read_text()) if prev_path.exists() else {}
    prev_files = {f["path"]: f for f in prev.get("files", [])}
    trust_over = {}
    if (work / "trust.json").exists():
        trust_over = json.loads((work / "trust.json").read_text())

    found: List[Path] = []
    for src in sources:
        src = src.expanduser().resolve()
        if src.is_file():
            found.append(src)
        else:
            found += [p for p in sorted(src.rglob("*")) if p.is_file()]
    found = [p for p in found if p.name not in SKIP_NAMES and not p.name.startswith("~$")
             and not any(part.startswith(".") for part in p.parts)]

    # one common base, so a path in sources.json is relative and stable between scans
    import os
    roots = [s.expanduser().resolve() for s in sources]
    base = Path(os.path.commonpath([str(r) for r in roots])) if roots else root
    if base.is_file():
        base = base.parent

    # ids: a file keeps its id across scans (matched by path); new files take the next free number
    used = {f["id"] for f in prev_files.values()}
    next_f = max([int(i[1:]) for i in used if i.startswith("F")] + [0]) + 1
    next_i = max([int(i[1:]) for i in used if i.startswith("I")] + [0]) + 1

    files: List[Dict[str, Any]] = []
    by_sha: Dict[str, str] = {}
    for p in found:
        rel = str(p.relative_to(base))
        kind = _kind(p)
        old = prev_files.get(rel)
        sha = _sha(p)
        if old:
            fid = old["id"]
        elif kind == "image":
            fid, next_i = f"I{next_i:04d}", next_i + 1
        else:
            fid, next_f = f"F{next_f:03d}", next_f + 1
        rec: Dict[str, Any] = {
            "id": fid, "path": rel, "abs": str(p), "kind": kind, "sha256": sha, "size": p.stat().st_size,
            "date": datetime.fromtimestamp(p.stat().st_mtime).date().isoformat(),
            "folder": str(Path(rel).parent) if str(Path(rel).parent) != "." else "",
            "trust": trust_over.get(rel) or _trust(rel),
            "status": "same" if old and old.get("sha256") == sha else ("changed" if old else "new"),
        }
        if not update and not prev:
            rec["status"] = "new"
        if sha in by_sha:
            rec["duplicate_of"] = by_sha[sha]
        else:
            by_sha[sha] = fid
        files.append(rec)

    # text, sections
    for rec in files:
        if rec["kind"] in ("image", "other") or rec.get("duplicate_of"):
            if rec["kind"] == "other":
                rec["unread"] = f"no reader for {Path(rec['path']).suffix or 'this file'}"
            continue
        out = text_dir / f"{rec['id']}.txt"
        if rec["status"] == "same" and out.exists() and prev_files.get(rec["path"], {}).get("sections"):
            rec["sections"] = prev_files[rec["path"]]["sections"]
            continue
        try:
            blocks = READERS[rec["kind"]](Path(rec["abs"]))
        except ImportError as e:
            rec["unread"] = f"reader not installed: {e.name}"
            continue
        except Exception as e:  # a damaged or protected file: say so, go on
            rec["unread"] = f"could not read: {type(e).__name__}: {str(e)[:120]}"
            continue
        secs = _sections(blocks)
        rec["sections"] = len(secs)
        with out.open("w") as f:
            f.write(f"# {rec['path']}\n")
            for n, s in enumerate(secs, 1):
                f.write(f"\n=== [{rec['id']}-{n:03d}] ===\n{s}\n")

    # screenshots: near-duplicates within a folder, in name order (screens are captured in sequence)
    images = [r for r in files if r["kind"] == "image" and not r.get("duplicate_of")]
    last: Dict[str, Any] = {}
    for im in sorted(images, key=lambda r: r["path"]):
        h = _dhash(Path(im["abs"]))
        if h is None:
            im["unread"] = "not an image Pillow can open"
            continue
        im["dhash"] = f"{h:016x}"
        keep = last.get(im["folder"])
        if keep and bin(int(keep["dhash"], 16) ^ h).count("1") <= NEAR_DUP_BITS:
            im["near_duplicate_of"] = keep["id"]
        else:
            last[im["folder"]] = im

    # a spreadsheet that names many of the screenshots is the customer's screen index: the skeleton uses it
    names = {Path(r["path"]).name.lower() for r in images}
    names |= {Path(r["path"]).stem.lower() for r in images}
    for rec in files:
        if rec["kind"] in ("excel", "excel-old") and rec.get("sections"):
            txt = (text_dir / f"{rec['id']}.txt").read_text(errors="replace").lower()
            hits = sum(1 for n in names if n and n in txt)
            if hits >= 20:
                rec["screen_index"] = hits

    # a screenshot the customer's index describes is read from the index, not looked at; the rest are sampled evenly,
    # at most SHEET_CAP per folder, and how many were left out is recorded (no silent caps)
    idx_text = " ".join((text_dir / f"{r['id']}.txt").read_text(errors="replace").lower()
                        for r in files if r.get("screen_index"))
    for im in images:
        n = Path(im["path"]).name.lower()
        if idx_text and (n in idx_text or Path(n).stem in idx_text):
            im["indexed"] = True
    pending = [im for im in images if not im.get("near_duplicate_of") and not im.get("indexed") and not im.get("unread")]
    by_f: Dict[str, List[Dict[str, Any]]] = {}
    for im in pending:
        by_f.setdefault(im["folder"], []).append(im)
    for folder, ims in by_f.items():
        if len(ims) > SHEET_CAP:
            step = len(ims) / SHEET_CAP
            keep = {ims[int(k * step)]["id"] for k in range(SHEET_CAP)}
            for im in ims:
                if im["id"] not in keep:
                    im["not_sampled"] = True
    tiled = [im for im in pending if not im.get("not_sampled")]
    sheets = _contact_sheets(tiled, base, work / "sheets") if tiled else []

    removed = [dict(f, status="removed") for path, f in prev_files.items() if path not in {r["path"] for r in files}]
    inv = {
        "scanned_at": _now(), "base": str(base), "sources": [str(s) for s in sources], "update": update,
        "files": files + removed, "sheets": sheets,
        "counts": {
            "files": len(files),
            "text_files": sum(1 for r in files if r.get("sections")),
            "sections": sum(r.get("sections", 0) for r in files),
            "images": len(images),
            "images_kept": sum(1 for r in images if not r.get("near_duplicate_of") and not r.get("unread")),
            "duplicates": sum(1 for r in files if r.get("duplicate_of")),
            "unread": sum(1 for r in files if r.get("unread")),
            "new": sum(1 for r in files if r["status"] == "new"),
            "changed": sum(1 for r in files if r["status"] == "changed"),
            "removed": len(removed),
            "screen_indexes": sum(1 for r in files if r.get("screen_index")),
            "images_indexed": sum(1 for r in images if r.get("indexed")),
            "images_not_sampled": sum(1 for r in images if r.get("not_sampled")),
            "images_tiled": len(tiled),
        },
    }
    inv["batches"] = _batches(inv, work / "digests")
    prev_path.write_text(json.dumps(inv, indent=1))
    (work / "sources.md").write_text(_markdown(inv))
    return inv


def _batches(inv: Dict[str, Any], digests: Path) -> List[Dict[str, Any]]:
    """Group the reading into digest batches: small files together, a big file split by section range, sheets in
    groups. In update mode only new and changed files are batched, only sheets that hold a new or changed
    screenshot, and batch ids go on after the digests already written (a new B01 would overwrite or be skipped as
    the old B01)."""
    def last(prefix: str) -> int:
        if not inv["update"] or not digests.is_dir():
            return 0
        nums = [int(p.stem[1:]) for p in digests.glob(f"{prefix}*.json") if p.stem[1:].isdigit()]
        return max(nums + [0])
    b0, s0 = last("B"), last("S")
    out: List[Dict[str, Any]] = []
    cur: List[str] = []
    n = 0

    def bid() -> str:
        return f"B{b0 + sum(1 for x in out if x['id'].startswith('B')) + 1:02d}"
    texts = [r for r in inv["files"] if r.get("sections") and r["status"] != "removed"
             and (not inv["update"] or r["status"] in ("new", "changed"))]
    for r in sorted(texts, key=lambda x: -x["sections"]):
        k = r["sections"]
        if k > BATCH_SECTIONS:
            for lo in range(1, k + 1, BATCH_SECTIONS):
                hi = min(k, lo + BATCH_SECTIONS - 1)
                out.append({"id": bid(), "sections": [f"{r['id']}-{lo:03d}..{hi:03d}"]})
            continue
        if n + k > BATCH_SECTIONS and cur:
            out.append({"id": bid(), "sections": cur})
            cur, n = [], 0
        cur.append(f"{r['id']}-001..{k:03d}")
        n += k
    if cur:
        out.append({"id": bid(), "sections": cur})
    sheets = inv.get("sheets", [])
    if inv["update"]:
        fresh = {r["id"] for r in inv["files"] if r["kind"] == "image" and r["status"] in ("new", "changed")}
        sheets = [s for s in sheets if fresh & set(s.get("images", []))]
    for i in range(0, len(sheets), SHEETS_PER_AGENT):
        out.append({"id": f"S{s0 + i // SHEETS_PER_AGENT + 1:02d}",
                    "sheets": [x["file"] for x in sheets[i:i + SHEETS_PER_AGENT]]})
    return out


def _markdown(inv: Dict[str, Any]) -> str:
    c = inv["counts"]
    lines = [
        "# Sources", "",
        f"Scanned {inv['scanned_at']} from {', '.join(inv['sources'])}.", "",
        f"{c['files']} files: {c['text_files']} read as text ({c['sections']} sections), {c['images']} screenshots "
        f"({c['images_kept']} kept after near-duplicates; {c['images_indexed']} described by the customer's screen index; "
        f"{c['images_tiled']} on {len(inv['sheets'])} contact sheets; {c['images_not_sampled']} not sampled), "
        f"{c['duplicates']} exact duplicates skipped, {c['unread']} unread."
        + (f" Since the last scan: {c['new']} new, {c['changed']} changed, {c['removed']} removed." if inv["update"] else ""),
        "", "| Id | File | Kind | Trust | Sections | Status | Note |", "|---|---|---|---|---|---|---|",
    ]
    for r in inv["files"]:
        if r["kind"] == "image":
            continue
        note = ("duplicate of " + r["duplicate_of"]) if r.get("duplicate_of") else r.get("unread", "")
        if r.get("screen_index"):
            note = f"screen index: names {r['screen_index']} screenshots"
        lines.append(f"| {r['id']} | {r['path']} | {r['kind']} | {r['trust']} | {r.get('sections', '')} | "
                     f"{r['status']} | {note} |")
    folders: Dict[str, List[int]] = {}
    for r in inv["files"]:
        if r["kind"] == "image":
            f = folders.setdefault(r["folder"] or "(top)", [0, 0])
            f[0] += 1
            f[1] += 0 if (r.get("near_duplicate_of") or r.get("duplicate_of")) else 1
    if folders:
        lines += ["", "| Screenshot folder | Screenshots | Kept |", "|---|---|---|"]
        lines += [f"| {k} | {v[0]} | {v[1]} |" for k, v in sorted(folders.items())]
    return "\n".join(lines) + "\n"


def show(root: Path, ids: List[str]) -> int:
    """Print the named sections. A feature pass reads its sources this way."""
    want: Dict[str, set] = {}
    for i in ids:
        m = re.fullmatch(r"(F\d{3})-(\d{3})(?:\.\.(\d{3}))?", i)
        if not m:
            print(f"! not a section id: {i}", file=sys.stderr)
            continue
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        want.setdefault(m.group(1), set()).update(range(lo, hi + 1))
    for fid, nums in want.items():
        p = root / ".discovery" / "text" / f"{fid}.txt"
        if not p.exists():
            print(f"! no text for {fid}", file=sys.stderr)
            continue
        parts = re.split(r"\n=== \[(F\d{3})-(\d{3})\] ===\n", p.read_text(errors="replace"))
        print(parts[0].strip())
        for k in range(1, len(parts) - 2, 3):
            if int(parts[k + 1]) in nums:
                print(f"\n=== [{parts[k]}-{parts[k + 1]}] ===\n{parts[k + 2].rstrip()}")
    return 0


def progress(root: Path) -> dict:
    """The work a run already finished, read from its files, counting only what was written since the last scan
    (older files belong to an earlier run): digests (batch ids), whether the lead's plan exists, evidence notes
    (module codes), written groups (group ids, the markdown and its index both there), the design notes, the front."""
    work, out = root / ".discovery", root / "inputs" / "discovery"
    inv = work / "sources.json"
    since = inv.stat().st_mtime if inv.exists() else 0
    new = lambda p: p.exists() and p.stat().st_mtime >= since
    stems = lambda d, ext="json": sorted(f.stem for f in (d).glob(f"*.{ext}") if new(f))
    plan = {}
    if new(work / "plan.json"):
        try:
            plan = json.loads((work / "plan.json").read_text())
        except ValueError:
            plan = {}
    groups = [g["id"] for g in plan.get("groups", [])
              if new(work / "groups" / f"{g['id']}.json") and new(out / "groups" / g.get("file", "-"))]
    return {"digests": stems(work / "digests"), "plan": bool(plan.get("groups")),
            "evidence": stems(work / "evidence", "md") if plan else [], "groups": groups,
            "design": ["design"] if plan and new(out / "design.md") else [],
            "front": new(out / "00-front.md"), "review": new(work / "review.md")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--root", required=True)
    s.add_argument("--update", action="store_true")
    s.add_argument("sources", nargs="+")
    sh = sub.add_parser("show")
    sh.add_argument("--root", required=True)
    sh.add_argument("ids", nargs="+")
    pr = sub.add_parser("progress")     # what a stopped run already wrote: /discovery resume passes it to the workflow
    pr.add_argument("--root", required=True)
    a = ap.parse_args()
    root = Path(a.root).expanduser().resolve()
    if a.cmd == "progress":
        print(json.dumps(progress(root)))
        return 0
    if a.cmd == "scan":
        inv = scan(root, [Path(x) for x in a.sources], a.update)
        c = inv["counts"]
        print(f"OK {c['files']} files, {c['text_files']} as text ({c['sections']} sections), "
              f"screenshots {c['images']}: {c['images_indexed']} in an index, {c['images_tiled']} on {len(inv['sheets'])} sheets, "
              f"{c['images_not_sampled']} not sampled, "
              f"{c['duplicates']} duplicates, {c['unread']} unread, {c['screen_indexes']} screen index(es)"
              + (f"; {c['new']} new, {c['changed']} changed, {c['removed']} removed" if a.update else ""))
        for r in inv["files"]:
            if r.get("unread"):
                print(f"UNREAD {r['id']} {r['path']}: {r['unread']}")
        return 0
    return show(root, a.ids)


if __name__ == "__main__":
    sys.exit(main())
