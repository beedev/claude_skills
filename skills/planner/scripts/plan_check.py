#!/usr/bin/env python3
"""Check that the delivery plan puts every register story in exactly one slice, the way Elixa reads it, so a plan
whose slices Elixa cannot see can never pass a review.

Why (2026-11-28, CRM App run 2026-11-28): the plan had one slice, SL-01, that said "Every story above" and listed
the story ids only under its build steps. Elixa reads a slice's stories only from the `- **Stories:** ...` line
inside its `### SL-nn` section, so all 30 rows of the board had no slice and `/builder sprint S-1` found nothing.
The plan read fine to every reviewer; only reading it the way Elixa does finds it.

    python3 plan_check.py [plan] [register] [board]

plan: default docs/deliverables/delivery-plan.md. register: default docs/requirements/register.json (its `items`,
each with an `id`). Both relative to the current folder (the project root). Prints one FAIL line per problem:
a register story in no slice, a story in two or more slices, a slice that names a story the register does not
hold, a slice with no stories. Exit 0 all good, 1 one or more FAIL, 2 the check could not run (say so; never count
it as a pass).

board: default .elixa/board-slices.json, written by /planner run step 2 from codeloom_planner_get_decisions
(`{"slices": [{key, rows, approved, started}], "rows": [every requirement key Elixa holds]}`). When it exists (2026-12-02:
the CRM App's plan numbered its new slices SL-02 to SL-04, sprints built and approved in November, because the plan
file itself only held SL-01):
- a story Elixa holds (a board change, a person's requirement) counts as known, though it is not in the register;
- a plan slice with the number of an approved or started board sprint may hold only that sprint's rows;
- a new slice (a number the board does not have) is numbered after the highest board slice.

KEEP IN STEP WITH ELIXA. `slices()` and `ids()` below copy the slice rules of Elixa's
codeloom/core/planner/requirements.py (`parse_plan` and `_ids`): the `### SL-nn` split (with or without the dot),
the section ending at the next `## ` heading, the `- **Stories:** ...` line, else `- DR-001: ...` lines, and the
"DR-052 to DR-058" ranges. The script must run on any machine without Elixa installed, so it cannot import that
code. Change one, change the other: Elixa's test codeloom/tests/test_plan_contract.py runs this script's parser and
Elixa's on the same plans and fails when they differ.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PLAN = "docs/deliverables/delivery-plan.md"
BOARD = ".elixa/board-slices.json"
REGISTER = "docs/requirements/register.json"
CONTRACT = ("Elixa reads a slice's stories only from the line `- **Stories:** DR-001, DR-002, ...` directly inside "
            "its `### SL-nn` section (prompts/delivery-plan.md). Write that line in every slice; every register "
            "story goes in exactly one slice.")


def ids(text: str) -> list:
    """Story ids in a list such as 'DR-052 to DR-058, NFS-003': ranges expanded, in order, each once (Elixa `_ids`)."""
    out = []
    for a, b in re.findall(r"([A-Z]{2,3}-\d+)(?:\s+to\s+([A-Z]{2,3}-\d+))?", text or ""):
        pa, na = a.rsplit("-", 1)
        if b and b.rsplit("-", 1)[0] == pa:
            nb = b.rsplit("-", 1)[1]
            out += [f"{pa}-{n:0{len(na)}d}" for n in range(int(na), int(nb) + 1)]
        else:
            out.append(a)
    return list(dict.fromkeys(out))


def slices(md: str) -> list:
    """[{key, title, stories}] from `### SL-03 Title` sections, in document order (Elixa `parse_plan`)."""
    out = []
    parts = re.split(r"^### (SL-\d+)\.? (.+)$", md or "", flags=re.M)
    for i in range(1, len(parts) - 2, 3):
        body = parts[i + 2].split("\n## ")[0]
        listed = re.search(r"^- \*\*Stories:\*\* (.+)$", body, re.M)
        stories = ids(listed.group(1)) if listed else re.findall(r"^- ([A-Z]{2,3}-\d+): ", body, re.M)
        out.append({"key": parts[i], "title": parts[i + 1].strip(), "stories": stories})
    return out


def register_ids(data) -> list:
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("no `items` list")
    return [str(r.get("id")).strip() for r in rows if isinstance(r, dict) and r.get("id")]


def _num(key: str) -> int:
    m = re.match(r"^SL-(\d+)$", key or "")
    return int(m.group(1)) if m else -1


def board_fails(found: list, board: dict) -> list:
    """The FAIL lines of the plan's slice numbers against the slices Elixa already has (empty when they agree)."""
    fails = []
    have = {str(b.get("key")).upper(): b for b in board.get("slices") or [] if isinstance(b, dict) and b.get("key")}
    top = max((_num(k) for k in have), default=0)
    for s in found:
        b = have.get(s["key"].upper())
        if b is None:
            if _num(s["key"]) <= top:
                fails.append(f"{s['key']} is a new slice but the board already has slices up to SL-{top:02d}: number "
                             f"new slices from SL-{top + 1:02d}")
            continue
        if b.get("approved") or b.get("started"):
            extra = [k for k in s["stories"] if k not in set(b.get("rows") or [])]
            if extra:
                state = "approved" if b.get("approved") else "started"
                fails.append(f"{s['key']} is a sprint the board has already {state}; it cannot take "
                             f"{', '.join(extra[:8])}{', ...' if len(extra) > 8 else ''}: put them in a new slice "
                             f"numbered from SL-{top + 1:02d}")
    return fails


def check(md: str, keys: list, board: dict = None) -> list:
    """The FAIL lines for one plan and one register's story ids (empty = the plan is readable).

    board: the board's slices and rows (.elixa/board-slices.json), or None when the file is not there.
    """
    fails = []
    found = slices(md)
    if not found:
        return [f"no `### SL-nn` slice section in the plan, so every one of the {len(keys)} register stories is in "
                f"no slice"]
    known, where = set(keys) | set((board or {}).get("rows") or []), {}
    for s in found:
        if not s["stories"]:
            fails.append(f"{s['key']} lists no stories Elixa can read (no `- **Stories:**` line)")
        for k in s["stories"]:
            where.setdefault(k, []).append(s["key"])
        bad = [k for k in s["stories"] if k not in known]
        if bad:
            fails.append(f"{s['key']} names stories the register does not hold: {', '.join(bad)}")
    none = [k for k in dict.fromkeys(keys) if k not in where]
    if none:
        fails.append(f"{len(none)} register stories in no slice: {', '.join(none)}")
    for k, v in where.items():
        if len(v) > 1:
            fails.append(f"{k} is in {len(v)} slices: {', '.join(v)}")
    if board:
        fails += board_fails(found, board)
    return fails


def main(argv: list) -> int:
    plan = Path(argv[0] if argv else PLAN)
    reg = Path(argv[1] if len(argv) > 1 else REGISTER)
    bpath = Path(argv[2] if len(argv) > 2 else BOARD)
    try:
        md = plan.read_text(errors="replace")
        keys = register_ids(json.loads(reg.read_text()))
        board = json.loads(bpath.read_text()) if bpath.is_file() else None
    except (OSError, ValueError) as e:
        print(f"CANNOT CHECK: {e}")
        return 2
    if not keys:
        print(f"CANNOT CHECK: {reg} holds no stories")
        return 2
    fails = check(md, keys, board)
    for f in fails:
        print(f"FAIL {plan}: {f}")
    n = len(slices(md))
    if fails:
        print(CONTRACT)
        return 1
    print(f"OK   {plan}: {len(keys)} register stories, each in exactly one of {n} slice(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
