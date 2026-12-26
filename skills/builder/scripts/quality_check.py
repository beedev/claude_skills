#!/usr/bin/env python3
"""Code quality, measured by scripts: coverage and static analysis every slice, one security scan at the end, and
the quality report for the developers who receive the code (Elixa tasks/todo.md 5e items 18 to 22, Bharath
2026-12-02: coverage "analysis and report, not optimize for threshold"; vulnerability scan "at the end of all slices
built"; "secrets when found should be moved to config").

    python3 quality_check.py slice [SPRINT]     coverage and static analysis now; writes quality-N.json
    python3 quality_check.py scan [SPRINT]      Trivy over the repository and the app's images; writes scan-N.json
    python3 quality_check.py report [report-only]   writes docs/quality-report.md from the files above;
                                                report-only marks it: findings as found, nothing upgraded or moved
    python3 quality_check.py start slice|scan [SPRINT]   the same check detached (.elixa/quality-check.log)
    python3 quality_check.py wait [SECONDS]     waits up to SECONDS (default 540); exit 3 while it still runs

Run from the code folder. SPRINT defaults to the latest sprint in .elixa/sprints, or CHECK (the project's own
checks) when there is none. What runs comes from builder.json `quality`, filled in sprint zero from the stack file's
`practice`:

    "quality": {"coverage": [{"part": "backend", "command": "./gradlew test jacocoTestReport",
                              "report": "build/reports/jacoco/test/jacocoTestReport.xml"}],
                "static":   [{"name": "PMD and SpotBugs", "command": "./gradlew pmdMain spotbugsMain", "security": true}],
                            # "security": true only when the tool has security rules on (e.g. SpotBugs with Find Security Bugs)
                "images":   ["crm-backend:latest"],
                "mavenCache": "crm-m2"}      # Maven projects: the cache the build fills (a volume or a folder)

`report` may be a glob (the newest match is read: coverlet writes TestResults/<id>/coverage.cobertura.xml). Formats
read: JaCoCo XML, Cobertura XML (coverlet, coverage.py `--cov-report=xml`, Vitest's cobertura reporter), coverage.py
JSON and Istanbul's coverage-summary.json. The line counts are reported as they are; there is no threshold.

slice: ok when every static analysis command exits 0 (a finding is a defect the builder fixes: the gate). Coverage
never decides ok; a part whose number could not be read is listed ("not measured"), and process_check.py end fails
the sprint until it is measured (coverage is wired, not optional).

scan: Trivy (aquasec/trivy, pinned TRIVY) in Docker, so nothing is installed and the scan is the same on a Mac, WSL
and a runner: `fs --scanners vuln,secret,misconfig` (misconfig: the app's own Dockerfiles and setup files) over the code folder and `image --scanners vuln` for each image (the
`images` list, else `docker compose config --images` when the folder has a compose file). Each finding is sorted:
"upgrade" (critical or high with a fixed version: the builder upgrades), "no fix" (critical or high without one:
recorded with its id and package), "report" (medium and below). Secrets are listed by file, line and rule, never their
value (Trivy's masked match is dropped too). ok when nothing is left to upgrade, no secret is found and every target
was scanned (a target that could not be scanned is "unknown", never a pass).

Each record is sent to Elixa (elixa_send.py, quality-N or scan-N) and shows in the Build tab's Checks list. Exit 0
ok, 1 not ok, 2 a usage error or the check could not run. Standard library only.
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sprint_keys import PROJECT_KEY, is_key, latest as _latest, order as _order  # noqa: E402 - one definition
import code_scan  # noqa: E402 - unsafe patterns in the code itself
TRIVY = "aquasec/trivy:0.76.2"   # 2026-11-05; 0.77.0 was a day old when this was written
SERIOUS = ("CRITICAL", "HIGH")
TIMEOUT = 1800
REPORT = Path("docs") / "quality-report.md"


# ------------------------------------------------------------------------------------------------- helpers

def order(name: str) -> tuple:
    """Return a sort key for sprint keys (sprint_keys.order: slices, then sprints, then BUILD)."""
    return _order(name)


def latest_sprint(code: Path) -> Optional[str]:
    """Return the latest sprint folder's key under .elixa/sprints (BUILD included), or None when there is none."""
    return _latest(code)


