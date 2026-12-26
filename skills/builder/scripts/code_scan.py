#!/usr/bin/env python3
"""Opengrep over the code a build wrote: unsafe patterns, in the backend and in the screens alike.

    python3 code_scan.py [FOLDER]     prints what it found, one line each; exit 0 nothing in the app, 1 findings in the app, 2 it could not run

Why (the CRM, 26 Dec 2026): the vulnerability report said of the screens "not checked for security, only for style": PMD and SpotBugs read Java
only, Trivy reads packages, and ESLint knows no security rules. quality_check.py runs this for every project; nobody has to wire it.

The rules are a pinned copy in ../opengrep. The program is fetched once to ~/.elixa/tools and used only when its fingerprint is the one below. Tests
are not read: they are not part of the app. A finding in a helper script (a `scripts` folder at the top, or at the top of one part of the code) is
listed with "helper": true and is no fault of the app: only findings in the app make the check fail. A finding that is no danger gets `nosemgrep: <rule>` with the reason in the code, seen by a reviewer.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict

VERSION = "2.0.0"
RULES = Path(__file__).resolve().parent.parent / "opengrep" / "rules"
TOOLS = Path.home() / ".elixa" / "tools" / "opengrep" / VERSION
FILES = {   # the release's file and its SHA-256, as GitHub gives it
    ("Darwin", "arm64"): ("opengrep_osx_arm64", "b51b3d83f165a2e0934497b8f1b08abb1c3041ef20ef911c97e04cb39af1ad55"),
    ("Darwin", "x86_64"): ("opengrep_osx_x86", "51d2f918d7aad0afc1426bb4fbf56e32fc70c3ffd5ddb78e32e7d61e51c029a2"),
    ("Linux", "x86_64"): ("opengrep_linux_x86", "37e93f4da5fd04a18c5c1febbdd12f7e98dfccd4d0c9cf2593bcb25eeb462da0"),
    ("Linux", "aarch64"): ("opengrep_linux_aarch64", "6257b65423a744b704af2ff9beeb8f222c2f6925236af386b56b031d4c06d6d8"),
    ("Windows", "AMD64"): ("opengrep_windows_x86.zip", "899a17e2b15863367cfd15032c93cdf482fd4e7ec8719c69de46f4f38b227864"),
}
READ = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".py", ".cs", ".go", ".php", ".kt", ".rb"}
CODE = READ | {".vue", ".svelte", ".swift", ".dart", ".scala", ".vb", ".c", ".cpp", ".rs", ".m", ".ex", ".pl", ".cbl", ".rpgle"}   # code no rule here reads is named
SKIP = ("tests", "test", "__tests__", "e2e", "*.test.*", "*.spec.*", ".elixa", ".elixa-worktrees", "node_modules")

HELPER = re.compile(r"^(?:[^/]+/)?scripts/")


class CannotRun(Exception):
    pass


def program() -> Path:
    """The program for this computer, fetched the first time. It is refused when its fingerprint is another."""
    exe = TOOLS / ("opengrep.exe" if os.name == "nt" else "opengrep")
    if exe.exists():
        return exe
    if (platform.system(), platform.machine()) not in FILES:
        raise CannotRun(f"Opengrep {VERSION} has no program for {platform.system()} {platform.machine()}")
    name, want = FILES[(platform.system(), platform.machine())]
    print(f"code_scan: fetching {name} {VERSION} from Opengrep's GitHub, once", file=sys.stderr)
    try:
        with urllib.request.urlopen(f"https://github.com/opengrep/opengrep/releases/download/v{VERSION}/{name}", timeout=60) as r:
            data = r.read()
    except OSError as e:
        raise CannotRun(f"Opengrep could not be fetched: {e}")
    if hashlib.sha256(data).hexdigest() != want:
        raise CannotRun("the fetched Opengrep is not the published one (its fingerprint is another); it was not kept")
    if name.endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(data))
        data = z.read(next(n for n in z.namelist() if n.endswith(".exe")))
    TOOLS.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=TOOLS, delete=False) as f:
        f.write(data)
    os.chmod(f.name, 0o755)
    os.replace(f.name, exe)
    return exe


def scan(code: Path) -> Dict[str, Any]:
    """{name, security, status pass|fail|notrun, seconds, files, findings, partly, unread}. No line of the code is kept: it could hold a secret."""
    out: Dict[str, Any] = {"name": "Opengrep", "security": True, "whole": True, "command": "code_scan.py", "findings": [], "partly": [], "unread": []}
    t0 = time.time()
    try:
        r = subprocess.run([str(program()), "scan", "--config", str(RULES), "--json", "--quiet", *(x for s in SKIP for x in ("--exclude", s)), "."],
                           cwd=code, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        d = json.loads(r.stdout)
        if r.returncode not in (0, 1):
            raise CannotRun(f"Opengrep ended with {r.returncode}")
    except (CannotRun, OSError, ValueError, subprocess.TimeoutExpired) as e:
        return {**out, "status": "notrun", "exit": 2, "seconds": round(time.time() - t0, 1), "tail": str(e)[-400:]}
    out["findings"] = [{"rule": x["check_id"].split(".")[-1], "file": x["path"].replace("\\", "/"), "line": x["start"]["line"], "weight": x["extra"].get("severity", ""),
                        "what": " ".join(x["extra"].get("message", "").split())[:300]} for x in d["results"]]
    for f in out["findings"]:
        f["helper"] = bool(HELPER.match(f["file"]))
    ours = [f for f in out["findings"] if not f["helper"]]
    # a file the program understands only in part: said, never hidden
    out["partly"] = sorted({str(e.get("path") or "") for e in d.get("errors") or []} - {""})
    files = subprocess.run(["git", "ls-files"], cwd=code, capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
    out["unread"] = sorted({Path(f).suffix.lower() for f in files if Path(f).suffix.lower() in CODE - READ})
    return {**out, "status": "fail" if ours else "pass", "exit": int(bool(ours)), "seconds": round(time.time() - t0, 1),
            "files": len((d.get("paths") or {}).get("scanned") or [])}


def main(argv) -> int:
    got = scan(Path(argv[0] if argv else ".").resolve())
    if got["status"] == "notrun":
        print("code_scan: did not run:", got["tail"])
        return 2
    for f in got["findings"]:
        print(f"{f['file']}:{f['line']}: [{f['weight']}] {f['rule']}: {f['what']}")
    print(f"code_scan: {sum(not f['helper'] for f in got['findings'])} finding(s) in the app, {sum(f['helper'] for f in got['findings'])} in helper scripts, {got['files']} files read"
          + (f"; read in part: {', '.join(got['partly'])}" if got["partly"] else "") + (f"; no rules for {', '.join(got['unread'])} files" if got["unread"] else ""))
    return got["exit"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
