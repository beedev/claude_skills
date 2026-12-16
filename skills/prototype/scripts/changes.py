"""What changed since the prototype was last made or updated, the change list, and the record behind the footer.
Elixa docs/elixa/PROTOTYPE-UPDATE-DESIGN-2026-12-16.md.

    python3 changes.py detect   --root <planning folder>
    python3 changes.py check    --root <planning folder> --n <update number>
    python3 changes.py finish   --root <planning folder> --proto <prototype folder> --n <update number>
    python3 changes.py snapshot --root <planning folder>
    python3 changes.py js       --root <planning folder> --proto <prototype folder>

detect compares three sources with what the prototype was last made from (.prototype/sources/, kept by `snapshot`
at the end of every run and update) and writes .prototype/changes/pending.json. Exit 0: something waits; 1: nothing;
3: the requirements cannot be compared (their source changed, or most ids are new: a regenerated list, not an edit).
  - requirements: by id against .prototype/sources/requirements.json: added, changed (title, text or priority),
    removed; decisions whose status changed. Never against .prototype/requirements.json, which `/prototype run`
    rewrites. The screens come from the live screen list (.prototype/coverage-after.json), else plan.json.
  - review: every export in inputs/prototype-review/*.md (the review service's "Export the markdown for Elixa"), its
    change items minus those an earlier update marked done (by review project and id). Questions are reported, not
    changes; comments not consolidated in the service are reported, never read.
  - design: inputs/design-system/ and the standards pack's DESIGN.md against their copies: changed sections of each
    .md, and images (Figma frames) added, changed or removed. No copies yet (a prototype made before 16 Dec 2026):
    every design file counts as new.
check refuses a change list (.prototype/changes/<n>.json) that drops a pending entry or has an item without source,
action, what or why. finish merges the fixers' results (.prototype/changes/<n>/fix-<group>.json: [{id, status:
done|failed, screens, note}]) into <n>.json, writes <proto>/changes.js (every update, newest first, for the kit's
footer), and keeps the current inputs as the next update's "before".
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from requirements import read as read_requirements  # noqa: E402

REVIEW_DIR = "inputs/prototype-review"
DESIGN_DIRS = ["inputs/design-system"]
SOURCES = ".prototype/sources"
CHANGES = ".prototype/changes"
ITEM = re.compile(r"^- \*\*\[(F-\d+\.\d+)\] ([^*]+)\*\* · (.*)$")
TITLE = re.compile(r"^# Prototype feedback: (.*), version (\d+)\s*$")
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".pdf"}
MOSTLY_NEW = 0.5


def jread(p: Path, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def jwrite(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def live_screens(root: Path) -> list:
    """[{id, title, reqs}] as the prototype registers them now (coverage-after.json, from the browser); plan.json
    only when no coverage was taken: fixers add and change screens after the plan."""
    rows = (jread(root / ".prototype" / "coverage-after.json", {}) or {}).get("screen_rows") or []
    if rows and all(r.get("id") for r in rows):
        return rows
    plan = jread(root / ".prototype" / "plan.json", {}) or {}
    return [s for g in plan.get("groups", []) for s in g.get("screens", [])]


# ---------------------------------------------------------------- requirements
def requirement_changes(root: Path) -> tuple:
    """(changes, problem). The problem is set when the lists cannot be compared item by item."""
    saved = jread(root / SOURCES / "requirements.json")
    before = (saved or {}).get("data") if saved else jread(root / ".prototype" / "requirements.json")
    rel, now = read_requirements(root)
    if not before or not now:
        return [], None
    if saved and saved.get("source") and saved["source"] != rel:
        return [], f"the requirements now come from {rel}, the prototype was made from {saved['source']}"
    where = {}
    for s in live_screens(root):
        for r in s.get("reqs") or []:
            where.setdefault(r, []).append(s.get("id"))
    old = {r["id"]: r for r in before.get("requirements", []) if r.get("id")}
    new = {r["id"]: r for r in now.get("requirements", []) if r.get("id")}
    added = sorted(new.keys() - old.keys())
    if new and len(added) > MOSTLY_NEW * len(new):
        return [], (f"{len(added)} of {len(new)} requirement ids are new: the list was made again, not edited "
                    "(planner stories are rewritten on every planner run)")
    out = [{"id": rid, "kind": "added", "after": new[rid], "screens": where.get(rid, [])} for rid in added]
    out += [{"id": rid, "kind": "removed", "before": old[rid], "screens": where.get(rid, [])}
            for rid in sorted(old.keys() - new.keys())]
    for rid in sorted(old.keys() & new.keys()):
        diff = [k for k in ("title", "text", "priority") if (old[rid].get(k) or "") != (new[rid].get(k) or "")]
        if diff:
            out.append({"id": rid, "kind": "changed", "fields": diff, "before": {k: old[rid].get(k) for k in diff},
                        "after": {k: new[rid].get(k) for k in diff}, "screens": where.get(rid, [])})
    od = {d["id"]: d for d in before.get("decisions", []) if d.get("id")}
    for d in now.get("decisions", []):
        if d.get("id") in od and (od[d["id"]].get("status") or "") != (d.get("status") or ""):
            scr = sorted({s for a in d.get("affects", []) or [] for s in where.get(a, [])})
            out.append({"id": d["id"], "kind": "decision", "before": od[d["id"]].get("status"),
                        "after": d.get("status"), "title": d.get("title"), "screens": scr})
    return out, None


# ---------------------------------------------------------------- review exports
def parse_export(text: str) -> dict:
    """The review service's export: '# Prototype feedback: <project>, version <v>', then '## Screen: <title>'
    sections, each item '- **[F-v.n] Kind** · as ...' followed by its words (one or more lines) up to '  From:'.
    Sections after '## Declined' or '## Not consolidated yet' hold no items."""
    project, items, screen, last, words = "", [], None, None, False
    for line in text.splitlines():
        m = TITLE.match(line)
        if m:
            project = m.group(1).strip()
            continue
        if line.startswith("## "):
            screen = line[len("## Screen: "):].strip() if line.startswith("## Screen: ") else None
            last = None
            continue
        m = ITEM.match(line)
        if m and screen:
            last = {"id": m.group(1), "screen": screen, "kind": m.group(2).strip().lower(), "seen": m.group(3).strip(),
                    "text": ""}
            items.append(last)
            words = True
        elif last is not None and words:
            if line.startswith("  From: ") or line.startswith("- ") or not line.strip():
                words = False
            else:
                last["text"] = (last["text"] + "\n" + line.strip()).strip()
    part = text.split("## Not consolidated yet", 1)
    open_ = sum(1 for l in part[1].splitlines() if l.startswith("- ")) if len(part) == 2 else 0
    return {"project": project, "items": items, "unconsolidated": open_}


def key(project: str, fid: str) -> str:
    return f"{project}/{fid}"


def updates(root: Path) -> list:
    return sorted((p for p in (root / CHANGES).glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem))


def handled(root: Path) -> dict:
    """review key -> the status an earlier update gave it; only `done` keeps an item from coming back."""
    out = {}
    for p in updates(root):
        for it in (jread(p, {}) or {}).get("items", []):
            if it.get("source") == "review":
                out[key(it.get("project", ""), it.get("id"))] = it.get("status") or it.get("action")
    return out


def review_changes(root: Path) -> tuple:
    done = {k for k, v in handled(root).items() if v == "done"}
    by_title = {}
    for s in live_screens(root):
        by_title.setdefault((s.get("title") or "").strip().lower(), []).append(s.get("id"))
    items, questions, notes, seen = [], [], [], set()
    for f in sorted((root / REVIEW_DIR).glob("*.md")):
        ex = parse_export(f.read_text(errors="replace"))
        if not ex["project"]:
            notes.append(f"{f.name}: not a review-service export (no '# Prototype feedback:' line); not read")
            continue
        for it in ex["items"]:
            k = key(ex["project"], it["id"])
            if k in done or k in seen or it["kind"] == "looks good":
                continue
            seen.add(k)
            ids = by_title.get(it["screen"].lower(), [])
            row = it | {"project": ex["project"], "file": f.name, "screens": ids,
                        **({"ambiguous": True} if len(ids) > 1 else {})}
            (questions if it["kind"] == "question" else items).append(row)
        if ex["unconsolidated"]:
            notes.append(f"{f.name}: {ex['unconsolidated']} comment(s) not consolidated in the review service; not read")
    return items, questions, notes


# ---------------------------------------------------------------- design
def design_files(root: Path) -> list:
    files = []
    for d in DESIGN_DIRS:
        base = root / d
        if base.is_dir():
            files += [p.relative_to(root).as_posix() for p in sorted(base.rglob("*"))
                      if p.is_file() and not p.name.startswith(".")]
    std = jread(root / "inputs" / "standards" / "resolved.json", {}) or {}
    if std.get("design_md") and (root / std["design_md"]).is_file():
        files.append(std["design_md"])
    return files


def sections(text: str) -> dict:
    out, head = {}, "(top)"
    for line in text.splitlines():
        if line.startswith("#"):
            head = line.lstrip("#").strip()
            continue
        out[head] = out.get(head, "") + line + "\n"
    return {k: v.strip() for k, v in out.items()}


def design_changes(root: Path) -> dict:
    src = root / SOURCES / "design"
    first = not src.is_dir()
    secs, images, files = [], [], []
    for rel in design_files(root):
        cur, old = root / rel, src / rel
        if old.is_file() and sha(old) == sha(cur):
            continue
        files.append(rel)
        if cur.suffix.lower() == ".md":
            a = sections(old.read_text(errors="replace")) if old.is_file() else {}
            b = sections(cur.read_text(errors="replace"))
            for h in [*b.keys(), *[k for k in a if k not in b]]:
                if a.get(h) != b.get(h):
                    secs.append({"file": rel, "heading": h,
                                 "kind": "added" if h not in a else "removed" if h not in b else "changed",
                                 "before": (a.get(h) or "")[:1200], "after": (b.get(h) or "")[:1200]})
        elif cur.suffix.lower() in IMAGE:
            images.append({"file": rel, "kind": "changed" if old.is_file() else "added"})
    if src.is_dir():
        for p in sorted(src.rglob("*")):
            rel = p.relative_to(src).as_posix()
            if p.is_file() and not (root / rel).exists():
                files.append(rel)
                (images if p.suffix.lower() in IMAGE else secs).append({"file": rel, "kind": "removed"})
    return {"changed": bool(files), "first": first and bool(files), "files": files, "sections": secs,
            "frames": images, "figma": bool(images)}


# ---------------------------------------------------------------- commands
def detect(root: Path) -> int:
    reqs, problem = requirement_changes(root)
    review, questions, notes = review_changes(root)
    design = design_changes(root)
    pending = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "requirements": reqs, "review": review,
               "questions": questions, "design": design, "notes": notes, "next": len(updates(root)) + 1,
               "problem": problem}
    jwrite(root / CHANGES / "pending.json", pending)
    if problem:
        print(f"CANNOT COMPARE THE REQUIREMENTS: {problem}. A person decides: update the screens from the whole new "
              "list (a new /prototype run in a new folder), or restore the list the prototype was made from.")
        return 3
    any_ = bool(reqs or review or design["changed"])
    print(f"{'PENDING' if any_ else 'NOTHING TO UPDATE'}: requirements {len(reqs)}, review items {len(review)}, "
          f"design files {len(design['files'])} ({len(design['sections'])} sections, {len(design['frames'])} frames"
          f"{', no earlier copy: all new' if design['first'] else ''}); update {pending['next']}")
    for q in questions:
        print(f"QUESTION {q['id']} ({q['screen']}): {q['text']}")
    for r in review:
        if r.get("ambiguous"):
            print(f"AMBIGUOUS {r['id']}: screen title '{r['screen']}' matches {', '.join(r['screens'])}; the lead picks")
    for n in notes:
        print("NOTE " + n)
    return 0 if any_ else 1


def check(root: Path, n: int) -> int:
    pend = jread(root / CHANGES / "pending.json", {}) or {}
    lst = jread(root / CHANGES / f"{n}.json")
    if not lst:
        print(f"FAIL no change list .prototype/changes/{n}.json")
        return 1
    items = lst.get("items", [])
    req_ids = {i.get("id") for i in items if i.get("source") == "requirement"}
    rev_keys = {key(i.get("project", ""), i.get("id")) for i in items if i.get("source") == "review"}
    problems = [f"requirement {r['id']} ({r['kind']}) is not in the list" for r in pend.get("requirements", [])
                if r["id"] not in req_ids]
    problems += [f"review item {r['id']} of '{r['project']}' is not in the list (give it its project)"
                 for r in pend.get("review", []) if key(r["project"], r["id"]) not in rev_keys]
    if pend.get("design", {}).get("changed") and not any(i.get("source") == "design" for i in items):
        problems.append("the design changed and the list has no design item (write one per change, or one saying "
                        "why nothing on a screen changes)")
    for i in items:
        if i.get("source") not in ("requirement", "design", "review"):
            problems.append(f"{i.get('id')}: source must be requirement, design or review")
        if i.get("action") not in ("apply", "hold"):
            problems.append(f"{i.get('id')}: action must be apply or hold")
        if not (i.get("why") or "").strip() or not (i.get("what") or "").strip():
            problems.append(f"{i.get('id')}: needs what and why")
        if i.get("source") == "design" and not re.fullmatch(rf"D-{n}\.\d+", str(i.get("id"))):
            problems.append(f"{i.get('id')}: a design item's id is D-{n}.<k>")
        if i.get("action") == "apply" and i.get("source") != "design" and not i.get("screens") and \
                not i.get("group"):
            problems.append(f"{i.get('id')}: name its screens, or for a new screen the group that makes it")
    print("OK" if not problems else "FAIL\n" + "\n".join("  " + p for p in problems))
    return 0 if not problems else 1


def finish(root: Path, proto: Path, n: int) -> int:
    p = root / CHANGES / f"{n}.json"
    lst = jread(p)
    if not lst:
        print(f"FAIL no change list {p}")
        return 1
    results = {}
    for g in sorted((root / CHANGES / str(n)).glob("fix-*.json")):
        for r in jread(g, []) or []:
            results[r.get("id")] = r
    for it in lst.get("items", []):
        if it.get("action") == "hold":
            it["status"] = "held"
            continue
        r = results.get(it.get("id")) or (results.get(f"{it.get('project')}/{it.get('id')}") if it.get("project") else None)
        if it.get("source") == "design" and not r and it.get("lead"):
            r = {"status": "done"}                   # the shared look files, which the lead changes itself
        it["status"] = (r or {}).get("status") or "failed"
        if r and r.get("screens"):
            it["screens"] = r["screens"]
        if r and r.get("note"):
            it["note"] = r["note"]
        if not r:
            it["note"] = "no fixer reported this item"
    lst["finished_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    jwrite(p, lst)
    write_js(root, proto)
    snapshot(root)
    c = Counter(i["status"] for i in lst.get("items", []))
    print(f"{'OK' if not c.get('failed') else 'FAILED ITEMS'} update {n}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    return 0 if not c.get("failed") else 1


def write_js(root: Path, proto: Path) -> None:
    ups = []
    for q in reversed(updates(root)):
        d = jread(q, {}) or {}
        ups.append({"n": int(q.stem), "at": (d.get("finished_at") or d.get("at") or "")[:10],
                    "items": [{k: i.get(k) for k in ("id", "source", "what", "screens", "status", "why")}
                              for i in d.get("items", [])]})
    (proto / "changes.js").write_text(
        "/* Written by changes.py from .prototype/changes/: the footer \"Changes on this screen\". Never edit by hand; "
        "prototype-only, never part of the product. */\nwindow.CHANGES = "
        + json.dumps(ups, indent=1, ensure_ascii=False) + ";\n")


def snapshot(root: Path) -> None:
    """Keep what the prototype is now made from: the next update compares against it."""
    src = root / SOURCES
    design = src / "design"
    if design.is_dir():
        shutil.rmtree(design)
    for rel in design_files(root):
        dst = design / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dst)
    rel, data = read_requirements(root)
    if data:
        jwrite(src / "requirements.json", {"source": rel, "data": data})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["detect", "check", "finish", "js", "snapshot"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--proto")
    ap.add_argument("--n", type=int)
    a = ap.parse_args()
    root = Path(a.root).resolve()
    if a.cmd == "detect":
        return detect(root)
    if a.cmd == "check":
        return check(root, a.n)
    if a.cmd == "snapshot":
        snapshot(root)
        print("OK sources kept")
        return 0
    proto = Path(a.proto).resolve() if a.proto else None
    if not proto:
        print("FAIL --proto is needed")
        return 2
    if a.cmd == "finish":
        return finish(root, proto, a.n)
    write_js(root, proto)
    print("OK changes.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
