#!/usr/bin/env python3
"""Assemble discovery's outputs from what the lead and the writers wrote. Uses no model.

    python3 assemble.py --root <planning folder>

The markdown is the master copy (as an analyst works); everything else is generated from it. Reads
.discovery/plan.json (the groups, which one is technical), inputs/discovery/00-front.md (the lead's front part: how to
read, the source codes, the baseline rule, the module map, the decision register, the ranked questions),
inputs/discovery/groups/*.md and .discovery/groups/*.json (one per module group), .discovery/decisions.json and
.discovery/questions.json (the lead's), .discovery/evidence/*.md and digests/ (for the completeness check). Writes, in
inputs/discovery/:
  brd.md                      the front part, then every functional group
  technical-requirements.md   the technical group(s)
  brd.json, brd.xlsx          the same as data and as a workbook (requirements, rules, decisions, questions, modules)
  sources.md, manifest.json   the inventory; each output with the planner input type it feeds, counts, changes
and .discovery/reverse-check.json: every text section that no evidence note cites and no digest marks as empty.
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


def _ids(text: str) -> Set[str]:
    """Every section id named in text (ranges expanded)."""
    out: Set[str] = set()
    for m in SEC.finditer(text):
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        out.update(f"{m.group(1)}-{n:03d}" for n in range(lo, hi + 1))
    return out


def assemble(root: Path) -> str:
    work, out = root / ".discovery", root / "inputs" / "discovery"
    out.mkdir(parents=True, exist_ok=True)
    inv = _load(work / "sources.json", {})
    groups = _load(work / "plan.json", {}).get("groups", [])
    if not groups:
        return "FAILED: .discovery/plan.json has no groups"
    front = out / "00-front.md"
    parts: List[str] = [front.read_text()] if front.exists() else []
    tech: List[str] = []
    missing: List[str] = []
    reqs: List[Dict[str, Any]] = []
    rules: List[Dict[str, Any]] = []
    for g in groups:
        md = out / "groups" / g["file"]
        if not md.exists():
            missing.append(g["id"])
            continue
        (tech if g.get("technical") else parts).append(md.read_text())
        idx = _load(work / "groups" / f"{g['id']}.json", {})
        reqs += [dict(r, group=g["id"]) for r in idx.get("requirements", [])]
        rules += [dict(r, group=g["id"]) for r in idx.get("rules", [])]
    decisions = _load(work / "decisions.json", [])
    questions = _load(work / "questions.json", [])
    modules = [dict(m, group=g["id"]) for g in groups for m in g.get("modules", [])]
    (out / "brd.md").write_text("\n\n".join(p.strip() for p in parts) + "\n")
    if tech:
        (out / "technical-requirements.md").write_text("\n\n".join(p.strip() for p in tech) + "\n")
    brd = {"requirements": reqs, "rules": rules, "decisions": decisions, "questions": questions,
           "modules": [{k: m.get(k) for k in ("code", "title", "covers", "group")} for m in modules]}
    (out / "brd.json").write_text(json.dumps(brd, indent=1))
    xlsx_note = _workbook(brd, out / "brd.xlsx")
    if (work / "sources.md").exists():
        (out / "sources.md").write_text((work / "sources.md").read_text())

    # completeness: every text section is cited by an evidence note (or listed there as read with nothing to note),
    # or marked empty by its digest
    sections = {f"{f['id']}-{n:03d}" for f in inv.get("files", []) if f.get("sections") and not f.get("duplicate_of")
                for n in range(1, f["sections"] + 1)}
    used: Set[str] = set()
    for e in (work / "evidence").glob("*.md"):
        used |= _ids(e.read_text())
    empty: Set[str] = set()
    for d in (work / "digests").glob("*.json"):
        for f in _load(d, {}).get("files", []):
            empty |= _ids(json.dumps(f.get("none", [])))
    unmapped = sorted(sections - used - empty)
    rc = {"sections": len(sections), "used": len(sections & used), "no_content": len((sections & empty) - used),
          "unmapped": unmapped}
    (work / "reverse-check.json").write_text(json.dumps(rc, indent=1))

    prev = _load(out / "manifest.json", {})
    counts = {"groups": len(groups), "modules": len(modules), "requirements": len(reqs), "rules": len(rules),
              "decisions": len(decisions), "questions": len(questions),
              "open_questions": sum(1 for q in questions if q.get("disposition", "open") in ("open", "data-request", "scope")),
              "blocks_signoff": sum(1 for q in questions if q.get("blocks_signoff")),
              "unmapped_sections": len(unmapped)}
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
    return (f"OK {c['groups']} groups, {c['modules']} modules, {c['requirements']} requirements, {c['rules']} rules, "
            f"{c['decisions']} decisions, {c['questions']} questions ({c['blocks_signoff']} block sign-off); "
            f"sections {rc['used']} cited, {rc['no_content']} empty, {len(unmapped)} unmapped"
            + (f"; MISSING groups {', '.join(missing)}" if missing else "") + (f"; {xlsx_note}" if xlsx_note else ""))


def _value(v: Any) -> Any:
    if isinstance(v, list):
        return ", ".join(x if isinstance(x, str) else json.dumps(x) for x in v)
    return json.dumps(v) if isinstance(v, dict) else v


def _workbook(b: Dict[str, Any], path: Path) -> str:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return "brd.xlsx skipped: openpyxl not installed"
    wb = Workbook()
    tabs = [("Requirements", ["id", "group", "module", "title", "priority"], b["requirements"]),
            ("Business rules", ["id", "group", "text"], b["rules"]),
            ("Decisions", ["id", "title", "sides", "baseline", "proposal", "owner", "affects", "status"], b["decisions"]),
            ("Questions", ["id", "rank", "group", "text", "to", "disposition", "blocks_signoff"], b["questions"]),
            ("Modules", ["code", "title", "group", "covers"], b["modules"])]
    wb.remove(wb.active)
    for name, cols, rows in tabs:
        ws = wb.create_sheet(name)
        ws.append([HEADINGS.get(c, c.replace("_", " ").capitalize()) for c in cols])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for r in rows:
            ws.append([_value(r.get(c)) for c in cols])
        ws.freeze_panes = "A2"
    wb.save(path)
    return ""


# What a person reads at the top of each workbook column (the keys stay as brd.json has them)
HEADINGS = {"id": "Id", "group": "Area", "module": "Module", "title": "Title",
            "priority": "Priority (M required, S asked-for improvement, C nice to have, A assumption to confirm, D waits on a decision, X not needed, P after the first release)",
            "text": "What it says", "sides": "What each side said", "baseline": "What stands until decided",
            "proposal": "Our proposal", "owner": "Who decides", "affects": "What it affects", "status": "Status",
            "rank": "Rank", "to": "Asked of", "disposition": "Until answered", "blocks_signoff": "Blocks sign-off",
            "code": "Code", "covers": "What it covers"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    print(assemble(Path(ap.parse_args().root).expanduser().resolve()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
