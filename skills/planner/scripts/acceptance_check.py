#!/usr/bin/env python3
"""Check that acceptance-tests.md gives every register story test cases in the layout Elixa reads, so a document
whose cases Elixa cannot see can never pass a review.

Why (2026-11-30, CRM App): the prompt asked for "Given/When/Then cases" and named no layout, so each run chose its
own. PromoEngine bp_promo wrote bullet lines, PromoEngine v2 lists under each criterion, v3 one block per case, and
the CRM App a table. Elixa's reader had been written from bp_promo's file, so the other three imported 0 test cases,
with no warning; the CRM App's 249 cases never reached the board. Every reviewer read the document fine; only
reading it the way Elixa does finds it.

    python3 acceptance_check.py [acceptance] [register] [board]

acceptance: default docs/deliverables/acceptance-tests.md. register: default docs/requirements/register.json (its
`items`, each with an `id`). board: default docs/requirements/board-requirements.json, the Board requirements the
run reviewed (SKILL.md step 2), same shape; when it exists their ids need cases too. Both relative to the current folder (the project root). Prints one FAIL line per
problem: a register story with no readable case (unless the "Stories too vague to test" section names it), a case
under the wrong story, a case id used twice, a case row with an empty Given, When or Then, a case table outside a
story section. Exit 0 all good, 1 one or more FAIL, 2 the check could not run (say so; never count it as a pass).

KEEP IN STEP WITH ELIXA. `cases()` below copies `parse_acceptance` of Elixa's codeloom/core/planner/requirements.py:
a story section is a `##`-`####` heading starting with the story id and ends at the next `##` heading that is not a
story; inside it, a table whose header row starts `| Id | Kind |` gives one case per row (a kind starting
"Withdrawn" is skipped); the older bullet `- **AT-XR-001-01** (kind) text` is still read. The script must run on any
machine without Elixa installed, so it cannot import that code. Change one, change the other: Elixa's test
codeloom/tests/test_plan_contract.py runs this script's reader and Elixa's on the same documents and fails when they
differ.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ACCEPTANCE = "docs/deliverables/acceptance-tests.md"
REGISTER = "docs/requirements/register.json"
BOARD = "docs/requirements/board-requirements.json"   # the Board requirements this run reviewed (SKILL.md step 2)
CASE_ID = re.compile(r"\bAT-[A-Z]{2,3}-\d+-\d+\b")
CONTRACT = ("Elixa reads a story's cases only from the table under its heading `### DR-001 Title`, whose header row "
            "is `| Id | Kind | Title | Why | Given | When | Then | Test data | Source |`, one case per row, in plain "
            "words a tester who never saw the planning documents can run "
            "(prompts/acceptance-tests.md). Every register story gets at least one case, or is named under "
            "`## Stories too vague to test`.")


def _cells(line: str) -> list:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def cases(md: str) -> dict:
    """{story key: [{key, kind, given, when, then, source}]}, read the way Elixa's `parse_acceptance` reads them."""
    out, current, columns = {}, None, None
    for line in (md or "").splitlines():
        h = re.match(r"^(#{2,4})\s+([A-Z]{2,3}-\d+)\b", line)
        if h:
            current, columns = h.group(2), None
            out.setdefault(current, [])
            continue
        if re.match(r"^##\s", line):
            current, columns = None, None
            continue
        if line.lstrip().startswith("|"):
            cells = _cells(line)
            if len(cells) >= 2 and cells[0].lower() == "id" and cells[1].lower() == "kind":
                columns = [c.lower() for c in cells]
                continue
            if columns is None or not current or not CASE_ID.fullmatch(cells[0]):
                continue
            row = dict(zip(columns, cells))
            if row.get("kind", "").lower().startswith("withdrawn"):
                continue
            out[current].append({"key": cells[0], "kind": row.get("kind", ""), "given": row.get("given", ""),
                                 "when": row.get("when", ""), "then": row.get("then", ""),
                                 "source": row.get("source", ""), "title": row.get("title"),
                                 "why": row.get("why")})
            continue
        columns = None
        m = re.match(r"^- \*\*(AT-[A-Z]{2,3}-\d+-\d+)\*\*\s*\(([^)]*)\)\s*(.*)$", line)
        if m and current:
            out[current].append({"key": m.group(1), "kind": m.group(2).strip(), "given": m.group(3).strip(),
                                 "when": "-", "then": "-", "source": ""})
    return out


# the wording rules of prompts/acceptance-tests.md a script can check (a reviewer judges the rest: one check per case,
# a result a tester can see). Why (2026-11-30, CRM App): cases read "Given person N1 ... holds no submit grant ...
# the lead-save endpoint answers 403" and "Then listContacts accepts a category parameter (... DM-009)": right, and
# unusable by a tester who never saw the planning documents.
INTERNAL_ID = re.compile(r"\b(?:AT|AC|ADR|DM|DR|DN|NFR|NFS|NG|XR|RQ|SL|Q)-\d+\b")
PERSONA_CODE = re.compile(r"\b[A-Z]\d\b")
VAGUE = re.compile(r"\b(?:as expected|works correctly|the expected set|is correct)\b", re.I)