def next_n(code: Path, kind: str) -> int:
    """Return the next number for a record of this kind (quality or scan), counted over the whole project.

    code: the code folder. kind: "quality" or "scan".
    """
    return len(list((code / ".elixa" / "sprints").glob(f"*/{kind}-*.json"))) + 1


def run(cmd: str, cwd: Path, timeout: int = TIMEOUT) -> Tuple[int, str, float]:
    """Return (exit code, output, seconds) of a shell command run in the code folder; 124 when it timed out.

    cmd: the command, as builder.json gives it. cwd: the folder to run it in. timeout: seconds.
    """
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or ""), round(time.time() - t0, 1)
    except subprocess.TimeoutExpired as e:
        return 124, f"{e.stdout or ''}{e.stderr or ''}\nTIMED OUT after {timeout}s", round(time.time() - t0, 1)


def tail(text: str, n: int = 40) -> str:
    """Return the last n lines of a command's output.

    text: the output. n: how many lines.
    """
    return "\n".join(text.splitlines()[-n:])


# ----------------------------------------------------------------------------------------------- coverage

def read_coverage(path: Path) -> Optional[Tuple[int, int]]:
    """Return (lines covered, lines measured) from a coverage report, or None when the format is not one this reads.

    path: a JaCoCo or Cobertura XML file, a coverage.py JSON file or an Istanbul coverage-summary.json.
    """
    text = path.read_text(errors="replace")
    if path.suffix == ".json":
        data = json.loads(text)
        if isinstance(data.get("totals"), dict) and "num_statements" in data["totals"]:   # coverage.py
            t = data["totals"]
            return int(t.get("covered_lines", 0)), int(t["num_statements"])
        lines = (data.get("total") or {}).get("lines")                                     # Istanbul summary
        if isinstance(lines, dict) and "total" in lines:
            return int(lines.get("covered", 0)), int(lines["total"])
        return None
    root = ET.fromstring(text)
    if root.tag == "report":                                                               # JaCoCo
        for c in root.findall("counter"):
            if c.get("type") == "LINE":
                covered, missed = int(c.get("covered", 0)), int(c.get("missed", 0))
                return covered, covered + missed
        return None
    if root.tag == "coverage":                                                             # Cobertura
        if root.get("lines-valid") is not None:
            return int(root.get("lines-covered", 0)), int(root.get("lines-valid", 0))
        hits = [int(ln.get("hits", 0)) for ln in root.iter("line")]
        return sum(1 for h in hits if h > 0), len(hits)
    return None


def read_folders(path: Path, code: Path) -> List[dict]:
    """Return [{folder, covered, lines}] from the same report, for the coverage report's list; [] when it has none.

    path: the report read_coverage read. code: the code folder (file paths are shown relative to it).
    """
    got: Dict[str, List[int]] = {}

    def add(folder: str, covered: int, lines: int) -> None:
        c = got.setdefault(folder or ".", [0, 0])
        c[0], c[1] = c[0] + covered, c[1] + lines

    def folder_of(file: str) -> str:
        p = Path(file)
        for base in (code.resolve(), code):
            if p.is_absolute() and p.is_relative_to(base):
                p = p.relative_to(base)
        return str(p.parent)

    text = path.read_text(errors="replace")
    if path.suffix == ".json":
        data = json.loads(text)
        files = data.get("files") if "totals" in data else {k: v for k, v in data.items() if k != "total"}
        for f, v in (files or {}).items():
            t = v.get("summary") or {}
            line = v.get("lines") or {}
            add(folder_of(f), int(t.get("covered_lines", line.get("covered", 0))), int(t.get("num_statements", line.get("total", 0))))
    else:
        root = ET.fromstring(text)
        for p in root.iter("package"):
            if root.tag == "report":
                for c in p.findall("counter"):
                    if c.get("type") == "LINE":
                        add(p.get("name") or "", int(c.get("covered", 0)), int(c.get("covered", 0)) + int(c.get("missed", 0)))
            else:
                for cl in p.iter("class"):
                    hits = [int(ln.get("hits", 0)) for ln in cl.findall("./lines/line")]
                    add(folder_of(cl.get("filename") or p.get("name") or ""), sum(h > 0 for h in hits), len(hits))
    names = [n.split("/") for n in got]
    lead = 0                                    # what every folder starts with says nothing: com/company/app/
    while len(names) > 1 and all(len(n) > lead for n in names) and len({n[lead] for n in names}) == 1:
        lead += 1
    lead = min([lead] + [len(n) - 1 for n in names])
    return [{"folder": "/".join(n.split("/")[lead:]), "covered": c, "lines": t} for n, (c, t) in got.items() if t]


