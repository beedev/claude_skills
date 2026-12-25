#!/usr/bin/env python3
"""What a test round keeps for the three reports: the test helper in place, where its proof goes, the code version, and
the images the app under test runs from (Elixa docs/elixa/THREE-REPORTS-DESIGN-2026-12-26.md).

Used by sprint_test.py, full_test.py and run_session.py; quality_check.py scans the images recorded here, and
reports.py writes the reports. Nothing here decides a test or stops a round.

  install(code)                the kit's proof.ts in tests/support/, for a project whose tests use Playwright (JavaScript)
  folder(sdir, label, kind)    a fresh, git-ignored folder for one run's proof, given to the tests as PROOF_DIR
  images(code, start_command)  the images behind the running containers of the app's compose project
Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

KIT = Path(__file__).resolve().parents[1] / "kit" / "proof" / "proof.ts"
HELPER = Path("tests") / "support" / "proof.ts"


def _out(cmd: list, code: Path) -> str:
    try:
        r = subprocess.run(cmd, cwd=code, capture_output=True, text=True, timeout=60)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def uses_playwright(code: Path) -> bool:
    """True when a package.json of the tests, or of the project itself, names @playwright/test."""
    for f in (code / "tests" / "package.json", code / "package.json", code / "tests" / "acceptance" / "package.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if any("@playwright/test" in (d.get(k) or {}) for k in ("dependencies", "devDependencies")):
            return True
    return False


def install(code: Path, commit: bool = False) -> bool:
    """Put the helper in place, replacing a changed copy. commit: record it in git, alone (before a tester's session,
    so the commit is never taken for the tester's). Returns whether the project has the helper."""
    if not uses_playwright(code):
        return False
    to = code / HELPER
    if not to.is_file() or to.read_bytes() != KIT.read_bytes():
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(KIT.read_bytes())
    if commit and _out(["git", "status", "--porcelain", "--", str(HELPER)], code).strip():
        _out(["git", "add", "--", str(HELPER)], code)
        _out(["git", "commit", "-qm", "Elixa's test helper (proof for the test report)", "--", str(HELPER)], code)
    return True


def folder(sdir: Path, label: str, kind: str) -> str:
    """The absolute folder one run's tests write their proof to, emptied; the proof stays out of git (its pictures go
    into the report)."""
    root = sdir / "evidence" / "proof"
    d = root / label / re.sub(r"[^A-Za-z0-9_.-]", "_", kind)
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("*\n")
    return str(d.resolve())


def show_results(code: Path) -> None:
    """After a test: the result per requirement for Elixa's Full test step, by the reports skill's own count. Never changes a test's outcome."""
    script = Path(__file__).resolve().parents[2] / "reports" / "scripts" / "reports.py"
    try:
        r = subprocess.run([sys.executable, str(script), "results"], cwd=code, capture_output=True, text=True, timeout=120)
        print((r.stdout or r.stderr).strip()[-300:])
    except (OSError, subprocess.SubprocessError) as e:
        print(f"results: not written ({e})")


def head(code: Path) -> Optional[str]:
    """The commit the code folder is on, or None."""
    return _out(["git", "rev-parse", "HEAD"], code).strip() or None


def compose_project(code: Path, start: str) -> str:
    """The compose project the start command brings up: its -p/--project-name, else COMPOSE_PROJECT_NAME, else the
    folder's name as compose writes it."""
    try:
        words = shlex.split(start or "")
    except ValueError:
        words = (start or "").split()
    for i, w in enumerate(words):
        if w in ("-p", "--project-name") and i + 1 < len(words) and "docker" in " ".join(words[max(0, i - 3):i]):
            return words[i + 1]
        if w.startswith("--project-name="):
            return w.split("=", 1)[1]
    return os.environ.get("COMPOSE_PROJECT_NAME") or re.sub(r"[^a-z0-9_-]", "", code.resolve().name.lower()).lstrip("_-")


def images(code: Path, start: str) -> List[dict]:
    """[{services, name, id, built, kept}] of the app's running containers, one per image; [] when it has none (no
    Docker, or an app that runs without it). built: made on this computer from this code, not pulled ready-made.
    kept: a name of our own on the image, one per service and moved at each round, because Docker drops an image whose
    name moved to a newer build, and then the version that was tested could no longer be scanned."""
    project = compose_project(code, start)
    ids = _out(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}"], code).split()
    if not ids:
        return []
    try:
        boxes = json.loads(_out(["docker", "inspect", *ids], code) or "[]")
    except ValueError:
        return []
    found = {}
    for b in boxes:
        label = (b.get("Config") or {}).get("Labels") or {}
        i = found.setdefault(b.get("Image"), {"services": [], "name": (b.get("Config") or {}).get("Image"), "id": b.get("Image")})
        i["services"].append(label.get("com.docker.compose.service") or b.get("Name", "").strip("/"))
    try:
        info = {x["Id"]: x for x in json.loads(_out(["docker", "image", "inspect", *found], code) or "[]")}
    except ValueError:
        info = {}
    for i in found.values():
        i["services"].sort()
        x = info.get(i["id"]) or {}
        # compose labels what it builds; Docker's newer image store gives a local build a digest too, so a digest alone
        # does not say "ready-made"
        i["built"] = "com.docker.compose.project" in ((x.get("Config") or {}).get("Labels") or {}) or not x.get("RepoDigests")
        kept = f"elixa-tested/{project}:{re.sub(r'[^A-Za-z0-9_.-]', '-', i['services'][0])}"
        i["kept"] = kept if subprocess.run(["docker", "tag", i["id"], kept], capture_output=True).returncode == 0 else None
    return sorted(found.values(), key=lambda i: (not i["built"], i["services"]))
