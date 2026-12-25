#!/usr/bin/env python3
"""Check the story designs (and the feature designs) against the planner documents they are made from.

    cd <project> && python3 <skill>/scripts/design_check.py [--index docs/deliverables/feature-designs/index.json]
                                                           [--brief DR-013]

Why (Elixa tasks/todo.md 5c item 18, Bharath 2026-11-28): the CRM App's SL-01 shipped smart search without vectors,
although req.md says contacts are kept in a vector database and the accepted decisions say how. No written design tied
the story to the decision, so each row session worked the design out in its head. Every story now has a short design
section (prompts/feature-design.md, part A), and this script checks the things a model reviewer checks badly, the same
way every time:

1. **Every story has a design, in its tier** (2026-12-08, Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section
   2.3). Each story of the register (not removed) is in index.json `stories`, its file exists, the file has a heading
   naming the story. A plain story has four parts (where it goes, touches existing code, how it is tested, open
   questions) in at most 2,500 characters; a story of a complex feature (index.json `designs`) names that feature
   design (FD- id) and adds "Rests on" and "Flow", and "Threats" when the feature is of kind security, in at most
   6,000. The index holds the key-flow list (`keyFlows`, 3 to 5 journeys across features: the smoke tests' list).
2. **Every id it cites exists**: ADR (decision log), NFR (NFR baseline), RK and TM while a risks or threat-model
   document still exists (they are retired), F- (a flow of a feature design or the architecture), the parts on its
   `- Parts:` line (architecture.json parts), the operations on its
   `- Operations:` line (an operationId of docs/deliverables/api/*.yaml, or an operation of a part), the tables on its
   `- Tables:` line (schema.sql), the layers on its `- Layers:` line (architecture.json layers, section 13).
3. **It does not go around an accepted decision.** A design that rests on a superseded or rejected ADR fails. And a
   design must cite every accepted ADR that binds its story: an ADR whose record names the story, or one cited (as
   ADR-nn, or as the architecture's D-nn) in the section of a flow that carries the story. Being silent on a binding
   decision is how SL-01 lost its vectors; citing it (even to say why it does not apply) is cheap. Whether the text
   agrees with the decision is the reviewer's to judge: `--brief <story>` prints the binding ADRs' decision text next
   to the design, so that comparison costs one read.

Each finding is one line: FAIL (a reviewer's blocker) or WARN (worth a look). The last line is JSON
{ok, fails, warns, stories, designed, features}. Exit 1 when anything FAILs. Standard library only; paths are relative
to the project folder (the current directory, or PLANNER_ROOT). A source document that does not exist is reported once
(WARN) and its ids are then not checked, never passed silently.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

# the parts of a story design, as `###` headings inside the story's section: (a word the heading holds, its name)
PLAIN_PARTS = [("where", "Where it goes"), ("touches", "Touches existing code"), ("test", "How it is tested"),
               ("open", "Open questions")]
COMPLEX_PARTS = PLAIN_PARTS + [("rests on", "Rests on"), ("flow", "Flow")]
SECURITY_PART = ("threat", "Threats")
MAX_CHARS = 6000          # the builder's pack carries a part up to this size (Elixa story_pack.PART_CAP)
MAX_PLAIN = 2500          # a plain story's design is about 1,000 characters; this is the hard limit
DEAD = {"superseded", "rejected"}
GONE = {"removed", "rejected", "withdrawn", "superseded", "deleted"}
STORY = r"\b[A-Z]{2,3}-\d{3}\b"
NONE = {"", "none", "-", "n/a", "nothing"}


SERVICE_ONLY = {"G6", "G7", "G8", "G9", "G10"}


def ids(text: str, prefix: str) -> Set[str]:
    return set(re.findall(rf"\b{prefix}-\d{{1,4}}\b", text))


def read(root: Path, rel: Optional[str]) -> Optional[str]:
    if not rel:
        return None
    p = root / rel
    if p.is_file():
        return p.read_text(encoding="utf-8", errors="replace")
    if p.is_dir():
        return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in sorted(p.rglob("*.md")))
    return None


def load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def architecture_paths(root: Path) -> tuple:
    """(the architecture document, its architecture.json): the profile's architectureDoc, else the generated one."""
    prof = load(root / ".elixa" / "planner.json") or {}
    cands = [(prof.get("paths") or {}).get("architectureDoc"), "architecture-generated/ARCHITECTURE.md",
             "docs/architecture/architecture.md"]
    doc = next((c for c in cands if c and (root / c).exists()), None)
    js = None
    for c in ([str(Path(doc) / "architecture.json") if doc and (root / doc).is_dir() else None,
               str(Path(doc).parent / "architecture.json") if doc else None,
               "architecture-generated/architecture.json"]):
        if c and (root / c).is_file():
            js = c
            break
    return doc, js


