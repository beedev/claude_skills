#!/usr/bin/env python3
"""Report this skill run to Elixa, however it was started: by hand in Claude Code, or by Elixa's launcher.

Why (Elixa tasks/todo.md 5c item 20, Bharath 2026-11-28: "Even done by hand through skills, it should reflect"):
Elixa may run on a server while the planner and builder run on a person's laptop. Elixa's Jobs page and its
Build/Planner strips only knew the runs its own launcher started, so an SL-02 build, two planner runs, a review and a
scope check started by hand never appeared. This script registers the run over MCP (`codeloom_skill_run`), keeps it
alive with heartbeats, tells the skill when a person asked it to stop, and finishes it.

    python3 elixa_run.py start <planner|builder> "<command>"   register the run (prints one line)
    python3 elixa_run.py check ["<what it does now>"]          heartbeat; exit 3 when a person asked it to stop
    python3 elixa_run.py finish <done|failed|stopped> "<summary>"

Run from the project folder (planner: the one with .elixa/planner.json; builder: the code folder, .elixa/builder.json).
The run's id is kept in .elixa/skill-run.json for `check` and `finish`.

  * A run Elixa launched has ELIXA_RUN_ID in its environment: `start` reports to that record, so there is one.
  * A run started by hand gets its own record ("started by hand on <machine>") and a small watcher process that sends
    a heartbeat every 2 minutes while the Claude Code session that started it is alive. Elixa shows "lost contact"
    after 10 minutes without one (the laptop slept or lost its network). If the session ends without `finish`, the
    watcher finishes the record as failed, saying so.
  * Never fails the run: when Elixa cannot be reached, one line says so and the run goes on (exit 0). Exit 3 means stop
    now: from `check` when a person asked, from `start` when a build may not begin (Elixa waits for an answer it never
    assumes, such as where the system runs; Elixa checkpoint 1, 2026-12-25). ELIXA_SEND=off turns it all off (scratch folders, tests).

The server is the profile's `mcpServer` (default "codeloom"), found as elixa_upload.py finds it. Standard library only.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

HERE = Path(__file__).resolve().parent
TOOL = "codeloom_skill_run"
STATE = Path(".elixa") / "skill-run.json"
PROFILE = {"planner": "planner.json", "builder": "builder.json", "discovery": "planner.json",
           "prototype": "planner.json", "functional-test": "builder.json", "reports": "builder.json"}
BEAT_SEC = 120          # Elixa's limit is 10 minutes: five missed beats
CALL_SEC = 90
STOP = 3


def _off() -> bool:
    return os.environ.get("ELIXA_SEND", "").lower() in ("off", "0", "no")


def _profile(root: Path, skill: str) -> Dict[str, Any]:
    try:
        return json.loads((root / ".elixa" / PROFILE[skill]).read_text())
    except (OSError, ValueError, KeyError):
        return {}


def _state(root: Path) -> Dict[str, Any]:
    try:
        return json.loads((root / STATE).read_text())
    except (OSError, ValueError):
        return {}


def _client(root: Path, server: str):
    sys.path.insert(0, str(HERE))
    from elixa_upload import Client, server_config
    return Client(server_config(root, server), root)


def call(root: Path, server: str, args: Dict[str, Any], client=None) -> Dict[str, Any]:
    """One tool call with a time limit; {"error": ...} instead of an exception, always."""
    answer: Dict[str, Any] = {}

    def go() -> None:
        c = client
        try:
            c = c or _client(root, server)
            answer["out"] = c.call(TOOL, args)
        except BaseException as e:  # noqa: BLE001 - server_config exits with SystemExit when nothing is configured
            answer["error"] = str(e).strip() or type(e).__name__
        finally:
            if client is None and c is not None:
                try:
                    c.close()
                except Exception:  # noqa: BLE001
                    pass

    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(CALL_SEC)
    if t.is_alive():
        return {"error": f"no answer in {CALL_SEC} s"}
    out = answer.get("out")
    if out is None:
        return {"error": answer.get("error") or "no answer"}
    return out


def machine_name() -> str:
    """This computer's name as people know it: on a Mac the host name can be a network placeholder
    ("Unknown_7e:a5:..."), so the computer name first. Elixa uses the same rule (core/skills/reported.py)."""
    if sys.platform == "darwin":
        try:
            name = subprocess.run(["scutil", "--get", "ComputerName"], capture_output=True, text=True,
                                  timeout=5).stdout.strip()
            if name:
                return name
        except (OSError, subprocess.TimeoutExpired):
            pass
    return socket.gethostname()


def _who(root: Path) -> str:
    try:
        name = subprocess.run(["git", "config", "user.name"], cwd=root, capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        name = ""
    return name or os.environ.get("USER", "")


def session_pid() -> Optional[int]:
    """The Claude Code process this command runs under (the nearest ancestor named claude), or None."""
    pid = os.getppid()
    for _ in range(12):
        try:
            line = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                  timeout=10).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return None
        if not line:
            return None
        ppid, _, comm = line.partition(" ")
        if os.path.basename(comm.strip()).startswith("claude"):
            return pid
        if not ppid.strip().isdigit() or int(ppid) <= 1:
            return None
        pid = int(ppid)
    return None


def _alive(pid: Optional[int]) -> bool:
    if not pid:
        return True             # no session found: the watcher ends when the record is finished, or after a day
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


# ── the commands ─────────────────────────────────────────────────────────────
def _hide_from_git(root: Path) -> None:
    """The run's id file and the watcher's log are this machine's, not the project's: keep them out of git status
    and out of the planner's `git add -A .elixa` (.git/info/exclude is local and never committed)."""
    ex = root / ".git" / "info" / "exclude"
    if not (root / ".git").is_dir():
        return
    try:
        have = ex.read_text() if ex.is_file() else ""
        add = [p for p in ("/.elixa/skill-run.json", "/.elixa/skill-run-watch.log") if p not in have.split("\n")]
        if add:
            ex.parent.mkdir(parents=True, exist_ok=True)
            ex.write_text(have + ("" if not have or have.endswith("\n") else "\n") + "\n".join(add) + "\n")
    except OSError:
        pass


