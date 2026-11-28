#!/usr/bin/env python3
"""Check the architecture overview against the planner documents it is made from (todo 5c item 16, 2026-11-28).

    cd <project> && python3 <skill>/scripts/overview_check.py [--overview docs/deliverables/architecture-overview.md]

The overview is a presentation made ONLY from the planner's own documents. Two things a reader cannot check by eye,
and a model reviewer checks badly, are checked here the same way every time:

1. **Every requirement group is covered.** Each epic (EP-nn) of the delivery plan has its own slide (an `##` heading
   naming it); every requirement in the register is cited somewhere; every non-functional area of the NFR baseline has
   at least one of its criteria cited; and each requirement-group slide has the five parts the prompt asks for (the
   need, how the architecture meets it, what it rests on, the risks, how it is built and tested).
2. **Every id it cites exists**: ADR in the decision log, RK in the risk register, TM in the threat model, NFR in the
   NFR baseline, EP / SL / B in the delivery plan, a story in the register, F (a flow) in the architecture document.
   An ADR that is superseded or rejected may be cited only on the "rejected" slide (else a warning).

It also checks the opening and closing slides exist (what the system is and for whom, the big picture, what was
rejected, what is still open).

Each finding is one line: FAIL (a reviewer's blocker), WARN (worth a look). The last line is JSON
{ok, fails, warns, slides, groups, cited}. Exit 1 when anything FAILs. Standard library only; paths are relative to
the project folder (the current directory, or PLANNER_ROOT). A source document that does not exist is reported once
(WARN) and its ids are then not checked, never passed silently.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

PARTS = [("the need", "The need"), ("how the architecture meets", "How the architecture meets it"),
         ("what it rests on", "What it rests on"), ("risks", "Risks and how each is handled"),
         ("how it is built", "How it is built and tested")]
OPENING = [("for whom", "What the system is, and for whom"), ("big picture", "The big picture")]
CLOSING = [("rejected", "What was rejected, and why"), ("still open", "What is still open")]
DEAD = {"superseded", "rejected"}
GONE = {"resolved", "rejected", "removed", "closed", "withdrawn", "superseded"}


def ids(text: str, prefix: str) -> Set[str]:
    return set(re.findall(rf"\b{prefix}-\d{{1,4}}\b", text))


def read(root: Path, rel: Optional[str]) -> Optional[str]:
    if not rel:
        return None
    p = root / rel
    if p.is_file():
        return p.read_text(encoding="utf-8", errors="replace")
    if p.is_dir():
        return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in sorted(p.rglob("*.md")))
    return None


def slides_of(md: str) -> Tuple[Optional[str], List[Tuple[str, str]]]:
    title, slides, cur, fence = None, [], None, False
    for ln in md.splitlines():
        if re.match(r"^\s*(```|~~~)", ln):
            fence = not fence
        if not fence and title is None and re.match(r"^#\s+", ln):
            title = ln[2:].strip()
            continue
        if not fence and re.match(r"^##\s+", ln):
            cur = [ln[3:].strip(), []]
            slides.append(cur)
            continue
        if cur is not None:
            cur[1].append(ln)
    return title, [(h, "\n".join(b)) for h, b in slides]


def architecture_doc(root: Path) -> Optional[str]:
    prof = root / ".elixa" / "planner.json"
    cands = []
    if prof.is_file():
        try:
            cands.append((json.loads(prof.read_text()).get("paths") or {}).get("architectureDoc"))
        except ValueError:
            pass
    cands += ["architecture-generated/ARCHITECTURE.md", "docs/architecture/architecture.md"]
    for c in cands:
        if c and (root / c).exists():
            return c
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--overview", default="docs/deliverables/architecture-overview.md")
    ap.add_argument("--decisions", default=".elixa/decisions.json")
    ap.add_argument("--decision-log", default="docs/deliverables/decision-log.md")
    ap.add_argument("--risks", default="docs/deliverables/risks.md")
    ap.add_argument("--threats", default="docs/deliverables/threat-model.md")
    ap.add_argument("--nfr", default="docs/deliverables/nfr-baseline.md")
    ap.add_argument("--plan", default="docs/deliverables/delivery-plan.md")
    ap.add_argument("--register", default="docs/requirements/register.json")
    ap.add_argument("--architecture", default=None, help="default: the profile's architectureDoc, else the generated one")
    a = ap.parse_args()
    root = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()
    fails: List[str] = []
    warns: List[str] = []

    md = read(root, a.overview)
    if md is None:
        print(f"FAIL {a.overview} not found")
        print(json.dumps({"ok": False, "fails": 1, "warns": 0}))
        sys.exit(1)
    title, slides = slides_of(md)
    if not title:
        fails.append("no '# ' title: the deck has no title slide")
    if not slides:
        fails.append("no '## ' slide")
    heads = [h.lower() for h, _ in slides]
    for key, name in OPENING + CLOSING:
        if not any(key in h for h in heads):
            fails.append(f"missing the slide '{name}'")

    # ── where each kind of id is defined ──
    known: Dict[str, Optional[Set[str]]] = {}
    status: Dict[str, str] = {}
    dec = root / a.decisions
    if dec.is_file():
        try:
            for r in json.loads(dec.read_text()).get("records") or []:
                if r.get("adr_id"):
                    status[r["adr_id"]] = str(r.get("status") or "")
        except ValueError:
            warns.append(f"{a.decisions} is not JSON; the decision log Markdown is used")
    log_md = read(root, a.decision_log)
    if status:
        known["ADR"] = set(status) | (ids(log_md, "ADR") if log_md else set())
    elif log_md:
        known["ADR"] = ids(log_md, "ADR")
    else:
        known["ADR"] = None
    for prefix, rel in (("RK", a.risks), ("TM", a.threats), ("NFR", a.nfr)):
        t = read(root, rel)
        known[prefix] = ids(t, prefix) if t is not None else None
    plan = read(root, a.plan)
    for prefix in ("EP", "SL", "B"):
        known[prefix] = ids(plan, prefix) if plan is not None else None
    arch_rel = a.architecture or architecture_doc(root)
    arch = read(root, arch_rel)
    known["F"] = ids(arch, "F") if arch is not None else None
    stories: Dict[str, dict] = {}
    reg = root / a.register
    if reg.is_file():
        try:
            data = json.loads(reg.read_text())
            items = data.get("items") if isinstance(data, dict) else data
            stories = {str(i["id"]): i for i in items or [] if isinstance(i, dict) and i.get("id")}
        except ValueError:
            warns.append(f"{a.register} is not JSON; story ids are not checked")
    sources = {"ADR": f"{a.decisions} / {a.decision_log}", "RK": a.risks, "TM": a.threats, "NFR": a.nfr,
               "EP": a.plan, "SL": a.plan, "B": a.plan, "F": arch_rel or "the architecture document"}
    for prefix, got in known.items():
        if got is None:
            warns.append(f"{sources[prefix]} not found: {prefix} ids are not checked")

    # ── every cited id exists ──
    cited: Dict[str, Set[str]] = {p: ids(md, p) for p in known}
    for prefix, got in known.items():
        if got is None:
            continue
        for i in sorted(cited[prefix] - got):
            fails.append(f"{i} is cited but does not exist in {sources[prefix]}")
    story_prefixes = {s.split("-")[0] for s in stories}
    cited_stories: Set[str] = set()
    for p in sorted(story_prefixes):
        cited_stories |= ids(md, p)
    for i in sorted(cited_stories - set(stories)):
        fails.append(f"{i} is cited but is not a requirement in {a.register}")
    rejected_slide = "\n".join(b for h, b in slides if "rejected" in h.lower())
    for i in sorted(cited["ADR"]):
        st = status.get(i, "")
        if st in DEAD:
            elsewhere = md.replace(rejected_slide, "") if rejected_slide else md
            if re.search(rf"\b{i}\b", elsewhere):
                warns.append(f"{i} is {st} in the decision log but cited outside the 'rejected' slide")

    # ── every requirement group is covered ──
    groups = []
    if known["EP"] is not None:
        for ep in sorted(known["EP"]):
            slide = [(h, b) for h, b in slides if re.search(rf"\b{ep}\b", h)]
            if not slide:
                fails.append(f"epic {ep} of the delivery plan has no slide of its own (an '##' heading naming it)")
            groups += slide
    quality = [(h, b) for h, b in slides if h.lower().startswith("quality")]
    groups += [s for s in quality if s not in groups]
    for h, body in groups:
        subs = [x.lower() for x in re.findall(r"^#{3,4}\s+(.*)$", body, flags=re.M)]
        for key, name in PARTS:
            if not any(s.startswith(key) or key in s for s in subs):
                fails.append(f"slide '{h}' lacks its part '{name}' (a '###' heading)")
        risk_part = re.split(r"^#{3,4}\s+", body, flags=re.M)
        risk_text = next((p for p in risk_part if p.lower().startswith("risks")), "")
        if risk_text and not (ids(risk_text, "RK") or ids(risk_text, "TM")) and "none" not in risk_text.lower():
            warns.append(f"slide '{h}': its risks part cites no RK or TM id and does not say 'none'")
    for sid, item in sorted(stories.items()):
        if str(item.get("status") or "").lower() in GONE:
            continue
        if sid not in cited_stories:
            fails.append(f"requirement {sid} ({item.get('title', '')}) is cited nowhere in the overview")
    nfr_md = read(root, a.nfr)
    if nfr_md:
        areas: Dict[str, Set[str]] = {}
        for m in re.finditer(r"^#{2,4}\s+(NFR-\d+)[.:]?\s+(.+?)\s*(\((?:assumed|supplied)[^)]*\))?\s*$", nfr_md, flags=re.M):
            areas.setdefault(m.group(2).strip(), set()).add(m.group(1))
        if areas and not quality:
            fails.append("no 'Quality: …' slide for the non-functional needs")
        for area, members in sorted(areas.items()):
            if not (members & cited["NFR"]):
                fails.append(f"NFR area '{area}' ({', '.join(sorted(members))}) has none of its criteria cited")

    for f in fails:
        print(f"FAIL {f}")
    for w in warns:
        print(f"WARN {w}")
    print(json.dumps({"ok": not fails, "fails": len(fails), "warns": len(warns), "slides": len(slides),
                      "groups": len(groups), "cited": {p: len(v) for p, v in cited.items()} | {"stories": len(cited_stories)}}))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