def sections(md: str, level: int = 2) -> List[tuple]:
    """(heading, body) for every heading of exactly `level` (# count), outside code fences."""
    out, cur, fence = [], None, False
    mark = "#" * level + " "
    for ln in md.splitlines():
        if re.match(r"^\s*(```|~~~)", ln):
            fence = not fence
        if not fence and ln.startswith(mark):
            cur = [ln[len(mark):].strip(), []]
            out.append(cur)
            continue
        if not fence and re.match(rf"^#{{1,{level - 1}}} ", ln):
            cur = None
            continue
        if cur is not None:
            cur[1].append(ln)
    return [(h, "\n".join(b)) for h, b in out]


def story_section(md: str, key: str) -> Optional[str]:
    """The section whose `##` heading names the story (to the next `##` or higher heading), heading included."""
    for h, body in sections(md, 2):
        if re.search(rf"\b{re.escape(key)}\b", h):
            return f"## {h}\n{body}"
    return None


def line_items(text: str, label: str) -> Optional[List[str]]:
    """The items of a `- <label>: a, b (why)` line; None when there is no such line. Backticks and brackets go."""
    m = re.search(rf"^\s*[-*]\s*\**{label}\**\s*:\s*(.*)$", text, re.M | re.I)
    if not m:
        return None
    raw = re.sub(r"\([^)]*\)", "", m.group(1))
    items = [re.sub(r"[`*\[\]]", "", x).strip().strip(".") for x in re.split(r"[,;]", raw)]
    return [x.split()[0] for x in items if x and x.lower() not in NONE]