def start(root: Path, skill: str, command: str) -> int:
    if _off():
        return 0
    prof = _profile(root, skill)
    if not prof.get("elixaProjectId"):
        print(f"Elixa: this run is not reported (no .elixa/{PROFILE.get(skill, '?')} naming the project); it goes on.")
        return 0
    server = prof.get("mcpServer") or "codeloom"
    launched = os.environ.get("ELIXA_RUN_ID") or None
    args = {"action": "start", "project_id": prof["elixaProjectId"], "skill": skill, "command": command[:300],
            "folder": str(root.resolve()), "machine": machine_name(), "started_by": _who(root)}
    if launched:
        args["skill_run_id"] = launched
    out = call(root, server, args)
    if out.get("error") == "checkpoint":        # the one refusal: a build may not start while Elixa waits for an answer
        print(f"Elixa: this build may not start yet. {out.get('detail') or ''}\nStart nothing: say this and stop.")
        return STOP
    if "error" in out:
        print(f"Elixa: this run is not reported ({str(out.get('detail') or out['error'])[:200]}); it goes on.")
        return 0
    state = {"skill_run_id": out["skill_run_id"], "skill": skill, "launched": bool(out.get("launched")),
             "server": server, "command": command[:300], "started": datetime.now().isoformat(timespec="seconds")}
    (root / ".elixa").mkdir(exist_ok=True)
    _hide_from_git(root)
    (root / STATE).write_text(json.dumps(state, indent=2) + "\n")
    if not state["launched"]:
        state["watcher"] = _spawn_watcher(root, session_pid())
        (root / STATE).write_text(json.dumps(state, indent=2) + "\n")
    print(f"Elixa: this run is reported as {out['skill_run_id']}"
          + (" (the launch's own record)" if state["launched"] else f" (started by hand on {machine_name()})"))
    return 0


