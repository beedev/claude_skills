"""The requirements in effect, in one shape, and the check before anything is designed.

    python3 requirements.py collect --root <planning folder>
    python3 requirements.py check --root <planning folder>

collect reads the first requirement input that exists, in this order:
  1. discovery's BRD: inputs/discovery/brd.json (requirements, rules, decisions);
  2. the planner's stories: docs/requirements/stories.json, or the stories it made from the customer's documents and
     Excel (docs/analysis/requirements-documents.json, requirements-excel.json, both read together);
  3. a requirements file the person supplied: inputs/requirements.json ([{id, who, need, priority}]).
It writes .prototype/requirements.json: {source, requirements: [{id, module, title, text, priority, group}],
rules: [{id, text}], decisions: [{id, title, status, affects}]} and prints a summary. Nothing found: exit 2.

check needs .prototype/people.json (written by the lead: [{id, name, what}] - the kinds of people who use it) and
fails when there are no people, or when most requirements are names, not needs (under 6 words: "Dashboard").
Exit 0 pass, 1 fail with the reasons printed.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PLAIN = re.compile(r"\*\*|\[F\d{3}-\d{3}[^\]]*\]|<!--.*?-->")


def plain(s) -> str:
    return re.sub(r"\s+", " ", PLAIN.sub("", str(s or ""))).strip()


def from_discovery(p: Path) -> dict:
    b = json.loads(p.read_text())
    reqs = [{"id": r["id"], "module": r.get("module", ""), "title": plain(r.get("title")), "text": plain(r.get("text")),
             "priority": r.get("priority", ""), "group": r.get("group", "")} for r in b.get("requirements", [])]
    rules = [{"id": r["id"], "text": plain(r.get("text"))} for r in b.get("rules", [])]
    decisions = [{"id": d["id"], "title": plain(d.get("title")), "status": d.get("status", "open"),
                  "affects": d.get("affects", [])} for d in b.get("decisions", [])]
    modules = [{"code": m.get("code"), "title": m.get("title"), "group": m.get("group")} for m in b.get("modules", [])]
    return {"source": str(p), "requirements": reqs, "rules": rules, "decisions": decisions, "modules": modules}


def from_stories(p: Path) -> dict:
    d = json.loads(p.read_text())
    stories = d.get("stories", d) if isinstance(d, dict) else d
    reqs = []
    for s in stories:
        text = s.get("story") or " ".join(x for x in [s.get("as_a") and f"As a {s['as_a']}", s.get("i_want") and f"I want {s['i_want']}", s.get("so_that") and f"so that {s['so_that']}"] if x)
        crit = s.get("acceptance_criteria") or s.get("acceptance") or []
        if crit:
            text += " Acceptance: " + "; ".join(c if isinstance(c, str) else json.dumps(c) for c in crit)
        reqs.append({"id": s.get("id"), "module": s.get("epic", ""), "title": plain(s.get("title", "")), "text": plain(text),
                     "priority": {"must": "M", "should": "S", "could": "C"}.get(str(s.get("priority", "")).lower(), s.get("priority", "M")),
                     "group": s.get("epic", "")})
    return {"source": str(p), "requirements": reqs, "rules": [], "decisions": [], "modules": []}


def from_supplied(p: Path) -> dict:
    d = json.loads(p.read_text())
    reqs = [{"id": r["id"], "module": r.get("module", ""), "title": plain(r.get("title", "")),
             "text": plain(f"{r.get('who', '')}: {r.get('need', r.get('text', ''))}".strip(": ")),
             "priority": r.get("priority", "M"), "group": r.get("module", "")} for r in d]
    return {"source": str(p), "requirements": reqs, "rules": [], "decisions": [], "modules": []}


def from_planner(p: Path) -> dict:
    """The planner's stories made from the customer's documents and from a customer Excel, together: for a project with
    documents and no discovery these ARE the requirements in effect (CRM, 13 Dec: the stage found none and the hosted
    prototype was never checked). Both files have the stories shape ({stories: [{id, title, story, acceptance}]})."""
    out = {"source": [], "requirements": [], "rules": [], "decisions": [], "modules": []}
    for name in ("requirements-documents.json", "requirements-excel.json"):
        f = p.parent / name
        if f.is_file():
            got = from_stories(f)
            out["source"].append(str(f))
            out["requirements"] += got["requirements"]
    out["source"] = ", ".join(out["source"])
    return out


SOURCES = (("inputs/discovery/brd.json", from_discovery), ("docs/requirements/stories.json", from_stories),
           ("docs/analysis/requirements-documents.json", from_planner),
           ("docs/analysis/requirements-excel.json", from_planner),
           ("inputs/requirements.json", from_supplied))


def read(root: Path):
    """The requirements in effect, without writing them: (the input it came from, the data), or (None, None).
    The update compares this with the copy the prototype was made from (changes.py)."""
    for rel, fn in SOURCES:
        p = root / rel
        if p.is_file():
            return rel, fn(p)
    return None, None


def collect(root: Path) -> int:
    for rel, fn in SOURCES:
        p = root / rel
        if p.is_file():
            data = fn(p)
            out = root / ".prototype" / "requirements.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            from collections import Counter
            pri = Counter(r["priority"] for r in data["requirements"])
            print(f"OK requirements from {rel}: {len(data['requirements'])} ({', '.join(f'{k} {v}' for k, v in sorted(pri.items()))}), "
                  f"{len(data['rules'])} rules, {len(data['decisions'])} decisions")
            return 0
    print("NO REQUIREMENTS: none of inputs/discovery/brd.json, docs/requirements/stories.json, inputs/requirements.json. "
          "Run discovery for loose material, set stories or a customer Excel in Elixa and run the planner's intake, "
          "or write inputs/requirements.json from a short interview.")
    return 2


def check(root: Path) -> int:
    problems = []
    rp = root / ".prototype" / "requirements.json"
    if not rp.is_file():
        print("FAIL: run collect first")
        return 1
    reqs = json.loads(rp.read_text())["requirements"]
    pp = root / ".prototype" / "people.json"
    people = json.loads(pp.read_text()) if pp.is_file() else []
    if not people:
        problems.append("no kinds of people: write .prototype/people.json from the inputs ([{id, name, what}])")
    short = [r["id"] for r in reqs if len((r["text"] or r["title"]).split()) < 6]
    if not reqs:
        problems.append("no requirements")
    elif len(short) > len(reqs) / 2:
        problems.append(f"{len(short)} of {len(reqs)} requirements are names, not needs (under 6 words), e.g. {short[:5]}: "
                        "say who does what, or run discovery on the material")
    if problems:
        print("FAIL\n- " + "\n- ".join(problems))
        return 1
    print(f"OK {len(people)} kinds of people, {len(reqs)} requirements written as needs")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "check"])
    ap.add_argument("--root", required=True)
    a = ap.parse_args()
    sys.exit(collect(Path(a.root)) if a.cmd == "collect" else check(Path(a.root)))
