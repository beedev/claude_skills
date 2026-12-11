#!/usr/bin/env python3
"""Build the single requirements register of a project.

Why: requirements came from three places (the client Excel: XR/NR; personas and
permissions: PS; the prototype: PR) and were checked against the data model. The
register puts every client-facing requirement in ONE place, with its coverage and gap,
so every deliverable (the Claude Sheets register, the BA report) is generated from the
same data and cannot drift apart.

Inputs (docs/analysis/):  requirements-excel.json, requirements-personas.json (optional),
                          traceability-matrix.xlsx (built by build_traceability.py)
Outputs (docs/requirements/):
  register.json                        - the register; ids are stable across runs
  <PROJECT>_Requirements_Register.xlsx - formatted workbook (Elixa shows the register and exports Excel)
Run:  python3 tools/pipeline/build_register.py YYYY-MM-DD
"""
import os
import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()  # the project folder, not this skill
PROJECT = os.environ.get("PLANNER_PROJECT_NAME") or (json.loads((ROOT / ".elixa" / "planner.json").read_text()).get("projectName")
           if (ROOT / ".elixa" / "planner.json").is_file() else None) or "the project"
ANA = ROOT / "docs" / "analysis"
OUT = ROOT / "docs" / "requirements"

HEAD = PatternFill("solid", fgColor="1E1E1E")
FILL = {"Full": "C6EFCE", "Supported": "C6EFCE", "Partial": "FFEB9C", "Partly": "FFEB9C",
        "Hint-only": "FFC7CE", "None": "FFC7CE", "Missing": "FFC7CE", "Conflict": "F4B183",
        "Not applicable": "E7E6E6", "Resolved": "E7E6E6"}

# Columns of the main sheet, most important first (the Sheets pane shows about six).
COLUMNS = [
    ("ID", "id", 10), ("Requirement", "title", 38), ("Priority", "priority", 10),
    ("Who", "persona", 18), ("Prototype", "prototype_coverage", 12), ("Data model", "model_support", 13),
    ("Gap and next step", "gap", 52), ("User story", "story", 52),
    ("Acceptance criteria (Given / When / Then)", "acceptance", 70),
    ("Source", "source", 34), ("Prototype screens", "routes", 22), ("Prototype stories", "prototype_stories", 22),
    ("Model reference", "model_ref", 22), ("Category", "category", 18),
    ("Status", "status", 10), ("Last seen", "last_seen", 11),
]


def sheet_rows(wb, name):
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:] if any(v not in (None, "") for v in r)]