def wording(c: dict) -> list:
    """FAIL lines for one table case against the plain-words rules (bullet cases, the old layout, are not judged)."""
    if c.get("title") is None:      # a row of the older 7-column table, or a bullet: no title or why column
        return [f"{c['key']} has no Title and Why columns (the table is | Id | Kind | Title | Why | Given | When | "
                f"Then | Test data | Source |)"] if c["when"] != "-" else []
    out = []
    for f in ("title", "why"):
        if not (c.get(f) or "").strip():
            out.append(f"{c['key']} has an empty {f.title()}")
    for f in ("title", "why", "given", "when", "then"):
        v = c.get(f) or ""
        ids = sorted(set(INTERNAL_ID.findall(v)))
        if ids:
            out.append(f"{c['key']}: {f.title()} names {', '.join(ids)}; ids go only in Source")
        codes = sorted(set(PERSONA_CODE.findall(v)))
        if codes:
            out.append(f"{c['key']}: {f.title()} uses the code(s) {', '.join(codes)}; name the test account or data")
        if VAGUE.search(v):
            out.append(f"{c['key']}: {f.title()} says \"{VAGUE.search(v).group(0)}\"; say the exact result")
    return out


def _orphan_tables(md: str) -> int:
    """Case tables (an `| Id | Kind |` header) outside any story section: Elixa ignores their rows."""
    n, current = 0, None
    for line in (md or "").splitlines():
        if re.match(r"^#{2,4}\s+[A-Z]{2,3}-\d+\b", line):
            current = True
        elif re.match(r"^##\s", line):
            current = None
        elif line.lstrip().startswith("|") and not current:
            cells = _cells(line)
            if len(cells) >= 2 and cells[0].lower() == "id" and cells[1].lower() == "kind":
                n += 1
    return n


def _too_vague(md: str) -> set:
    """Story ids named in the `## Stories too vague to test` section."""
    m = re.search(r"^## Stories too vague to test\s*$(.*?)(?=^## |\Z)", md or "", re.M | re.S)
    return set(re.findall(r"\b[A-Z]{2,3}-\d+\b", m.group(1))) if m else set()


def register_ids(data) -> list:
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("no `items` list")
    return [str(r.get("id")).strip() for r in rows if isinstance(r, dict) and r.get("id")]


def check(md: str, keys: list) -> list:
    """The FAIL lines for one document and one register's story ids (empty = Elixa reads a case for every story)."""
    fails = []
    found = cases(md)
    total = sum(len(v) for v in found.values())
    if not total:
        ids = len(set(CASE_ID.findall(md or "")))
        return [f"0 cases readable ({ids} case ids in the document): none is a row of an `| Id | Kind | Given | "
                f"When | Then | Test data | Source |` table under a story heading"]
    vague = _too_vague(md)
    none = [k for k in dict.fromkeys(keys) if not found.get(k) and k not in vague]
    if none:
        fails.append(f"{len(none)} requirements with no readable case: {', '.join(none)}")
    seen = {}
    for story, rows in found.items():
        for c in rows:
            seen.setdefault(c["key"], []).append(story)
            if not c["key"].startswith(f"AT-{story}-"):
                fails.append(f"{c['key']} is under {story}: a case's id names its own story")
            empty = [w for w in ("given", "when", "then") if not c[w].strip()]
            if empty:
                fails.append(f"{c['key']} has an empty {', '.join(empty)}")
            fails += wording(c)
    for k, v in seen.items():
        if len(v) > 1:
            fails.append(f"{k} is used {len(v)} times")
    orphans = _orphan_tables(md)
    if orphans:
        fails.append(f"{orphans} case table(s) outside a story section: Elixa reads none of their rows")
    return fails


def main(argv: list) -> int:
    doc = Path(argv[0] if argv else ACCEPTANCE)
    reg = Path(argv[1] if len(argv) > 1 else REGISTER)
    board = Path(argv[2] if len(argv) > 2 else BOARD)
    try:
        md = doc.read_text(errors="replace")
        keys = register_ids(json.loads(reg.read_text()))
        if board.is_file():   # the Board's requirements need cases too (CRM App 2026-11-30: 83 had none)
            keys += [k for k in register_ids(json.loads(board.read_text())) if k not in keys]
    except (OSError, ValueError) as e:
        print(f"CANNOT CHECK: {e}")
        return 2
    if not keys:
        print(f"CANNOT CHECK: {reg} holds no stories")
        return 2
    fails = check(md, keys)
    for f in fails:
        print(f"FAIL {doc}: {f}")
    if fails:
        print(CONTRACT)
        return 1
    found = cases(md)
    print(f"OK   {doc}: {sum(len(v) for v in found.values())} cases Elixa reads, covering "
          f"{sum(1 for k in keys if found.get(k))} of {len(keys)} register stories and Board requirements")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
