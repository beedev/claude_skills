#!/usr/bin/env python3
"""Stop hook for a row session, or a slice session (every row of the slice): it may not end until each row's outcome,
and for a done row its as-built note, is written down.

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

The customer's standards (14 Dec): when the planning folder has a standards pack and the session changed the code,
`scripts/standards_gate.py` must pass on the whole code (any breach or crashed check blocks the end).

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


def row_problem(code: Path, key: str, started: float, criteria, slice_mode: bool) -> str:
    """What is missing from one row's outcome file, or "" when it is complete.

    code: the code folder. key: the row. started: when the session began (an older file is from another session).
    criteria: the row's criteria count, or None. slice_mode: True in a slice session, where "skipped" (a person asked
    the run to stop before this row) is an outcome too.
    """
    out = code / ".elixa" / "rows" / f"{key}.json"
    if not out.is_file() or out.stat().st_mtime < started:
        return f"write .elixa/rows/{key}.json with this row's outcome"
    try:
        r = json.loads(out.read_text())
    except ValueError:
        return f".elixa/rows/{key}.json is not valid JSON"
    st = r.get("status")
    allowed = ("done", "failed", "parked") + (("skipped",) if slice_mode else ())
    if st not in allowed:
        return f"{key}: status must be " + ", ".join(allowed)
    if st == "done":
        qc = r.get("quickCheck") or {}
        if not r.get("evidence"):
            return f"{key}: a done row needs evidence (commit, test file, test output)"
        if qc.get("exit") != 0 or not qc.get("command"):
            return f"{key}: a done row needs the quick check it ran: quickCheck {{command, exit: 0}}"
        p = as_built_problem(code, r, criteria)
        return f"{key}: {p}" if p else ""
    return "" if r.get("reason") else f"{key}: a {st} row needs a reason"


def changed_code(code: Path, base) -> bool:
    """Did this session change the code (a commit since `base`, or uncommitted work)?"""
    import subprocess
    def git(*a):
        p = subprocess.run(["git", "-C", str(code), *a], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else ""
    if git("status", "--porcelain", "--untracked-files=normal"):
        return True
    return bool(base) and git("rev-parse", "HEAD") != git("rev-parse", base)


def standards_breach(code: Path, planning: str, base) -> str:
    """The standards gate's breaches anywhere in the code, or "" (no pack, or clean). Since 14 Dec the gate judges the
    whole code: the project starts clean (sprint zero), so any breach was made by this session."""
    import subprocess
    gate = Path(__file__).resolve().parent.parent / "scripts" / "standards_gate.py"
    cmd = [sys.executable, str(gate), "--code", str(code), "--planning", planning]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if p.returncode != 1:
        return ""
    lines = [l[7:] for l in p.stdout.splitlines() if l.startswith(("BREACH ", "CHECK ERROR "))]
    return ("the customer's standards are breached in the code; fix each (the pack's rules: "
            f"{planning}/inputs/standards/resolved.json), then end again: " + "; ".join(lines[:15])
            + (f" (+{len(lines) - 15} more)" if len(lines) > 15 else ""))


def left_unsaid(code: Path, key: str) -> str:
    """The handoff record's two fields (scripts/handoff.py): who settles each departure, and what became of each thing
    another story left for this one. Only in a build that keeps the record. Asked for once: it is never written down as
    a failed guard, because that fails the end check and stops full auto."""
    try:
        given = json.loads((code / ".elixa/build/left-for-you.json").read_text())
        r = json.loads((code / ".elixa" / "rows" / f"{key}.json").read_text())
        if given.get("story") != key or r.get("status") != "done":
            return ""
        out = [f"the departure \"{str(d.get('what'))[:80]}\" does not say who settles it: \"settledBy\": \"nobody\" (a lasting "
               "difference), a story's key, or \"release\"" for d in r["asBuilt"]["departures"] if not d.get("settledBy")]
        done = {str(s.get("id")) for s in r.get("settled") or [] if s.get("file") and s.get("test")}
        out += [f"{i['id']} was left for this story and \"settled\" does not name its file and test: {i['what']}"
                for i in given.get("items") or [] if i["id"] not in done]
        return "; ".join(out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def main() -> None:
    hook = json.load(sys.stdin)
    code = Path(hook.get("cwd") or ".")
    state = json.loads((code / ".elixa" / "row.json").read_text())
    # a row session names one key; a slice session (5e item 23) names its rows and their criteria counts
    keys = state.get("keys") or [state["key"]]
    counts = state.get("criteria") if isinstance(state.get("criteria"), dict) else {keys[0]: state.get("criteria")}
    slice_mode = state.get("mode") == "slice"
    problems = {k: row_problem(code, k, state["started"], counts.get(k), slice_mode) for k in keys}
    problems = {k: p for k, p in problems.items() if p}
    # the standards gate (13 Dec; whole code since 14 Dec): a session that changed the code, whatever its rows'
    # status (a failed row and a fix session commit too: CRM rerun 5's DR-002), may not leave a breach of the
    # customer's pack anywhere. A breach the row cannot fix is a parked question, never a departure.
    if state.get("planning") and changed_code(code, state.get("base")):
        breach = standards_breach(code, state["planning"], state.get("base"))
        if breach:
            problems[keys[0]] = problems.get(keys[0], "") + ("; " if keys[0] in problems else "") + breach
    if not problems:
        ask = "" if hook.get("stop_hook_active") or slice_mode else left_unsaid(code, keys[0])
        if ask:
            block("Before ending, complete .elixa/rows/" + keys[0] + ".json: " + ask)
        sys.exit(0)
    if hook.get("stop_hook_active"):
        (code / ".elixa" / "rows").mkdir(parents=True, exist_ok=True)
        for k, p in problems.items():
            (code / ".elixa" / "rows" / f"{k}.guard-failed").write_text(p + "\n")
        sys.exit(0)
    block("Before ending: " + "; ".join(problems.values()) + ". Send the same to codeloom_board_update. "
          f"Schema: {SCHEMA}")


if __name__ == "__main__":
    main()
