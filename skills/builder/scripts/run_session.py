#!/usr/bin/env python3
"""Start one short, fresh headless Claude Code session for one board row, a fix, or the blind acceptance tester.

Why (Elixa tasks/todo.md 5a items 3, 5, 9, 12): v3 spawned 361 agents and its long sessions re-sent their whole
history on every call. One fresh session per row, built from the project memory file and the row's pack, keeps each
context small; the board, not a long chat, carries memory from row to row.

    python3 run_session.py row  <KEY> <S-n>     build one row (prompts/build-row.md), Stop hook: row_guard.py
    python3 run_session.py fix  <KEY> <S-n>     fix one failing row after a sprint test round (same prompt and hook)
    python3 run_session.py blind <S-n>          the blind tester (prompts/blind-tester.md); it may not read the code

Run from the code folder. Model: "rowModel" in builder.json (default sonnet). The blind tester runs with Read, Grep
and Glob denied on the project's "sourceDirs", by the harness, so it cannot look at the code even by mistake.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ALLOWED = "Bash,Read,Write,Edit,Glob,Grep,ToolSearch,TodoWrite,mcp__codeloom,mcp__plugin_context7_context7"


def main(argv: list) -> int:
    if not argv or argv[0] not in ("row", "fix", "blind") or len(argv) != (2 if argv[0] == "blind" else 3):
        print(__doc__)
        return 2
    mode = argv[0]
    code = Path.cwd()
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    key, sprint = (None, argv[1]) if mode == "blind" else (argv[1].upper(), argv[2])
    prompt_file = SKILL / "prompts" / ("blind-tester.md" if mode == "blind" else "build-row.md")
    prompt = prompt_file.read_text()
    for k, v in {"{KEY}": key or "", "{SPRINT}": sprint, "{PROJECT_ID}": profile.get("elixaProjectId", ""),
                 "{MODE}": mode, "{PLANNING}": profile.get("planningRoot", ""), "{SKILL_DIR}": str(SKILL)}.items():
        prompt = prompt.replace(k, v)
    cmd = ["claude", "-p", prompt, "--model", profile.get("rowModel", "sonnet"), "--allowedTools", ALLOWED]
    settings = {}
    if mode == "blind":
        deny = []
        for d in profile.get("sourceDirs") or []:
            deny += [f"Read(./{d}/**)", f"Grep(./{d}/**)", f"Glob(./{d}/**)"]
        settings["permissions"] = {"deny": deny}
    else:
        # the blind tester's tests and expected results are not the row's to change (fixed only by a person)
        settings["permissions"] = {"deny": ["Edit(./tests/acceptance/**)", "Write(./tests/acceptance/**)",
                                            "Edit(./.elixa/sprints/*/expected.json)",
                                            "Write(./.elixa/sprints/*/expected.json)"]}
        state = code / ".elixa" / "row.json"
        state.write_text(json.dumps({"key": key, "sprint": sprint, "mode": mode,
                                     "started": datetime.now().timestamp()}) + "\n")
        settings["hooks"] = {"Stop": [{"hooks": [{"type": "command",
                                                  "command": f"python3 {SKILL / 'hooks' / 'row_guard.py'}"}]}]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(settings, fh)
    cmd += ["--settings", fh.name]
    log = code / ".elixa" / "sprints" / sprint / "sessions" / f"{mode}-{key or 'blind'}-{datetime.now():%H%M%S}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as out:
        r = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=code)
    Path(fh.name).unlink(missing_ok=True)
    tail = log.read_text().strip().splitlines()[-5:]
    print(f"{mode} {key or sprint}: exit {r.returncode}; log {log}")
    print("\n".join(tail))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
