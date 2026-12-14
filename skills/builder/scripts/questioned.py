"""The tests a builder session questions, and whether the blind tester reviewed them (14 Dec 2026).

Why: in CRM rerun 6's final fix rounds ten rows questioned tests in their notes ("AC-1 test sends DELETE without the
required If-Match"), and none reached the blind tester, though SKILL.md says full auto sends a wrong-looking test to
it. Nothing checked it, so three rounds fixed code only and eight rows were rejected with no app defect. Now a row
names each test it questions in its record (`.elixa/rows/<KEY>.json` "questionedTests": [{"test": "path::name",
"why"}]), `run_session.py review` hands every unreviewed one to the blind tester and records them in blind.json as
"reviewed", and sprint_test.py runs no round while one is unreviewed.
"""
from __future__ import annotations

import json
from pathlib import Path


def questioned(code: Path) -> list:
    """Every questioned test: [{"test", "why", "row"}], from the row records, one per test."""
    out, seen = [], set()
    for f in sorted((code / ".elixa" / "rows").glob("*.json")):
        try:
            rec = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for q in rec.get("questionedTests") or []:
            t = str((q or {}).get("test") or "").strip() if isinstance(q, dict) else ""
            if t and t not in seen:
                seen.add(t)
                out.append({"test": t, "why": str(q.get("why") or ""), "row": rec.get("key") or f.stem})
    return out


def reviewed(code: Path) -> set:
    """The tests a blind review session was given, from every sprint's blind.json."""
    out = set()
    for f in (code / ".elixa" / "sprints").glob("*/blind.json"):
        try:
            data = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for s in data.get("sessions") or []:
            out.update(s.get("reviewed") or [])
    return out


def unreviewed(code: Path) -> list:
    done = reviewed(code)
    return [q for q in questioned(code) if q["test"] not in done]


def write_for_review(code: Path, sprint: str) -> list:
    """Add the unreviewed questioned tests to `.elixa/sprints/<sprint>/questioned-tests.md` (the blind tester's input);
    returns their ids. The builder's own write-up in that file, if any, is kept above."""
    todo = unreviewed(code)
    if not todo:
        return []
    f = code / ".elixa" / "sprints" / sprint / "questioned-tests.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    head = f.read_text() if f.is_file() else f"# Tests the builder questions ({sprint})\n"
    lines = ["", "## Questioned by the rows (their records, `questionedTests`)", ""]
    for q in todo:
        lines.append(f"- `{q['test']}` (row {q['row']}): {q['why']}")
    f.write_text(head.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    return [q["test"] for q in todo]
