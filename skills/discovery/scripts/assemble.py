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
import os
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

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


REF = re.compile(r"\b([DQ])-(\d{2,3})\b")
GAPS = re.compile(r"^## (Gaps, conflicts and open questions|Decisions and open questions)[^\n]*\n.*?(?=^## |\Z)",
                  re.M | re.S)


ROW = re.compile(r"^\|\s*([A-Z][A-Z0-9]{1,5}-(?:BR-)?\d{2,3})\s*\|(.*)\|\s*$", re.M)


def _table_rows(md: str) -> Dict[str, List[str]]:
    """id -> the other cells of its table row, from the markdown master (requirements: text, priority, sources;
    rules: text, sources). The workbook and brd.json carry the words and the sources, not only ids (2026-12-12)."""
    return {m.group(1): [c.strip() for c in m.group(2).split("|")] for m in ROW.finditer(md)}


def _cell(v: Any) -> str:
    return str(_value(v) if v is not None else "").replace("|", "/").replace("\n", " ")


def _id_range(ids: List[str]) -> str:
    """"USR-01 to USR-16 (16)", from the ids themselves (a range typed by hand was wrong once, 2026-12-12)."""
    def num(i: str) -> int:
        m = re.search(r"(\d+)$", i)
        return int(m.group(1)) if m else 0
    ids = sorted(set(ids), key=num)
    if not ids:
        return "none yet"
    return ids[0] if len(ids) == 1 else f"{ids[0]} to {ids[-1]} ({len(ids)})"


def _register_md(decisions: List[Dict[str, Any]], questions: List[Dict[str, Any]], title: str) -> str:
    """The decisions and questions of one area, printed from the registers: the registers are the one copy."""
    out = [f"## Decisions and open questions for {title}", ""]
    if decisions:
        out += ["Decisions waiting for the customer (the full record is in the decision register on the front page):",
                "", "| Id | Decision | What stands until it is decided | Who decides |", "|---|---|---|---|"]
        out += [f"| {_cell(d.get('id'))} | {_cell(d.get('title'))} | {_cell(d.get('baseline'))} | {_cell(d.get('owner'))} |"
                for d in decisions]
        out.append("")
    if questions:
        out += ["Open questions (ranked across the whole BRD; the full list is in the workbook):", "",
                "| Id | Rank | Question | Asked of | Blocks sign-off |", "|---|---|---|---|---|"]
        out += [f"| {_cell(q.get('id'))} | {_cell(q.get('rank'))} | {_cell(q.get('text'))} | {_cell(q.get('to'))} | "
                f"{'yes' if q.get('blocks_signoff') else 'no'} |" for q in questions]
        out.append("")
    if not decisions and not questions:
        out += ["Nothing waits on the customer in this area.", ""]
    return "\n".join(out) + "\n"


def _with_register(md: str, section: str) -> str:
    """Put the generated section where the writer's own was (or the marker), never beside a stale copy."""
    if "<!-- register -->" in md:
        return md.replace("<!-- register -->", section.rstrip() + "\n")
    if GAPS.search(md):
        return GAPS.sub(lambda m: section + "\n", md, count=1)
    return md.rstrip() + "\n\n" + section


