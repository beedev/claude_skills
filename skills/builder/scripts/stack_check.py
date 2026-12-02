#!/usr/bin/env python3
"""The stack manifest's check: is every chosen version still supported, current in its line, and free of serious
known vulnerabilities? Live sources decide, never an agent's memory (lesson L3; SL-01 shipped Spring Boot 3.5 from
memory and failed its dependency check, amendment A-1).

    python3 stack_check.py MANIFEST [--json]           check a manifest (e.g. <planning>/.elixa/stack.json)
    python3 stack_check.py --init CATALOG MANIFEST       write a manifest from a stack catalog's defaults, resolved live
    python3 stack_check.py --init CATALOG MANIFEST --decided FILE
                                                       the same, with versions already decided (a locked architecture
                                                       answer): FILE is {"<component>": {"version", "decidedIn"}}

A manifest is JSON: {"stack": "java-spring", "checked": "<date>", "components": [{"name", "role", "version",
"why", "eol", "maven", "npm", "pypi", "nuget", "policy", "follows"}]}. `eol` is the product's name on endoflife.date
(support windows); `maven` (group:artifact), `npm`, `pypi` and `nuget` name the package in that registry (latest
release, and OSV advisories for the exact version). `policy` is how --init picks a default: "lts" (latest
long-term-support line), "latest" (latest supported line), "settled" (the newest supported line released at least
six months ago, so the libraries have caught up; used for Python) or "managed" (left to the framework that manages
it; not checked for a newer release). `follows` names another component whose line this one keeps to: Entity
Framework Core follows .NET, so on .NET 10 it is the newest 10.x, never 11.0 (NuGet's newest on 2026-12-02).

A stack catalog may also carry `rules.pins`: where the code states a component's version, as [{"component",
"files": [glob], "patterns": [regex whose group 1 is the version]}]. process_check.py reads them through
pin_problems() and fails a file whose version is not the manifest's (Java 17 in a Dockerfile when the decision is 21).

For each component the check reports: the line (cycle) the version belongs to and its end-of-support date; the
latest release of that line (a newer patch is a warning); the newest line (a newer line is information); and the
OSV advisories for that exact version with CVSS 7.0 or more (a failure). A source that cannot be reached makes the
component "unknown", never a pass. Exit codes: 0 every component supported with no serious advisory (warnings
allowed), 1 something is out of support or vulnerable, 2 a source could not be reached or the check could not run. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

UA = {"User-Agent": "elixa-builder-stack-check"}
CVSS_FAIL = 7.0
STACKS = Path(__file__).resolve().parent.parent / "stacks"
SETTLED_DAYS = 183
FINAL = re.compile(r"\d+(?:\.\d+)*")  # a final release: numbers only (not 4.0.0-rc-7, 11.0.0-preview.1, 2.0b1)


def fetch(url: str, body: Optional[dict] = None, timeout: int = 20) -> Optional[str]:
    """Return the text at url (POSTing body as JSON when given), or None when it cannot be read.

    url: the address. body: a JSON body for a POST, or None for a GET. timeout: seconds.
    """
    try:
        data = json.dumps(body).encode() if body is not None else None
        headers = {**UA, **({"Content-Type": "application/json"} if body is not None else {})}
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 — any failure means "unknown", reported as such
        return None


def cycles(product: str) -> Optional[List[dict]]:
    """Return endoflife.date's release lines for a product, newest first, or None when unreachable.

    product: the product's name on endoflife.date (e.g. spring-boot, eclipse-temurin, postgresql).
    """
    text = fetch(f"https://endoflife.date/api/{product}.json")
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def supported(cycle: dict, today: date) -> bool:
    """Return True when a release line is still supported today (its `eol` is False or a later date).

    cycle: one endoflife.date entry. today: the date to judge against.
    """
    eol = cycle.get("eol")
    if eol is False or eol is None:
        return True
    if eol is True:
        return False
    try:
        return date.fromisoformat(str(eol)) > today
    except ValueError:
        return False


def cycle_of(version: str, lines: List[dict]) -> Optional[dict]:
    """Return the release line a version belongs to: the longest cycle name that prefixes it, or None.

    version: e.g. "4.0.9" or "25". lines: endoflife.date entries.
    """
    best = None
    for c in lines:
        name = str(c.get("cycle"))
        if version == name or version.startswith(name + "."):
            if best is None or len(name) > len(str(best.get("cycle"))):
                best = c
    return best


def maven_latest(coord: str, line: str = "") -> Optional[str]:
    """Return the newest final release of a Maven artifact (within `line` when given) from Maven Central's
    maven-metadata.xml, or None.

    coord: "group:artifact". line: a version prefix the release must keep to, or "" for any. The metadata's own
    <release> is not used: it names pre-releases too (Maven resolved to 4.0.0-rc-7 on 2026-12-02). (Maven
    Central's search API was found stale on 2026-11-15; the metadata is not.)
    """
    group, artifact = coord.split(":", 1)
    text = fetch(f"https://repo1.maven.org/maven2/{group.replace('.', '/')}/{artifact}/maven-metadata.xml")
    finals = [v for v in re.findall(r"<version>([^<]+)</version>", text or "") if FINAL.fullmatch(v)]
    return newest(finals, line)


def npm_latest(package: str) -> Optional[str]:
    """Return the npm registry's `latest` version of a package, or None.

    package: the npm package name.
    """
    text = fetch(f"https://registry.npmjs.org/{package}/latest")
    try:
        return json.loads(text)["version"] if text else None
    except (ValueError, KeyError):
        return None


def pypi_latest(package: str, line: str = "") -> Optional[str]:
    """Return the newest final release of a PyPI package (within `line`, e.g. "2", when given), or None.

    package: the PyPI name. line: a version prefix the release must keep to, or "" for any.
    """
    text = fetch(f"https://pypi.org/pypi/{package}/json")
    try:
        data = json.loads(text) if text else None
    except ValueError:
        return None
    if not data:
        return None
    if not line:
        return (data.get("info") or {}).get("version")
    finals = [v for v, files in (data.get("releases") or {}).items() if files and FINAL.fullmatch(v)]
    return newest(finals, line)


def nuget_latest(package: str, line: str = "") -> Optional[str]:
    """Return the newest final (not preview) release of a NuGet package (within `line` when given), or None.

    package: the package id (any case). line: a version prefix the release must keep to, e.g. "10".
    """
    text = fetch(f"https://api.nuget.org/v3-flatcontainer/{package.lower()}/index.json")
    try:
        versions = json.loads(text)["versions"] if text else None
    except (ValueError, KeyError):
        return None
    return newest([v for v in versions or [] if "-" not in v], line)


def newest(versions: List[str], line: str = "") -> Optional[str]:
    """Return the highest version of a list, numerically, keeping to `line` (a prefix such as "10") when given.

    versions: release numbers such as "10.0.3". line: "" for any, or the line the result must belong to.
    """
    keep = [v for v in versions if not line or v == line or v.startswith(line + ".")]
    key = lambda v: [int(x) if x.isdigit() else 0 for x in re.split(r"[.]", v)]  # noqa: E731
    return max(keep, key=key) if keep else None


# registry key in a component -> (OSV ecosystem, latest-release reader)
SOURCES = {"maven": ("Maven", maven_latest), "npm": ("npm", lambda n, line="": npm_latest(n)),
           "pypi": ("PyPI", pypi_latest), "nuget": ("NuGet", nuget_latest)}


def cvss_of(vuln: dict) -> float:
    """Return the highest CVSS base score an OSV advisory carries (vector or number), or 7.5 when it has none.

    vuln: one OSV advisory. An advisory without a score counts as HIGH, the same rule as the project's dep_scan.
    """
    best = -1.0
    for sev in vuln.get("severity") or []:
        score = str(sev.get("score", ""))
        try:
            best = max(best, float(score))
            continue
        except ValueError:
            pass
        best = max(best, cvss3_base(score))
    if best < 0:
        label = str((vuln.get("database_specific") or {}).get("severity", "")).upper()
        best = {"CRITICAL": 9.0, "HIGH": 7.5, "MODERATE": 5.0, "MEDIUM": 5.0, "LOW": 2.0}.get(label, 7.5)
    return best


def cvss3_base(vector: str) -> float:
    """Return the CVSS 3.x base score of a vector string such as CVSS:3.1/AV:N/AC:L/..., or -1 when not one.

    vector: the CVSS vector. Implements the base-score formula of the CVSS 3.1 specification.
    """
    if not vector.startswith("CVSS:3"):
        return -1.0
    m = dict(p.split(":", 1) for p in vector.split("/")[1:] if ":" in p)
    try:
        av = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}[m["AV"]]
        ac = {"L": 0.77, "H": 0.44}[m["AC"]]
        ui = {"N": 0.85, "R": 0.62}[m["UI"]]
        changed = m["S"] == "C"
        pr = {"N": 0.85, "L": 0.68 if changed else 0.62, "H": 0.5 if changed else 0.27}[m["PR"]]
        cia = [{"H": 0.56, "L": 0.22, "N": 0.0}[m[k]] for k in ("C", "I", "A")]
    except KeyError:
        return -1.0
    iss = 1 - (1 - cia[0]) * (1 - cia[1]) * (1 - cia[2])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
    if impact <= 0:
        return 0.0
    exploit = 8.22 * av * ac * pr * ui
    raw = min(1.08 * (impact + exploit), 10) if changed else min(impact + exploit, 10)
    return math.ceil(raw * 10 - 1e-9) / 10


def advisories(ecosystem: str, name: str, version: str) -> Optional[List[dict]]:
    """Return the OSV advisories for one exact package version as [{id, cvss}], or None when OSV is unreachable.

    ecosystem: "Maven", "npm", "PyPI" or "NuGet". name: the package's name there. version: the exact version.
    """
    text = fetch("https://api.osv.dev/v1/query", {"package": {"ecosystem": ecosystem, "name": name}, "version": version})
    if text is None:
        return None
    try:
        vulns = json.loads(text).get("vulns") or []
    except ValueError:
        return None
    return [{"id": v.get("id"), "cvss": cvss_of(v)} for v in vulns]


def check_component(c: dict, today: date) -> dict:
    """Return the verdict for one component: status (ok / warn / fail / unknown) and the facts behind it.

    c: one manifest component. today: the date support is judged against.
    """
    version = str(c.get("version") or "")
    out: Dict[str, Any] = {"name": c.get("name"), "version": version, "status": "ok", "notes": []}
    if not version:
        return {**out, "status": "fail", "notes": ["no version chosen"]}
    if c.get("eol"):
        lines = cycles(c["eol"])
        if lines is None:
            out["status"], out["notes"] = "unknown", out["notes"] + ["support dates unreachable (endoflife.date)"]
        else:
            line = cycle_of(version, lines)
            newest = next((l for l in lines if supported(l, today)), None)
            if line is None:
                out["status"] = "unknown"
                out["notes"].append(f"no release line on endoflife.date matches {version}")
            else:
                out["line"], out["supported_until"] = line.get("cycle"), line.get("eol")
                if not supported(line, today):
                    out["status"] = "fail"
                    out["notes"].append(f"line {line.get('cycle')} is out of support since {line.get('eol')}")
                latest_in_line = str(line.get("latest") or "")
                if (latest_in_line and latest_in_line != version and version.count(".") >= 1
                        and c.get("policy") != "managed" and c.get("pin") != "line"):
                    out["notes"].append(f"newer patch in line {line.get('cycle')}: {latest_in_line}")
                    out["status"] = "warn" if out["status"] == "ok" else out["status"]
                if newest and newest.get("cycle") != line.get("cycle"):
                    lts = next((l for l in lines if l.get("lts") and supported(l, today)), None)
                    out["notes"].append(f"newest line: {newest.get('cycle')}"
                                        + (f"; newest LTS line: {lts.get('cycle')}" if lts else ""))
    for key, (eco, _latest) in SOURCES.items():
        if not c.get(key):
            continue
        found = advisories(eco, c[key], version)
        if found is None:
            out["status"] = "unknown" if out["status"] in ("ok", "warn") else out["status"]
            out["notes"].append("OSV unreachable")
            continue
        serious = [a for a in found if a["cvss"] >= CVSS_FAIL]
        if serious:
            out["status"] = "fail"
            out["notes"].append("advisories with CVSS >= 7: " + ", ".join(f"{a['id']} ({a['cvss']})" for a in serious))
        elif found:
            out["notes"].append(f"{len(found)} advisory(ies) below CVSS 7")
    return out


def check(manifest_path: Path) -> dict:
    """Return the check of a whole manifest: one verdict per component and the overall result.

    manifest_path: the manifest file (JSON).
    """
    m = json.loads(manifest_path.read_text())
    today = date.today()
    results = [check_component(c, today) for c in m.get("components") or []]
    worst = "fail" if any(r["status"] == "fail" for r in results) else \
        "unknown" if any(r["status"] == "unknown" for r in results) else \
        "warn" if any(r["status"] == "warn" for r in results) else "ok"
    return {"manifest": str(manifest_path), "checked": today.isoformat(), "result": worst, "components": results}


def resolve_default(c: dict, today: date, chosen: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Return the catalog's default version for one component, resolved live (None when no source answers).

    c: a catalog component. today: the date that decides which lines are supported. chosen: the versions already
    picked for the other components ({name: version}), read when `follows` names one of them.
    """
    if c.get("eol") and c.get("policy") in ("lts", "latest", "settled"):
        lines = cycles(c["eol"]) or []
        pick = next((l for l in lines if supported(l, today) and fits_policy(l, c["policy"], today)), None)
        if pick:
            return str(pick.get("cycle")) if c.get("pin") == "line" else str(pick.get("latest") or pick.get("cycle"))
    line = major((chosen or {}).get(c.get("follows") or "", ""))
    for key, (_eco, latest) in SOURCES.items():
        if c.get(key):
            return latest(c[key], line)
    return None


def fits_policy(line: dict, policy: str, today: date) -> bool:
    """Return True when a supported release line suits the policy: any for "latest", an LTS line for "lts", and
    for "settled" a line released at least SETTLED_DAYS ago (Python 3.15 came out 2026-10-09; libraries lag it).

    line: one endoflife.date entry. policy: the component's policy. today: the date to judge against.
    """
    if policy == "lts":
        return bool(line.get("lts"))
    if policy == "settled":
        try:
            return (today - date.fromisoformat(str(line.get("releaseDate")))).days >= SETTLED_DAYS
        except ValueError:
            return False
    return True


def major(version: str) -> str:
    """Return the first number of a version ("10" of "10.0.15" or of "10"), or "" for none.

    version: a version such as 10.0.15.
    """
    m = re.match(r"\d+", version or "")
    return m.group(0) if m else ""


def catalog(stack: str) -> dict:
    """Return the stack catalog SKILL_DIR/stacks/<stack>.json, or {} when there is none.

    stack: the stack's name, e.g. dotnet-blazor.
    """
    p = STACKS / f"{stack}.json"
    try:
        return json.loads(p.read_text()) if stack and p.is_file() else {}
    except ValueError:
        return {}


def same_line(found: str, version: str) -> bool:
    """Return True when a version stated in the code belongs to the decided one: "21" and "21", "10.0" (net10.0)
    and "10", "10.0.100" (global.json) and "10", "3.13" and "3.13".

    found: the version the code states. version: the manifest's version.
    """
    return found == version or found.startswith(version + ".") or version.startswith(found + ".")


def pin_problems(manifest: dict, code: Path) -> List[str]:
    """Return each place the code states a component's version that is not the manifest's, as printable lines.

    manifest: the project's stack manifest (its own `rules`, else its catalog's). code: the code folder.
    """
    rules = manifest.get("rules") or catalog(str(manifest.get("stack") or "")).get("rules") or {}
    versions = {c.get("name"): str(c.get("version") or "") for c in manifest.get("components") or []}
    out: List[str] = []
    for pin in rules.get("pins") or []:
        want = versions.get(pin.get("component"))
        if not want:
            continue
        files = sorted({f for g in pin.get("files") or [] for f in code.glob(g)})
        for f in files:
            if not f.is_file() or {"node_modules", ".venv", "bin", "obj", "target", "build"} & set(f.relative_to(code).parts[:-1]):
                continue
            text = f.read_text(errors="ignore")
            for pat in pin.get("patterns") or []:
                for m in re.finditer(pat, text):
                    if not same_line(m.group(1), want):
                        out.append(f"{f.relative_to(code)} uses {pin['component']} {m.group(1)}; "
                                   f"the stack decision is {want}")
    return out


def init(catalog_path: Path, manifest_path: Path, decided: Optional[Dict[str, dict]] = None) -> dict:
    """Write a manifest from a catalog, resolving each default version live, and return it.

    catalog_path: a stack catalog (JSON with the same component shape, without versions). manifest_path: where
    to write the manifest. decided: versions fixed before the build, {name: {"version", "decidedIn"}} (a locked
    architecture answer, Elixa tasks/todo.md 5e item 17); they are taken as they are and count as decided. An
    existing manifest is never overwritten.
    """
    if manifest_path.exists():
        raise SystemExit(f"{manifest_path} exists; edit it instead")
    cat = json.loads(catalog_path.read_text())
    today = date.today()
    decided = decided or {}
    comps, chosen = [], {}
    for c in cat["components"]:
        d = decided.get(c.get("name")) or {}
        default = c.get("version") or resolve_default(c, today, chosen)
        version = str(d.get("version") or default or "") or None
        why = c.get("why", "") or (f"catalog default: {c.get('policy')}, resolved {today.isoformat()}" if version else "")
        # `default` is kept so a later change of version can be seen (Elixa tasks/todo.md 5a item 21: v3 moved Java
        # 25 to 21 because 21 was installed, with a "why" line and no question). process_check.py fails a version
        # that differs from `default` unless the component names who or what decided it (`decidedBy`, `decidedIn`).
        comp = {**c, "version": version, "default": default, "why": why}
        if d.get("version"):
            comp["decidedIn"] = str(d.get("decidedIn") or "architecture answer")
            comp["why"] = f"decided before the build: {comp['decidedIn']}"
        comps.append(comp)
        if version:
            chosen[c.get("name")] = version
    manifest = {"stack": cat.get("stack"), "checked": today.isoformat(), "components": comps}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: List[str]) -> int:
    """Run --init or a check from the command line and return the exit code (see the module docstring).

    argv: the arguments after the script name.
    """
    ap = argparse.ArgumentParser(description="Check a stack manifest against live sources.")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--decided")
    a = ap.parse_args(argv)
    if a.init:
        if len(a.paths) != 2:
            print("usage: stack_check.py --init CATALOG MANIFEST [--decided FILE]", file=sys.stderr)
            return 2
        decided = json.loads(Path(a.decided).read_text()) if a.decided else None
        print(json.dumps(init(Path(a.paths[0]), Path(a.paths[1]), decided), indent=2))
        return 0
    path = Path(a.paths[0])
    if not path.is_file():
        print(f"stack_check: no manifest at {path}", file=sys.stderr)
        return 2
    rep = check(path)
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        for r in rep["components"]:
            until = r.get("supported_until")
            until = "no end date announced" if until in (False, None) else f"supported until {until}"
            line = f" (line {r['line']}, {until})" if r.get("line") else ""
            print(f"{r['status'].upper():8} {r['name']} {r['version']}{line}" + ("".join(f"\n         - {n}" for n in r["notes"])))
        print(f"stack_check: {rep['result'].upper()}")
    return {"fail": 1, "unknown": 2}.get(rep["result"], 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
