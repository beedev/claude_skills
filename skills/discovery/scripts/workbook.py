"""brd.xlsx: the BRD as a workbook a customer reviews (Bharath 2026-12-12: "formatting is missing", "the content seems
to be copied from md - has the tags", "technical was in a separate sheet"). Modelled on the workbook Cowork built
for the same material: an Overview and a Summary first, then one styled table per tab, clean text in every cell,
technical requirements on their own tab, and Status and comment columns for the customer's review.

Called by assemble.py; no model. Every value comes from brd.json and the front page.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

NAVY, HDR, IDF, ZEB, TILE, EDIT = "1F3864", "2F5496", "E7E6E6", "F2F6FC", "EAF1FB", "E2EFDA"
PRI_FILL = {"M": "E2EFDA", "S": "DDEBF7", "C": "F2F2F2", "A": "FFF2CC", "D": "F8CBAD", "X": "D9D9D9", "P": "EDE7F6"}
PRI_NAME = {"M": "Required", "S": "Improvement the customer asked for", "C": "Nice to have",
            "A": "Assumption to confirm", "D": "Waits on a decision", "X": "Not needed", "P": "After the first release"}
CODE = re.compile(r"\s*\[F\d{3}-\d{3}(?:\.\.\d{3})?(?:,\s*F\d{3}-\d{3}(?:\.\.\d{3})?)*\]")


def plain(v: Any) -> str:
    """Text a person reads in a cell: no Markdown marks, no internal section codes, no HTML comments."""
    if v is None:
        return ""
    if isinstance(v, list):
        v = "; ".join(plain(x) for x in v)
    s = str(v)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = CODE.sub("", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)          # [text](link) -> text
    s = re.sub(r"~~([^~]*)~~", r"\1", s)
    s = s.replace("**", "").replace("__", "").replace("`", "")
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)", r"\1", s)   # *italic*
    s = re.sub(r"\s+;", ";", re.sub(r"[ \t]+", " ", s))
    return s.strip(" ;")


def split_name(text: str, title: str = "") -> (str, str):
    """'**Name.** rest' -> ('Name', 'rest'); otherwise the index title and the whole text."""
    m = re.match(r"\s*\*\*(.+?)\*\*\s*(.*)", text or "", re.S)
    if m:
        return plain(m.group(1)).rstrip("."), plain(m.group(2))
    return plain(title), plain(text)


def front_tables(front: str) -> Dict[str, List[List[str]]]:
    """The front page's small tables by their header row: the priority codes and the source codes."""
    out, cur, head = {}, [], None
    for line in front.splitlines() + [""]:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if head is None:
                head = cells
            elif not all(set(c) <= set("-: ") for c in cells):
                cur.append([plain(c) for c in cells])
        elif head is not None:
            out[" | ".join(head)] = cur
            cur, head = [], None
    return out


