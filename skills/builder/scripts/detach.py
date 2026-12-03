"""Run a long check detached from the Claude session, then wait for it in short calls.

Why (the CRM App, 2026-12-03): a full test run (about 2.5 hours) and a coverage run (about 1.5 hours) are longer
than one command a claude -p session can hold (killed at 10 minutes, then at the 2-hour background limit, twice, with
no record). A session starts the check, then calls wait until it ends; each call stays under the tool's limit.

Used by full_test.py and quality_check.py as `<script> start <args>` and `<script> wait [SECONDS]`.
Files, per check NAME, in the code folder's .elixa/: NAME.pid ("<pid> <start time>") and NAME.log (its output).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

STILL_RUNNING = 3


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def start(script: Path, name: str, args: list) -> int:
    """Start `python3 script args` in its own process group; return at once."""
    pid_file, out = Path(".elixa") / f"{name}.pid", Path(".elixa") / f"{name}.log"
    if pid_file.exists() and _alive(int(pid_file.read_text().split()[0])):
        print(f"{name} is already going (pid {pid_file.read_text().split()[0]}); use: {script.name} wait")
        return 2
    with open(out, "w") as fh:
        proc = subprocess.Popen([sys.executable, str(script), *args], stdout=fh, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    pid_file.write_text(f"{proc.pid} {time.time():.0f}")
    print(f"{name} started (pid {proc.pid}); output in {out}. Next: {script.name} wait")
    return 0


def wait(script: Path, name: str, argv: list, records) -> int:
    """Wait up to argv[0] seconds (default 540). Exit 3 while it runs; else 0 or 1 from the newest record it wrote.

    records: a glob (or a list of globs) under .elixa/ for the record files the check writes (their "ok" decides the exit code).
    """
    pid_file, out = Path(".elixa") / f"{name}.pid", Path(".elixa") / f"{name}.log"
    if not pid_file.exists():
        print(f"No started {name} ({script.name} start).")
        return 2
    pid, since = (int(x) for x in pid_file.read_text().split())
    limit = time.time() + (int(argv[0]) if argv else 540)
    while _alive(pid) and time.time() < limit:
        time.sleep(10)
    text = out.read_text() if out.exists() else ""
    if _alive(pid):
        tail = [ln for ln in text.splitlines() if ln.strip()][-1:] or ["no output yet"]
        print(f"Still running ({(time.time() - since) / 60:.0f} min); last line: {tail[0][:200]}. Call wait again.")
        return STILL_RUNNING
    pid_file.unlink()
    print("\n".join(text.splitlines()[-15:]))
    globs = [records] if isinstance(records, str) else records
    made = [q for g in globs for q in Path(".elixa").glob(g) if q.stat().st_mtime >= since]
    if not made:
        print(f"{name} ended without writing its record; see {out}")
        return 1
    rec = max(made, key=lambda q: q.stat().st_mtime)
    ok = bool(json.loads(rec.read_text()).get("ok"))
    print(f"Record: {rec} ({'OK' if ok else 'NOT OK'})")
    return 0 if ok else 1
