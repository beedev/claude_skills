"""What every release kit shares: running a command, the security scan, and the result each command writes."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TRIVY = "aquasec/trivy:0.76.2"


class Refused(Exception):
    """The release must not start. Nothing was changed."""


class Failed(Exception):
    """A step did not work."""


def sh(args: List[str], cwd: Path = REPO, env: Optional[Dict[str, str]] = None, stdin: Optional[str] = None,
       ok: tuple = (0,)) -> str:
    """Return a command's output; raise Failed with its last lines when it does not end well."""
    r = subprocess.run(args, cwd=cwd, env={**os.environ, **(env or {})}, input=stdin, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode not in ok:
        raise Failed(f"{' '.join(args[:3])} ended with {r.returncode}:\n" + "\n".join(out.splitlines()[-40:]))
    return r.stdout or ""


class Run:
    """One command's run: its steps, and the result it writes."""

    def __init__(self, command: str, environment: Optional[str]):
        self.command, self.env = command, environment
        self.steps: List[Dict[str, Any]] = []
        self.version: Optional[str] = None

    def step(self, name: str, fn: Callable[[], Optional[str]]) -> Optional[str]:
        t0 = time.time()
        print(f"> {name}", flush=True)
        try:
            detail = fn()
        except Exception as e:
            self.steps.append({"name": name, "ok": False, "seconds": round(time.time() - t0, 1), "detail": str(e)[-4000:]})
            raise
        self.steps.append({"name": name, "ok": True, "seconds": round(time.time() - t0, 1), "detail": detail or ""})
        print(f"  ok, {time.time() - t0:.0f}s{': ' + detail if detail else ''}", flush=True)
        return detail

    def result(self, ok: bool, summary: str) -> Dict[str, Any]:
        r = {"command": self.command, "environment": self.env, "version": self.version, "ok": ok, "summary": summary,
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "steps": self.steps,
             "by": os.environ.get("RELEASE_BY", ""), "run": os.environ.get("RELEASE_RUN_URL", "")}
        d = HERE / "results"
        d.mkdir(exist_ok=True)
        (d / f"{self.command}{'-' + self.env if self.env else ''}.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
        return r


def trivy(*args: str, folder: Optional[Path] = None) -> str:
    """Return Trivy's answer. It runs in Docker, reads the folder and can change nothing in it."""
    vol = ["-v", f"{folder}:/src:ro"] if folder else []
    return sh(["docker", "run", "--rm", "-v", "elixa-trivy-cache:/root/.cache/", *vol, TRIVY, *args, "--quiet"], ok=(0, 1))


def accepted(folder: Path) -> List[str]:
    """Put the risks a person accepted beside what is scanned; return Trivy's arguments for them. Each needs an end date."""
    src = HERE / "accepted-risks.yaml"
    if not src.exists():
        return []
    text = "\n".join(ln.split("#")[0] for ln in src.read_text(encoding="utf-8").splitlines())
    n = [len(re.findall(p, text, re.M)) for p in (r"\bid:\s*\S", r"\bexpired_at:\s*\d{4}-\d\d-\d\d\b", r"\bstatement:\s*\S")]
    if len(set(n)) != 1:
        raise Refused("every risk in release/accepted-risks.yaml needs an id, an expired_at date and a statement that says why")
    if folder != REPO:
        (folder / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return ["--ignorefile", f"/src/{src.name if folder != REPO else src.relative_to(REPO).as_posix()}"] if n[0] else []


def scan_findings(text: str) -> List[str]:
    """Return what must be fixed: any secret, a serious unsafe setting, a serious weakness that has a fixed version."""
    found = []
    for res in json.loads(text).get("Results") or []:
        where = res.get("Target")
        for x in res.get("Secrets") or []:                                      # the value itself is never printed
            found.append(f"secret in {where} line {x.get('StartLine')}: {x.get('Title')}")
        for x in res.get("Misconfigurations") or []:
            if x.get("Severity") in ("HIGH", "CRITICAL") and x.get("Status") == "FAIL":
                line = (x.get("CauseMetadata") or {}).get("StartLine", "")
                found.append(f"unsafe setting in {where} line {line}: {x.get('ID')} {x.get('Title')}")
        for x in res.get("Vulnerabilities") or []:
            if x.get("Severity") in ("HIGH", "CRITICAL") and x.get("FixedVersion"):
                found.append(f"known weakness in {where}: {x.get('PkgName')} {x.get('InstalledVersion')}, fixed in {x.get('FixedVersion')} ({x.get('VulnerabilityID')})")
    return sorted(set(found))


def commit() -> str:
    """Return this commit's short name; refuse when files changed since, because the name would then be a lie."""
    if sh(["git", "status", "--porcelain", "--untracked-files=no"]).strip():
        raise Refused("there are uncommitted changes, so this version has no name. Commit them, or give --version")
    return sh(["git", "rev-parse", "--short=12", "HEAD"]).strip()