def newest(code: Path, pattern: str) -> Optional[Path]:
    """Return the most recently written file matching a glob under the code folder, or None.

    code: the code folder. pattern: a path or glob relative to it (** allowed).
    """
    found = [Path(p) for p in glob.glob(str(code / pattern), recursive=True) if Path(p).is_file()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def coverage_part(code: Path, part: dict, started: float) -> Dict[str, Any]:
    """Return one part's coverage: run its command, then read its report (which must be newer than the run's start).

    code: the code folder. part: {part, command, report}. started: the time the slice check began; an older report
    is from an earlier run and is not read.
    """
    out: Dict[str, Any] = {"part": part.get("part"), "command": part.get("command"), "report": part.get("report")}
    if part.get("command"):
        exit_code, text, secs = run(part["command"], code)
        out.update({"exit": exit_code, "seconds": secs})
        if exit_code != 0:
            out["tail"] = tail(text)
    rep = newest(code, part.get("report") or "")
    if rep is None or rep.stat().st_mtime < started - 1:
        return {**out, "measured": False, "why": "no report written by this run at " + str(part.get("report"))}
    try:
        got = read_coverage(rep)
    except (ValueError, ET.ParseError, OSError) as e:
        return {**out, "measured": False, "why": f"the report could not be read: {e}"}
    if got is None:
        return {**out, "measured": False, "why": f"{rep.name} is not a coverage format this reads"}
    covered, total = got
    try:
        folders = read_folders(rep, code)
    except (ValueError, ET.ParseError, OSError, AttributeError):
        folders = []
    return {**out, "folders": folders, "measured": True, "covered": covered, "lines": total,
            "percent": round(100.0 * covered / total, 1) if total else None, "file": str(rep.relative_to(code))}


def slice_check(code: Path, profile: dict, sprint: str) -> Dict[str, Any]:
    """Return the slice's quality record: coverage per part (reported) and static analysis (the gate).

    code: the code folder. profile: builder.json. sprint: the key the record goes under.
    """
    q = profile.get("quality") or {}
    started = time.time()
    cov = [coverage_part(code, p, started) for p in q.get("coverage") or []]
    static = []
    for s in q.get("static") or []:
        exit_code, text, secs = run(s["command"], code)
        static.append({"name": s.get("name") or s["command"], "security": bool(s.get("security")), "command": s["command"], "exit": exit_code,
                       "seconds": secs, "status": "pass" if exit_code == 0 else "fail",
                       **({"tail": tail(text)} if exit_code else {})})
    wired = bool(static)
    static.append(code_scan.scan(code))                             # unsafe patterns, for every project: nobody has to wire it
    problems = []
    if not cov:
        problems.append("no coverage is wired (builder.json quality.coverage is empty)")
    if not wired:
        problems.append("no static analysis is wired (builder.json quality.static is empty)")
    problems += [f"{s['name']} did not run: {s.get('tail')}" if s["status"] == "notrun" else f"{s['name']} found problems (exit {s['exit']})"
                 for s in static if s["status"] != "pass"]
    measured = [c for c in cov if c.get("measured")]
    words = ", ".join(f"{c['part']} {c['percent']}%" for c in measured) or "not measured"
    summary = f"line coverage {words}; static analysis " + (
        "clean" if static and all(s["status"] == "pass" for s in static) else "has findings" if any(s["status"] == "fail" for s in static) else "not complete")
    return {"commit": git_head(code), "kind": "quality", "sprint": sprint, "at": datetime.now().isoformat(timespec="seconds"),
            "ok": not problems, "summary": summary, "coverage": cov, "static": static, "problems": problems}


# --------------------------------------------------------------------------------------------------- scan

def docker_trivy(args: List[str], folder: Optional[Path] = None, socket: bool = False,
                 maven: Optional[str] = None) -> Tuple[int, str, float]:
    """Return (exit, output, seconds) of Trivy run in Docker with a cache volume kept between runs.

    args: Trivy's own arguments. folder: a folder to mount read-only at /src, or None. socket: True to give it the
    Docker socket (to read the images built on this computer). maven: a Maven cache (a Docker volume name or a host
    folder holding repository/) to mount read-only at /root/.m2, or None.
    """
    vols = ["-v", "elixa-trivy-cache:/root/.cache/"]
    if maven:
        vols += ["-v", f"{maven}:/root/.m2:ro"]
    if folder is not None:
        vols += ["-v", f"{folder}:/src:ro"]
    if socket:
        vols += ["-v", "/var/run/docker.sock:/var/run/docker.sock"]
    t0 = time.time()
    try:
        r = subprocess.run(["docker", "run", "--rm", *vols, TRIVY, *args], capture_output=True, text=True,
                           timeout=TIMEOUT)
        return r.returncode, (r.stdout or "") + ("" if r.returncode == 0 else r.stderr or ""), round(time.time() - t0, 1)
    except (subprocess.TimeoutExpired, OSError) as e:
        return 124, str(e), round(time.time() - t0, 1)


def parse_trivy(text: str, target: str) -> Dict[str, Any]:
    """Return the findings of one Trivy JSON answer, sorted into upgrade, no fix and report, and its secrets.

    text: Trivy's JSON output. target: what was scanned (the repository or an image name), for the record.
    """
    data = json.loads(text)
    vulns, secrets, setup = [], [], []
    for res in data.get("Results") or []:
        where = res.get("Target")
        for v in res.get("Vulnerabilities") or []:
            sev = str(v.get("Severity") or "UNKNOWN").upper()
            fixed = v.get("FixedVersion") or ""
            vulns.append({"id": v.get("VulnerabilityID"), "package": v.get("PkgName"),
                          "installed": v.get("InstalledVersion"), "fixed": fixed, "severity": sev,
                          "where": where, "title": (v.get("Title") or "")[:160],
                          "action": "upgrade" if sev in SERIOUS and fixed else "no fix" if sev in SERIOUS else "report"})
        for s in res.get("Secrets") or []:
            # the value is never kept, not even Trivy's masked match: file, line and rule are enough to move it
            secrets.append({"file": where, "line": s.get("StartLine"), "rule": s.get("RuleID"),
                            "title": s.get("Title"), "severity": s.get("Severity")})
        for m in res.get("Misconfigurations") or []:
            if str(m.get("Status") or "FAIL").upper() == "FAIL":
                setup.append({"file": where, "line": (m.get("CauseMetadata") or {}).get("StartLine"), "rule": m.get("ID"), "title": m.get("Title"),
                              "fix": (m.get("Resolution") or "")[:200], "severity": str(m.get("Severity") or "UNKNOWN").upper()})
    return {"target": target, "scanned": True, "vulnerabilities": vulns, "secrets": secrets, "setup": setup}


def compose_images(code: Path) -> List[str]:
    """Return the images the folder's compose file names (`docker compose config --images`), or [] when none.

    code: the code folder.
    """
    if not any((code / f).is_file() for f in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")):
        return []
    exit_code, text, _ = run("docker compose config --images", code, 120)
    return sorted({ln.strip() for ln in text.splitlines() if ln.strip()}) if exit_code == 0 else []


def ignored_env_files(code: Path) -> List[str]:
    """Return the .env files in the code folder that git ignores (paths relative to it), to leave out of the scan.

    Why (the CRM App, 2026-12-04): Trivy scans the folder, not git, so it reported the key in the untracked .env as a
    secret in the code; .env is where step 3 moves secrets, so every scan after that fix would fail. A .env file git
    tracks is still scanned: that one is a leak.
    code: the code folder.
    """
    r = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--directory"], cwd=code,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return []
    return sorted(f for f in r.stdout.splitlines()
                  if not f.endswith("/") and re.fullmatch(r"\.env(\..+)?", Path(f).name)
                  and not Path(f).name.endswith(".example"))


def maven_cache(code: Path, profile: dict) -> Optional[str]:
    """Return the Maven cache the repository scan mounts, or None when the code has no pom.xml.

    Why (the CRM App, 2026-12-03): Trivy resolves a pom.xml's dependencies from Maven Central unless they are in
    ~/.m2; with no cache it asks for every library, Central answers 429 and the repository goes unscanned.
    code: the code folder. profile: builder.json; quality.mavenCache names the cache the build uses (a Docker volume
    such as "hcrm-m2", or a host folder). Without it, this computer's ~/.m2 when it holds a repository/ folder.
    """
    if not any(code.glob("pom.xml")) and not any(code.glob("*/pom.xml")):
        return None
    named = (profile.get("quality") or {}).get("mavenCache")
    if named:
        return str(Path(named).expanduser()) if ("/" in named or named.startswith("~")) else named
    home = Path.home() / ".m2"
    return str(home) if (home / "repository").is_dir() else None


def git_head(code: Path) -> Optional[str]:
    """Return the commit the code folder is on, or None."""
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=code, capture_output=True, text=True)
    return r.stdout.strip() or None if r.returncode == 0 else None


def kept_image(image: dict) -> Tuple[Optional[str], str]:
    """Return (the name to scan a tested image by, why not). Trivy cannot export an image by its id, so the round keeps
    a name on it (proof.images); a name that now points at another image is not scanned: it was not what was tested."""
    for name in (image.get("kept"), image.get("name")):
        r = subprocess.run(["docker", "image", "inspect", str(name), "--format", "{{.Id}}"], capture_output=True, text=True)
        if name and r.returncode == 0 and r.stdout.strip() == image["id"]:
            return name, ""
    return None, "the image that was tested is no longer on this computer; run the tests again, then scan"


def tested_images(code: Path) -> Tuple[Optional[str], Optional[List[dict]]]:
    """Return (record name, images) of the newest test run that wrote down what the app ran from, else (None, None).

    Why (a finished build, 15 Dec 2026): builder.json named an earlier build's image and one that did not exist, so
    the scan read the wrong image and left the web app out. The image itself is scanned, not whatever its name means now.
    code: the code folder.
    """
    runs = []
    for p in (code / ".elixa" / "sprints").glob("*/*.json"):
        if not re.match(r"(round|full-run)-\d+$", p.stem):
            continue
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and "images" in d and not d.get("blocker"):
            runs.append((str(d.get("at") or ""), p.stem, d))
    if not runs:
        return None, None
    _, name, d = max(runs, key=lambda x: x[0])
    return name, [{**i, "ran": d.get("commit")} for i in d["images"]]


def scan(code: Path, profile: dict, sprint: str) -> Dict[str, Any]:
    """Return the scan record: Trivy over the repository and every image, with each finding sorted.

    code: the code folder. profile: builder.json (its quality.images). sprint: the key the record goes under.
    """
    targets = []
    env_files = ignored_env_files(code)
    skips = [a for f in env_files for a in ("--skip-files", f"/src/{f}")]
    exit_code, text, secs = docker_trivy(["fs", "--scanners", "vuln,secret,misconfig", "--skip-check-update", "--format", "json", "--quiet",
                                          "--skip-dirs", "/src/.elixa", "--skip-dirs", "/src/.elixa-worktrees", *skips, "/src"], folder=code,
                                         maven=maven_cache(code, profile))
    try:
        targets.append({**parse_trivy(text, "repository"), "seconds": secs,
                        **({"why": "not scanned for secrets, git ignores them (where secrets belong): "
                                   + ", ".join(env_files)} if env_files else {})})
    except ValueError:
        targets.append({"target": "repository", "scanned": False, "why": tail(text, 15) or f"exit {exit_code}"})
    ran, images = tested_images(code)
    if images is None:
        # no round recorded what it ran: the names in the settings, which may be another build's (said in the report)
        images = [{"name": i, "scan": i} for i in (profile.get("quality") or {}).get("images") or compose_images(code)]
    if not images and ran and compose_images(code):
        targets.append({"target": "the app's images", "scanned": False,
                        "why": f"the project has a compose file, but {ran} found no running container of the app"})
    for i in images:
        img, extra = i.get("scan"), {k: i[k] for k in ("name", "id", "services", "built", "ran") if k in i}
        if "id" in i:
            img, why = kept_image(i)
            if img is None:
                targets.append({"target": i["name"], "scanned": False, "why": why, **extra})
                continue
        exit_code, text, secs = docker_trivy(["image", "--scanners", "vuln", "--format", "json", "--quiet", img],
                                             socket=True)
        try:
            targets.append({**parse_trivy(text, i["name"]), "seconds": secs, **extra})
        except ValueError:
            targets.append({"target": i["name"], "scanned": False, "why": tail(text, 15) or f"exit {exit_code}", **extra})
    vulns = [v for t in targets for v in t.get("vulnerabilities") or []]
    secrets = [s for t in targets for s in t.get("secrets") or []]
    setup = [s for t in targets for s in t.get("setup") or []]
    serious_setup = [s for s in setup if s["severity"] in SERIOUS]
    upgrade = [v for v in vulns if v["action"] == "upgrade"]
    nofix = [v for v in vulns if v["action"] == "no fix"]
    unscanned = [t["target"] for t in targets if not t.get("scanned")]
    by_sev: Dict[str, int] = {}
    for v in vulns:
        by_sev[v["severity"]] = by_sev.get(v["severity"], 0) + 1
    problems = ([f"{len(upgrade)} critical or high vulnerabilities have a fixed version: upgrade"] if upgrade else []) \
        + ([f"{len(secrets)} secret(s) in the code: move them to configuration"] if secrets else []) \
        + ([f"{len(serious_setup)} critical or high finding(s) in the app's own setup files: fix"] if serious_setup else []) \
        + [f"{t} could not be scanned" for t in unscanned]
    summary = (f"{len(vulns)} vulnerabilities ({', '.join(f'{n} {k.lower()}' for k, n in sorted(by_sev.items()))})"
               if vulns else "no vulnerabilities") + f"; {len(upgrade)} to upgrade, {len(nofix)} with no fix; " \
        f"{len(secrets)} secret(s); {len(setup)} setup finding(s); {len(targets) - len(unscanned)} of {len(targets)} targets scanned"
    return {"kind": "scan", "sprint": sprint, "at": datetime.now().isoformat(timespec="seconds"), "tool": TRIVY,
            "commit": git_head(code), "images_from": ran or "settings",
            "ok": not problems, "summary": summary, "counts": by_sev, "findings": [
                {**{k: v[k] for k in ("id", "package", "installed", "fixed", "severity", "where", "title")},
                 "target": t["target"]} for t in targets for v in t.get("vulnerabilities") or []], "upgrade": upgrade, "nofix": nofix,
            "secrets": secrets, "setup": setup, "targets": [{k: t.get(k) for k in ("target", "scanned", "why", "seconds", "id",
                                                                   "services", "built", "ran") if k in t or k != "ran"}
                                            for t in targets],
            "problems": problems}


# ------------------------------------------------------------------------------------------------- report

def records(code: Path, kind: str) -> List[dict]:
    """Return every record of a kind in the code folder, oldest first by its number.

    code: the code folder. kind: "quality" or "scan".
    """
    out = []
    for p in (code / ".elixa" / "sprints").glob(f"*/{kind}-*.json"):
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        d["_n"] = int(re.sub(r"\D", "", p.stem) or 0)
        out.append(d)
    return sorted(out, key=lambda d: d["_n"])


def report(code: Path, report_only: bool = False) -> Tuple[Path, str]:
    """Write docs/quality-report.md from the quality and scan records; return its path and its verdict line.

    code: the code folder.
    """
    qs, scans = records(code, "quality"), records(code, "scan")
    last_q = qs[-1] if qs else None
    last_s = scans[-1] if scans else None
    first_s = scans[0] if scans else None
    lines = ["# Quality report", ""]
    verdict = []
    if last_q:
        verdict.append("static analysis " + ("clean" if all(s["status"] == "pass" for s in last_q["static"])
                                             else "has findings"))
    if last_s:
        verdict.append("security scan " + ("clean" if last_s["ok"] else "has open items"))
    head = "; ".join(verdict) or "no quality check has run yet"
    lines += [f"**{head[0].upper() + head[1:]}.** Written {datetime.now():%Y-%m-%d %H:%M} by the Elixa builder "
              "from its own records in `.elixa/sprints/`. Coverage is reported to show where the code needs work; "
              "there is no threshold.", ""]
    if report_only:
        lines += ["**Report only.** This check was run to report, not to fix: no dependency was upgraded, no secret "
                  "was moved to configuration and nothing was re-tested. Every finding below is as found.", ""]
    lines += ["## Line coverage", ""]
    if qs:
        parts = sorted({c["part"] for q in qs for c in q.get("coverage") or []})
        lines += ["| sprint | " + " | ".join(parts) + " |", "|---|" + "---|" * len(parts)]
        for q in qs:
            by = {c["part"]: c for c in q.get("coverage") or []}
            cells = [f"{by[p]['percent']}% ({by[p]['covered']} of {by[p]['lines']} lines)" if by.get(p, {}).get("measured")
                     else "not measured" if p in by else "" for p in parts]
            lines.append(f"| {q.get('sprint')} (check {q['_n']}) | " + " | ".join(cells) + " |")
        lines.append("")
    else:
        lines += ["Not measured: no slice check has run.", ""]
    lines += ["## Static analysis", ""]
    if last_q and last_q.get("static"):
        lines += ["| tool | command | result |", "|---|---|---|"]
        lines += [f"| {s['name']} | `{s['command']}` | {'no findings' if s['status'] == 'pass' else 'findings (exit ' + str(s['exit']) + ')'} |"
                  for s in last_q["static"]]
        lines.append("")
    else:
        lines += ["Not wired.", ""]
    lines += ["## Security scan", ""]
    if last_s:
        lines += [f"{TRIVY.split(':')[0]} {last_s.get('tool', '').split(':')[-1]}, {last_s['at']}: {last_s['summary']}.", ""]
        lines += ["| target | scanned |", "|---|---|"]
        lines += [f"| {t['target']} | {('yes' + (' (' + str(t['why']) + ')' if t.get('why') else '')) if t['scanned'] else 'no: ' + str(t.get('why') or '')[:120]} |"
                  for t in last_s["targets"]]
        lines.append("")
        if last_s["upgrade"]:
            lines += ["**Still to upgrade** (critical or high, a fixed version exists):", ""]
            lines += [f"- {v['id']} in {v['package']} {v['installed']} ({v['where']}): fixed in {v['fixed']}"
                      for v in last_s["upgrade"]]
            lines.append("")
        lines += ["**Critical or high with no fixed version** (recorded; nothing to upgrade to yet):", ""]
        lines += [f"- {v['id']} ({v['severity'].lower()}) in {v['package']} {v['installed']} ({v['where']}): {v['title']}"
                  for v in last_s["nofix"]] or ["- none"]
        lines.append("")
        found = {(s["file"], s["rule"]) for s in (first_s or {}).get("secrets") or []}
        still = {(s["file"], s["rule"]) for s in last_s.get("secrets") or []}
        lines += ["**Secrets**", ""]
        if found - still:
            lines += [f"- {f} ({r}): found by scan {first_s['_n']}, no longer in the code at scan {last_s['_n']}"
                      for f, r in sorted(found - still)]
        lines += [f"- still in the code: {f} ({r})" for f, r in sorted(still)] or ([] if found else ["- none found"])
        lines.append("")
    else:
        lines += ["Not run yet (it runs once, after the last slice: `quality_check.py scan`).", ""]
    lines += ["## What Elixa did not verify", "",
              "- Tests against the production database engine and its real data volumes: the tests run against the "
              "project's own test database. The receiving developers run them against theirs.",
              "- Performance and load, and penetration testing.",
              "- Medium and low vulnerabilities are counted above, not fixed.", ""]
    path = code / REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines))
    return path, head