def check(root: Path, note: str = "") -> int:
    """Heartbeat with what the run does now; exit 3 when a person asked it to stop."""
    if _off():
        return 0
    st = _state(root)
    if not st.get("skill_run_id"):
        return 0
    args = {"action": "heartbeat", "skill_run_id": st["skill_run_id"]}
    if note:
        args["note"] = note[:300]
    out = call(root, st.get("server") or "codeloom", args)
    if "error" in out:
        print(f"Elixa: no heartbeat sent ({str(out.get('detail') or out['error'])[:200]}); the run goes on.")
        return 0
    if out.get("stop"):
        print("Elixa: a person asked this run to stop. Start nothing new; finish with: "
              f"python3 {HERE / 'elixa_run.py'} finish stopped \"<what was done>\"")
        return STOP
    return 0


def finish(root: Path, status: str, summary: str) -> int:
    if _off():
        return 0
    st = _state(root)
    if not st.get("skill_run_id"):
        return 0
    out = call(root, st.get("server") or "codeloom", {"action": "finish", "skill_run_id": st["skill_run_id"],
                                                     "status": status, "summary": summary[:2000]})
    if "error" in out:
        print(f"Elixa: the finish was not recorded ({str(out.get('detail') or out['error'])[:200]}).")
    else:
        print(f"Elixa: run {st['skill_run_id']} recorded as {status}")
    try:
        (root / STATE).unlink()
    except OSError:
        pass
    return 0


# ── the watcher (a run started by hand) ──────────────────────────────────────
def _spawn_watcher(root: Path, pid: Optional[int]) -> Optional[int]:
    log = root / ".elixa" / "skill-run-watch.log"
    try:
        with open(log, "a") as out:
            p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "watch", str(pid or 0)], cwd=root,
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        return p.pid
    except OSError as e:
        print(f"Elixa: no heartbeat watcher ({e}); the run goes on, Elixa may show it as lost contact.")
        return None


def watch(root: Path, pid: Optional[int], beat: float = BEAT_SEC, max_sec: float = 24 * 3600) -> int:
    """Heartbeat every `beat` seconds while the session lives and the record is open. One client for its life."""
    st = _state(root)
    rid, server = st.get("skill_run_id"), st.get("server") or "codeloom"
    if not rid:
        return 0
    client, began = None, time.monotonic()
    while time.monotonic() - began < max_sec:
        time.sleep(beat)
        if _state(root).get("skill_run_id") != rid:
            break                                           # finished (the state file is gone) or a newer run
        if not _alive(pid):
            out = call(root, server, {"action": "finish", "skill_run_id": rid, "status": "failed",
                                      "summary": "The Claude Code session that ran this ended without finishing it "
                                                 "(closed, crashed or stopped). Work already committed is kept."})
            print(f"{datetime.now():%H:%M:%S} session {pid} gone; finished as failed: {out}", flush=True)
            try:
                (root / STATE).unlink()
            except OSError:
                pass
            break
        if client is None:
            try:
                client = _client(root, server)
            except BaseException as e:  # noqa: BLE001
                print(f"{datetime.now():%H:%M:%S} cannot reach Elixa: {e}", flush=True)
                continue
        out = call(root, server, {"action": "heartbeat", "skill_run_id": rid}, client=client)
        if "error" in out:
            print(f"{datetime.now():%H:%M:%S} heartbeat failed: {out}", flush=True)
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
            client = None
            continue
        if out.get("status") not in ("running", "lost"):
            break                                           # closed in Elixa, or finished
    if client is not None:
        try:
            client.close()
        except Exception:  # noqa: BLE001
            pass
    return 0


def main(argv: list) -> int:
    root = Path.cwd()
    try:
        if argv[:1] == ["start"] and len(argv) >= 2 and argv[1] in PROFILE:
            return start(root, argv[1], " ".join(argv[2:]))
        if argv[:1] == ["check"]:
            return check(root, " ".join(argv[1:]))
        if argv[:1] == ["finish"] and len(argv) >= 2 and argv[1] in ("done", "failed", "stopped"):
            return finish(root, argv[1], " ".join(argv[2:]))
        if argv[:1] == ["watch"]:
            return watch(root, int(argv[1]) if len(argv) > 1 and argv[1].isdigit() and int(argv[1]) else None)
    except Exception as e:  # noqa: BLE001 - reporting never fails the run
        print(f"Elixa: reporting failed ({e}); the run goes on.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
