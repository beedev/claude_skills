#!/usr/bin/env python3
"""Check a drafted standards pack before a person is offered it (Elixa's "Use this pack" waits for ok).

    python3 check_pack.py <draft folder>      (inputs/standards-draft: reads pack/, text/, elixa/)

Checks, each reported as `FAIL <what>`:
  shape      standards.json parses; name; layer org or project; every rule has id, rule, covers, check, source
  quotes     every rule's source.quote is in its source's text, word for word (spaces and line breaks ignored)
  checks     every rule with a check (not "review") has checks/<check>.py (or .mjs/.sh); each runs on an empty
             folder and on a small sample tree, exits 0 or 1 (never 2, never a crash, within 120 s)
  defaults   no rule repeats a default rule's text under a new id (same id replaces; a new id adds)
  answers    every architecture answer names a question that exists and has a why; a choice fits the options; an answer for
             one environment (K1@env:test) only where the question may differ per environment
  services   every shared service has a name of its own and a source whose quote is word for word in its text
Writes <draft>/pack-check.json {ok, rules, checked, review, problems}. Exit 0 ok, 1 problems.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

AREAS = {"ui", "backend", "auth", "data", "docs", "build", "general", "security", "test", "ops"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[‘’]", "'", re.sub(r"[“”]", '"', s or ""))).strip().lower()


def sample(root: Path) -> None:
    (root / "src" / "main" / "java" / "x").mkdir(parents=True)
    (root / "src" / "main" / "java" / "x" / "A.java").write_text("package x;\npublic class A { void a() { } }\n")
    (root / "frontend" / "src").mkdir(parents=True)
    (root / "frontend" / "src" / "App.tsx").write_text("export default function App() { return <div>Hi</div>; }\n")
    (root / "frontend" / "package.json").write_text('{"name": "x", "dependencies": {}}\n')
    (root / "pom.xml").write_text("<project><modelVersion>4.0.0</modelVersion></project>\n")
    (root / "README.md").write_text("# x\n")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    d = Path(sys.argv[1])
    pack, problems = d / "pack", []
    try:
        spec = json.loads((pack / "standards.json").read_text())
    except (OSError, ValueError) as e:
        spec, problems = {}, [f"shape: pack/standards.json: {e}"]
    if spec:
        if not spec.get("name"):
            problems.append("shape: no name")
        if spec.get("layer") not in ("org", "project"):
            problems.append(f"shape: layer is {spec.get('layer')!r}, not org or project")
    rules = spec.get("rules") or []
    services = spec.get("services") or []
    if spec and not rules and not services and not spec.get("architecture"):
        problems.append("shape: no rules")
    texts = {}
    for t in (d / "text").glob("*.txt") if (d / "text").is_dir() else []:
        texts[t.name[:-4].replace("__", "/")] = norm(t.read_text(errors="replace"))
    defaults = {}
    for f in (d / "elixa").rglob("standards.json") if (d / "elixa").is_dir() else []:
        for r in json.loads(f.read_text()).get("rules", []):
            defaults[norm(r.get("rule", ""))] = r.get("id")
    ids, checked, review = set(), 0, 0
    with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryDirectory() as tree:
        sample(Path(tree))
        for r in rules:
            rid = r.get("id") or "?"
            for k in ("id", "rule", "covers", "check", "source"):
                if not r.get(k):
                    problems.append(f"shape: rule {rid} has no {k}")
            if rid in ids:
                problems.append(f"shape: rule id {rid} twice")
            ids.add(rid)
            bad = [a for a in r.get("covers") or [] if a not in AREAS]
            if bad:
                problems.append(f"shape: rule {rid} covers {bad}: use {sorted(AREAS)}")
            src = r.get("source") or {}
            body = texts.get(src.get("file", ""))
            if body is None:
                problems.append(f"quotes: rule {rid} cites {src.get('file')!r}, which is not a source with text")
            elif norm(src.get("quote", "")) not in body or len(norm(src.get("quote", ""))) < 12:
                problems.append(f"quotes: rule {rid}'s quote is not word for word in {src.get('file')}")
            other = defaults.get(norm(r.get("rule", "")))
            if other and other != rid:
                problems.append(f"defaults: rule {rid} repeats the default rule {other}: give it id {other}")
            chk = r.get("check")
            if chk == "review":
                review += 1
                continue
            script = next((pack / "checks" / f"{chk}{e}" for e in (".py", ".mjs", ".sh", "")
                           if chk and (pack / "checks" / f"{chk}{e}").is_file()), None)
            if script is None:
                problems.append(f"checks: rule {rid} names check {chk!r}, but pack/checks/ has no such script")
                continue
            checked += 1
            run = {".py": [sys.executable], ".mjs": ["node"], ".sh": ["bash"]}.get(script.suffix, [])
            args = sum(([f"--{k}", v if isinstance(v, str) else json.dumps(v)] for k, v in (r.get("args") or {}).items()), [])
            for where in (empty, tree):
                try:
                    p = subprocess.run(run + [str(script), "--code", where, *args], capture_output=True, text=True, timeout=120)
                except subprocess.TimeoutExpired:
                    problems.append(f"checks: {script.name} took over 120 s on a tiny folder")
                    break
                if p.returncode not in (0, 1):
                    problems.append(f"checks: {script.name} exits {p.returncode} on a {'empty' if where == empty else 'sample'} "
                                    f"folder: {(p.stderr or p.stdout).strip()[-300:]}")
                    break
    try:
        qs = {q["id"]: q for q in json.loads((d / "elixa" / "architecture-questions.json").read_text())}
    except (OSError, ValueError):
        qs = None
    seen = set()
    for n, s in enumerate(services, 1):
        name = s.get("name") if isinstance(s, dict) else None
        if not name:
            problems.append(f"services: number {n} has no name")
            continue
        if name.lower() in seen:
            problems.append(f"services: {name} twice")
        seen.add(name.lower())
        src = s.get("source") or {}
        body = texts.get(src.get("file", ""))
        if body is None or norm(src.get("quote", "")) not in body or len(norm(src.get("quote", ""))) < 12:
            problems.append(f"services: {name}'s quote is not word for word in {src.get('file')!r}")
        if s.get("address") is not None and not isinstance(s["address"], dict):
            problems.append(f"services: {name}'s address is an object, environment -> address")
    answers = spec.get("architecture") or {}
    if not isinstance(answers, dict):
        problems.append("shape: architecture is an object, question -> {value, why}")
        answers = {}
    for fid, a in answers.items():
        qid, _, where = fid.partition("@")
        if "@" in fid and (not re.fullmatch(r"env:[^,:@]+", where) or (qs is not None and qid in qs and not qs[qid].get("per_environment"))):
            problems.append(f"answers: {fid}: write K1@env:<one environment>, and only for a question that may differ per environment")
            continue
        if qs is not None and qid not in qs:
            problems.append(f"answers: {qid} is not an architecture question")
            continue
        if not isinstance(a, dict) or "value" not in a or not a.get("why"):
            problems.append(f"answers: {qid} needs {{value, why}}")
            continue
        q = (qs or {}).get(qid) or {}
        if q.get("type") == "choice" and q.get("options") and a["value"] not in q["options"]:
            problems.append(f"answers: {qid} = {a['value']!r} is not one of {q['options']}")
    res = {"ok": not problems, "services": len(services), "rules": len(rules), "checked": checked, "review": review, "problems": problems}
    (d / "pack-check.json").write_text(json.dumps(res, indent=1))
    for p in problems:
        print(f"FAIL {p}")
    print(f"{'OK' if not problems else 'NOT OK'}: {len(rules)} rules ({checked} checked by script, {review} judged by a person), "
          f"{len(problems)} problem{'' if len(problems) == 1 else 's'}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
