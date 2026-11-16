#!/usr/bin/env python3
"""Every planning document reaches the code (Elixa's docs/planner/BUILDER-DESIGN.md, Part E).

    sources.py list  <planning>                     the binding documents present, with path and fingerprint (JSON)
    sources.py check <slice-dir> <planning>         the DoD accounts for every binding document and every id it names
    sources.py behaviour <slice-dir>                writes <slice-dir>/dod.behaviour.json: the DoD without its design
    sources.py stale <slice-dir> <planning>         binding documents changed since the DoD's design was made
    sources.py setup <slice-dir>                    merges <slice-dir>/setup.json (the tests agent's setup and
                                                    teardown steps) into dod.json

Run from the code folder root. A binding document is one the planner's catalog marks `build: binding` whose output
exists in the planning folder, plus those the catalog cannot name by path: the architecture decisions
(.elixa/architecture.json), the decision log (.elixa/decisions.json, Elixa's; or the ADR files of a project from before
it), and the solution architecture, the data model and the prototype in effect (their refs in the newest planner run's
inputs.json: a supplied file, or the generated one a person approved).

`check` rules (each problem is one line; exit 1 when there is any):
- every binding document present has a row in dod.json `design.sources` ({source, path, fingerprint, applies: [ids],
  none_because}), with `applies` or `none_because`;
- every id a row lists is cited by an item (`source` of its behaviour half, or `design.source`), or is listed in
  `design.not_checkable` with a reason;
- an item with a `design` half has a design statement, its own source ids and its own check.
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List

CATALOG = Path(__file__).resolve().parents[2] / "planner" / "catalog.json"
# the generated or supplied inputs that are sources in their own right; their generators are not listed again
INPUT_SOURCES = {"data-model": "data model", "prototype": "prototype", "architecture": "solution architecture"}
BY_INPUT = {"data-model-generate", "prototype-generate", "prototype-refresh", "architecture-generate"}


def fingerprint(path: Path) -> str:
    """sha256 of a file, or of a folder's files (sorted relative paths and contents); "missing" when absent."""
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if path.is_dir():
        h = hashlib.sha256()
        for f in sorted(p for p in path.rglob("*") if p.is_file() and ".git" not in p.parts):
            h.update(str(f.relative_to(path)).encode())
            h.update(f.read_bytes())
        return h.hexdigest()
    return "missing"


def _run_order(name: str):
    """A run key YYYY-MM-DD[-n] as (date, n): as text, -10 would sort before -2."""
    date, _, n = name[:10], name[10:11], name[11:]
    return (date, int(n) if n.isdigit() else 0)


def _last_inputs(planning: Path) -> Dict[str, str]:
    """The refs of the data model and prototype in effect: the newest planner run that has an inventory (a run in
    progress counts: its plan was approved with these inputs)."""
    prof = planning / ".elixa" / "planner.json"
    runs = (json.loads(prof.read_text()).get("paths") or {}).get("runs") if prof.is_file() else None
    rdir = planning / (runs or ".elixa/planner/runs")
    found = sorted((d for d in rdir.glob("*") if (d / "inputs.json").is_file()), key=lambda d: _run_order(d.name))
    if not found:
        return {}
    data = json.loads((found[-1] / "inputs.json").read_text())
    items = data.get("inputs", data) if isinstance(data, dict) else data
    out = {}
    for i in items if isinstance(items, list) else []:
        if i.get("type") in INPUT_SOURCES and i.get("status") in ("supplied", "default") and i.get("ref"):
            out[i["type"]] = i["ref"]
    return out


def binding(planning: Path) -> List[Dict[str, str]]:
    cat = json.loads(CATALOG.read_text())
    out = []
    arch = planning / ".elixa" / "architecture.json"
    if arch.is_file():
        out.append({"source": "architecture-decisions", "title": "Architecture decisions",
                    "path": ".elixa/architecture.json", "use": "every answer and other constraint the slice touches"})
    # the decision log, held by Elixa (2026-11-16): accepted ADRs bind the slice; a proposed one is not decided yet.
    # A project from before the log still has its ADR files, which bind until they are imported into Elixa.
    log = planning / ".elixa" / "decisions.json"
    if log.is_file() and (json.loads(log.read_text()).get("records") or []):
        out.append({"source": "decisions", "title": "Decision log", "path": ".elixa/decisions.json",
                    "use": "the accepted ADRs the slice follows (ADR-); a proposed one it needs blocks it"})
    elif (planning / "docs" / "deliverables" / "decisions").is_dir():
        out.append({"source": "decisions", "title": "Decisions (ADR files, before the decision log)",
                    "path": "docs/deliverables/decisions", "use": "the ADRs the slice follows (ADR-)"})
    for t, ref in _last_inputs(planning).items():
        if (planning / ref).exists():
            use = {"data-model": "tables and fields", "prototype": "the screens and their states",
                   "architecture": "the parts, flows and design decisions (D-) the slice belongs to"}[t]
            out.append({"source": t, "title": INPUT_SOURCES[t].capitalize(), "path": ref, "use": use})
    for d in cat["deliverables"]:
        if d.get("build") != "binding" or d["id"] in BY_INPUT:
            continue
        for o in d.get("outputs") or []:
            if "<runId>" not in o and (planning / o).exists():
                out.append({"source": d["id"], "title": d.get("shortTitle") or d["title"], "path": o,
                            "use": d.get("buildUse", "")})
                break
    for b in out:
        b["fingerprint"] = fingerprint(planning / b["path"])
    return out


