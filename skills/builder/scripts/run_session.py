#!/usr/bin/env python3
"""Start one short, fresh headless Claude Code session for one board row, a fix, or the blind acceptance tester.

Why (Elixa tasks/todo.md 5a items 3, 5, 9, 12): v3 spawned 361 agents and its long sessions re-sent their whole
history on every call. One fresh session per row, built from the project memory file and the row's pack, keeps each
context small; the board, not a long chat, carries memory from row to row.

    python3 run_session.py row  <KEY> <S-n> [i/n]   build one row (prompts/build-row.md), Stop hook: row_guard.py
    python3 run_session.py fix  <KEY> <S-n> [i/n]   fix one failing row after a sprint test round (same prompt and hook)
    python3 run_session.py blind <S-n>              the blind tester (prompts/blind-tester.md); it may not read the code

`i/n` is the row's place in the sprint (3/5): Elixa's Build tab then shows "Now: building RQ-038 (3 of 5)".

Run from the code folder. Model: "rowModel" in builder.json (default sonnet). The blind tester runs with Read, Grep
and Glob denied on the project's "sourceDirs", by the harness, so it cannot look at the code even by mistake. Row and
fix sessions run with Edit/Write denied on tests/acceptance, expected.json and blind.json (5c item 19, 2026-11-28);
after a blind session this script records the commits it made in `.elixa/sprints/<S-n>/blind.json`, the end check's
proof that the blind tester made them.

Before every session it sends Elixa a heartbeat for the run (`../planner/scripts/elixa_run.py check`, Elixa 5c
item 20) whose note names the step: "building RQ-038 (3 of 5)", "fixing RQ-038 (1 of 2)", "writing the blind tests"
(Elixa's Now line, 5c item 25). When a person asked in Elixa to stop, it starts no session and exits 3. Elixa being
unreachable never stops a row.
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


PROTECTED = ("tests/acceptance/**", ".elixa/sprints/*/expected.json", ".elixa/sprints/*/blind.json")


def protected_denies(code: Path) -> list:
    """Edit denies, anchored at the code folder by absolute path, for what only the blind tester writes. Elixa's
    launcher gives the orchestrator the same list (codeloom/core/skills/launcher.py BUILDER_PROTECTED)."""
    root = str(code.resolve()).rstrip("/")
    return [f"Edit(/{root}/{p})" for p in PROTECTED]


def _git(code: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=code, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def record_blind(code: Path, sprint: str, head_before: str, started: datetime, log: Path) -> list:
    """After a blind session: write the commits it made (git, from the HEAD before it to the HEAD after) into
    `.elixa/sprints/<S>/blind.json`. This script writes it, not the model; builder sessions are denied Edit/Write on
    it. process_check.py end accepts a test-changing commit as the blind tester's only when a file like this names
    it, whatever its message says (5c item 19)."""
    rng = f"{head_before}..HEAD" if head_before else "HEAD"
    commits = [c for c in _git(code, "rev-list", rng).splitlines() if c]
    f = code / ".elixa" / "sprints" / sprint / "blind.json"
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        data = {"sprint": sprint, "sessions": []}
    data.setdefault("sessions", []).append({"started": started.isoformat(timespec="seconds"),
                                            "ended": datetime.now().isoformat(timespec="seconds"),
                                            "headBefore": head_before or None, "commits": commits,
                                            "log": str(log.relative_to(code))})
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2) + "\n")
    return commits


def stop_asked(code: Path, note: str) -> bool:
    """Heartbeat for this run in Elixa; True when a person asked it to stop (never True when Elixa is unreachable)."""
    try:
        sys.path.insert(0, str(SKILL.parent / "planner" / "scripts"))
        import elixa_run
        return elixa_run.check(code, note) == elixa_run.STOP
    except Exception:  # noqa: BLE001 - reporting never stops a row
        return False


def now_note(mode: str, key: str, place: str = "") -> str:
    """The step as Elixa's Now line shows it: "building RQ-038 (3 of 5)", "writing the blind tests"."""
    if mode == "blind":
        return "writing the blind tests"
    i, _, n = place.partition("/")
    where = f" ({i} of {n})" if i.isdigit() and n.isdigit() else ""
    return f"{'building' if mode == 'row' else 'fixing'} {key}{where}"


def main(argv: list) -> int:
    base = 2 if argv[:1] == ["blind"] else 3
    if not argv or argv[0] not in ("row", "fix", "blind") or len(argv) not in (base, base + (argv[0] != "blind")):
        print(__doc__)
        return 2
    mode = argv[0]
    code = Path.cwd()
    if stop_asked(code, now_note(mode, argv[1].upper(), argv[3] if len(argv) > 3 else "")):
        print(f"{mode} {argv[1] if mode == 'blind' else argv[1].upper()}: not started; a person asked this run to stop "
              "in Elixa")
        return 3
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
        # the blind tester's tests, expected results and record of its commits are not the row's to change (5c item
        # 19). `Edit(...)` covers Edit, Write and NotebookEdit; a `Write(path)` rule never matches (Claude Code
        # permissions docs), and the path is absolute (`//...`): in a --settings file `/path` would mean the temp
        # file's own folder
        settings["permissions"] = {"deny": protected_denies(code)}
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
    head_before, started = _git(code, "rev-parse", "HEAD"), datetime.now()
    with open(log, "w") as out:
        r = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=code)
    Path(fh.name).unlink(missing_ok=True)
    mcp_file.unlink(missing_ok=True)
    if mode == "blind":
        made = record_blind(code, sprint, head_before, started, log)
        print(f"blind {sprint}: {len(made)} commit(s) recorded in .elixa/sprints/{sprint}/blind.json")
    tail = log.read_text().strip().splitlines()[-5:]
    print(f"{mode} {key or sprint}: exit {r.returncode}; log {log}")
    print("\n".join(tail))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
