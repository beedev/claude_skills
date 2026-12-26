#!/usr/bin/env python3
"""Send one sprint test round or process check to Elixa, right after the script wrote it. Never fails the caller.

Why (Elixa tasks/todo.md 5c item 1, Bharath 2026-11-28): the rounds and process checks lived only in the code
folder, so Elixa's Build tab showed "Nothing built yet" for the CRM App although SL-01 was built, tested in 3 rounds
and decided. Elixa may run on a server and never reads the code folder, so the builder pushes each file there
(MCP tool `codeloom_builder_check`), exactly as written. The old `elixa_sync.py` did the same for the slice model.

    from elixa_send import send_check;  send_check(code, "SL-01", "round-2", data)   (sprint_test.py, process_check.py)
    python3 elixa_send.py SL-01 round-2        send the file .elixa/sprints/SL-01/round-2.json again, by hand

Run from the code folder. The project is `.elixa/builder.json` elixaProjectId; the server is the MCP server named
`mcpServer` there (default "codeloom"), found the way the planner's upload script finds it (ELIXA_MCP_CONFIG, then
.mcp.json, then Claude Code's config for this folder); that script's client is reused. A round's screen results
(screens/rN-results.json) go with it; the images stay in the code folder. If Elixa cannot be reached, or refuses,
one line says so and the round goes on: the file in the code folder is the record, and it can be sent again.
ELIXA_SEND=off turns sending off (scratch folders, tests). Standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
TIMEOUT_SEC = 120
DEFECT_TYPES = ("ui", "requirement", "nfr", "test", "data", "environment")
ITEM_FIELDS = ("n", "type", "what", "where", "evidence", "fault", "fix")


def final_problem(data: Any) -> Optional[str]:
    """Why an end review record (final-N) may not be sent, or None. The record must carry the typed defect list of
    SKILL.md check final step 5c and the report must open with it (Bharath 15 Dec 2026: an end review skipped the
    section when it was only an instruction; a record without it is refused, so the skip shows)."""
    if not isinstance(data, dict):
        return "the record is not an object"
    d = data.get("defects")
    if not isinstance(d, dict) or not isinstance(d.get("counts"), dict) or not isinstance(d.get("items"), list):
        return "no defects {counts, items} (check final step 5c)"
    counts = d["counts"]
    missing = [k for k in DEFECT_TYPES + ("accepted",) if not isinstance(counts.get(k), int)]
    if missing:
        return "defects.counts has no number for " + ", ".join(missing)
    for i, it in enumerate(d["items"], 1):
        if not isinstance(it, dict) or it.get("type") not in DEFECT_TYPES:
            return f"defect item {i} has no type among {', '.join(DEFECT_TYPES)}"
        empty = [f for f in ITEM_FIELDS if it.get(f) in (None, "")]
        if empty:
            return f"defect item {i} has no " + ", ".join(empty)
    for k in DEFECT_TYPES:
        n = sum(1 for it in d["items"] if it.get("type") == k)
        if n != counts[k]:
            return f"defects.counts.{k} is {counts[k]} but {n} items have that type"
    if "Open defects" not in str(data.get("report_md") or ""):
        return "the report (report_md) has no Open defects section"
    return None


def _commit(code: Path) -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=code, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _call(code: Path, server: str, args: dict, answer: dict, tool: str = "codeloom_builder_check") -> None:
    try:
        sys.path.insert(0, str(HERE.parent.parent / "planner" / "scripts"))
        from elixa_upload import Client, server_config  # the planner skill's MCP client
        client = Client(server_config(code, server), code)
        try:
            answer["out"] = client.call(tool, args)
        finally:
            client.close()
    except BaseException as e:  # noqa: BLE001 - server_config exits with SystemExit when nothing is configured
        answer["error"] = str(e).strip() or type(e).__name__


def send_check(code: Path, sprint: str, name: str, data: Any, screens: Any = None) -> bool:
    """Send one check; print one line; return whether Elixa kept it. Never raises.

    code: the code folder. sprint: the key the builder was started with (SL-01, S-1). name: round-N, process-start
    or process-end. data: the file's JSON as written. screens: the round's screen results, or None.
    """
    if name.startswith("final-"):
        why = final_problem(data)
        if why:
            print(f"Elixa: {name} not sent: {why}. Write the Open defects list (SKILL.md check final step 5c) into "
                  f"the record and docs/final-report.md, then send it again.")
            return False
    if os.environ.get("ELIXA_SEND", "").lower() in ("off", "0", "no"):
        return False
    try:
        profile = json.loads((code / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError):
        print(f"Elixa: {name} not sent (no readable .elixa/builder.json); it is kept in the code folder.")
        return False
    if not profile.get("elixaProjectId"):
        print(f"Elixa: {name} not sent (builder.json names no elixaProjectId); it is kept in the code folder.")
        return False
    args = {"project_id": profile["elixaProjectId"], "sprint": sprint, "name": name, "data": data}
    if screens is not None:
        args["screens"] = screens
    commit = _commit(code)
    if commit:
        args["code_commit"] = commit
    answer: dict = {}
    t = threading.Thread(target=_call, args=(code, profile.get("mcpServer") or "codeloom", args, answer), daemon=True)
    t.start()
    t.join(TIMEOUT_SEC)
    if t.is_alive():
        print(f"Elixa: {name} not sent (no answer in {TIMEOUT_SEC} s); send it again later with "
              f"python3 {HERE / 'elixa_send.py'} {sprint} {name}")
        return False
    out = answer.get("out")
    if out is None or "error" in (out or {}):
        why = answer.get("error") or (out or {}).get("detail") or (out or {}).get("error") or "no answer"
        print(f"Elixa: {name} not sent ({str(why)[:200]}); it is kept in the code folder. Send it again later with "
              f"python3 {HERE / 'elixa_send.py'} {sprint} {name}")
        return False
    print(f"Elixa: {sprint} {name} sent" + (" (replaced the earlier copy)" if out.get("replaced") else ""))
    return True


def read_tool(code: Path, tool: str, args: dict, timeout: float = TIMEOUT_SEC) -> Any:
    """Call one Elixa read tool for the code folder's project (builder.json elixaProjectId is added to `args`).

    Used by process_check.py to read what a person recorded in Elixa (5c item 19). Unlike send_check this one raises
    when Elixa cannot answer (RuntimeError, with the reason): a check that needs the answer must fail, not pass.
    ELIXA_SEND=off does not apply: reading changes nothing.
    """
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    if not profile.get("elixaProjectId"):
        raise RuntimeError("builder.json names no elixaProjectId")
    answer: dict = {}
    t = threading.Thread(target=_call, args=(code, profile.get("mcpServer") or "codeloom",
                                             {"project_id": profile["elixaProjectId"], **args}, answer, tool),
                         daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise RuntimeError(f"no answer in {timeout} s")
    out = answer.get("out")
    if out is None or (isinstance(out, dict) and "error" in out):
        why = answer.get("error") or (out or {}).get("detail") or (out or {}).get("error") or "no answer"
        raise RuntimeError(str(why)[:300])
    return out


def screens_of(sdir: Path, n: int) -> Optional[list]:
    """The round's screen comparison results, as screen_check.py wrote them, or None when the round had none."""
    try:
        v = json.loads((sdir / "screens" / f"r{n}-results.json").read_text())
        return v if isinstance(v, list) else None
    except (OSError, ValueError):
        return None


def main(argv: list) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    sprint, name = argv
    code = Path.cwd()
    sdir = code / ".elixa" / "sprints" / sprint
    try:
        data = json.loads((sdir / f"{name}.json").read_text())
    except (OSError, ValueError) as e:
        print(f"Cannot read {sdir / (name + '.json')}: {e}")
        return 2
    rnd = name[len("round-"):] if name.startswith("round-") else ""
    screens = screens_of(sdir, int(rnd)) if rnd.isdigit() else None
    return 0 if send_check(code, sprint, name, data, screens) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