def text(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return "\n".join(str(x) for x in v)
    return str(v)


def build(date):
    # every requirement set that exists: the client Excel (XR/NR), the customer's documents (DR/DN, 2026-11-16) and the
    # persona and permission stories (PS). A new project may have only one of them.
    # The reference set is the customer's documents when they were itemised (DR/DN); otherwise the client Excel (XR/NR).
    # With documents, the Excel only VALIDATES them (requirements-validation): listing both would count every need twice.
    docs = ANA / "requirements-documents.json"
    names = (["requirements-documents.json"] if docs.exists() else ["requirements-excel.json"]) + ["requirements-personas.json"]
    stories = []
    for name in names:
        f = ANA / name
        if f.exists():
            data = json.loads(f.read_text())
            # requirements-documents.json is an object {"stories": [...], "permissions": [...]}; older sets and the
            # Excel and persona sets are a bare list (a planner run hit the object and fixed this in place, 2026-12-11)
            stories += data.get("stories", []) if isinstance(data, dict) else data
    if not stories:
        sys.exit("No requirement set in docs/analysis/ (requirements-excel.json or requirements-documents.json)")
    by_id = {s["id"]: s for s in stories}

    # the traceability matrix is optional: a project with no prototype or data model yet has none
    tm = ANA / "traceability-matrix.xlsx"
    if tm.exists():
        wb = load_workbook(tm, read_only=True)
        matrix = {r["ID"]: r for r in sheet_rows(wb, "Matrix")}
        extra = {name: sheet_rows(wb, name) for name in ("Prototype-only", "Conflicts", "Client questions") if name in wb.sheetnames}
    else:
        matrix, extra = {}, {}

    items = []
    for sid, s in by_id.items():
        m = matrix.get(sid, {})
        gap = " ".join(x for x in [text(m.get("Gap note")), text(m.get("Recommended action"))] if x).strip()
        items.append({
            "id": sid, "title": s.get("title", ""), "priority": s.get("priority", ""),
            "persona": s.get("persona") or s.get("role", ""), "category": s.get("category", ""),
            # the story tree (Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 3): Epic, then Feature
            "epic_key": s.get("epic_key", ""), "epic_name": s.get("epic_name", ""),
            "feature_key": s.get("feature_key", ""), "feature_name": s.get("feature_name", ""),
            "story": s.get("story", ""), "acceptance": text(acceptance_marked(s)),
            # stories from documents: questions linked to the story, assumed criteria, functional or not
            "questions": s.get("questions") or [], "nfr": bool(s.get("nfr")) or sid.startswith(("NR-", "DN-")),
            "source": " · ".join(x for x in [s.get("source_ref", ""), s.get("source_quote", "")] if x),
            "prototype_coverage": text(m.get("Prototype coverage") or s.get("prototype_coverage")),
            "model_support": text(m.get("Data model support") or s.get("model_support")),
            "model_ref": text(m.get("Model reference") or s.get("model_ref")),
            "routes": text(m.get("Prototype routes") or ", ".join(s.get("prototype_routes", []))),
            "prototype_stories": text(m.get("Prototype stories")),
            "gap": gap or text(s.get("notes")), "status": "Open", "last_seen": date,
        })

    # Stable ids: carry history from the previous register.
    # The baseline is the COMMITTED register (git HEAD), the same one the traceability md diffs against.
    # Diffing against the file on disk would always say "nothing changed", because an earlier build in
    # the same run already overwrote it. Without git history, fall back to the disk copy.
    prev_path = OUT / "register.json"
    prev_json = committed_register()
    if prev_json is None and prev_path.exists():
        prev_json = json.loads(prev_path.read_text())
    prev = {i["id"]: i for i in prev_json["items"]} if prev_json else {}
    changes = {"new": [], "changed": [], "resolved": []}
    now_ids = {i["id"] for i in items}
    keys = ("title", "story", "acceptance", "priority", "prototype_coverage", "model_support", "gap",
            "prototype_stories")
    for i in items:
        p = prev.get(i["id"])
        if not p:
            changes["new"].append(i["id"])
        elif any(p.get(k) != i.get(k) for k in keys):
            changes["changed"].append(i["id"])
    for pid, p in prev.items():
        if pid not in now_ids:
            if p.get("status") != "Resolved":
                p = {**p, "status": "Resolved", "resolved": date}
                changes["resolved"].append(pid)
            items.append(p)
    order = {"DR": 0, "DN": 1, "XR": 2, "NR": 3, "PS": 4}
    items.sort(key=lambda i: (i["status"] == "Resolved", order.get(i["id"][:2], 9), i["id"]))

    OUT.mkdir(parents=True, exist_ok=True)
    register = {"date": date, "counts": counts(items), "changes": changes, "items": items, **extra}
    prev_path.write_text(json.dumps(register, indent=1, ensure_ascii=False, default=str))
    write_xlsx(register, OUT / f"{PROJECT}_Requirements_Register.xlsx")
    print(json.dumps({"items": len(items), "counts": register["counts"], "changes": {k: len(v) for k, v in changes.items()}}))


def acceptance_marked(s):
    """The criteria, with the ones the generator had to assume marked "(assumed)": never shown as given."""
    acc = s.get("acceptance") or []
    if not isinstance(acc, list):
        return acc
    assumed = set(s.get("assumed") or [])
    return [f"(assumed) {a}" if n in assumed else a for n, a in enumerate(acc)]


def committed_register():
    """The register as committed at git HEAD, or None when git or the file is missing."""
    import subprocess
    try:
        rel = (OUT / "register.json").relative_to(ROOT).as_posix()
        out = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True, text=True, check=True)
        return json.loads(out.stdout)
    except Exception:
        return None


def counts(items):
    out = {}
    for i in items:
        if i["status"] == "Resolved":
            continue
        out.setdefault(i["priority"] or "?", {}).setdefault(i["prototype_coverage"] or "?", 0)
        out[i["priority"] or "?"][i["prototype_coverage"] or "?"] += 1
    return out


