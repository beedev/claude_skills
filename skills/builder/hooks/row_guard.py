#!/usr/bin/env python3
"""Stop hook for a row session: it may not end until the row's outcome is written down.

Why (Elixa tasks/todo.md 5a item 23, Bharath 2026-11-24: skills grow bulky and rules in text get skipped): the harness
runs a hook, the model cannot skip it. A row session ends only when `.elixa/rows/<KEY>.json` exists, was written in
this session, and says: status done with evidence and the quick check it ran (command and exit 0), or failed /
parked with a reason. The same outcome goes to the board with codeloom_board_update (the prompt says so); this file is
what the harness can see.

Started by run_session.py through `claude -p --settings`. When the hook already blocked once (stop_hook_active) it
lets the session end, so it can never loop, and records that the row ended without its outcome.
"""
import json
import sys
from pathlib import Path


def block(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": reason}))
    sys.exit(0)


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
        elif not problem and not r.get("reason"):
            problem = f"a {st} row needs a reason"
    if problem is None:
        sys.exit(0)
    if hook.get("stop_hook_active"):
        (code / ".elixa" / "rows").mkdir(parents=True, exist_ok=True)
        (code / ".elixa" / "rows" / f"{key}.guard-failed").write_text(problem + "\n")
        sys.exit(0)
    block(f"Before ending: {problem}, and send the same to codeloom_board_update. Schema: "
          '{"key", "status": "done|failed|parked", "evidence": [{"kind", "ref", "note"}], '
          '"quickCheck": {"command", "exit"}, "commit", "reason"}')


if __name__ == "__main__":
    main()
