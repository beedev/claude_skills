#!/usr/bin/env python3
"""Stop hook for a row session: it may not end until the row's outcome, and for a done row its as-built note, is
written down.

Why (Elixa tasks/todo.md 5a item 23, Bharath 2026-11-24: skills grow bulky and rules in text get skipped): the harness
runs a hook, the model cannot skip it. A row session ends only when `.elixa/rows/<KEY>.json` exists, was written in
this session, and says: status done with evidence, the quick check it ran (command and exit 0) and its as-built note,
or failed / parked with a reason. The same outcome goes to the board with codeloom_board_update (the prompt says so);
this file is what the harness can see.

The as-built note (5c item 18, 2026-11-28: requirement to design to code to test, all written): `asBuilt` =
{"design": the design the row followed (its refs "design"), "criteria": [{"criterion", "files": [...], "tests":
[...]}], "departures": [{"what", "why"}]}: which files implement each criterion and which tests prove it, and where the
code departed from the design and why (an empty list when it did not). One entry per criterion of the row (the count
run_session.py read from the sprint's board.json), every file and test file must exist in the code folder, and the
row's evidence carries an item of kind "as-built". A failed or parked row needs no note: nothing was finished.

Started by run_session.py through `claude -p --settings`. When the hook already blocked once (stop_hook_active) it
lets the session end, so it can never loop, and records that the row ended without its outcome.
"""
import json
import sys
from pathlib import Path

SCHEMA = ('{"key", "status": "done|failed|parked", "evidence": [{"kind", "ref", "note"}, {"kind": "as-built", ...}], '
          '"quickCheck": {"command", "exit"}, "commit", "reason", "asBuilt": {"design", "criteria": [{"criterion", '
          '"files": [...], "tests": [...]}], "departures": [{"what", "why"}]}}')


def block(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": reason}))
    sys.exit(0)


def _file_part(ref: str) -> str:
    """`src/a/B.java:12-40`, `tests/x_test.py::test_y` or `tests/X.java#method` -> the file path."""
    for sep in ("::", "#"):
        ref = ref.split(sep)[0]
    head, _, tail = ref.rpartition(":")
    return head if head and tail.replace("-", "").isdigit() else ref


def as_built_problem(code: Path, r: dict, criteria) -> str:
    ab = r.get("asBuilt")
    if not isinstance(ab, dict):
        return ("a done row needs its as-built note: asBuilt {design, criteria: [{criterion, files, tests}], "
                "departures: [{what, why}]}")
    entries = ab.get("criteria")
    if not isinstance(entries, list) or not entries:
        return "asBuilt.criteria is empty: one entry per acceptance criterion, with the files and the tests"
    if isinstance(criteria, int) and criteria and len(entries) < criteria:
        return f"asBuilt.criteria has {len(entries)} entries and the row has {criteria} criteria: one per criterion"
    for i, e in enumerate(entries, 1):
        if not isinstance(e, dict) or not e.get("criterion"):
            return f"asBuilt.criteria entry {i} does not say which criterion it is"
        for kind in ("files", "tests"):
            refs = e.get(kind)
            if not isinstance(refs, list) or not refs:
                return f"asBuilt.criteria entry {i} ({str(e['criterion'])[:60]}) names no {kind}"
            for ref in refs:
                if not (code / _file_part(str(ref))).exists():
                    return f"asBuilt names {ref!r} ({kind} of entry {i}), which is not in the code folder"
    if not isinstance(ab.get("departures"), list):
        return "asBuilt.departures is missing: where the code departed from the design and why ([] when it did not)"
    for d in ab["departures"]:
        if not isinstance(d, dict) or not d.get("what") or not d.get("why"):
            return "each asBuilt.departures entry says what departed from the design and why"
    if not any(isinstance(e, dict) and e.get("kind") == "as-built" for e in r.get("evidence") or []):
        return "the evidence has no item of kind \"as-built\" (the note goes to the board as evidence too)"
    return ""


def main() -> None:
    hook = json.load(sys.stdin)
    code = Path(hook.get("cwd") or ".")
    state = json.loads((code / ".elixa" / "row.json").read_text())
    key = state["key"]
    out = code / ".elixa" / "rows" / f"{key}.json"
    problem = None
    if not out.is_file() or out.stat().st_mtime < state["started"]:
        problem = f"write .elixa/rows/{key}.json with this row's outcome"
    else:
        try:
            r = json.loads(out.read_text())
        except ValueError:
            r, problem = {}, f".elixa/rows/{key}.json is not valid JSON"
        st = r.get("status")
        if not problem and st not in ("done", "failed", "parked"):
            problem = "status must be done, failed or parked"
        elif not problem and st == "done":
            qc = r.get("quickCheck") or {}
            if not r.get("evidence"):
                problem = "a done row needs evidence (commit, test file, test output)"
            elif qc.get("exit") != 0 or not qc.get("command"):
                problem = "a done row needs the quick check it ran: quickCheck {command, exit: 0}"
            else:
                problem = as_built_problem(code, r, state.get("criteria")) or None
        elif not problem and not r.get("reason"):
            problem = f"a {st} row needs a reason"
    if problem is None:
        sys.exit(0)
    if hook.get("stop_hook_active"):
        (code / ".elixa" / "rows").mkdir(parents=True, exist_ok=True)
        (code / ".elixa" / "rows" / f"{key}.guard-failed").write_text(problem + "\n")
        sys.exit(0)
    block(f"Before ending: {problem}, and send the same to codeloom_board_update. Schema: {SCHEMA}")


if __name__ == "__main__":
    main()
