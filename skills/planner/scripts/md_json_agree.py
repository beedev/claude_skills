#!/usr/bin/env python3
"""Do a requirements document's markdown and its JSON hold the same stories? A script, not a reviewer's judgement.

Why (the simple-rag run, 2026-12-01; Elixa tasks/todo.md 5e item 6): a review added DN-005 to
requirements-documents.md by hand but not to its JSON; the review converged with "0 open issues", the register was
built from the JSON with 25 rows instead of 26, and DN-005 never reached the board. Check 1 of the `analysis:<name>`
review target ("the md and the json agree: the same ids and the same counts") was left to a reviewer, who missed it.
Comparing two lists of ids is counting, so a script does it and the review takes its answer.

What it compares. The story ids in the markdown: each heading `## ID ...`, `### ID ...` or `#### ID ...`, and, when
the document has no such heading, each table row starting `| ID |`. An id is two to four capital letters, a dash and
three or more digits (DR-001, XR-120, DN-005). The ids in the JSON: a list of objects with "id", or an object holding
that list under "stories", "items" or "requirements".

Usage:
  md_json_agree.py <file.md> [<file.json>]      one pair (the JSON defaults to the md's name with .json)
  md_json_agree.py --stories [<project root>]   the story documents of docs/analysis that exist (STORY_DOCS)
Prints one JSON line {ok, pairs: [{md, json, md_count, json_count, only_in_md, only_in_json, duplicates}]}; exit 0
when every pair agrees, 1 when one does not, 2 on a usage or reading error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

ID = r"[A-Z]{2,4}-\d{3,}"
HEADING = re.compile(rf"^#{{2,4}}\s+({ID})\b", re.M)
TABLE_ROW = re.compile(rf"^\|\s*({ID})\s*\|", re.M)
LIST_KEYS = ("stories", "items", "requirements")
# the deliverables whose markdown and JSON are the same stories (catalog outputs of stories-from-documents,
# excel-stories, prototype-stories); review and gap documents have other JSON shapes and are not compared
STORY_DOCS = ("requirements-documents", "requirements-excel", "requirements-prototype", "prototype-stories",
              "req-coverage")   # its items (RC ids) are written directly since 13 Dec, so a script checks them


def md_ids(text: str) -> List[str]:
    """The story ids of a markdown document, in order, duplicates kept (they are reported)."""
    found = HEADING.findall(text)
    return found if found else TABLE_ROW.findall(text)


def json_ids(data: Any) -> List[str]:
    """The story ids of the JSON, in order, duplicates kept."""
    if isinstance(data, dict):
        data = next((data[k] for k in LIST_KEYS if isinstance(data.get(k), list)), [])
    return [str(x["id"]) for x in data if isinstance(x, dict) and x.get("id")] if isinstance(data, list) else []


def compare(md: Path, js: Path) -> Dict[str, Any]:
    """One pair's answer; `agree` is true when both hold the same ids, each once."""
    a = md_ids(md.read_text(encoding="utf-8"))
    b = json_ids(json.loads(js.read_text(encoding="utf-8")))
    dup = sorted({x for x in a if a.count(x) > 1} | {x for x in b if b.count(x) > 1})
    only_md, only_js = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    return {"md": str(md), "json": str(js), "md_count": len(set(a)), "json_count": len(set(b)),
            "only_in_md": only_md, "only_in_json": only_js, "duplicates": dup,
            "agree": not (only_md or only_js or dup)}


def story_pairs(root: Path) -> List[tuple]:
    """The story documents of <root>/docs/analysis that have both a .md and a .json."""
    a = root / "docs" / "analysis"
    return [(a / f"{n}.md", a / f"{n}.json") for n in STORY_DOCS
            if (a / f"{n}.md").is_file() and (a / f"{n}.json").is_file()]


def main(argv: List[str]) -> int:
    try:
        if argv[:1] == ["--stories"] and len(argv) <= 2:
            pairs = story_pairs(Path(argv[1] if len(argv) == 2 else "."))
        elif 1 <= len(argv) <= 2 and not argv[0].startswith("-"):
            md = Path(argv[0])
            pairs = [(md, Path(argv[1]) if len(argv) == 2 else md.with_suffix(".json"))]
        else:
            print(__doc__.split("Usage:")[1].split("Prints")[0].strip(), file=sys.stderr)
            return 2
        results = [compare(m, j) for m, j in pairs]
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 2
    ok = all(r["agree"] for r in results)
    print(json.dumps({"ok": ok, "pairs": results}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
