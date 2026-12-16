"""The decision log, and the manifest that records what the prototype was made from.

    python3 finish.py log --root <planning folder> --proto <prototype folder>
    python3 finish.py manifest --root <planning folder> --proto <prototype folder> --mode made|updated|update [--supplied <folder>] [--version <v>]
    (update: a prototype update; the baseline's mode, supplied and made_at are kept, last_update is added)
    python3 finish.py stale --root <planning folder>
    python3 finish.py time --root <planning folder> --step <name>

time records that a step starts now in .prototype/timings.json (the previous step ends when the next starts; "end"
closes the last); the manifest carries each step's minutes, so every run shows where its time went.

log merges .prototype/decisions/<group>.json into .prototype/decisions.json and renders it ([{id: "PD-01", action: "add|remove|change", item, requirement, why, screens}])
as <proto>/prototype-decisions.md, checking every entry has an action, a reason and, for an addition, a requirement.
manifest writes .prototype/manifest.json: the prototype folder, how it came about, a sha of every input it read
(requirements, design system, discovery's design notes, the supplied prototype), the counts from the coverage, crawl
and assertion results, and the decisions. stale prints the inputs that changed since (exit 1 when any did).
"""
import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

# what the prototype is made from: the requirement files Elixa also watches (core/planner/prototype_stage.py
# REQUIREMENT_FILES, the planner's stories included: CRM), the design (the whole design-system folder: DESIGN.md and
# the Figma frames), and the review exports a prototype update reads (PROTOTYPE-UPDATE-DESIGN-2026-12-16)
INPUTS = ["inputs/discovery/brd.json", "docs/requirements/stories.json", "docs/analysis/requirements-documents.json",
          "docs/analysis/requirements-excel.json", "inputs/requirements.json",
          "inputs/discovery/design.md", "inputs/design-system", "DESIGN.md", "standards/DESIGN.md",
          "inputs/prototype-review", ".prototype/people.json"]


def sha(p: Path) -> str:
    if p.is_dir():
        h = hashlib.sha256()
        for f in sorted(p.rglob("*")):
            if f.is_file() and "results" not in f.parts:
                h.update(f.read_bytes())
        return h.hexdigest()
    return hashlib.sha256(p.read_bytes()).hexdigest()


def log(root: Path, proto: Path) -> int:
    p = root / ".prototype" / "decisions.json"
    entries = json.loads(p.read_text()) if p.is_file() else []
    have = {e.get("id") for e in entries}
    for g in sorted((root / ".prototype" / "decisions").glob("*.json")):  # each fixer's own log, merged once
        entries += [e for e in json.loads(g.read_text()) if e.get("id") not in have]
    p.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n")
    bad = [e.get("id", "?") for e in entries if not e.get("action") or not e.get("why")
           or (e.get("action") == "add" and not e.get("requirement"))]
    md = ["# Prototype decisions", "",
          "Every change the prototype stage made, and why. Each can be reversed: a removal brought back becomes a "
          "requirement to add.", "", "| Id | Action | What | Requirement | Why | Screens |", "|---|---|---|---|---|---|"]
    md += [f"| {e.get('id')} | {e.get('action')} | {e.get('item', '')} | {e.get('requirement', '')} | {e.get('why', '')} | "
           f"{', '.join(e.get('screens', []))} |" for e in entries]
    (proto / "prototype-decisions.md").write_text("\n".join(md) + "\n")
    from collections import Counter
    c = Counter(e.get("action") for e in entries)
    print(f"{'OK' if not bad else 'INCOMPLETE'} {len(entries)} decisions ({', '.join(f'{k} {v}' for k, v in c.items())})"
          + (f"; missing action, reason or requirement: {bad}" if bad else ""))
    return 1 if bad else 0