def _front(front: str, groups, modules, reqs, decisions, questions) -> str:
    gtitle = {g["id"]: g.get("title", g["id"]) for g in groups}
    if "<!-- module-map -->" in front:
        rows = ["| Module | Area | Requirements |", "|---|---|---|"]
        for m in modules:
            ids = [r["id"] for r in reqs if r.get("module") == m.get("code")]
            rows.append(f"| {_cell(m.get('code'))} {_cell(m.get('title'))} | {_cell(gtitle.get(m['group']))} | {_id_range(ids)} |")
        front = front.replace("<!-- module-map -->", "\n".join(rows))
    if "<!-- decision-register -->" in front:
        rows = ["| Id | Decision | What each side said | What stands until decided | Our proposal | Who decides | Status |",
                "|---|---|---|---|---|---|---|"]
        for d in [d for d in decisions if d.get("status") != "settled"]:
            sides = "; ".join(f"{x.get('says', '')} ({x.get('source', '')})" for x in d.get("sides") or [])
            rows.append("| " + " | ".join(_cell(v) for v in (d.get("id"), d.get("title"), sides, d.get("baseline"),
                                                            d.get("proposal"), d.get("owner"), d.get("status"))) + " |")
        front = front.replace("<!-- decision-register -->", "\n".join(rows))
    if "<!-- settled -->" in front:
        done = [d for d in decisions if d.get("status") == "settled"]
        rows = ["| Id | What disagreed | What stands, and the source that settles it | What changes in our documents |",
                "|---|---|---|---|"]
        rows += [f"| {_cell(d.get('id'))} | {_cell(d.get('title'))} | {_cell(d.get('baseline'))} | {_cell(d.get('proposal'))} |"
                 for d in done] if done else ["| | Nothing | | |"]
        front = front.replace("<!-- settled -->", "\n".join(rows))
    if "<!-- top-questions -->" in front:
        top = sorted(questions, key=lambda q: (q.get("rank") or 9999))[:30]
        rows = ["| Rank | Id | Question | Asked of | Blocks sign-off |", "|---|---|---|---|---|"]
        rows += [f"| {_cell(q.get('rank'))} | {_cell(q.get('id'))} | {_cell(q.get('text'))} | {_cell(q.get('to'))} | "
                 f"{'yes' if q.get('blocks_signoff') else 'no'} |" for q in top]
        front = front.replace("<!-- top-questions -->", "\n".join(rows))
    return front


def _ref_problems(texts: List[str], decisions, questions) -> List[str]:
    """Every D- and Q- id named anywhere exists in its register, and each register id is used once."""
    probs = []
    for kind, reg in (("D", decisions), ("Q", questions)):
        ids = [str(x.get("id")) for x in reg]
        probs += [f"{i} appears twice in the {'decision' if kind == 'D' else 'question'} register"
                  for i in sorted({i for i in ids if ids.count(i) > 1})]
    known = {str(x.get("id")) for x in list(decisions) + list(questions)}
    named = {f"{m.group(1)}-{m.group(2)}" for t in texts for m in REF.finditer(t)}
    probs += [f"{i} is named in the documents but is in no register" for i in sorted(named - known)]
    return probs


SECTION = re.compile(r"\[(F\d{3})-\d{3}")
OURS = ("ours-plan", "ours-presales", "open-log")


def _authority_problems(reqs: List[Dict[str, Any]], sources: List[Dict[str, Any]]) -> List[str]:
    """A requirement whose every cited section comes from our own material (our plan, our pre-sales documents, our
    unanswered question log) is an assumption for the customer to confirm, never a requirement they gave us: its
    priority must be A, D, X or P. Works from the section codes in the cites and the authority the lead gave each
    source file in plan.json, so it holds for any project's material."""
    authority = {f: s.get("authority") for s in sources for f in s.get("files") or []}
    probs = []
    for r in reqs:
        files = set(SECTION.findall(str(r.get("sources") or "")))
        if files and all(authority.get(f) in OURS for f in files) and r.get("priority") in ("M", "S", "C"):
            probs.append(f"{r.get('id')} rests only on our own material ({', '.join(sorted(files))}) but is "
                         f"priority {r.get('priority')}: make it A, or cite the customer's source")
    return probs


MOD_H = re.compile(r"^##\s+([A-Z][A-Z0-9]{1,5})\.\s+(.+)$")


