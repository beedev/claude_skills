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
ALLOWED = "Bash,Read,Write,Edit,Glob,Grep,ToolSearch,TodoWrite,mcp__codeloom,mcp__context7"
CONTEXT7 = {"type": "http", "url": "https://mcp.context7.com/mcp"}


def codeloom_server(code: Path) -> dict:
    """The code folder's own `codeloom` MCP entry: builder.json "mcp", then the folder's .mcp.json, then the entry
    `claude mcp add --scope local` wrote in ~/.claude.json. None when the folder has none."""
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    if (profile.get("mcp") or {}).get("codeloom"):
        return profile["mcp"]["codeloom"]
    for f, pick in ((code / ".mcp.json", lambda d: d.get("mcpServers", {})),
                    (Path.home() / ".claude.json",
                     lambda d: next((v.get("mcpServers", {}) for p, v in d.get("projects", {}).items()
                                     if Path(p).resolve() == code.resolve()), {}))):
        try:
            found = pick(json.loads(f.read_text())).get("codeloom")
        except (OSError, ValueError):
            found = None
        if found:
            return found
    return None


def lean_args(code: Path) -> tuple:
    """What every headless builder session starts with: the code folder's codeloom server and Context7, nothing else.
    Why (2026-11-26): a session started with the person's whole user setup - their CLAUDE.md and portrait, 180 skills
    and commands, the explanatory output style, Gmail, Drive and Atlassian - began each call with 35,644 tokens;
    this way 24,279, and an unattended row session cannot reach the person's mail. Project settings of the code folder
    still apply, and so does --settings (the hook and the denies). Returns (args, the temporary MCP file)."""
    cl = codeloom_server(code)
    if not cl:
        raise SystemExit(f"no codeloom MCP entry for {code}: run `claude mcp add codeloom --scope local ...` there "
                         "(see /builder init step 1), or put it under \"mcp\" in .elixa/builder.json")
    fh = tempfile.NamedTemporaryFile("w", suffix=".mcp.json", delete=False)
    json.dump({"mcpServers": {"codeloom": cl, "context7": CONTEXT7}}, fh)
    fh.close()
    return (["--setting-sources", "project,local", "--disable-slash-commands", "--strict-mcp-config",
             "--mcp-config", fh.name], Path(fh.name))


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
    lean, mcp_file = lean_args(code)
    cmd = ["claude", "-p", prompt, "--model", profile.get("rowModel", "sonnet"), "--allowedTools", ALLOWED] + lean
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
        # the row's criteria count, from the sprint's saved board, so the Stop hook can ask for one as-built entry per
        # criterion (5c item 18); unknown (no board.json) leaves the count out and the hook asks for at least one
        try:
            rows = json.loads((code / ".elixa" / "sprints" / sprint / "board.json").read_text()).get("rows") or []
            criteria = next((len(r.get("criteria") or []) for r in rows if r.get("key") == key), None)
        except (OSError, ValueError):
            criteria = None
        state.write_text(json.dumps({"key": key, "sprint": sprint, "mode": mode, "criteria": criteria,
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
    mcp_file.unlink(missing_ok=True)
    tail = log.read_text().strip().splitlines()[-5:]
    print(f"{mode} {key or sprint}: exit {r.returncode}; log {log}")
    print("\n".join(tail))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
