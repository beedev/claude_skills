#!/usr/bin/env python3
"""Assemble discovery's outputs from the agents' JSON. Uses no model, so the result is the same every time.

    python3 assemble.py --root <planning folder>

Reads .discovery/ (sources.json, digests/, skeleton.json, features/*.json, decisions.json) and writes, in
inputs/discovery/:
  brd.json, brd.md   the BRD: features, requirements (priority D when a decision is pending), business rules,
                     screens with the customer's change wishes, decisions, open questions
  brd.xlsx           the same as a workbook (needs openpyxl; skipped with a note when it is missing)
  sources.md         the inventory
  manifest.json      each output and the planner input type it feeds, counts, and what changed since last time
and .discovery/reverse-check.json: every text section that no feature cites, covers or marks as having no
requirement content. This is the completeness check: nothing in the sources goes unread without being listed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

SEC = re.compile(r"(F\d{3})-(\d{3})(?:\.\.(\d{3}))?")
OUTPUTS = [  # file, the planner input type it feeds, title
    ("brd.md", "requirement-documents", "BRD"),
    ("technical-requirements.md", "nfr", "Technical requirements"),
    ("design.md", "design-docs", "Design notes"),
]


def _load(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def _ids(value: Any) -> Set[str]:
    """Every section id named anywhere in value (ranges expanded)."""
    out: Set[str] = set()
    for m in SEC.finditer(json.dumps(value)):
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        out.update(f"{m.group(1)}-{n:03d}" for n in range(lo, hi + 1))
    return out


def _cell(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ")


def _src(lst: List[str]) -> str:
    return ", ".join(lst or [])


def assemble(root: Path) -> str:
    work, out = root / ".discovery", root / "inputs" / "discovery"
    out.mkdir(parents=True, exist_ok=True)
    inv = _load(work / "sources.json", {})
    skeleton = _load(work / "skeleton.json", {}).get("features", [])
    order = {f["id"]: i for i, f in enumerate(skeleton)}
    feats = sorted((_load(p, None) for p in (work / "features").glob("*.json")), key=lambda f: order.get((f or {}).get("id"), 999))
    feats = [f for f in feats if f]
    dec = _load(work / "decisions.json", {})
    pending = dec.get("pending", {}) or {}

    reqs, rules, screens = [], [], []
    for f in feats:
        for r in f.get("requirements", []):
            r = dict(r, feature=f["id"])
            if r["id"] in pending:
                r["priority"], r["decision"] = "D", pending[r["id"]]
            reqs.append(r)
        rules += [dict(x, feature=f["id"]) for x in f.get("rules", [])]
        screens += [dict(x, feature=f["id"]) for x in f.get("screens", [])]
    questions = dec.get("questions", [])
    decisions = dec.get("decisions", [])

    # reverse check
    all_secs: Set[str] = set()
    for r in inv.get("files", []):
        if r.get("sections") and not r.get("duplicate_of") and r.get("status") != "removed":
            all_secs.update(f"{r['id']}-{n:03d}" for n in range(1, r["sections"] + 1))
    none: Set[str] = set()
    for d in (work / "digests").glob("*.json"):
        for fl in _load(d, {}).get("files", []):
            none |= _ids(fl.get("none", []))
    used = _ids(feats) | _ids(decisions) | _ids(questions)
    unmapped = sorted(all_secs - used - none)
    rc = {"sections": len(all_secs), "used": len(all_secs & used), "no_content": len(all_secs & none - used),
          "unmapped": unmapped}
    (work / "reverse-check.json").write_text(json.dumps(rc, indent=1))

    brd = {"features": [{k: f.get(k) for k in ("id", "title", "group", "summary")} for f in feats],
           "requirements": reqs, "rules": rules, "screens": screens, "decisions": decisions, "questions": questions}
    (out / "brd.json").write_text(json.dumps(brd, indent=1))
    (out / "brd.md").write_text(_markdown(brd, inv, rc))
    xlsx_note = _workbook(brd, out / "brd.xlsx")
    if (work / "sources.md").exists():
        (out / "sources.md").write_text((work / "sources.md").read_text())

    prev = _load(out / "manifest.json", {})
    counts = {"features": len(feats), "requirements": len(reqs), "rules": len(rules), "decisions": len(decisions),
              "questions": len(questions),
              "open_questions": sum(1 for q in questions if q.get("disposition") in ("open", "data-request", "scope")),
              "blocks_signoff": sum(1 for q in questions if q.get("blocks_signoff")),
              "unmapped_sections": len(unmapped), "screens": len(screens)}
    pc = prev.get("counts", {})
    changed = {k: counts[k] - pc.get(k, 0) for k in counts if pc and counts[k] != pc.get(k, 0)}
    man = {"generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
           "sources": inv.get("sources", []), "scanned_at": inv.get("scanned_at"),
           "source_counts": inv.get("counts", {}), "counts": counts, "changed_since_last": changed,
           "outputs": [{"file": f"inputs/discovery/{fn}", "input_type": t, "title": title}
                       for fn, t, title in OUTPUTS if (out / fn).exists()],
           "extras": [f"inputs/discovery/{fn}" for fn in ("brd.xlsx", "brd.json", "sources.md") if (out / fn).exists()]}
    (out / "manifest.json").write_text(json.dumps(man, indent=1))
    c = counts
    return (f"OK {c['features']} features, {c['requirements']} requirements, {c['rules']} rules, {c['decisions']} "
            f"decisions, {c['questions']} questions ({c['open_questions']} open, {c['blocks_signoff']} block sign-off); "
            f"sections {rc['used']}/{rc['sections']} cited, {rc['no_content']} no content, {len(unmapped)} unmapped"
            + (f"; {xlsx_note}" if xlsx_note else ""))


def _markdown(b: Dict[str, Any], inv: Dict[str, Any], rc: Dict[str, Any]) -> str:
    sc = inv.get("counts", {})
    L = ["# Business requirements (from discovery)", "",
         f"Made from {sc.get('files', 0)} source files ({sc.get('sections', 0)} text sections, {sc.get('images', 0)} "
         f"screenshots). Every line cites its sources: `F003-012` is section 12 of file F003, `I0123` a screenshot "
         f"(see sources.md). Priority D means it waits on a decision. Completeness: {rc['used']} of {rc['sections']} "
         f"sections cited, {rc['no_content']} hold no requirement content, {len(rc['unmapped'])} unmapped.", "",
         "## Features", "", "| Id | Feature | Group | Requirements | Rules |", "|---|---|---|---|---|"]
    for f in b["features"]:
        L.append(f"| {f['id']} | {_cell(f['title'])} | {_cell(f.get('group'))} | "
                 f"{sum(1 for r in b['requirements'] if r['feature'] == f['id'])} | "
                 f"{sum(1 for r in b['rules'] if r['feature'] == f['id'])} |")
    if b["decisions"]:
        L += ["", "## Decisions waiting", "", "| Id | Decision | Sides | Proposal | Owner | Affects |", "|---|---|---|---|---|---|"]
        L += [f"| {d.get('id')} | {_cell(d.get('title'))} | {_cell(d.get('sides'))} | {_cell(d.get('proposal'))} | "
              f"{_cell(d.get('owner'))} | {_cell(', '.join(d.get('affects') or []))} |" for d in b["decisions"]]
    oq = [q for q in b["questions"] if q.get("disposition") not in ("answered", "duplicate")]
    if oq:
        L += ["", "## Open questions", "", "| Id | Feature | Question | Disposition | Blocks sign-off |", "|---|---|---|---|---|"]
        oq.sort(key=lambda q: (not q.get("blocks_signoff"), q.get("id", "")))
        L += [f"| {q.get('id')} | {q.get('feature', '')} | {_cell(q.get('text'))} | {q.get('disposition')} | "
              f"{'yes' if q.get('blocks_signoff') else ''} |" for q in oq]
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for f in b["features"]:
        groups.setdefault(f.get("group") or "Other", []).append(f)
    for g, fs in groups.items():
        L += ["", f"## {g}"]
        for f in fs:
            L += ["", f"### {f['id']}. {f['title']}", "", f.get("summary") or ""]
            rs = [r for r in b["requirements"] if r["feature"] == f["id"]]
            if rs:
                L += ["", "| Id | Requirement | Priority | Scope | Sources |", "|---|---|---|---|---|"]
                L += [f"| {r['id']} | **{_cell(r.get('title'))}**: {_cell(r.get('text'))} | {r.get('priority', '')}"
                      f"{' (' + r['decision'] + ')' if r.get('decision') else ''} | {r.get('scope', '')} | {_src(r.get('sources'))} |"
                      for r in rs]
            ru = [r for r in b["rules"] if r["feature"] == f["id"]]
            if ru:
                L += ["", "Business rules:", ""] + [f"- **{r['id']}** {r.get('text')} ({_src(r.get('sources'))})" for r in ru]
            sw = [s for s in b["screens"] if s["feature"] == f["id"] and s.get("change_wish")]
            if sw:
                L += ["", "Customer's change wishes on today's screens:", ""] + \
                     [f"- {s.get('shows')}: {s.get('change_wish')} ({s.get('ref')})" for s in sw]
    return "\n".join(L) + "\n"


def _workbook(b: Dict[str, Any], path: Path) -> str:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return "brd.xlsx skipped: openpyxl not installed"
    wb = Workbook()
    tabs = [("Requirements", ["id", "feature", "title", "text", "kind", "priority", "decision", "scope", "sources"], b["requirements"]),
            ("Business rules", ["id", "feature", "text", "sources"], b["rules"]),
            ("Decisions", ["id", "title", "sides", "baseline", "proposal", "owner", "affects", "sources"], b["decisions"]),
            ("Questions", ["id", "feature", "text", "disposition", "answer", "blocks_signoff", "sources"], b["questions"]),
            ("Screens", ["feature", "ref", "shows", "change_wish"], b["screens"]),
            ("Features", ["id", "title", "group", "summary"], b["features"])]
    wb.remove(wb.active)
    for name, cols, rows in tabs:
        ws = wb.create_sheet(name)
        ws.append([c.replace("_", " ").capitalize() for c in cols])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for r in rows:
            ws.append([", ".join(v) if isinstance(v, list) else v for v in (r.get(c) for c in cols)])
        ws.freeze_panes = "A2"
    wb.save(path)
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    print(assemble(Path(ap.parse_args().root).expanduser().resolve()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
