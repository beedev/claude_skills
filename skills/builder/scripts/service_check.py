#!/usr/bin/env python3
"""The outside services check: an enabler never becomes a gate, and each enabler says plainly whether a real call
was proven (Bharath 14 Dec 2026; Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md section 4).

    python3 service_check.py degraded      the stack with every enabler's key empty: it starts, the stack smoke
                                           passes, and each enabler's feature gives its plain "unavailable" answer
    python3 service_check.py real          each enabler's real-call check, where its key is set
    python3 service_check.py all           both (the full test runs this; the conductor runs `degraded` at the merge
                                           of every story that wires an enabler)

Why. A gate (an enterprise sign-in) blocks access to the app and is connected last; an enabler (an AI model, web
search, payments) makes one feature work and is wired by the first story that uses it. If the app refuses to start
without a web search key, web search has quietly become a gate. So this starts the stack with the enablers' keys
empty and checks that the app is still up and the feature says it is unavailable (the FD-05 503 pattern), never a
500 and never a silent answer from the test stand-in.

Reads `.elixa/builder.json`:
  "services": [{"name": "OpenAI", "kind": "enabler", "keyEnv": ["AI_API_KEY"],
                "degradedCheck": "a command that exits 0 when the feature answers its plain unavailable answer",
                "realCheck": "a command that makes one real call and exits 0 when it answers"}]
  (the foundation writes the entry with its seam; the story that wires the enabler fills in the two checks),
  "sprintTest".start (how the stack starts) and "stackSmoke".
The keys are blanked by the process environment only: the start command must let the environment win over the env
files (docker compose substitution does); `.env` is never read for its values here beyond "is it set", never
written, never printed.

Writes `.elixa/build/services.json`: one entry per service {name, kind, status, why, at}. Status of an enabler:
"seam" (no real wiring yet), "wired-not-proven-no-key", "proven", "real call failed"; and the last degraded result.
The approval and the end review read it, so "not proven" is never read as a pass.
Exit 0 all checks that could run passed, 1 one failed, 2 bad use.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

OUT = Path(".elixa/build/services.json")
ENV_FILES = (".env", ".env.test", ".env.local")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def profile(code: Path) -> dict:
    return json.loads((code / ".elixa" / "builder.json").read_text())


def enablers(prof: dict) -> list:
    return [s for s in prof.get("services") or [] if isinstance(s, dict) and s.get("kind") == "enabler"]


def key_set(code: Path, name: str) -> bool:
    """Whether a key has a value: the process environment or one of the env files. The value is never returned."""
    if os.environ.get(name):
        return True
    for f in ENV_FILES:
        try:
            for line in (code / f).read_text().splitlines():
                k, _, v = line.partition("=")
                if k.strip() == name and v.strip().strip('"').strip("'"):
                    return True
        except OSError:
            continue
    return False


def sh(cmd: str, code: Path, env: dict, timeout: int) -> tuple:
    try:
        r = subprocess.run(cmd, shell=True, cwd=code, env=env, capture_output=True, text=True, timeout=timeout)
        out, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired:
        out, rc = f"timed out after {timeout}s", 124
    tail = " | ".join([l for l in out.splitlines() if l.strip()][-6:])[:400]
    return rc, tail


def degraded(code: Path, prof: dict) -> dict:
    """Start the stack with every enabler key empty, check, then start it again as it was (always)."""
    ens = enablers(prof)
    if not ens:
        return {"ok": True, "skipped": "no enablers in builder.json services"}
    start = (prof.get("sprintTest") or {}).get("start")
    if not start:
        return {"ok": False, "problems": ["builder.json sprintTest.start is not set: the stack cannot be started"]}
    timeout = int((prof.get("sprintTest") or {}).get("timeoutSec") or 1800)
    blank = {k: "" for s in ens for k in (s.get("keyEnv") or [])}
    env = {**os.environ, **blank}
    problems, checked = [], []
    try:
        rc, tail = sh(start, code, env, timeout)
        if rc != 0:
            problems.append(f"the stack does not start with the enablers' keys empty ({', '.join(blank) or 'none'}):"
                            f" an enabler has become a gate. {tail}")
        else:
            if prof.get("stackSmoke"):
                rc, tail = sh(prof["stackSmoke"], code, env, timeout)
                if rc != 0:
                    problems.append(f"the stack smoke fails with the enablers' keys empty: {tail}")
            for s in ens:
                if not s.get("degradedCheck"):
                    if s.get("status", "seam") != "seam":
                        problems.append(f"{s['name']}: wired, but builder.json names no degradedCheck")
                    continue
                rc, tail = sh(s["degradedCheck"], code, env, 300)
                checked.append(s["name"])
                if rc != 0:
                    problems.append(f"{s['name']}: with its key empty the feature does not give its plain "
                                    f"unavailable answer: {tail}")
    finally:
        rc, tail = sh(start, code, dict(os.environ), timeout)      # back as it was, whatever happened
        if rc != 0:
            problems.append(f"the stack did not start again with its keys after the check: {tail}")
    return {"ok": not problems, "problems": problems, "blanked": sorted(blank), "checked": checked}


def real(code: Path, prof: dict, before: dict) -> list:
    rows = []
    for s in enablers(prof):
        keys = s.get("keyEnv") or []
        row = {"name": s["name"], "kind": "enabler", "at": now()}
        if not s.get("realCheck"):
            row.update(status=before.get(s["name"], {}).get("status") or "seam",
                       why="no realCheck yet: the story that uses it first wires it")
        elif keys and not all(key_set(code, k) for k in keys):
            row.update(status="wired-not-proven-no-key",
                       why="not proven: no key (" + ", ".join(k for k in keys if not key_set(code, k)) + " empty)")
        else:
            rc, tail = sh(s["realCheck"], code, dict(os.environ), 300)
            row.update(status="proven" if rc == 0 else "real call failed", why="" if rc == 0 else tail)
        rows.append(row)
    return rows


def main(argv: list) -> int:
    if len(argv) != 1 or argv[0] not in ("degraded", "real", "all"):
        print(__doc__)
        return 2
    code = Path.cwd()
    try:
        prof = profile(code)
    except (OSError, ValueError) as e:
        print(f"Cannot read .elixa/builder.json: {e}")
        return 2
    out = code / OUT
    try:
        rec = json.loads(out.read_text())
    except (OSError, ValueError):
        rec = {}
    before = {r["name"]: r for r in rec.get("services") or []}
    ok = True
    if argv[0] in ("real", "all"):
        rows = real(code, prof, before)
        gates = [{"name": s["name"], "kind": "gate", "status": "connected last", "at": now()}
                 for s in prof.get("services") or [] if isinstance(s, dict) and s.get("kind") == "gate"]
        rec["services"] = rows + gates
        ok = ok and all(r["status"] != "real call failed" for r in rows)
        for r in rows:
            print(f"{r['name']}: {r['status']}" + (f" ({r['why']})" if r.get("why") else ""))
    if argv[0] in ("degraded", "all"):
        d = degraded(code, prof)
        rec["degraded"] = {**d, "at": now()}
        ok = ok and d["ok"]
        print("degraded: " + ("ok" if d["ok"] else "FAIL") + (f" ({d['skipped']})" if d.get("skipped") else "")
              + "".join(f"\n  - {p}" for p in d.get("problems") or []))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