def style_sheet(ws, widths, colour_cols=()):
    for c, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    for cell in ws[1]:
        cell.fill, cell.font = HEAD, Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if cell.column in colour_cols and str(cell.value) in FILL:
                cell.fill = PatternFill("solid", fgColor=FILL[str(cell.value)])
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def inputs_used_line(run):
    """'Inputs used: ...' from tools/pipeline/runs/<run>/inputs.json; empty when that file is missing."""
    f = ROOT / "tools" / "pipeline" / "runs" / run / "inputs.json"
    if not f.exists():
        return ""
    st = {i["type"]: i.get("status", "") for i in json.loads(f.read_text())["inputs"]}
    req = "supplied team stories" if st.get("requirements-stories") == "supplied" else \
        "default (client Excel XR/NR plus persona PS stories; no supplied stories)"
    dm = "supplied" if st.get("data-model") == "supplied" else "default (docs/design/promotion_data_model.md)"
    arch = "default plus supplied AC- constraints" if st.get("arch-constraints") == "supplied" else "default, no AC- constraints"
    return f"Inputs used: requirements = {req}, data model = {dm}, architecture = {arch}"


def write_xlsx(reg, path):
    wb = Workbook()
    readme = wb.active
    readme.title = "Read me"
    c = reg["counts"]
    lines = [
        (f"{PROJECT} requirements register", ""),
        ("Built", reg["date"]),
        ("Inputs used", inputs_used_line(reg["date"]).removeprefix("Inputs used: ")),
        ("What this is", f"Every requirement for the {PROJECT} POC in one list: the client's Excel use cases (XR), the "
         "non-functional needs (NR) and the persona and permission rules (PS). Each row says whether the prototype "
         "shows it, whether the data model can hold it, and what is missing."),
        ("How to read a row", "Prototype: Full = works on screen; Partial = some of it; Hint-only = a control with nothing "
         "behind it; None = not shown. Data model: Supported, Partly, Missing, Conflict (the model says something "
         "different), or Not applicable."),
        ("Where it comes from", "Generated by tools/pipeline/build_register.py from docs/analysis/. Edit the sources, not this "
         "sheet: the next pipeline run rebuilds it. Ids never change; a requirement that no longer applies is marked Resolved."),
        ("Changes in this build", f"New {len(reg['changes']['new'])} · changed {len(reg['changes']['changed'])} · "
         f"resolved {len(reg['changes']['resolved'])} (see the Changes sheet)"),
        ("", ""),
        ("Coverage by priority", "Full / Partial / Hint-only / None"),
    ] + [(p, " / ".join(str(c.get(p, {}).get(k, 0)) for k in ("Full", "Partial", "Hint-only", "None")))
         for p in ("Must", "Should", "Future")]
    for a, b in lines:
        readme.append([a, b])
    readme.column_dimensions["A"].width, readme.column_dimensions["B"].width = 26, 110
    readme["A1"].font = Font(bold=True, size=14)
    for row in readme.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        row[0].font = Font(bold=True, size=14 if row[0].row == 1 else 11)

    ws = wb.create_sheet("Requirements")
    ws.append([h for h, _, _ in COLUMNS])
    for i in reg["items"]:
        ws.append([text(i.get(k)) for _, k, _ in COLUMNS])
    style_sheet(ws, [w for _, _, w in COLUMNS], colour_cols=(5, 6, 15))

    for name, widths in (("Prototype-only", [9, 18, 40, 22, 9, 8, 30, 60]),
                         ("Conflicts", [8, 30, 40, 40, 40, 16, 50, 18, 24]),
                         ("Client questions", [6, 60, 40, 22, 14, 10, 30, 12])):
        rows = reg.get(name, [])
        s = wb.create_sheet(name)
        if rows:
            head = list(rows[0].keys())
            s.append(head)
            for r in rows:
                s.append([text(r.get(h)) for h in head])
            style_sheet(s, widths[:len(head)] + [20] * (len(head) - len(widths)))

    ch = wb.create_sheet("Changes")
    ch.append(["Change", "Requirement ids"])
    for k in ("new", "changed", "resolved"):
        ch.append([k.capitalize(), ", ".join(reg["changes"][k]) or "none"])
    style_sheet(ch, [14, 120])
    wb.save(path)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
