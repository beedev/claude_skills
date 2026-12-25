"""What every release kit shares: running a command, the security scan, and the result each command writes."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1] if HERE.name == "web" else HERE.parent         # release/, or release/web/ for a web app hosted on its own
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
        self.part: Optional[str] = None                        # "web": the web app, released apart from the backend
        self.steps: List[Dict[str, Any]] = []
        self.version: Optional[str] = None
        self.serving: Optional[str] = None                     # the version seen running, never the one only asked for
        self.proposed = False                                  # True: this wrote a change for a person to approve, and changed nothing that runs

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
        r = {"command": self.command, **({"part": self.part} if self.part else {}), "environment": self.env, "version": self.version, "serving": self.serving, "proposed": self.proposed, "ok": ok, "summary": summary,
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "steps": self.steps,
             "by": os.environ.get("RELEASE_BY", ""), "run": os.environ.get("RELEASE_RUN_URL", "")}
        d = HERE / "results"
        d.mkdir(exist_ok=True)
        (d / f"{self.command}{'-' + self.env if self.env else ''}.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
        return r


def open_facts(v: Any, at: str = "") -> List[str]:
    """OPEN means nobody has said it, wherever it stands, also where the setting may be left out."""
    out: List[str] = []
    for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
        here = f"{at}.{k}" if at else str(k)
        if isinstance(x, str) and x.strip().upper() == "OPEN":
            out.append(f"{here}: nobody has said it")
        out += open_facts(x, here)
    return out


def secret_name(k: str) -> bool:
    """Whether a setting of this name holds a secret itself, not the name or place of one."""
    return bool(re.search(r"(?i)(password|passwd|passphrase|(^|_)pass(_|$)|pwd|secret|token|credential|(api|private|signing|access|encryption)_?key)", k)
                and not re.search(r"(?i)(name|path|url|file|ttl|seconds|_id)$", k))


def secret_values(v: Any, at: str = "") -> List[str]:
    """Where a password or a private key is written into the settings themselves. The value is never repeated."""
    if isinstance(v, str):
        # $(NAME) and ${NAME} are filled in where the app runs
        return [f"{at} holds a password or a private key. It belongs in the secret store, and here only its name"] \
            if re.search(r"://[^/\s:@]*:(?!\$[({])[^/\s@]+@|-----BEGIN [A-Z ]*PRIVATE KEY", v) else []
    out: List[str] = []
    for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
        out += secret_values(x, f"{at}.{k}" if at else str(k))
    return out


def stand_ins(values: Dict[str, str]) -> str:
    """Raise Refused when an address in these settings is answered by one of our stand-ins; else say what was asked."""
    asked, silent = 0, 0
    for name, v in sorted(values.items()):
        m = re.match(r"https?://[^/\s]+", str(v))
        if not m:
            continue
        try:
            with urllib.request.urlopen(m.group(0) + "/_stub/health", timeout=5) as a:
                if a.headers.get("X-Elixa-Stub"):
                    raise Refused(f"{name} is the address of a stand-in, not of the real service: {m.group(0)}")
            asked += 1
        except urllib.error.HTTPError as e:                        # the real service does not know this page
            if e.headers.get("X-Elixa-Stub"):
                raise Refused(f"{name} is the address of a stand-in, not of the real service: {m.group(0)}")
            asked += 1
        except (OSError, ValueError):
            silent += 1
    return f"{asked} addresses asked, none is a stand-in" + (f"; {silent} cannot be reached from here, so not known" if silent else "")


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