def build(brd: Dict[str, Any], path, *, title: str, front: str, technical_groups: List[str],
          group_titles: Dict[str, str], written_from: str) -> str:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError:
        return "brd.xlsx skipped: openpyxl not installed"
    thin = Side(style="thin", color="D9D9D9")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    top = Alignment(vertical="top", wrap_text=True)

    def F(**k):
        return Font(name="Calibri", **k)

    def fill(c):
        return PatternFill("solid", fgColor=c)

    wb = Workbook()

    def table(name: str, cols: List[tuple], rows: List[List[Any]], *, pri_col: Optional[int] = None, start: int = 1,
              ws=None, editable=(), lists: Optional[Dict[str, List[str]]] = None, freeze: Optional[str] = "B") -> Any:
        """cols: (heading, width). lists: column letter -> the choices of its drop-down (the review columns)."""
        ws = ws or wb.create_sheet(name)
        for j, (h, w) in enumerate(cols, 1):
            c = ws.cell(row=start, column=j, value=h)
            c.font, c.fill, c.border = F(b=True, color="FFFFFF", sz=11), fill(HDR), box
            c.alignment = Alignment(vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.row_dimensions[start].height = 32
        for k, vals in enumerate(rows):
            r = start + 1 + k
            for j, v in enumerate(vals, 1):
                c = ws.cell(row=r, column=j, value=v)
                c.alignment, c.border, c.font = top, box, F(sz=10)
                if k % 2:
                    c.fill = fill(ZEB)
                if j == 1:
                    c.fill, c.font = fill(IDF), F(sz=10, b=True, color=NAVY)
                if j in editable:
                    c.fill = fill(EDIT)
                if pri_col and j == pri_col and v in PRI_FILL:
                    c.fill = fill(PRI_FILL[v])
                    c.alignment = Alignment(vertical="top", horizontal="center")
        if rows:
            ws.auto_filter.ref = f"A{start}:{get_column_letter(len(cols))}{start + len(rows)}"
        if freeze:
            ws.freeze_panes = f"{freeze}{start + 1}"
        for letter, choices in (lists or {}).items():
            if rows:
                dv = DataValidation(type="list", formula1='"' + ",".join(choices) + '"', allow_blank=True)
                ws.add_data_validation(dv)
                dv.add(f"{letter}{start + 1}:{letter}{start + len(rows)}")
        ws.sheet_properties.tabColor = NAVY
        return ws

    reqs, rules = brd.get("requirements", []), brd.get("rules", [])
    decisions, questions, modules = brd.get("decisions", []), brd.get("questions", []), brd.get("modules", [])
    mod_title = {m.get("code"): plain(m.get("title")) for m in modules}
    area = lambda g: group_titles.get(g, g)  # noqa: E731
    func = [r for r in reqs if r.get("group") not in technical_groups]
    tech = [r for r in reqs if r.get("group") in technical_groups]
    open_d = [d for d in decisions if d.get("status") != "settled"]
    settled = [d for d in decisions if d.get("status") == "settled"]

    # Overview
    ws = wb.active
    ws.title = "Overview"
    ws.sheet_properties.tabColor = NAVY
    ws["A1"] = plain(title) or "Business requirements"
    ws["A1"].font = F(b=True, sz=18, color=NAVY)
    ws["A2"] = "Working draft, not yet reviewed or approved by the customer. Requirements marked D and every open decision are not agreed."
    ws["A2"].font = F(sz=9, color="808080")
    ws["A3"] = written_from
    ws["A3"].font = F(sz=9, color="808080")
    ws["A3"].alignment = Alignment(wrap_text=True)
    ws.merge_cells("A3:C3")
    ws.row_dimensions[3].height = 30
    ws["A5"] = "What is in this workbook"
    ws["A5"].font = F(b=True, sz=13, color=NAVY)
    tabs = [("Overview", "This guide: the tabs, the codes, and who edits what.", "Read only"),
            ("Summary", "Headline counts, and each module broken down by priority.", "Read only"),
            ("Modules", "Every module: its area, what it covers and its requirement ids.", "Read only"),
            ("Requirements", "Every business requirement with its priority and sources. Status and Comment are for your review.", "Editable"),
            ("Technical requirements", "Security, sign-in, hosting, the ships' offline copies, integrations, migration and quality targets.", "Editable"),
            ("Business rules", "The exact rules: thresholds, sequences, who may do what, each with its source.", "Editable"),
            ("Decisions", "Every point the customer must decide: what each side said, what stands until it is decided, our proposal, who decides.", "Editable"),
            ("Settled conflicts", "Points where sources disagreed and the higher authority settles it; what changes in our documents.", "Read only"),
            ("Open questions", "The questions to take to the customer first (those that block sign-off), with a column for the answer.", "Editable"),
            ("Question disposition", "Every question, merged and ranked, with what happens to it: open, data request, scope decision, answered or proposed in the BRD.", "Editable")]
    table("", [("Tab", 26), ("What it holds", 90), ("Edit?", 14)], [list(t) for t in tabs], start=6, ws=ws, freeze=None)
    r = 6 + len(tabs) + 2
    ws.cell(row=r, column=1, value="Priority codes").font = F(b=True, sz=13, color=NAVY)
    table("", [("Code", 26), ("Meaning", 90)], [[k, v] for k, v in PRI_NAME.items()], start=r + 1, ws=ws, pri_col=1, freeze=None)
    r += 1 + len(PRI_NAME) + 2
    srcs = next((rows for head, rows in front_tables(front).items() if head.lower().startswith("code | source")), [])
    if srcs:
        ws.cell(row=r, column=1, value="Source codes (how much each one weighs)").font = F(b=True, sz=13, color=NAVY)
        table("", [("Code", 26), ("Source", 90), ("Authority", 14)], [row[:3] for row in srcs], start=r + 1, ws=ws, freeze=None)
    ws.auto_filter.ref = None
    ws.sheet_view.showGridLines = False

    # Summary
    sm = wb.create_sheet("Summary")
    sm.sheet_properties.tabColor = NAVY
    sm.sheet_view.showGridLines = False
    sm["A1"] = "Summary"
    sm["A1"].font = F(b=True, sz=18, color=NAVY)
    tiles = [("Business requirements", len(func)), ("Required (M)", sum(r.get("priority") == "M" for r in reqs)),
             ("Technical requirements", len(tech)), ("Business rules", len(rules)),
             ("Decisions waiting", len(open_d)), ("Questions blocking sign-off", sum(bool(q.get("blocks_signoff")) for q in questions))]
    for i, (lab, val) in enumerate(tiles):
        col = 1 + (i % 3) * 3
        row = 3 + (i // 3) * 3
        a = sm.cell(row=row, column=col, value=lab)
        a.font, a.fill = F(sz=10, color="595959"), fill(TILE)
        b = sm.cell(row=row + 1, column=col, value=val)
        b.font, b.fill = F(sz=22, b=True, color=NAVY), fill(TILE)
        for c in (col + 1,):
            sm.cell(row=row, column=c).fill = fill(TILE)
            sm.cell(row=row + 1, column=c).fill = fill(TILE)
    pr = list(PRI_NAME)
    rows = []
    for m in modules:
        mine = [r for r in reqs if r.get("module") == m.get("code")]
        n = lambda *ps: sum(r.get("priority") in ps for r in mine)  # noqa: E731
        rows.append([m.get("code"), mod_title.get(m.get("code")), area(m.get("group")), len(mine), n("M"), n("D"),
                     n("S"), n("C"), n("A"), n("P", "X"),
                     sum(1 for r in rules if str(r.get("id", "")).startswith(f"{m.get('code')}-BR-"))])
    cols = [("Module", 10), ("Name", 32), ("Area", 24), ("Requirements", 13), ("Required (M)", 11),
            ("Waits on a decision (D)", 13), ("Improvements (S)", 13), ("Nice to have (C)", 11),
            ("Assumptions (A)", 12), ("Later or not needed (P, X)", 13), ("Business rules", 11)]
    start = 10
    table("", cols, rows, start=start, ws=sm, freeze=None)
    tr = start + len(rows) + 1
    sm.cell(row=tr, column=2, value="Total").font = F(b=True, color=NAVY)
    for j in range(4, len(cols) + 1):
        L = get_column_letter(j)
        c = sm.cell(row=tr, column=j, value=f"=SUM({L}{start + 1}:{L}{tr - 1})")
        c.font, c.fill, c.border = F(b=True, color=NAVY), fill(TILE), box
    sm.auto_filter.ref = None

    # Modules
    table("Modules", [("Module", 10), ("Name", 30), ("Area", 26), ("What it covers", 64), ("Requirements", 13),
                      ("Required (M)", 12), ("Business rules", 13), ("Requirement ids", 26)],
          [[m.get("code"), mod_title.get(m.get("code")), area(m.get("group")), plain(m.get("covers")),
            sum(r.get("module") == m.get("code") for r in reqs),
            sum(r.get("module") == m.get("code") and r.get("priority") == "M" for r in reqs),
            sum(str(r.get("id", "")).startswith(f"{m.get('code')}-BR-") for r in rules),
            _range([r["id"] for r in reqs if r.get("module") == m.get("code")])] for m in modules])

    status_dv = ["Draft", "Agreed", "Changed", "Open", "Rejected"]

    def req_rows(rs, technical=False):
        out = []
        for r in rs:
            name, text = split_name(r.get("text", ""), r.get("title", ""))
            words = f"{name}. {text}" if name and text else (name or text)
            row = [r.get("id"), r.get("module"), mod_title.get(r.get("module"), ""), area(r.get("group")), words,
                   r.get("priority"), PRI_NAME.get(r.get("priority"), ""), plain(r.get("sources")), "Draft", ""]
            out.append(row)
        return out
    rcols = [("Id", 10), ("Module", 10), ("Module name", 24), ("Area", 18), ("Requirement", 80), ("Priority", 9),
             ("Priority meaning", 18), ("Sources (workshop, minute, speaker; scope rows)", 36), ("Status", 11),
             ("Customer comment", 36)]
    table("Requirements", rcols, req_rows(func), pri_col=6, editable=(9, 10), lists={"I": status_dv})
    table("Technical requirements", rcols, req_rows(tech), pri_col=6, editable=(9, 10), lists={"I": status_dv})

    ref = re.compile(r"\b([A-Z]{2,4}-\d{2,3}|D-\d{2,3})\b")

    def rule_row(r):
        text = plain(r.get("text"))
        refs = ref.findall(text)
        code = str(r.get("id", "")).split("-BR-")[0]
        decs = [x for x in refs if x.startswith("D-")]
        return {"Id": r.get("id"), "Module": code, "Module name": mod_title.get(code, ""),
                "Category": plain(r.get("category")), "Business rule": text, "Severity": plain(r.get("severity")),
                "Status": "Pending decision" if decs else "Confirmed", "Depends on decision": ", ".join(decs),
                "Traces to": plain(r.get("traces_to")) or ", ".join(x for x in refs if not x.startswith("D-")),
                "Sources": plain(r.get("sources")), "Customer comment": ""}
    rrows = [rule_row(r) for r in rules]
    widths = {"Id": 12, "Module": 10, "Module name": 24, "Category": 12, "Business rule": 80, "Severity": 11,
              "Status": 16, "Depends on decision": 14, "Traces to": 18, "Sources": 34, "Customer comment": 34}
    # a column only the data can fill is shown only when the data fills it: an empty column reads as broken
    keep = [h for h in widths if h in ("Status", "Customer comment") or any(x[h] for x in rrows)]
    letter = lambda h: get_column_letter(keep.index(h) + 1)  # noqa: E731
    lists = {letter("Status"): ["Confirmed", "Pending decision", "Assumed", "Open", "Changed", "Rejected"]}
    if "Severity" in keep:
        lists[letter("Severity")] = ["critical", "important", "minor"]
    table("Business rules", [(h, widths[h]) for h in keep], [[x[h] for h in keep] for x in rrows],
          editable=(len(keep),), lists=lists)
    sides = lambda d: "\n".join(f"{plain(x.get('says'))} ({plain(x.get('source'))})" for x in d.get("sides") or [])  # noqa: E731
    table("Decisions", [("Id", 8), ("Decision needed", 32), ("Conflicting sources (what each side said)", 50),
                        ("What stands until decided", 36), ("Proposed resolution", 36), ("Who decides", 20),
                        ("Decision date", 12), ("Status", 11), ("Affected requirements", 22)],
          [[d.get("id"), plain(d.get("title")), sides(d), plain(d.get("baseline")), plain(d.get("proposal")),
            plain(d.get("owner")), "", "Open", plain(d.get("affects"))] for d in open_d], editable=(7, 8),
          lists={"H": ["Open", "Approved", "Rejected", "Parked"]}, freeze="C")
    table("Settled conflicts", [("Id", 8), ("What disagreed", 40), ("What stands, and the source that settles it", 60),
                                ("What changes in our documents", 50)],
          [[d.get("id"), plain(d.get("title")), plain(d.get("baseline")), plain(d.get("proposal"))] for d in settled])
    qs = sorted(questions, key=lambda q: (q.get("rank") or 9999))
    first = [q for q in qs if q.get("blocks_signoff")][:30] or qs[:30]
    table("Open questions", [("#", 5), ("Id", 8), ("Question for the customer", 70), ("Why it matters", 36),
                             ("Area", 18), ("Asked of", 28), ("Status", 11), ("Answer", 40)],
          [[k + 1, q.get("id"), plain(q.get("text")), plain(q.get("why")) or ("Blocks sign-off" if q.get("blocks_signoff") else ""),
            area(q.get("group")), plain(q.get("to")), "Open", ""] for k, q in enumerate(first)], editable=(7, 8),
          lists={"G": ["Open", "Answered", "Closed", "Parked"]})
    disp = {"open": "Open", "data-request": "Data request", "scope": "Scope decision", "answered": "Answered",
            "proposed": "Proposed in the BRD", "settled": "Settled"}
    table("Question disposition", [("Rank", 7), ("Id", 8), ("Question", 70), ("Area", 18), ("Asked of", 28),
                                   ("Disposition", 16), ("Needed before", 16), ("Merged from", 24), ("Status", 11)],
          [[q.get("rank"), q.get("id"), plain(q.get("text")), area(q.get("group")), plain(q.get("to")),
            disp.get(q.get("disposition"), plain(q.get("disposition"))),
            "Blocks sign-off" if q.get("blocks_signoff") else "Before the module is built", plain(q.get("merged")),
            "Closed" if q.get("disposition") in ("answered", "settled") else "Open"] for q in qs],
          editable=(9,), lists={"I": ["Open", "Answered", "Closed"]}, freeze="D")
    for s in wb.worksheets:
        s.page_setup.orientation = "landscape"
        s.page_setup.fitToWidth, s.page_setup.fitToHeight = 1, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return ""


def _range(ids: List[str]) -> str:
    def num(i):
        m = re.search(r"(\d+)$", i)
        return int(m.group(1)) if m else 0
    ids = sorted(set(ids), key=num)
    return "" if not ids else ids[0] if len(ids) == 1 else f"{ids[0]} to {ids[-1]} ({len(ids)})"
