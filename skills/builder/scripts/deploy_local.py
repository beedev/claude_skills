#!/usr/bin/env python3
"""Start the approved version of the app on this computer, beside the test stack, and tell Elixa.

Why (Bharath, 2026-11-30: "local Docker deployment only"): the builder keeps one test stack up and resets its data
before every test round, so nobody can use it. After a sprint is approved, the approved version runs as its own
compose project (its own name and ports), with data no test ever resets; the Build tab shows "Approved version
running" with its address. Design: Elixa's docs/planner/WORKSTATION-AND-RUNNER-DESIGN.md, "The app's deployment step".

    python3 deploy_local.py SL-03          from the code folder, after the sprint's approval

`.elixa/builder.json` `deploy` (written in sprint zero):
    {"command": "docker compose -p crm-approved --env-file .env.approved up -d --build",
     "health": "http://localhost:4390/", "url": "http://localhost:4390/", "timeoutSec": 300}

It runs `command` in the code folder, waits until `health` answers (any 2xx or 3xx), writes
`.elixa/sprints/<sprint>/deploy-N.json` and sends it to Elixa (check deploy-N). No `deploy` entry: it says so and does
nothing (exit 0). Exit 1 when the command failed or the app did not answer in time. Standard library only.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=10) as r:
            return 200 <= r.status < 400
    except urllib.error.HTTPError as e:
        return 300 <= e.code < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def deploy(code: Path, sprint: str) -> int:
    try:
        cfg = json.loads((code / ".elixa" / "builder.json").read_text()).get("deploy")
    except (OSError, ValueError) as e:
        print(f"deploy: cannot read .elixa/builder.json: {e}")
        return 1
    if not cfg or not cfg.get("command"):
        print("deploy: builder.json has no `deploy` entry; nothing started (sprint zero writes it)")
        return 0
    folder = code / ".elixa" / "sprints" / sprint
    folder.mkdir(parents=True, exist_ok=True)
    n = 1 + max((int(p.stem.split("-")[1]) for p in folder.glob("deploy-*.json") if p.stem.split("-")[1].isdigit()),
                default=0)
    start = time.monotonic()
    timeout = int(cfg.get("timeoutSec") or 300)
    print(f"deploy: {cfg['command']}")
    try:
        proc = subprocess.run(cfg["command"], shell=True, cwd=code, capture_output=True, text=True, timeout=timeout)
        out, ok = (proc.stdout + proc.stderr)[-4000:], proc.returncode == 0
        why = None if ok else f"the command ended with code {proc.returncode}"
    except subprocess.TimeoutExpired as e:
        out, ok, why = str(e)[-4000:], False, f"the command took more than {timeout} s"
    health = cfg.get("health") or cfg.get("url")
    if ok and health:
        deadline = start + timeout
        while not answers(health):
            if time.monotonic() > deadline:
                ok, why = False, f"{health} did not answer within {timeout} s"
                break
            time.sleep(3)
    data = {"kind": "deploy", "sprint": sprint, "ok": ok, "at": datetime.now(timezone.utc).isoformat(),
            "command": cfg["command"], "health": health, "url": cfg.get("url") or health,
            "seconds": round(time.monotonic() - start, 1),
            "summary": (f"running at {cfg.get('url') or health}" if ok else why), "tail": out}
    (folder / f"deploy-{n}.json").write_text(json.dumps(data, indent=2))
    print(f"deploy: {'up' if ok else 'NOT up'}: {data['summary']}")
    try:
        from elixa_send import send_check
        send_check(code, sprint, f"deploy-{n}", data)
    except Exception as e:  # noqa: BLE001 - the file is the record; it can be sent again
        print(f"deploy: not sent to Elixa: {e}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(deploy(Path.cwd(), sys.argv[1].upper()))