def _dod(sdir: Path) -> dict:
    return json.loads((sdir / "dod.json").read_text())


def check(sdir: Path, planning: Path) -> List[str]:
    dod = _dod(sdir)
    design = dod.get("design") or {}
    rows = {r.get("source"): r for r in design.get("sources") or []}
    problems = []
    for b in binding(planning):
        r = rows.get(b["source"])
        if r is None:
            problems.append(f"{b['source']} ({b['path']}): no row in design.sources: say what applies to this slice, "
                            "or 'none_because'")
        elif not (r.get("applies") or r.get("none_because")):
            problems.append(f"{b['source']}: the row has neither 'applies' nor 'none_because'")
    cited = set()
    for it in dod.get("items") or []:
        cited.update(it.get("source") or [])
        d = it.get("design")
        if d:
            cited.update(d.get("source") or [])
            if not d.get("statement") or not d.get("source") or not d.get("check"):
                problems.append(f"{it['id']}: its design half needs a statement, its source ids and its own check")
    excused = {x.get("id") for x in design.get("not_checkable") or [] if x.get("why")}
    for src, r in rows.items():
        for i in r.get("applies") or []:
            if i not in cited and i not in excused:
                problems.append(f"{src}: '{i}' applies to this slice but no item cites it (cite it, or list it in "
                                "design.not_checkable with why)")
    return problems


def behaviour(sdir: Path) -> Path:
    """The DoD as the tests agent may see it: the design section and every design half removed."""
    dod = _dod(sdir)
    dod.pop("design", None)
    items = []
    for it in dod.get("items") or []:
        if it.get("kind") == "design":
            continue                     # a slice-level design item is checked by conformance checks only
        it = {k: v for k, v in it.items() if k != "design"}
        items.append(it)
    dod["items"] = items
    out = sdir / "dod.behaviour.json"
    out.write_text(json.dumps(dod, indent=1))
    return out


def merge_setup(sdir: Path) -> dict:
    """The tests agent never opens dod.json (it holds the design): it writes its setup and teardown steps to
    setup.json, and this puts them into dod.json."""
    f = sdir / "setup.json"
    if not f.is_file():
        return {"merged": False, "why": "no setup.json"}
    steps = json.loads(f.read_text())
    dod = _dod(sdir)
    for k in ("setup", "teardown", "howToRun"):
        if k in steps:
            dod[k] = steps[k]
    (sdir / "dod.json").write_text(json.dumps(dod, indent=1))
    return {"merged": True, "setup": len(dod.get("setup") or []), "teardown": len(dod.get("teardown") or [])}


def stale(sdir: Path, planning: Path) -> List[Dict[str, object]]:
    dod = _dod(sdir)
    rows = (dod.get("design") or {}).get("sources") or []
    out = []
    for r in rows:
        if not r.get("path") or not r.get("fingerprint"):
            continue
        now = fingerprint(planning / r["path"])
        if now != r["fingerprint"]:
            ids = set(r.get("applies") or [])
            items = [it["id"] for it in dod.get("items") or []
                     if ids & set((it.get("source") or []) + ((it.get("design") or {}).get("source") or []))]
            out.append({"source": r.get("source"), "path": r["path"], "items": items,
                        "missing": now == "missing"})
    return out


def main() -> None:
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "list" and len(a) == 2:
        print(json.dumps(binding(Path(a[1]).resolve()), indent=1))
    elif a[0] == "check" and len(a) == 3:
        p = check(Path(a[1]), Path(a[2]).resolve())
        print("\n".join(p) if p else "ok: every binding document and every id it names is accounted for")
        sys.exit(1 if p else 0)
    elif a[0] == "behaviour" and len(a) == 2:
        print(behaviour(Path(a[1])))
    elif a[0] == "setup" and len(a) == 2:
        print(json.dumps(merge_setup(Path(a[1]))))
    elif a[0] == "stale" and len(a) == 3:
        print(json.dumps(stale(Path(a[1]), Path(a[2]).resolve())))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