def _as_part(md: str, n: Optional[int]) -> str:
    """One numbered part of the customer's BRD (Bharath 2026-12-12: the BRD had a title per area and no numbering,
    so its outline fell apart). The area's title becomes "Part n. <title>" one level under the document's title; its
    modules are numbered n.1, n.2 with their code after the name; every other heading moves down one level.
    n None: the document is the area itself (technical-requirements.md): the title stays, modules are numbered."""
    out, k = [], 0
    for line in md.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not m:
            out.append(line)
            continue
        level, text = len(m.group(1)), m.group(2).strip()
        mod = MOD_H.match(line)
        if level == 1:
            out.append(f"## Part {n}. {text}" if n else line)
        elif mod:
            k += 1
            num = f"{n}.{k}" if n else f"{k}."
            out.append(f"{'###' if n else '##'} {num} {mod.group(2).strip()} ({mod.group(1)})")
        else:
            out.append(("#" * min(level + 1, 6) if n else "#" * level) + " " + text)
    return "\n".join(out)


def _customer_copy(md: str) -> str:
    """What the customer reads: no internal section codes ([F053-005]: they are for tracing, kept in the group
    files, brd.json and the workbook's sources) and no leftover markers."""
    md = re.sub(r"\s*\[F\d{3}-\d{3}(?:\.\.\d{3})?(?:,\s*F\d{3}-\d{3}(?:\.\.\d{3})?)*\]", "", md)
    md = re.sub(r"<!--.*?-->\n?", "", md, flags=re.S)
    return re.sub(r"[ \t]+\|", " |", md)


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
    decisions = _load(work / "decisions.json", [])
    questions = _load(work / "questions.json", [])
    modules = [dict(m, group=g["id"]) for g in groups for m in g.get("modules", [])]
    for g in groups:
        idx = _load(work / "groups" / f"{g['id']}.json", {})
        md = out / "groups" / g["file"]
        rows = _table_rows(md.read_text()) if md.exists() else {}
        for r in idx.get("requirements", []):
            cells = rows.get(r.get("id"), [])
            reqs.append(dict(r, group=g["id"], text=r.get("text") or (cells[0] if cells else ""),
                             sources=r.get("sources") or (cells[-1] if len(cells) >= 3 else "")))
        for r in idx.get("rules", []):
            cells = rows.get(r.get("id"), [])
            rules.append(dict(r, group=g["id"], sources=r.get("sources") or (cells[-1] if len(cells) >= 2 else "")))
    for g in groups:
        md = out / "groups" / g["file"]
        if not md.exists():
            missing.append(g["id"])
            continue
        mine = {r["id"] for r in reqs if r.get("group") == g["id"]}
        gd = [d for d in decisions if d.get("status") != "settled"
              and (d.get("group") == g["id"] or mine & set(d.get("affects") or []))]
        gq = [q for q in questions if q.get("group") == g["id"]]
        text = _with_register(md.read_text(), _register_md(gd, gq, g.get("title", g["id"])))
        md.write_text(text)                       # the group file says the same as the BRD
        (tech if g.get("technical") else parts).append(text)
    if parts and front.exists():
        parts[0] = _front(parts[0], groups, modules, reqs, decisions, questions)
    design_text = (out / "design.md").read_text() if (out / "design.md").exists() else ""
    problems = _ref_problems(parts + tech + [design_text], decisions, questions)
    problems += _authority_problems(reqs, _load(work / "plan.json", {}).get("sources", []))
    has_front = bool(parts) and front.exists()
    body = [p if (i == 0 and has_front) else _as_part(p, i + (0 if has_front else 1)) for i, p in enumerate(parts)]
    (out / "brd.md").write_text(_customer_copy("\n\n".join(p.strip() for p in body)) + "\n")
    if tech:
        (out / "technical-requirements.md").write_text(
            _customer_copy("\n\n".join(_as_part(p.strip(), None) for p in tech)) + "\n")
    brd = {"requirements": reqs, "rules": rules, "decisions": decisions, "questions": questions,
           "modules": [{k: m.get(k) for k in ("code", "title", "covers", "group")} for m in modules]}
    (out / "brd.json").write_text(json.dumps(brd, indent=1))
    front_text = front.read_text() if front.exists() else ""
    m = re.search(r"^# (.+)$", front_text, re.M)
    w = re.search(r"(It was written from[^\n]*(?:\n(?!\n)[^\n]*)*)", front_text)
    sc = inv.get("counts", {})
    try:
        from workbook import build as _build_workbook
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from workbook import build as _build_workbook
    # the customer's copy is named after the project, as the planner names the register (<project>_Requirements_
    # Register.xlsx): Elixa's project name, from .elixa/planner.json (Bharath, 13 Dec: "it stores as brd.xls")
    xlsx_name = workbook_name(root)
    for old in out.glob("*BRD.xlsx"):
        if old.name != xlsx_name:
            old.unlink()
    if xlsx_name != "brd.xlsx" and (out / "brd.xlsx").exists():
        (out / "brd.xlsx").unlink()
    xlsx_note = _build_workbook(
        brd, out / xlsx_name, title=m.group(1) if m else "Business requirements", front=front_text,
        technical_groups=[g["id"] for g in groups if g.get("technical")],
        group_titles={g["id"]: g.get("title", g["id"]) for g in groups},
        written_from=(re.sub(r"\s+", " ", w.group(1)) if w else
                      f"Written from {sc.get('text_files', 0)} documents and {sc.get('images_kept', 0)} screenshots."))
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
              "decisions": sum(1 for d in decisions if d.get("status") != "settled"),
              "settled": sum(1 for d in decisions if d.get("status") == "settled"), "questions": len(questions),
              "open_questions": sum(1 for q in questions if q.get("disposition", "open") in ("open", "data-request", "scope")),
              "blocks_signoff": sum(1 for q in questions if q.get("blocks_signoff")),
              "unmapped_sections": len(unmapped), "reference_problems": len(problems)}
    pc = prev.get("counts", {})
    changed = {k: counts[k] - pc.get(k, 0) for k in counts if pc and counts[k] != pc.get(k, 0)}
    man = {"generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
           "sources": inv.get("sources", []), "scanned_at": inv.get("scanned_at"),
           "source_counts": inv.get("counts", {}), "counts": counts, "changed_since_last": changed,
           "outputs": [{"file": f"inputs/discovery/{fn}", "input_type": t, "title": title}
                       for fn, t, title in OUTPUTS if (out / fn).exists()],
           "reference_problems": problems,
           "extras": [f"inputs/discovery/{fn}" for fn in (xlsx_name, "brd.json", "sources.md") if (out / fn).exists()]}
    (out / "manifest.json").write_text(json.dumps(man, indent=1))
    c = counts
    return (f"OK {c['groups']} groups, {c['modules']} modules, {c['requirements']} requirements, {c['rules']} rules, "
            f"{c['decisions']} decisions, {c['questions']} questions ({c['blocks_signoff']} block sign-off); "
            f"sections {rc['used']} cited, {rc['no_content']} empty, {len(unmapped)} unmapped"
            + (f"; {len(problems)} REFERENCE PROBLEMS (manifest.json reference_problems)" if problems else "")
            + (f"; MISSING groups {', '.join(missing)}" if missing else "") + (f"; {xlsx_note}" if xlsx_note else ""))


def _value(v: Any) -> Any:
    if isinstance(v, list):
        return ", ".join(x if isinstance(x, str) else json.dumps(x) for x in v)
    return json.dumps(v) if isinstance(v, dict) else v


def workbook_name(root: Path) -> str:
    """<Elixa project name>_BRD.xlsx; brd.xlsx when the folder is not linked to an Elixa project."""
    name = os.environ.get("PLANNER_PROJECT_NAME") or ""
    pj = root / ".elixa" / "planner.json"
    if not name and pj.is_file():
        try:
            name = json.loads(pj.read_text()).get("projectName") or ""
        except ValueError:
            name = ""
    name = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .-")
    return f"{name}_BRD.xlsx" if name else "brd.xlsx"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    print(assemble(Path(ap.parse_args().root).expanduser().resolve()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
