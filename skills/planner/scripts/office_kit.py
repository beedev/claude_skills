#!/usr/bin/env python3
"""Make the deliverable kit: Word, Excel and PowerPoint copies of a project's planner documents, for people.

    cd <project> && python3 <skill>/scripts/office_kit.py [--out docs/kit] [--date YYYY-MM-DD] [--no-zip]

Why (Elixa todo 5a item 18 and 5c item 16, Bharath 2026-11-24 and 2026-11-29): Markdown and JSON are the source the
planner, Elixa and the builder read; customers read Office documents. This script renders fresh copies from that source
every time, so a copy never says something its source does not. Nobody edits a copy: a customer's change comes back as
feedback and the planner changes the source.

What it makes, in <out>/<date>/:
- word/       one .docx per document: planning (scope, personas), deliverables, feature and story designs, and an
              annex of the analyses. One house template: cover page (product, document, client, date, run, written and
              reviewed by), header and page-numbered footer, contents (Word fills it when the file is opened), heading,
              table, list and code styles. A ```text or ```mermaid block keeps its layout in a monospaced box.
- excel/      Requirements register (from docs/requirements/register.json: stories with acceptance, plus its other
              lists), NFR baseline, scope and personas (from their JSON), API endpoints (from the OpenAPI files), and
              one workbook for each table-heavy document with one sheet per table. The planner's own register workbook
              is copied as well when it exists.
- <Product>-Architecture.pptx   the architecture kit, 5 to 10 slides (scope, constraints, diagram, login, scalability,
              extensibility, deployment, risks and how each is handled, status), drawn from
              docs/deliverables/architecture-deck.json, which the planner's Architect writes from the planning
              documents and which is reviewed like any document. The diagram is PowerPoint shapes, so it can be edited.
- data-model/ schema.sql and the data model document when the project has them.
- README.md   what is in the kit and where each file came from; and, unless --no-zip, <Product>-Deliverable-Kit-<date>.zip.

Brand and names come from .elixa/kit.json when present: product, client, vendor, brand (hex), brandDark, tint, logo
(a PNG path), confidentiality. Without it: the folder name, a neutral navy, no logo.

Needs python-docx, openpyxl, python-pptx and PyYAML (the shared venv has them). Prints one JSON line
{ok, out, word, excel, slides, zip}; exits 1 when the project has no docs/ folder.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches
from pptx.util import Pt as PPt

# --------------------------------------------------------------------------------------------------------------------
# Which documents go where. Paths are relative to docs/; a missing file is skipped. Order is the reading order.
WORD_DOCS: List[Tuple[str, str]] = [
    ("planning/scope.md", "01 Scope"),
    ("planning/user-personas.md", "02 User personas"),
    ("deliverables/architecture-overview.md", "03 Architecture overview"),
    ("deliverables/architecture-decisions.md", "04 Architecture decisions"),
    ("deliverables/decision-log.md", "05 Decision log"),
    ("deliverables/nfr-baseline.md", "06 Non-functional requirements"),
    ("deliverables/threat-model.md", "07 Threat model"),
    ("deliverables/risks.md", "08 Risks"),
    ("deliverables/test-plan.md", "09 Test plan"),
    ("deliverables/acceptance-tests.md", "10 Acceptance tests"),
    ("deliverables/delivery-plan.md", "11 Delivery plan"),
    ("deliverables/api/README.md", "12 API guide"),
]
DESIGNS_DIR = "deliverables/feature-designs"
ANNEX_DOCS: List[Tuple[str, str]] = [
    ("analysis/requirements-validation.md", "A1 Requirements validation"),
    ("analysis/traceability-and-gaps.md", "A2 Traceability and gaps"),
    ("analysis/architecture-review.md", "A3 Architecture review"),
    ("analysis/data-model-vs-prototype.md", "A4 Data model against the prototype"),
    ("analysis/nfr-persona-gaps.md", "A5 NFR and persona gaps"),
    ("analysis/requirements-documents-coverage.md", "A6 Requirements documents coverage"),
]
TABLE_WORKBOOK_MIN_ROWS = 10    # a document with at least this many table rows also gets a workbook of its tables
IDS = re.compile(r"\b[A-Z]{1,4}-\d{2,4}\b")


# --------------------------------------------------------------------------------------------------------------------
# Markdown, read once into blocks that all three writers share.
@dataclass
class Block:
    kind: str                      # heading | para | list | table | code | quote | rule
    text: str = ""
    level: int = 0                 # heading level
    items: List[Tuple[int, bool, str]] = field(default_factory=list)   # list: (indent, ordered, text)
    rows: List[List[str]] = field(default_factory=list)                # table: header first
    lang: str = ""


def parse_md(text: str) -> Tuple[Dict[str, str], List[Block]]:
    """Reads Markdown into blocks; the lines before the first `# ` heading that look like "Key: value" become meta."""
    lines = text.splitlines()
    meta: Dict[str, str] = {}
    blocks: List[Block] = []
    i = 0
    seen_title = False
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            lang = s[3:].strip()
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            blocks.append(Block("code", "\n".join(body), lang=lang))
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            blocks.append(Block("heading", m.group(2).strip(), level=len(m.group(1))))
            seen_title = seen_title or len(m.group(1)) == 1
            i += 1
            continue
        if not seen_title and re.match(r"^[A-Z][A-Za-z ]{2,30}:\s", s) and not s.startswith("- "):
            k, v = s.split(":", 1)
            meta[k.strip()] = v.strip()
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            blocks.append(Block("rule"))
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            rows = [_cells(s)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i].strip()))
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        if re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
            items = []
            while i < len(lines) and (re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i]) or
                                      (lines[i].startswith("  ") and lines[i].strip() and items)):
                lm = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", lines[i])
                if lm:
                    items.append((len(lm.group(1).replace("\t", "    ")) // 2, lm.group(2)[0].isdigit(), lm.group(3).strip()))
                else:
                    ind, ordered, t = items[-1]
                    items[-1] = (ind, ordered, t + " " + lines[i].strip())
                i += 1
            blocks.append(Block("list", items=items))
            continue
        if s.startswith(">"):
            body = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                body.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append(Block("quote", " ".join(body)))
            continue
        body = [s]
        i += 1
        while i < len(lines):
            n = lines[i].strip()
            if (not n or n.startswith(("#", "```", "|", ">")) or re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i])):
                break
            body.append(n)
            i += 1
        blocks.append(Block("para", " ".join(body)))
    return meta, blocks


def _cells(row: str) -> List[str]:
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)]


INLINE = re.compile(r"(`[^`]+`)|(\*\*[^*]+\*\*)|(\[[^\]]+\]\([^)\s]+\))|(\*[^*\s][^*]*\*)")


def runs(text: str) -> List[Tuple[str, str]]:
    """Splits text into (style, text) pieces: plain, bold, italic, code; a link keeps its words (and its address)."""
    out: List[Tuple[str, str]] = []
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append(("plain", text[pos:m.start()]))
        t = m.group(0)
        if m.group(1):
            out.append(("code", t[1:-1]))
        elif m.group(2):
            out.append(("bold", t[2:-2]))
        elif m.group(3):
            lm = re.match(r"\[([^\]]+)\]\(([^)]+)\)", t)
            out.append(("plain", lm.group(1) + (f" ({lm.group(2)})" if lm.group(2).startswith("http") else "")))
        else:
            out.append(("italic", t[1:-1]))
        pos = m.end()
    if pos < len(text):
        out.append(("plain", text[pos:]))
    return out


def plain(text: str) -> str:
    return "".join(t for _, t in runs(text))


# --------------------------------------------------------------------------------------------------------------------
@dataclass
class Brand:
    product: str
    client: str
    vendor: str
    brand: str
    dark: str
    tint: str
    logo: Optional[Path]
    confidentiality: str

    def rgb(self, hex_: str) -> Tuple[int, int, int]:
        h = hex_.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def load_brand(root: Path) -> Brand:
    cfg: Dict[str, Any] = {}
    p = root / ".elixa" / "kit.json"
    if p.exists():
        cfg = json.loads(p.read_text())
    logo = root / cfg["logo"] if cfg.get("logo") else None
    return Brand(cfg.get("product", root.name), cfg.get("client", ""), cfg.get("vendor", ""), cfg.get("brand", "#1F3864"),
                 cfg.get("brandDark", "#13243f"), cfg.get("tint", "#e8edf5"), logo if logo and logo.exists() else None,
                 cfg.get("confidentiality", "Confidential"))


# --------------------------------------------------------------------------------------------------------------------
# Word
def _field(paragraph, instr: str) -> None:
    """Adds a Word field (PAGE, NUMPAGES, TOC) that Word fills in."""
    r = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = instr
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    ph = OxmlElement("w:t"); ph.text = "Right-click and choose Update Field." if instr.startswith("TOC") else "1"
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    r._r.append(b); r._r.append(t); r._r.append(s); r._r.append(ph); r._r.append(e)


def _shade(cell, hex_: str) -> None:
    tc = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hex_.lstrip("#"))
    tc.append(sh)


def _add_runs(par, text: str, size: Optional[float] = None, colour: Optional[Tuple[int, int, int]] = None) -> None:
    for style, t in runs(text):
        r = par.add_run(t)
        if style == "bold":
            r.bold = True
        elif style == "italic":
            r.italic = True
        elif style == "code":
            r.font.name = "Consolas"
            r.font.size = Pt((size or 10.5) - 1)
        if size and style != "code":
            r.font.size = Pt(size)
        if colour:
            r.font.color.rgb = RGBColor(*colour)


def word_doc(src: Path, out: Path, title: str, brand: Brand, run_date: str, extra: Optional[List[Path]] = None) -> None:
    """Writes one .docx in the house template from one Markdown file (or several, each a chapter)."""
    sources = [src] + (extra or [])
    doc = Document()
    st = doc.styles
    st["Normal"].font.name = "Calibri"
    st["Normal"].font.size = Pt(10.5)
    st["Normal"].paragraph_format.space_after = Pt(6)
    st["Normal"].paragraph_format.line_spacing = 1.15
    for lvl, size in ((1, 18), (2, 14), (3, 12), (4, 11)):
        h = st[f"Heading {lvl}"]
        h.font.name = "Calibri"
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.color.rgb = RGBColor(*brand.rgb(brand.brand if lvl < 3 else brand.dark))
        h.paragraph_format.space_before = Pt(14 if lvl < 3 else 10)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    sec.different_first_page_header_footer = True

    meta, _ = parse_md(src.read_text(encoding="utf-8"))
    # cover
    if brand.logo:
        doc.add_paragraph().add_run().add_picture(str(brand.logo), width=Cm(6))
    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph(); r = p.add_run(brand.product); r.font.size = Pt(16); r.font.color.rgb = RGBColor(*brand.rgb(brand.dark))
    p = doc.add_paragraph(); r = p.add_run(title.split(" ", 1)[1] if title[:2].strip().isalnum() and " " in title else title)
    r.font.size = Pt(30); r.bold = True; r.font.color.rgb = RGBColor(*brand.rgb(brand.brand))
    lines = []
    if brand.client:
        lines.append(f"Prepared for {brand.client}" + (f" by {brand.vendor}" if brand.vendor else ""))
    lines.append(f"Date: {run_date}")
    for k in ("Run key", "Written by"):
        if k in meta:
            lines.append(f"{k}: {plain(meta[k])}")
    lines.append(f"Source: docs/{src.relative_to(src.parents[len(src.relative_to(src.anchor).parts) - 1]).as_posix() if False else _rel(src)}")
    doc.add_paragraph()
    for ln in lines:
        p = doc.add_paragraph(); r = p.add_run(ln); r.font.size = Pt(11); r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    p = doc.add_paragraph(); r = p.add_run(brand.confidentiality); r.italic = True; r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x77, 0x77, 0x77)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    # contents
    h = doc.add_paragraph("Contents", style="Heading 1")
    _field(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u')
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    # header and footer
    hp = sec.header.paragraphs[0]; hp.text = ""
    r = hp.add_run(f"{brand.product}  ·  {title.split(' ', 1)[-1]}"); r.font.size = Pt(8.5); r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = fp.add_run(f"{brand.confidentiality}    Page "); r.font.size = Pt(8.5)
    _field(fp, "PAGE"); r = fp.add_run(" of "); r.font.size = Pt(8.5); _field(fp, "NUMPAGES")
    # body
    for n, path in enumerate(sources):
        meta_i, blocks = parse_md(path.read_text(encoding="utf-8"))
        if n and blocks and blocks[0].kind == "heading":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        if meta_i and n == 0:
            for k, v in meta_i.items():
                p = doc.add_paragraph(); r = p.add_run(f"{k}: "); r.bold = True; r.font.size = Pt(9)
                _add_runs(p, v, size=9, colour=(0x55, 0x55, 0x55))
        _blocks_to_word(doc, blocks, brand, shift=0 if len(sources) == 1 else 0)
    _set_update_fields(doc)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))


def _rel(p: Path) -> str:
    parts = p.as_posix().split("/docs/", 1)
    return parts[1] if len(parts) == 2 else p.name


def _set_update_fields(doc) -> None:
    """Asks Word to fill the contents and page fields when the file opens. The schema fixes where this setting goes:
    before hdrShapeDefaults, footnotePr, endnotePr, compat, docVars and rsids."""
    settings = doc.settings.element
    e = OxmlElement("w:updateFields"); e.set(qn("w:val"), "true")
    for tag in ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids"):
        nxt = settings.find(qn(f"w:{tag}"))
        if nxt is not None:
            nxt.addprevious(e)
            return
    settings.append(e)


def _blocks_to_word(doc, blocks: List[Block], brand: Brand, shift: int = 0) -> None:
    for b in blocks:
        if b.kind == "heading":
            doc.add_paragraph(plain(b.text), style=f"Heading {min(4, b.level + shift)}")
        elif b.kind == "para":
            _add_runs(doc.add_paragraph(), b.text)
        elif b.kind == "quote":
            p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(0.8)
            _add_runs(p, b.text, colour=(0x44, 0x44, 0x44))
        elif b.kind == "rule":
            doc.add_paragraph("")
        elif b.kind == "list":
            for ind, ordered, t in b.items:
                style = ("List Number" if ordered else "List Bullet") + ("" if ind == 0 else f" {min(3, ind + 1)}")
                try:
                    p = doc.add_paragraph(style=style)
                except KeyError:
                    p = doc.add_paragraph(style="List Number" if ordered else "List Bullet")
                p.paragraph_format.space_after = Pt(2)
                _add_runs(p, t)
        elif b.kind == "code":
            t = doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER
            c = t.rows[0].cells[0]; _shade(c, "F3F4F6")
            p = c.paragraphs[0]
            for k, line in enumerate(b.text.splitlines() or [""]):
                r = p.add_run(line); r.font.name = "Consolas"; r.font.size = Pt(8.5)
                if k < len(b.text.splitlines()) - 1:
                    r.add_break()
            doc.add_paragraph()
        elif b.kind == "table" and b.rows:
            width = max(len(r) for r in b.rows)
            t = doc.add_table(rows=0, cols=width)
            t.style = "Table Grid"
            for ri, row in enumerate(b.rows):
                cells = t.add_row().cells
                for ci in range(width):
                    p = cells[ci].paragraphs[0]
                    txt = row[ci] if ci < len(row) else ""
                    _add_runs(p, txt, size=9, colour=(0xFF, 0xFF, 0xFF) if ri == 0 else None)
                    if ri == 0:
                        for r in p.runs:
                            r.bold = True
                        _shade(cells[ci], brand.brand)
                    elif ri % 2 == 0:
                        _shade(cells[ci], brand.tint)
            _repeat_header(t)
            doc.add_paragraph()


def _repeat_header(table) -> None:
    tr = table.rows[0]._tr
    trPr = tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader"); trPr.append(h)  # present = repeat the header row on each page


# --------------------------------------------------------------------------------------------------------------------
# Excel
def _sheet(wb: Workbook, name: str, header: List[str], rows: List[List[Any]], brand: Brand, widths: Optional[List[int]] = None):
    ws = wb.create_sheet(_sheet_name(wb, name))
    ws.append(header)
    for r in rows:
        ws.append([_cell(v) for v in r])
    fill = PatternFill("solid", fgColor=brand.brand.lstrip("#"))
    thin = Side(style="thin", color="D0D5DD")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = fill
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = Border(bottom=thin)
    for i, h in enumerate(header, start=1):
        if widths and i <= len(widths):
            w = widths[i - 1]
        else:
            longest = max([len(str(h))] + [len(str(r[i - 1])) if i - 1 < len(r) and r[i - 1] is not None else 0 for r in rows[:200]])
            w = max(10, min(60, longest + 2))
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    return ws


def _sheet_name(wb: Workbook, name: str) -> str:
    base = re.sub(r"[\[\]\*\?/\\:]", " ", name).strip()[:31] or "Sheet"
    n, cand = 2, base
    while cand in wb.sheetnames:
        suffix = f" ({n})"; cand = base[:31 - len(suffix)] + suffix; n += 1
    return cand


def _cell(v: Any) -> Any:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "\n".join(_cell(x) if not isinstance(x, dict) else json.dumps(x, ensure_ascii=False) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, str):
        return plain(v)[:32000]
    return v


def _new_wb() -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def excel_register(reg: Dict[str, Any], out: Path, brand: Brand) -> None:
    wb = _new_wb()
    items = reg.get("items") or []
    cols = ["id", "title", "priority", "persona", "category", "story", "acceptance", "status", "gap", "source", "nfr",
            "questions", "model_ref", "routes"]
    _sheet(wb, "Stories", [c.replace("_", " ").title() for c in cols], [[it.get(c) for c in cols] for it in items], brand,
           [10, 40, 9, 16, 14, 60, 80, 12, 30, 24, 16, 30, 20, 24])
    for key, val in reg.items():
        if key in ("items", "date", "counts", "changes") or not isinstance(val, list) or not val:
            continue
        if isinstance(val[0], dict):
            hdr = list(dict.fromkeys(k for d in val for k in d))
            _sheet(wb, key, [h.replace("_", " ").title() for h in hdr], [[d.get(h) for h in hdr] for d in val], brand)
        else:
            _sheet(wb, key, [key], [[v] for v in val], brand)
    if reg.get("counts"):
        _sheet(wb, "Counts", ["What", "Count"], [[k, v] for k, v in reg["counts"].items()], brand, [30, 10])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def excel_records(records: List[Dict[str, Any]], sheet: str, out: Path, brand: Brand) -> None:
    wb = _new_wb()
    hdr = list(dict.fromkeys(k for d in records for k in d))
    _sheet(wb, sheet, [h.replace("_", " ").title() for h in hdr], [[d.get(h) for h in hdr] for d in records], brand)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def excel_scope(scope: Dict[str, Any], personas: Any, out: Path, brand: Brand) -> None:
    wb = _new_wb()
    for key in ("in", "out", "questions", "documents"):
        val = scope.get(key)
        if isinstance(val, list) and val:
            if isinstance(val[0], dict):
                hdr = list(dict.fromkeys(k for d in val for k in d))
                _sheet(wb, {"in": "In scope", "out": "Out of scope"}.get(key, key.title()), [h.title() for h in hdr],
                       [[d.get(h) for h in hdr] for d in val], brand)
            else:
                _sheet(wb, key.title(), [key.title()], [[v] for v in val], brand)
    if isinstance(personas, list) and personas and isinstance(personas[0], dict):
        hdr = list(dict.fromkeys(k for d in personas for k in d))
        _sheet(wb, "Personas", [h.replace("_", " ").title() for h in hdr], [[d.get(h) for h in hdr] for d in personas], brand)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def excel_endpoints(api_dir: Path, out: Path, brand: Brand) -> int:
    rows = []
    for f in sorted(api_dir.glob("*.yaml")):
        try:
            spec = yaml.safe_load(f.read_text())
        except yaml.YAMLError:
            continue
        for path, ops in (spec.get("paths") or {}).items():
            for method, op in (ops or {}).items():
                if method.lower() not in ("get", "post", "put", "patch", "delete"):
                    continue
                op = op or {}
                rows.append([f.stem, method.upper(), path, op.get("operationId", ""), op.get("summary", ""),
                             op.get("x-auth-scope", ""), ", ".join(sorted(str(k) for k in (op.get("responses") or {})))])
    if not rows:
        return 0
    wb = _new_wb()
    _sheet(wb, "Endpoints", ["Module", "Method", "Path", "Operation", "Summary", "Auth scope", "Responses"], rows, brand,
           [12, 9, 44, 30, 60, 26, 28])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return len(rows)


def excel_tables(src: Path, out: Path, brand: Brand) -> int:
    """One workbook with every table of a Markdown document, one sheet each, named after the heading above it."""
    _, blocks = parse_md(src.read_text(encoding="utf-8"))
    wb = _new_wb()
    heading = src.stem
    n = 0
    for b in blocks:
        if b.kind == "heading":
            heading = plain(b.text)
        elif b.kind == "table" and len(b.rows) > 1:
            width = max(len(r) for r in b.rows)
            rows = [r + [""] * (width - len(r)) for r in b.rows[1:]]
            _sheet(wb, heading, [plain(h) for h in b.rows[0]] + [""] * (width - len(b.rows[0])), rows, brand)
            n += 1
    if n:
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out)
    return n


# --------------------------------------------------------------------------------------------------------------------
# PowerPoint: the architecture kit, 5 to 10 slides, from docs/deliverables/architecture-deck.json.
#
# The planner's Architect writes that outline from the planning documents (each slide names its sources) and it is
# reviewed like any document; this renderer only draws it, so the deck never says what the outline does not. Slide kinds:
#   {"kind": "title", "title", "subtitle"}
#   {"kind": "points", "title", "lead"?, "columns": [{"heading"?, "bullets": [...]}] (1-3), "sources"?}
#   {"kind": "diagram", "title", "groups": [{"label", "x", "y", "w", "h"}], "nodes": [{"id", "label", "sub"?, "x", "y",
#     "w", "h", "style": "user|edge|app|module|data|external|ops"}], "edges": [{"from", "to", "label"?}], "caption"?,
#     "sources"?}   (positions in inches on a 12.3 x 5.6 canvas below the title)
#   {"kind": "table", "title", "header": [...], "rows": [[...]], "widths"?: [inches], "note"?, "sources"?}
SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)
CANVAS_X, CANVAS_Y = 0.5, 1.35


def _textbox(slide, x, y, w, h):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    return tf


def _p_runs(par, text: str, size: float, colour: Tuple[int, int, int] = (0x22, 0x22, 0x22), bold: bool = False):
    for style, t in runs(text):
        r = par.add_run(); r.text = t
        r.font.size = PPt(size if style != "code" else size - 1)
        r.font.bold = bold or style == "bold"
        r.font.italic = style == "italic"
        r.font.name = "Consolas" if style == "code" else "Calibri"
        r.font.color.rgb = PRGB(*colour)


def _rect(slide, x, y, w, h, fill, line=None, rounded=True):
    shp = slide.shapes.add_shape(5 if rounded else 1, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid(); shp.fill.fore_color.rgb = PRGB(*fill)
    if line:
        shp.line.color.rgb = PRGB(*line); shp.line.width = PPt(1.25)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    if rounded:
        shp.adjustments[0] = 0.12
    return shp


def _arrow(slide, a, b, colour, label: str = ""):
    """A straight connector from the nearest side of box a to the nearest side of box b, with an arrow head."""
    ax, ay, aw, ah = a; bx, by, bw, bh = b
    acx, acy, bcx, bcy = ax + aw / 2, ay + ah / 2, bx + bw / 2, by + bh / 2
    if abs(bcx - acx) * ah > abs(bcy - acy) * aw:          # mostly sideways
        x1, y1 = (ax + aw, acy) if bcx > acx else (ax, acy)
        x2, y2 = (bx, bcy) if bcx > acx else (bx + bw, bcy)
    else:
        x1, y1 = (acx, ay + ah) if bcy > acy else (acx, ay)
        x2, y2 = (bcx, by) if bcy > acy else (bcx, by + bh)
    c = slide.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = PRGB(*colour); c.line.width = PPt(1.5)
    ln = c.line._get_or_add_ln()
    tail = OxmlElement("a:tailEnd"); tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")
    ln.append(tail)
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        sideways = abs(x2 - x1) >= abs(y2 - y1)
        w = max(0.5, 0.075 * len(label) + 0.2)
        lx, ly = (mx - w / 2, my - 0.34) if sideways else (mx + 0.08, my - 0.14)
        tb = slide.shapes.add_textbox(Inches(lx), Inches(ly), Inches(w), Inches(0.26))
        tb.fill.solid(); tb.fill.fore_color.rgb = PRGB(0xFF, 0xFF, 0xFF)
        tf = tb.text_frame; tf.margin_left = tf.margin_right = Inches(0.03); tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER; _p_runs(p, label, 9, (0x44, 0x44, 0x44))


def render_deck(spec: Dict[str, Any], out: Path, brand: Brand, run_date: str) -> int:
    prs = Presentation()
    prs.slide_width, prs.slide_height = SLIDE_W, SLIDE_H
    blank = prs.slide_layouts[6]
    # the default template's blank layout carries date, footer and slide-number placeholders that some viewers draw;
    # the deck draws its own footer, so they go
    for ph in list(blank.placeholders):
        if ph.placeholder_format.type in (16, 15, 13):     # DATE, FOOTER, SLIDE_NUMBER
            ph._element.getparent().remove(ph._element)
    B, D, T = brand.rgb(brand.brand), brand.rgb(brand.dark), brand.rgb(brand.tint)
    WHITE, INK, GREY = (0xFF, 0xFF, 0xFF), (0x22, 0x22, 0x22), (0x77, 0x77, 0x77)
    styles = {"user": ((0xFF, 0xFF, 0xFF), B, INK), "edge": (T, B, INK), "app": ((0xFF, 0xFF, 0xFF), B, D),
              "module": (B, None, WHITE), "data": (D, None, WHITE), "external": ((0xF3, 0xF4, 0xF6), (0x9C, 0xA3, 0xAF), INK),
              "ops": ((0xFF, 0xF7, 0xE6), (0xD9, 0x9A, 0x2B), INK)}
    deck_title = spec.get("title", "Architecture")
    slides = spec.get("slides", [])

    def frame(s, n, title):
        bar = s.shapes.add_shape(1, 0, 0, SLIDE_W, Inches(0.12)); bar.fill.solid(); bar.fill.fore_color.rgb = PRGB(*B); bar.line.fill.background()
        tf = _textbox(s, Inches(0.5), Inches(0.3), Inches(12.3), Inches(0.9))
        _p_runs(tf.paragraphs[0], title, 26, B, True)
        tf = _textbox(s, Inches(0.5), Inches(7.05), Inches(11.8), Inches(0.35))
        _p_runs(tf.paragraphs[0], f"{brand.product}  ·  {deck_title}  ·  {brand.confidentiality}", 9, GREY)
        tf = _textbox(s, Inches(12.3), Inches(7.05), Inches(0.6), Inches(0.35))
        q = tf.paragraphs[0]; q.alignment = PP_ALIGN.RIGHT; _p_runs(q, str(n), 9, GREY)

    def sources(s, sl):
        if sl.get("sources"):
            tf = _textbox(s, Inches(0.5), Inches(6.72), Inches(12.3), Inches(0.32))
            _p_runs(tf.paragraphs[0], "Sources: " + sl["sources"], 9, GREY)

    for n, sl in enumerate(slides, start=1):
        s = prs.slides.add_slide(blank)
        kind = sl.get("kind", "points")
        if kind == "title":
            bg = s.shapes.add_shape(1, 0, 0, SLIDE_W, SLIDE_H); bg.fill.solid(); bg.fill.fore_color.rgb = PRGB(*B); bg.line.fill.background()
            if brand.logo:
                _rect(s, 0.6, 0.55, 3.6, 1.15, WHITE, rounded=False)
                s.shapes.add_picture(str(brand.logo), Inches(0.75), Inches(0.68), height=Inches(0.9))
            tf = _textbox(s, Inches(0.8), Inches(2.5), Inches(11.5), Inches(2.6))
            _p_runs(tf.paragraphs[0], sl.get("title", deck_title), 42, WHITE, True)
            if sl.get("subtitle"):
                p = tf.add_paragraph(); p.space_before = PPt(14); _p_runs(p, sl["subtitle"], 18, (0xE6, 0xEB, 0xF5))
            tf = _textbox(s, Inches(0.8), Inches(6.3), Inches(11.5), Inches(0.6))
            who = f"Prepared for {brand.client}" + (f" by {brand.vendor}" if brand.vendor else "") if brand.client else ""
            _p_runs(tf.paragraphs[0], "  ·  ".join(x for x in (who, run_date) if x), 12, (0xE6, 0xEB, 0xF5))
            continue
        frame(s, n, sl.get("title", ""))
        if kind == "points":
            top = CANVAS_Y
            if sl.get("lead"):
                tf = _textbox(s, Inches(0.5), Inches(top), Inches(12.3), Inches(0.8))
                _p_runs(tf.paragraphs[0], sl["lead"], 16, D)
                top += 0.75
            cols = sl.get("columns", [])
            gap = 0.3
            width = (12.3 - gap * (len(cols) - 1)) / max(1, len(cols))
            for ci, col in enumerate(cols):
                x = 0.5 + ci * (width + gap)
                if len(cols) > 1:
                    _rect(s, x, top, width, 6.6 - top, T)
                tf = _textbox(s, Inches(x + 0.15), Inches(top + 0.1), Inches(width - 0.3), Inches(6.5 - top))
                first = True
                if col.get("heading"):
                    _p_runs(tf.paragraphs[0], col["heading"], 18, B, True); first = False
                size = 16 if len(cols) < 3 else 14
                for bl in col.get("bullets", []):
                    p = tf.paragraphs[0] if first else tf.add_paragraph(); first = False
                    p.space_before = PPt(9); _p_runs(p, "•  " + bl, size, INK)
            sources(s, sl)
        elif kind == "diagram":
            for g in sl.get("groups", []):
                box = _rect(s, CANVAS_X + g["x"], CANVAS_Y + g["y"], g["w"], g["h"], (0xFA, 0xFB, 0xFD), B)
                box.line.dash_style = 4
                tf = _textbox(s, Inches(CANVAS_X + g["x"] + 0.1), Inches(CANVAS_Y + g["y"] + 0.04), Inches(g["w"] - 0.2), Inches(0.3))
                _p_runs(tf.paragraphs[0], g["label"], 10.5, B, True)
            boxes = {}
            for nd in sl.get("nodes", []):
                fill, line, ink = styles.get(nd.get("style", "app"), styles["app"])
                x, y, w, h = CANVAS_X + nd["x"], CANVAS_Y + nd["y"], nd["w"], nd["h"]
                shp = _rect(s, x, y, w, h, fill, line)
                tf = shp.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                tf.margin_left = tf.margin_right = Inches(0.06); tf.margin_top = tf.margin_bottom = Inches(0.02)
                p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
                _p_runs(p, nd["label"], nd.get("size", 11), ink, True)
                if nd.get("sub"):
                    q = tf.add_paragraph(); q.alignment = PP_ALIGN.CENTER; _p_runs(q, nd["sub"], nd.get("size", 11) - 2, ink)
                boxes[nd["id"]] = (x, y, w, h)
            for e in sl.get("edges", []):
                if e["from"] in boxes and e["to"] in boxes:
                    _arrow(s, boxes[e["from"]], boxes[e["to"]], (0x4B, 0x55, 0x63), e.get("label", ""))
            if sl.get("caption"):
                tf = _textbox(s, Inches(0.5), Inches(6.35), Inches(12.3), Inches(0.4))
                _p_runs(tf.paragraphs[0], sl["caption"], 11, D)
            sources(s, sl)
        elif kind == "table":
            header, rows = sl.get("header", []), sl.get("rows", [])
            widths = sl.get("widths") or [12.3 / max(1, len(header))] * len(header)
            shp = s.shapes.add_table(len(rows) + 1, len(header), Inches(0.5), Inches(CANVAS_Y), Inches(sum(widths)), Inches(0.4))
            tbl = shp.table
            for ci, w in enumerate(widths):
                tbl.columns[ci].width = Inches(w)
            for ri, row in enumerate([header] + rows):
                for ci in range(len(header)):
                    cell = tbl.cell(ri, ci); cell.text = ""
                    cell.margin_top = cell.margin_bottom = Inches(0.04)
                    _p_runs(cell.text_frame.paragraphs[0], row[ci] if ci < len(row) else "", sl.get("size", 12),
                            WHITE if ri == 0 else INK, ri == 0 or ci == 0)
                    cell.fill.solid(); cell.fill.fore_color.rgb = PRGB(*(B if ri == 0 else (T if ri % 2 == 0 else WHITE)))
            if sl.get("note"):
                tf = _textbox(s, Inches(0.5), Inches(6.35), Inches(12.3), Inches(0.4))
                _p_runs(tf.paragraphs[0], sl["note"], 11, D)
            sources(s, sl)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return len(slides)


# --------------------------------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="docs/kit")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--no-zip", action="store_true")
    a = ap.parse_args()
    root = Path.cwd()
    docs = root / "docs"
    if not docs.is_dir():
        print(json.dumps({"ok": False, "error": "no docs/ folder here"}))
        return 1
    brand = load_brand(root)
    out = root / a.out / a.date
    if out.exists():
        shutil.rmtree(out)
    made: Dict[str, List[str]] = {"word": [], "excel": [], "deck": [], "data-model": []}
    index: List[Tuple[str, str]] = []

    def name(t: str) -> str:
        return re.sub(r"[^A-Za-z0-9 ._-]", "", t).strip().replace(" ", "-")

    for rel, title in WORD_DOCS:
        src = docs / rel
        if src.exists():
            dst = out / "word" / f"{name(title)}.docx"
            word_doc(src, dst, title, brand, a.date)
            made["word"].append(dst.name); index.append((f"word/{dst.name}", f"docs/{rel}"))
    designs = sorted((docs / DESIGNS_DIR).glob("*.md")) if (docs / DESIGNS_DIR).is_dir() else []
    for n, src in enumerate(designs, start=1):
        dst = out / "word" / "designs" / f"{src.stem}.docx"
        word_doc(src, dst, f"D{n:02d} {plain(parse_md(src.read_text())[1][0].text) if parse_md(src.read_text())[1] else src.stem}", brand, a.date)
        made["word"].append(f"designs/{dst.name}"); index.append((f"word/designs/{dst.name}", f"docs/{DESIGNS_DIR}/{src.name}"))
    for rel, title in ANNEX_DOCS:
        src = docs / rel
        if src.exists():
            dst = out / "word" / "annex" / f"{name(title)}.docx"
            word_doc(src, dst, title, brand, a.date)
            made["word"].append(f"annex/{dst.name}"); index.append((f"word/annex/{dst.name}", f"docs/{rel}"))

    reg = docs / "requirements" / "register.json"
    if reg.exists():
        dst = out / "excel" / "Requirements-Register.xlsx"
        excel_register(json.loads(reg.read_text()), dst, brand)
        made["excel"].append(dst.name); index.append((f"excel/{dst.name}", "docs/requirements/register.json"))
    for x in sorted((docs / "requirements").glob("*.xlsx")) if (docs / "requirements").is_dir() else []:
        shutil.copy2(x, out / "excel" / x.name); made["excel"].append(x.name); index.append((f"excel/{x.name}", f"docs/requirements/{x.name}"))
    nfr = docs / "deliverables" / "nfr-baseline.json"
    if nfr.exists():
        data = json.loads(nfr.read_text())
        if isinstance(data, list) and data:
            dst = out / "excel" / "NFR-Baseline.xlsx"; excel_records(data, "NFRs", dst, brand)
            made["excel"].append(dst.name); index.append((f"excel/{dst.name}", "docs/deliverables/nfr-baseline.json"))
    scope = docs / "planning" / "scope.json"
    if scope.exists():
        pers = docs / "planning" / "user-personas.json"
        dst = out / "excel" / "Scope-and-Personas.xlsx"
        excel_scope(json.loads(scope.read_text()), json.loads(pers.read_text()) if pers.exists() else [], dst, brand)
        made["excel"].append(dst.name); index.append((f"excel/{dst.name}", "docs/planning/scope.json, user-personas.json"))
    api = docs / "deliverables" / "api"
    if api.is_dir():
        dst = out / "excel" / "API-Endpoints.xlsx"
        if excel_endpoints(api, dst, brand):
            made["excel"].append(dst.name); index.append((f"excel/{dst.name}", "docs/deliverables/api/*.yaml"))
    for rel, title in WORD_DOCS + ANNEX_DOCS:
        src = docs / rel
        if src.exists() and len(re.findall(r"^\|.*\|\s*$", src.read_text(), re.M)) >= TABLE_WORKBOOK_MIN_ROWS:
            dst = out / "excel" / "tables" / f"{name(title)}.xlsx"
            if excel_tables(src, dst, brand):
                made["excel"].append(f"tables/{dst.name}"); index.append((f"excel/tables/{dst.name}", f"docs/{rel} (its tables)"))

    slides = 0
    spec_path = docs / "deliverables" / "architecture-deck.json"
    if spec_path.exists():
        dst = out / f"{name(brand.product)}-Architecture.pptx"
        slides = render_deck(json.loads(spec_path.read_text()), dst, brand, a.date)
        made["deck"].append(dst.name); index.append((dst.name, "docs/deliverables/architecture-deck.json"))
    else:
        # until 2026-12-08 a missing outline left the deck out without a word (Study Anchors: two kits, no deck)
        print("no docs/deliverables/architecture-deck.json: the kit has no architecture deck (the planner's "
              "architecture-deck deliverable makes it once the architecture is approved)", file=sys.stderr)

    for d in ("data-model-generated", "data-model"):
        dm = root / d
        if dm.is_dir():
            for f in ("schema.sql",):
                if (dm / f).exists():
                    (out / "data-model").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dm / f, out / "data-model" / f); made["data-model"].append(f); index.append((f"data-model/{f}", f"{d}/{f}"))
            if (dm / "DATA-MODEL.md").exists():
                dst = out / "data-model" / "Data-Model.docx"
                word_doc(dm / "DATA-MODEL.md", dst, "Data model", brand, a.date)
                made["data-model"].append(dst.name); index.append((f"data-model/{dst.name}", f"{d}/DATA-MODEL.md"))
            break

    readme = [f"# {brand.product}: deliverable kit, {a.date}", "",
              (f"Prepared for {brand.client}" + (f" by {brand.vendor}" if brand.vendor else "") + ".") if brand.client else "",
              "", "Office copies of the planner's documents. The Markdown and JSON in the project are the source; these "
              "copies are made from them by `office_kit.py` and are never edited. A change comes back as feedback and the "
              "source is changed, then the kit is made again.", "", "| File | Made from |", "|---|---|"]
    readme += [f"| {f} | {s} |" for f, s in index]
    (out / "README.md").write_text("\n".join(readme) + "\n")
    zpath = None
    if not a.no_zip:
        zpath = out.parent / f"{name(brand.product)}-Deliverable-Kit-{a.date}.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.rglob("*")):
                if f.is_file():
                    z.write(f, f"{name(brand.product)}-Deliverable-Kit-{a.date}/{f.relative_to(out).as_posix()}")
    print(json.dumps({"ok": True, "out": str(out.relative_to(root)), "word": len(made["word"]), "excel": len(made["excel"]),
                      "slides": slides, "data_model": made["data-model"], "zip": str(zpath.relative_to(root)) if zpath else None}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