def manifest(root: Path, proto: Path, mode: str, supplied: str, version: int = None) -> int:
    def j(p):
        return json.loads(p.read_text()) if p.is_file() else None
    ins = {rel: sha(root / rel) for rel in INPUTS if (root / rel).exists()}
    if supplied:
        ins["supplied:" + supplied] = sha(Path(supplied) if Path(supplied).is_absolute() else root / supplied)
    cov = j(proto / "coverage.json") or {}
    crawls = {p.stem[6:]: {k: (len(v) if isinstance(v, list) else v) for k, v in j(p).items()
                           if k in ("pages", "clicks", "formSubmits", "notFound", "dead", "errors")}
              for p in sorted((proto / "results").glob("crawl-*.json")) if not p.stem.endswith(("-part", ".progress"))}
    asr = j(proto / "results" / "assertions.json") or {}
    dec = j(root / ".prototype" / "decisions.json") or []
    m = {"prototype": str(proto.relative_to(root)) if proto.is_relative_to(root) else str(proto), "mode": mode,
         "supplied": supplied or None, "made_at": datetime.datetime.now().isoformat(timespec="seconds"), "inputs": ins,
         "screens": cov.get("screens"), "coverage": cov.get("counts"), "must": cov.get("must"),
         "missing": len(cov.get("missing", [])), "failing": cov.get("failing", []), "crawl": crawls,
         "timings": minutes(root),
         "assertions": {"passed": asr.get("passed"), "failed": asr.get("failed"),
                        "rule_tests": sum(1 for t in asr.get("tests", []) if t.get("kind") == "rule")},
         "decisions": len(dec)}
    old = j(root / ".prototype" / "manifest.json") or {}
    if mode == "update":
        # a prototype update (PROTOTYPING-DESIGN-2026-12-16): the baseline keeps how and when it was made; the update
        # is recorded beside it, so Setup never reads a later update as the way the baseline was made
        m.update({k: old.get(k) for k in ("mode", "supplied", "made_at")})
        m["mode"] = m["mode"] or "made"
        m["last_update"] = {"version": version, "at": datetime.datetime.now().isoformat(timespec="seconds")}
    (root / ".prototype" / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    print(f"OK manifest: {m['screens']} screens, {m['missing']} missing, {m['assertions']['passed']} tests passed, "
          f"{len(dec)} decisions")
    return 0


def timing(root: Path, step: str) -> int:
    p = root / ".prototype" / "timings.json"
    t = json.loads(p.read_text()) if p.is_file() else []
    t.append({"step": step, "at": datetime.datetime.now().isoformat(timespec="seconds")})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(t, indent=2) + "\n")
    print(f"OK {step} at {t[-1]['at']}")
    return 0


def minutes(root: Path) -> list:
    p = root / ".prototype" / "timings.json"
    t = json.loads(p.read_text()) if p.is_file() else []
    at = [datetime.datetime.fromisoformat(x["at"]) for x in t]
    return [{"step": t[i]["step"], "minutes": round((at[i + 1] - at[i]).total_seconds() / 60, 1)}
            for i in range(len(t) - 1) if t[i]["step"] != "end"]


def stale(root: Path) -> int:
    p = root / ".prototype" / "manifest.json"
    if not p.is_file():
        print("NO PROTOTYPE")
        return 1
    m = json.loads(p.read_text())
    changed = [k for k, v in m["inputs"].items() if not k.startswith("supplied:") and
               (not (root / k).exists() or sha(root / k) != v)]
    changed += [rel for rel in INPUTS if (root / rel).exists() and rel not in m["inputs"]]
    print("CURRENT" if not changed else "STALE: " + ", ".join(changed))
    return 1 if changed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["log", "manifest", "stale", "time"])
    ap.add_argument("--step", default="end")
    ap.add_argument("--root", required=True)
    ap.add_argument("--proto")
    ap.add_argument("--mode", default="made")
    ap.add_argument("--supplied", default="")
    ap.add_argument("--version", type=int, help="manifest --mode update: the version the update made")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    proto = None
    if a.proto:
        proto = Path(a.proto) if Path(a.proto).is_absolute() else root / a.proto
    sys.exit({"time": lambda: timing(root, a.step), "log": lambda: log(root, proto), "manifest": lambda: manifest(root, proto, a.mode, a.supplied, a.version),
              "stale": lambda: stale(root)}[a.cmd]())