# --------------------------------------------------------------------------------------------------- main

def main(argv: List[str]) -> int:
    """Run slice, scan or report from the code folder and return the exit code (see the module docstring).

    argv: the arguments after the script name.
    """
    if argv and argv[0] == "start" and len(argv) in (2, 3) and argv[1] in ("slice", "scan"):
        sys.path.insert(0, str(HERE))
        import detach  # noqa: E402
        return detach.start(Path(__file__).resolve(), "quality-check", argv[1:])
    if argv and argv[0] == "wait":
        sys.path.insert(0, str(HERE))
        import detach  # noqa: E402
        return detach.wait(Path(__file__).resolve(), "quality-check", argv[1:], ["sprints/*/quality-*.json", "sprints/*/scan-*.json"])
    if not argv or argv[0] not in ("slice", "scan", "report") or len(argv) > 2:
        print(__doc__.split("\n\n")[1])
        return 2
    code = Path.cwd()
    try:
        profile = json.loads((code / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError) as e:
        print(f"quality_check: cannot read .elixa/builder.json: {e}")
        return 2
    if argv[0] == "report":
        if len(argv) == 2 and argv[1] != "report-only":
            print("report takes only: report-only")
            return 2
        path, head = report(code, report_only=len(argv) == 2)
        print(f"quality_check: wrote {path.relative_to(code)} ({head})")
        return 0
    sprint = (argv[1] if len(argv) == 2 else latest_sprint(code)) or PROJECT_KEY
    if sprint != PROJECT_KEY and not is_key(sprint):
        print(f"Not a sprint key: {sprint}")
        return 2
    kind = "quality" if argv[0] == "slice" else "scan"
    n = next_n(code, kind)
    rec = slice_check(code, profile, sprint) if kind == "quality" else scan(code, profile, sprint)
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / f"{kind}-{n}.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(f"{kind}-{n} ({sprint}): {'OK' if rec['ok'] else 'NOT OK'}: {rec['summary']}")
    for p in rec["problems"]:
        print(f"  - {p}")
    try:
        sys.path.insert(0, str(HERE))
        from elixa_send import send_check  # noqa: E402
        send_check(code, sprint, f"{kind}-{n}", rec)
    except Exception as e:  # noqa: BLE001 - sending never changes the result
        print(f"Elixa: {kind}-{n} not sent ({e}); it is kept in the code folder.")
    return 0 if rec["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
