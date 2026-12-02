#!/usr/bin/env python3
"""The layer check: every cross-cutting layer the architecture names is real code, tested, and fenced by a rule.

Why (Elixa tasks/todo.md 5a item 20, Bharath 2026-11-24: the layers "like caching auth" must be taken care of). In
PromoEngine v3 the architecture covered sign-in, errors, observability, resilience and the AI gateway in prose, and
the code did not follow: the gap was between the architecture and the code. A line in the skill ("build the platform
pieces, each with a test") can be skipped; this script cannot. It does not run tests (sprint_test.py does); it checks
that, for each layer, the three things exist and point at each other:

  1. a named place in the code: builder.json `layers[].where`, paths that exist, and named in .elixa/memory.md
     (row sessions read the memory file, not builder.json, so the place must be there too);
  2. at least one test that exercises it: `layers[].tests`, files that exist and name the layer's code (the stem of a
     `where` path), and that are not rule files;
  3. an architecture rule that stops a feature going around it: `layers[].rules`, each {file, name} with the name
     inside the file and the file run by `sprintTest.architecture`; or {none, decidedBy} when a person decided the
     layer cannot be fenced by a rule.

Where the list of layers comes from: the planner writes it at the end of the architecture, as `layers` in
`<planning>/architecture-generated/architecture.json` ({id, name, needed, part, job, rule, why}). A project with a
supplied architecture document has no such list; then sprint zero writes each layer's `name` and `needed` into
builder.json itself and names the document in `layersSource`. Either way the six common layers (STANDARD below) must
each be decided, as needed or not needed with a reason: a layer nobody decided is the gap this check exists for.

    python3 layer_check.py            from the code folder; prints the problems; exit 0 none, 1 some

process_check.py end runs the same function (`problems`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# The layers almost every web application has. Each must be decided (needed, or not needed with why); the architecture
# adds its own (ai-gateway, audit, jobs, files, ...).
STANDARD = {
    "auth": "sign-in and authorisation",
    "errors": "error handling (one error format)",
    "logging": "logging and tracing",
    "config": "configuration and secrets",
    "cache": "cache",
    "http-client": "HTTP client for outside calls (time-outs, retries)",
}


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="ignore")
    except OSError:
        return ""


def _stem(path: str) -> str:
    """The name a test or a memory line would use for a code path: `.../AiGateway.java` -> AiGateway, `src/api.ts` ->
    api, a folder -> its own name."""
    name = Path(path.rstrip("/")).name
    return name.split(".")[0] or name


def planned_layers(planning: Path, profile: dict) -> tuple:
    """(layers, problems). The planner's list when it exists; else the builder.json entries, which then carry their
    own name and needed, with `layersSource` naming the supplied document."""
    arch = _load(planning / "architecture-generated" / "architecture.json") or {}
    if isinstance(arch.get("layers"), list) and arch["layers"]:
        return arch["layers"], []
    own = profile.get("layers") or []
    src = profile.get("layersSource")
    probs = []
    if not src:
        probs.append("the architecture has no machine-readable layer list (architecture-generated/architecture.json "
                     "\"layers\", written by the planner) and builder.json names no \"layersSource\" (the supplied "
                     "architecture document sprint zero read the layers from)")
    elif not (planning / src).exists() and not Path(src).expanduser().exists():
        probs.append(f"builder.json layersSource {src!r} does not exist")
    return own, probs


def problems(code: Path, profile: dict, done_rows: set = None) -> list:
    """The layer problems of a code folder, as printable lines.

    A builder.json layer entry may say `deferred_to: "<row key>"` (2026-12-02): the plan builds that layer in that
    row (the CRM App's new cache layer, built with RQ-085 in SL-13). While the row is not done the layer is passed
    with no check; once it is done the layer is checked like any other. done_rows: the keys of the rows that are
    done on the board, or None when the board could not be read (then a deferral does not count).
    """
    planning = Path(profile.get("planningRoot") or ".").expanduser()
    layers, out = planned_layers(planning, profile)
    by_id = {}
    for lay in layers:
        if lay.get("id"):
            by_id[lay["id"]] = lay
    for sid, what in STANDARD.items():
        if sid not in by_id:
            out.append(f"layer {sid} ({what}) is not decided: the list must say needed, or not needed and why")
    built = {b.get("id"): b for b in (profile.get("layers") or []) if b.get("id")}
    memory = _read(code / ".elixa" / "memory.md")
    arch_cmd = (profile.get("sprintTest") or {}).get("architecture") or ""
    for lid, lay in by_id.items():
        label = f"layer {lid}"
        needed = lay.get("needed", True)
        if needed is False:
            if not str(lay.get("why") or "").strip():
                out.append(f"{label} is marked not needed without a why")
            continue
        b = built.get(lid)
        if b and b.get("deferred_to"):
            if done_rows is None:
                out.append(f"{label} is deferred to {b['deferred_to']}, but the board could not be read to confirm it "
                           "is still open")
                continue
            if b["deferred_to"] not in done_rows:
                continue                    # built by a planned row that is still open
        if not b:
            out.append(f"{label} ({lay.get('name') or STANDARD.get(lid, '')}) has no entry in builder.json \"layers\" "
                       f"(sprint zero builds it and records where, tests and rules)")
            continue
        where = [w for w in (b.get("where") or []) if w]
        if not where:
            out.append(f"{label}: no \"where\" (the code that is the layer)")
        missing = [w for w in where if not (code / w).exists()]
        out += [f"{label}: where {w} does not exist" for w in missing]
        stems = {_stem(w) for w in where if w not in missing}
        if stems and not any(re.search(rf"\b{re.escape(s)}\b", memory) for s in stems):
            out.append(f"{label}: .elixa/memory.md does not name its code ({', '.join(sorted(stems))}); row sessions "
                       f"read the memory file, so the place must be written there")
        rule_files = {r.get("file") for r in (b.get("rules") or []) if r.get("file")}
        tests = [t for t in (b.get("tests") or []) if t]
        if not tests:
            out.append(f"{label}: no test that exercises it")
        for t in tests:
            text = _read(code / t)
            if not (code / t).is_file():
                out.append(f"{label}: test {t} does not exist")
            elif t in rule_files:
                out.append(f"{label}: test {t} is a rule file; a rule fences the layer, it does not exercise it")
            elif stems and not any(re.search(rf"\b{re.escape(s)}\b", text) for s in stems):
                out.append(f"{label}: test {t} does not name the layer's code ({', '.join(sorted(stems))})")
        rules = b.get("rules") or []
        if not rules:
            out.append(f"{label}: no architecture rule stops a feature going around it "
                       f"(the architecture's rule: {lay.get('rule') or 'not written'})")
        for r in rules:
            if r.get("none") is not None:
                if not str(r.get("none")).strip() or not str(r.get("decidedBy") or "").strip():
                    out.append(f"{label}: a rule marked none needs the reason and \"decidedBy\" (the person)")
                continue
            f, name = r.get("file"), r.get("name")
            if not f or not name:
                out.append(f"{label}: a rule needs \"file\" and \"name\" (or none + decidedBy)")
                continue
            text = _read(code / f)
            if not (code / f).is_file():
                out.append(f"{label}: rule file {f} does not exist")
            elif name not in text:
                out.append(f"{label}: rule {name!r} is not in {f}")
            elif _stem(f) not in arch_cmd and Path(f).name not in arch_cmd:
                out.append(f"{label}: rule file {f} is not run by sprintTest.architecture ({arch_cmd!r})")
    return out


def main() -> int:
    code = Path.cwd()
    profile = _load(code / ".elixa" / "builder.json") or {}
    if not profile:
        print("no .elixa/builder.json: run from the code folder after /builder init")
        return 2
    probs = problems(code, profile)
    for p in probs:
        print(f"- {p}")
    print(f"layer check: {'OK' if not probs else f'{len(probs)} problem(s)'}")
    return 0 if not probs else 1


if __name__ == "__main__":
    sys.exit(main())