def line_facts(text: str) -> Optional[List[str]]:
    """The answers of the `- Facts:` line, whole ids: "G7@service:payments,env:test" is one. None without the line."""
    m = re.search(r"^\s*[-*]\s*\**Facts\**\s*:\s*(.*)$", text, re.M | re.I)
    return None if not m else re.findall(r"\b[A-Z]\d{1,2}(?:@[a-z]+:[\w-]+(?:,[a-z]+:[\w-]+)*)?(?![\w-])", m.group(1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--index", default="docs/deliverables/feature-designs/index.json")
    ap.add_argument("--register", default="docs/requirements/register.json")
    ap.add_argument("--decisions", default=".elixa/decisions.json")
    ap.add_argument("--answers", default=".elixa/architecture.json")
    ap.add_argument("--decision-log", default="docs/deliverables/decision-log.md")
    ap.add_argument("--risks", default="docs/deliverables/risks.md")
    ap.add_argument("--threats", default="docs/deliverables/threat-model.md")
    ap.add_argument("--nfr", default="docs/deliverables/nfr-baseline.md")
    ap.add_argument("--api", default="docs/deliverables/api")
    ap.add_argument("--schema", default="data-model-generated/schema.sql")
    ap.add_argument("--brief", metavar="STORY", help="print the story's design and its binding decisions, then stop")
    a = ap.parse_args()
    root = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()
    fails: List[str] = []
    warns: List[str] = []

    idx = load(root / a.index)
    if not isinstance(idx, dict):
        print(f"FAIL {a.index} is missing or not JSON (the feature-designs deliverable writes it)")
        print(json.dumps({"ok": False, "fails": 1, "warns": 0}))
        sys.exit(1)
    entries = idx.get("stories")
    if not isinstance(entries, list):
        fails.append("index.json has no \"stories\" list (one entry per story: {story, file, feature})")
        entries = []
    of_story = {e.get("story"): e for e in entries if isinstance(e, dict) and e.get("story")}
    features = [d for d in (idx.get("designs") or []) if isinstance(d, dict)]
    fd_of: Dict[str, str] = {}
    kinds_of: Dict[str, Set[str]] = {}
    for d in features:
        kinds_of[d.get("id")] = {str(k).lower() for k in d.get("kinds") or []}
        f = d.get("file") or ""
        if not f or not (root / f).is_file():
            fails.append(f"feature design {d.get('id')}: its file {f!r} does not exist")
        for s in d.get("stories") or []:
            fd_of[s] = d.get("id")

    # ── what exists ──
    reg = load(root / a.register)
    stories: Dict[str, dict] = {}
    if isinstance(reg, dict):
        for it in reg.get("items") or []:
            if it.get("id") and str(it.get("status") or "").lower() not in GONE:
                stories[it["id"]] = it
    else:
        fails.append(f"{a.register} is missing or not JSON: no list of stories to check against")
    status: Dict[str, str] = {}
    origin: Dict[str, List[str]] = {}
    adr_text: Dict[str, str] = {}
    dec = load(root / a.decisions)
    for r in (dec or {}).get("records") or []:
        aid = r.get("adr_id")
        if not aid:
            continue
        status[aid] = str(r.get("status") or "").lower()
        adr_text[aid] = f"{r.get('title') or ''}: {r.get('decision') or ''}"
        m = re.match(r"architecture:(D-\d+)", str(r.get("origin") or ""))
        if m:
            origin.setdefault(m.group(1), []).append(aid)
    log_md = read(root, a.decision_log)
    known: Dict[str, Optional[Set[str]]] = {}
    known["ADR"] = (set(status) | (ids(log_md, "ADR") if log_md else set())) if (status or log_md) else None
    for prefix, rel in (("RK", a.risks), ("TM", a.threats), ("NFR", a.nfr)):
        t = read(root, rel)
        known[prefix] = ids(t, prefix) if t is not None else None
    doc_rel, js_rel = architecture_paths(root)
    arch_md = read(root, doc_rel) or ""
    arch = load(root / js_rel) if js_rel else None
    arch = arch if isinstance(arch, dict) else {}
    known["F"] = (ids(arch_md, "F") | {f.get("id") for f in arch.get("flows") or [] if f.get("id")}) \
        if (arch_md or arch.get("flows")) else None
    parts = {str(p.get("id") or p.get("name")).lower() for p in arch.get("parts") or []} or None
    layers = {str(x.get("id")).lower() for x in arch.get("layers") or [] if x.get("id")} or None
    ops: Set[str] = set()
    api = root / a.api
    for y in sorted(api.glob("*.y*ml")) if api.is_dir() else []:
        ops |= set(re.findall(r"operationId:\s*['\"]?([\w.-]+)", y.read_text(errors="replace")))
    part_ops = {o for p in arch.get("parts") or [] for o in p.get("operations") or []}
    schema = read(root, a.schema)
    tables = ({t.split(".")[-1].strip('"').lower() for t in
               re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?([\w.\"]+)", schema or "", re.I)}
              if schema is not None else None)
    for what, val, rel in (("ADR", known["ADR"], a.decisions), ("NFR", known["NFR"], a.nfr),
                           ("part", parts, js_rel or "architecture.json"),
                           ("layer", layers, (js_rel or "architecture.json") + " layers"),
                           ("table", tables, a.schema)):
        if val is None:
            warns.append(f"{rel} not found: {what} ids are not checked")
    if not ops:
        warns.append(f"no operationId found under {a.api}: operations are not checked")

    given = load(root / a.answers)
    answers = services = None
    if isinstance(given, dict):
        services = {str(s.get("id")).lower() for s in given.get("services") or []}
        envs = {str(e.get("id")).lower() for e in given.get("environments") or []}
        # G6 to G10 are asked only for a service, so they are in `scoped` alone
        answers = {str(x.get("id")).split("@")[0] for k in ("answers", "scoped", "engineering", "nfr") for x in given.get(k) or []} | SERVICE_ONLY

        def exists(fact: str) -> bool:
            qid, _, rest = fact.partition("@")
            sc = dict(p.split(":", 1) for p in rest.split(",") if ":" in p)
            return qid in answers and sc.get("env", "") in envs | {""} and sc.get("service", "") in services | {""} \
                and not (qid in SERVICE_ONLY and "service" not in sc)
    elif idx.get("factsContract"):
        warns.append(f"{a.answers} not found: architecture answers and services are not checked")

    # ── which accepted decisions bind each story ──
    def accepted(aid: str, seen=()) -> List[str]:
        """The accepted ADR an id stands for: itself, or what replaced it (superseded_by), followed to the end."""
        if status.get(aid) == "accepted":
            return [aid]
        for r in (dec or {}).get("records") or []:
            if r.get("adr_id") == aid and r.get("superseded_by") and r["superseded_by"] not in seen:
                return accepted(r["superseded_by"], seen + (aid,))
        return []

    flow_text: Dict[str, str] = {}
    flow_stories: Dict[str, Set[str]] = {}
    for h, body in sections(arch_md, 3):
        m = re.search(r"\bF-\d{1,4}\b", h)
        if m and re.search(r"flow", h, re.I):
            flow_text[m.group(0)] = h + "\n" + body
            flow_stories.setdefault(m.group(0), set()).update(re.findall(STORY, h))
    for f in arch.get("flows") or []:
        if f.get("id"):
            flow_stories.setdefault(f["id"], set()).update(f.get("stories") or [])
            flow_text.setdefault(f["id"], json.dumps(f))

    def binding(key: str) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for r in (dec or {}).get("records") or []:
            blob = " ".join(str(r.get(k) or "") for k in ("title", "context", "decision", "consequences"))
            if r.get("adr_id") and status.get(r["adr_id"]) == "accepted" and re.search(rf"\b{key}\b", blob):
                out.setdefault(r["adr_id"], "its record names the story")
        for fid, ss in sorted(flow_stories.items()):
            if key not in ss:
                continue
            t = flow_text.get(fid, "")
            for aid in sorted(ids(t, "ADR")):
                for acc in accepted(aid):
                    out.setdefault(acc, f"cited in flow {fid}")
            for d in sorted(ids(t, "D")):
                for aid in origin.get(d, []):
                    for acc in accepted(aid):
                        out.setdefault(acc, f"flow {fid} cites {d}")
        return out

    if a.brief:
        key = a.brief
        e = of_story.get(key) or {}
        sec = story_section(read(root, e.get("file")) or "", key) if e.get("file") else None
        print(sec or f"(no design section for {key})")
        print("\n--- accepted decisions that bind it ---")
        for aid, why in sorted(binding(key).items()):
            print(f"{aid} ({why}): {adr_text.get(aid, '')}")
        return

    # ── each story ──
    designed = 0
    for key in sorted(stories):
        e = of_story.get(key)
        if not e:
            fails.append(f"{key} has no story design (no entry in index.json \"stories\")")
            continue
        rel = e.get("file") or ""
        md = read(root, rel)
        if md is None:
            fails.append(f"{key}: its design file {rel!r} does not exist")
            continue
        sec = story_section(md, key)
        if sec is None:
            fails.append(f"{key}: {rel} has no '## ' heading naming {key}")
            continue
        designed += 1
        complex_ = key in fd_of
        cap = MAX_CHARS if complex_ else MAX_PLAIN
        if len(sec) > cap:
            fails.append(f"{key}: its design is {len(sec)} characters; a {'complex' if complex_ else 'plain'} story's "
                         f"limit is {cap} ({'split the feature design' if complex_ else 'about 1,000 is the aim; the detail of a complex story goes in a feature design'})")
        subs = [h.lower() for h, _ in sections(sec, 3)]
        want = (COMPLEX_PARTS + ([SECURITY_PART] if "security" in kinds_of.get(fd_of.get(key), set()) else [])
                if complex_ else PLAIN_PARTS)
        for word, name in want:
            if not any(word in h for h in subs):
                fails.append(f"{key}: the part '{name}' is missing (a '### {name}' heading)")
        part_of = {h.lower(): body for h, body in sections(sec, 3)}
        rests = next((b for h, b in part_of.items() if "rests on" in h), "")
        m_rest = re.search(r"^\s*[-*]\s*\**Rests on\**\s*:.*$", sec, re.M | re.I)      # a plain story's line
        rests += "\n" + (m_rest.group(0) if m_rest else "")
        # ids that must exist
        for prefix in ("ADR", "RK", "TM", "NFR"):
            if known.get(prefix) is None:
                continue
            for i in sorted(ids(sec, prefix) - known[prefix]):
                fails.append(f"{key}: cites {i}, which does not exist")
        for i in sorted(ids(rests, "ADR")):
            if status.get(i) in DEAD:
                repl = ", ".join(accepted(i)) or "nothing accepted"
                fails.append(f"{key}: rests on {i}, which is {status[i]} (in force instead: {repl})")
        for i in sorted(ids(sec, "ADR")):
            if status.get(i) == "proposed":
                warns.append(f"{key}: cites {i}, which is only proposed (a person has not accepted it)")
        for aid, why in sorted(binding(key).items()):
            if aid not in ids(sec, "ADR"):
                fails.append(f"{key}: accepted {aid} binds this story ({why}) and the design does not cite it: "
                             f"\"{adr_text.get(aid, '')[:120]}\"")
        # the named lines
        for label, have, what in (("Parts", parts, "part"), ("Operations", ops | part_ops if ops else None,
                                                             "operation"),
                                  ("Tables", tables, "table"), ("Layers", layers, "layer")):
            items = line_items(sec, label)
            if items is None:
                fails.append(f"{key}: no '- {label}:' line (write 'none' when there is none)")
                continue
            if have is None:
                continue
            low = {h.lower() for h in have}
            for it in items:
                if it.lower() not in low and it.split(".")[-1].lower() not in low:
                    fails.append(f"{key}: {what} {it!r} does not exist (never invent one: an open question instead)")
        # what it rests on in the architecture answers: Elixa plans a changed answer again from these two lines
        if idx.get("factsContract"):
            named = line_items(sec, "Services")
            facts = line_facts(sec)
            if named is None:
                fails.append(f"{key}: no '- Services:' line (write 'none' when it calls no outside service)")
            if facts is None:
                fails.append(f"{key}: no '- Facts:' line (write 'none' when no architecture answer shapes it)")
            if answers is not None:
                for s in [s for s in named or [] if s.lower() not in services]:
                    fails.append(f"{key}: service {s!r} is not in the architecture answers (G1)")
                for f in [f for f in facts or [] if not exists(f)]:
                    fails.append(f"{key}: architecture answer {f!r} does not exist")
            for s in sorted({m for f in facts or [] for m in re.findall(r"service:([\w-]+)", f)} - {s.lower() for s in named or []}):
                fails.append(f"{key}: names an answer of the service {s!r} but not the service on its '- Services:' line")
        arch_flows = {f for f, ss in flow_stories.items() if key in ss}
        missing = sorted(arch_flows - ids(sec, "F"))
        if missing:
            warns.append(f"{key}: the architecture's flows {', '.join(missing)} carry it and the design names none of "
                         "them")
        if key in fd_of and fd_of[key] not in sec:
            fails.append(f"{key} is in complex feature {fd_of[key]} and its design does not name {fd_of[key]}")
        if e.get("feature") and e["feature"] != fd_of.get(key):
            warns.append(f"{key}: index.json says feature {e['feature']}, the designs list says {fd_of.get(key)}")
    for key in sorted(set(of_story) - set(stories)):
        warns.append(f"index.json has a story design for {key}, which is not a story of the register (removed?)")

    # ── the key flows: the journeys across features that define "the app works" (the smoke tests' list) ──
    kf = idx.get("keyFlows")
    if not isinstance(kf, list) or not kf:
        fails.append("index.json has no \"keyFlows\": the 3 to 5 journeys across features the smoke tests check "
                     "([{id: \"KF-1\", name, stories, steps}])")
    else:
        if not 3 <= len(kf) <= 5:
            warns.append(f"index.json has {len(kf)} key flows; 3 to 5 is the aim (a small app may have fewer)")
        for f in kf:
            if not isinstance(f, dict) or not f.get("id") or not f.get("steps"):
                fails.append(f"key flow {f!r}: each has an id, a name, its stories and its steps")
                continue
            for st in f.get("stories") or []:
                if stories and st not in stories:
                    fails.append(f"key flow {f['id']} names {st}, which is not a story of the register")

    # ── the feature designs: the ids they cite exist ──
    for d in features:
        md = read(root, d.get("file"))
        if not md:
            continue
        for prefix in ("ADR", "RK", "TM", "NFR"):
            if known.get(prefix) is None:
                continue
            for i in sorted(ids(md, prefix) - known[prefix]):
                fails.append(f"feature design {d.get('id')}: cites {i}, which does not exist")
            if prefix == "ADR":
                for i in sorted(ids(md, "ADR")):
                    if status.get(i) in DEAD and not re.search(rf"{i}[^\n]{{0,80}}(supersed|replac|reject)", md, re.I):
                        fails.append(f"feature design {d.get('id')}: cites {i}, which is {status[i]}")

    for f in fails:
        print(f"FAIL {f}")
    for w in warns:
        print(f"WARN {w}")
    print(json.dumps({"ok": not fails, "fails": len(fails), "warns": len(warns), "stories": len(stories),
                      "designed": designed, "features": len(features)}))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
