"""What changed since the prototype was last made or updated, the change list, and the record behind the footer.
Elixa docs/elixa/PROTOTYPE-UPDATE-DESIGN-2026-12-16.md.

    python3 changes.py detect   --root <planning folder>
    python3 changes.py check    --root <planning folder> --n <update number>
    python3 changes.py finish   --root <planning folder> --proto <prototype folder> --n <update number>
    python3 changes.py snapshot --root <planning folder>
    python3 changes.py js       --root <planning folder> --proto <prototype folder>
    python3 changes.py freeze   --root <planning folder> --proto <prototype folder> --v <version> [--kind baseline|update]

Versions (Elixa docs/elixa/PROTOTYPING-DESIGN-2026-12-16.md): the first prototype is version 1, the baseline; each
update makes the next version, and its change list carries that number (the first update writes changes/2.json, its
design items are D-2.<k>). `freeze` keeps a version for good in .prototype/versions/<v>/: the prototype as it was,
every input it was made from, the records, version.json and package.json (each file with its sha256): the folder is
also what is shared with another Elixa. `detect --print` writes nothing and prints the pending JSON (Elixa's
Prototyping page). A fourth source, typed changes, is read from inputs/prototype-changes.json.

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
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from requirements import read as read_requirements  # noqa: E402

REVIEW_DIR = "inputs/prototype-review"
TYPED = "inputs/prototype-changes.json"
VERSIONS = ".prototype/versions"
DESIGN_DIRS = ["inputs/design-system"]
SOURCES = ".prototype/sources"
CHANGES = ".prototype/changes"
ITEM = re.compile(r"^- \*\*\[(F-\d+\.\d+)\] ([^*]+)\*\* · (.*)$")
COMMENT = re.compile(r"^- \*\*\[(RC-\d+\.\d+)\] ([^*]+)\*\* · (.*)$")
OUTCOMES = ("change", "hold", "question", "looks good", "declined")
KINDS = {"change": "Change", "question": "Question", "good": "Looks good"}
CHECKS = ("absent", "present", "person")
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
    part = text.split("## Every comment", 1)[0].split("## Not consolidated yet", 1)
    open_ = [l[2:].strip() for l in part[1].splitlines() if l.startswith("- ")] if len(part) == 2 else []
    every = text.split("\n## Every comment", 1)
    return {"project": project, "items": items, "unconsolidated": len(open_), "open": open_,
            "has_every": len(every) == 2, "comments": comments_of(every[1]) if len(every) == 2 else []}


def comments_of(section: str) -> list:
    """The section's JSON block when it is there (exact, whatever the free text holds), else its lines."""
    m = re.search(r"^```json\n(.*?)\n```", section, re.M | re.S)
    if m:
        try:
            rows = json.loads(m.group(1))
            return [{"id": r["id"], "kind": KINDS.get(r.get("kind"), str(r.get("kind") or "change")).lower(),
                     "screen": r.get("screen") or "", "reviewer": r.get("reviewer") or "",
                     "persona": r.get("persona") or "", "device": r.get("device") or "", "state": r.get("state") or "",
                     "address": r.get("address") or "", "at": r.get("at") or "", "status": r.get("status") or "open",
                     "item": r.get("item"), "reason": r.get("reason"), "text": r.get("text") or "",
                     "in_view": r.get("in_view") or ""} for r in rows]
        except (ValueError, KeyError, TypeError):
            pass
    return parse_comments(section)


def parse_comments(text: str) -> list:
    """The export's '## Every comment' section (the review service writes it since 20 Dec 2026, Elixa
    PROTOTYPE-REVIEW-COMMENTS-DESIGN-2026-12-20.md): '### Screen: <title>', then per comment
    '- **[RC-v.n] Kind** · reviewer · as persona, device, state s · at address · time · status', its lines indented by
    two spaces ('.' for a blank line), and an optional '  In view: ...'. Status: open, 'in F-v.k' or 'declined: why'."""
    out, screen, cur = [], None, None
    for line in text.splitlines():
        if line.startswith("### Screen: "):
            screen, cur = line[len("### Screen: "):].strip(), None
            continue
        if line.startswith("#"):
            screen, cur = None, None
            continue
        m = COMMENT.match(line)
        if m and screen is not None:
            f = m.group(3).split(" · ")
            seen = (f[1][3:] if len(f) > 1 and f[1].startswith("as ") else "").split(", ")
            status = " · ".join(f[4:]).strip() if len(f) > 4 else "open"
            cur = {"id": m.group(1), "kind": m.group(2).strip().lower(), "screen": screen,
                   "reviewer": f[0].strip(), "persona": _known(seen[0] if seen else ""),
                   "device": _known(seen[1] if len(seen) > 1 else ""),
                   "state": _known(seen[2][6:] if len(seen) > 2 and seen[2].startswith("state ") else ""),
                   "address": _known(f[2][3:] if len(f) > 2 and f[2].startswith("at ") else ""),
                   "at": f[3].strip() if len(f) > 3 else "",
                   "status": "open" if status == "open" else "item" if status.startswith("in ") else "declined",
                   "item": status[3:].strip() if status.startswith("in ") else None,
                   "reason": status[len("declined: "):].strip() if status.startswith("declined") else None,
                   "text": "", "in_view": ""}
            out.append(cur)
            continue
        if cur is not None and line.startswith("  "):
            body = line[2:]
            if body.startswith("In view: "):
                cur["in_view"] = body[len("In view: "):].strip()
            else:
                cur["text"] = (cur["text"] + "\n" + ("" if body.strip() == "." else body)).strip("\n")
        elif cur is not None and line.strip():
            cur = None
    return out


def _known(v: str) -> str:
    v = (v or "").strip()
    return "" if v == "?" else v


def key(project: str, fid: str) -> str:
    return f"{project}/{fid}"


def updates(root: Path) -> list:
    return sorted((p for p in (root / CHANGES).glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem))


def next_version(root: Path) -> int:
    """The version an update makes: one after the newest version (frozen, or whose change list exists); the
    baseline is version 1."""
    made = [int(p.name) for p in (root / VERSIONS).glob("*") if p.name.isdigit()]
    return max([1, *made, *(int(p.stem) for p in updates(root))]) + 1


def typed_changes(root: Path) -> list:
    """What a person typed on Elixa's Prototyping page and no update has done yet."""
    done = {it.get("id") for p in all_lists(root) for it in (jread(p, {}) or {}).get("items", [])
            if it.get("source") == "change" and it.get("status") == "done"}
    ids = {}
    for s in live_screens(root):
        ids[(s.get("title") or "").strip().lower()] = s.get("id")
        ids[(s.get("id") or "").strip().lower()] = s.get("id")
    out = []
    for c in jread(root / TYPED, []) or []:
        if c.get("id") and c["id"] not in done:
            scr = ids.get((c.get("screen") or "").strip().lower())
            out.append({"id": c["id"], "text": c.get("text", ""), "screen": c.get("screen"),
                        "screens": [scr] if scr else [], "by": c.get("by"), "at": c.get("at")})
    return out


def all_lists(root: Path) -> list:
    """Every change list that shaped this prototype: this project's updates and those a brought-in prototype carried
    from the Elixa it was made in (an item done there is done here)."""
    return updates(root) + sorted((root / CHANGES / "brought-in").glob("*/*.json"))


def handled(root: Path) -> dict:
    """review key -> the status an earlier update gave it; only `done` keeps an item from coming back."""
    out = {}
    for p in all_lists(root):
        for it in (jread(p, {}) or {}).get("items", []):
            if it.get("source") == "review":
                out[key(it.get("project", ""), it.get("id"))] = it.get("status") or it.get("action")
    return out


def comments_reported(root: Path) -> dict:
    """review-comment key -> how a finished update left it: the outcome, and for a change or a hold its item's
    status. A comment comes back only when its change failed or was held (held_before), never when answered as a
    question, looks good or declined, or when its change was done."""
    out = {}
    for p in all_lists(root):
        lst = jread(p, {}) or {}
        if not lst.get("finished_at") and "brought-in" not in p.parts:
            continue
        status = {i.get("id"): i.get("status") for i in lst.get("items", [])}
        for c in lst.get("comments", []):
            out[key(c.get("project", ""), c.get("id"))] = {"outcome": c.get("outcome"), "status": status.get(c.get("item"))}
    return out


def comment_settled(r: dict) -> bool:
    if r["outcome"] in ("question", "looks good", "declined"):
        return True
    return r["outcome"] == "change" and r.get("status") == "done"


def review_changes(root: Path) -> tuple:
    seen_before = handled(root)
    reported = comments_reported(root)
    done = {k for k, v in seen_before.items() if v == "done"}
    by_title = {}
    for s in live_screens(root):
        by_title.setdefault((s.get("title") or "").strip().lower(), []).append(s.get("id"))
    items, questions, notes, seen = [], [], [], set()
    open_comments = []                       # an old export's unconsolidated comments: shown, never applied
    comments, cseen = [], set()              # an export's every comment: the update sorts the open ones
    for f in sorted((root / REVIEW_DIR).glob("*.md")):
        ex = parse_export(f.read_text(errors="replace"))
        if not ex["project"]:
            notes.append(f"{f.name}: not a review-service export (no '# Prototype feedback:' line); not read")
            continue
        in_item = {}                         # F-item -> its comments, when the export lists every comment
        for cm in ex["comments"]:
            if cm.get("item"):
                in_item.setdefault(cm["item"], []).append(key(ex["project"], cm["id"]))
        for it in ex["items"]:
            k = key(ex["project"], it["id"])
            if k in done or k in seen or it["kind"] == "looks good":
                continue
            ck = in_item.get(it["id"]) or []
            if ck and all(c in reported and comment_settled(reported[c]) for c in ck):
                continue                     # a person made an item of comments an update already settled
            seen.add(k)
            ids = by_title.get(it["screen"].lower(), [])
            row = it | {"project": ex["project"], "file": f.name, "screens": ids,
                        **({"ambiguous": True} if len(ids) > 1 else {}),
                        **({"held_before": True} if seen_before.get(k) in ("held", "hold") else {})}
            (questions if it["kind"] == "question" else items).append(row)
        if ex["has_every"]:
            for cm in ex["comments"]:
                k = key(ex["project"], cm["id"])
                if cm["status"] != "open" or k in cseen or (k in reported and comment_settled(reported[k])):
                    continue
                cseen.add(k)
                ids = by_title.get(cm["screen"].lower(), [])
                comments.append(cm | {"project": ex["project"], "file": f.name, "screens": ids,
                                      **({"ambiguous": True} if len(ids) > 1 else {}),
                                      **({"held_before": True} if (reported.get(k) or {}).get("outcome") == "hold" else {})})
        elif ex["unconsolidated"]:
            notes.append(f"{f.name}: {ex['unconsolidated']} comment(s) not consolidated in the review service; not read")
            open_comments += [{"project": ex["project"], "file": f.name, "text": t} for t in ex["open"]]
    return items, questions, notes, open_comments, comments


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
                                 "before": a.get(h) or "", "after": b.get(h) or ""})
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
def pending_changes(root: Path) -> dict:
    reqs, problem = requirement_changes(root)
    review, questions, notes, open_comments, comments = review_changes(root)
    return {"at": datetime.datetime.now().isoformat(timespec="seconds"), "requirements": reqs, "review": review,
            "questions": questions, "typed": typed_changes(root), "design": design_changes(root), "notes": notes,
            "open_comments": open_comments, "comments": comments,
            "next": next_version(root), "problem": problem}


def detect(root: Path, show: bool = False) -> int:
    pending = pending_changes(root)
    reqs, review, design, problem, notes, questions = (pending[k] for k in
                                                       ("requirements", "review", "design", "problem", "notes", "questions"))
    if show:                                         # Elixa's page: nothing written, the JSON on stdout
        print(json.dumps(pending, ensure_ascii=False))
        return 3 if problem else 0 if (reqs or review or pending["comments"] or pending["typed"] or design["changed"]) else 1
    jwrite(root / CHANGES / "pending.json", pending)
    if problem:
        print(f"CANNOT COMPARE THE REQUIREMENTS: {problem}. A person decides: update the screens from the whole new "
              "list (a new /prototype run in a new folder), or restore the list the prototype was made from.")
        return 3
    any_ = bool(reqs or review or pending["comments"] or pending["typed"] or design["changed"])
    print(f"{'PENDING' if any_ else 'NOTHING TO UPDATE'}: requirements {len(reqs)}, review items {len(review)}, "
          f"review comments to sort {len(pending['comments'])}, "
          f"typed changes {len(pending['typed'])}, "
          f"design files {len(design['files'])} ({len(design['sections'])} sections, {len(design['frames'])} frames"
          f"{', no earlier copy: all new' if design['first'] else ''}); makes version {pending['next']}")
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
    typed_ids = {i.get("id") for i in items if i.get("source") == "change"}
    problems += [f"typed change {t['id']} is not in the list" for t in pend.get("typed", []) if t["id"] not in typed_ids]
    by_id = {i.get("id"): i for i in items}
    listed = {key(c.get("project", ""), c.get("id")): c for c in lst.get("comments", [])}
    problems += [f"review comment {c['id']} of '{c['project']}' is not in the list's comments (one entry per comment)"
                 for c in pend.get("comments", []) if key(c["project"], c["id"]) not in listed]
    for c in lst.get("comments", []):
        o, it = c.get("outcome"), by_id.get(c.get("item"))
        if o not in OUTCOMES:
            problems.append(f"comment {c.get('id')}: outcome must be one of {', '.join(OUTCOMES)}")
        elif o in ("change", "hold") and not it:
            problems.append(f"comment {c.get('id')}: {o} names no item of the list ({c.get('item')})")
        elif o in ("change", "hold") and it.get("action") != ("apply" if o == "change" else "hold"):
            problems.append(f"comment {c.get('id')}: a {o} needs an item whose action is {'apply' if o == 'change' else 'hold'}")
        elif o in ("question", "declined") and not (c.get("why") or "").strip():
            problems.append(f"comment {c.get('id')}: a {o} says why (the question to ask, or the reason)")
    for i in items:
        if i.get("source") != "review" or i.get("action") != "apply":
            continue
        if not i.get("where"):
            problems.append(f"{i.get('id')}: a review change names where it shows (every place, found by searching)")
        if not i.get("done_when"):
            problems.append(f"{i.get('id')}: a review change says when it is done (done_when checks)")
        for ch in i.get("done_when") or []:
            ty = (ch or {}).get("type")
            if ty not in CHECKS:
                problems.append(f"{i.get('id')}: a done_when check's type is absent, present or person")
            elif ty in ("absent", "present") and not (ch.get("text") or "").strip():
                problems.append(f"{i.get('id')}: an {ty} check needs the text it looks for")
            elif ty == "person" and not (ch.get("what") or "").strip():
                problems.append(f"{i.get('id')}: a person check says what to look at")
    if pend.get("design", {}).get("changed") and not any(i.get("source") == "design" for i in items):
        problems.append("the design changed and the list has no design item (write one per change, or one saying "
                        "why nothing on a screen changes)")
    for i in items:
        if i.get("source") not in ("requirement", "design", "review", "change"):
            problems.append(f"{i.get('id')}: source must be requirement, design, review or change")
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
            k = r.get("id")
            if k not in results:
                results[k] = dict(r)
                continue
            # one item spread over groups (its screens sit in several): a failure in any group wins, the screens add up
            had = results[k]
            if r.get("status") == "failed" and had.get("status") != "failed":
                had["status"], had["note"] = "failed", r.get("note")
            had["screens"] = list(dict.fromkeys((had.get("screens") or []) + (r.get("screens") or [])))
    for it in lst.get("items", []):
        if it.get("action") == "hold":
            it["status"] = "held"
            continue
        r = results.get(it.get("id")) or (results.get(f"{it.get('project')}/{it.get('id')}") if it.get("project") else None)
        if it.get("source") == "design" and not r and it.get("lead"):
            r = {"status": "done"}                   # the shared look files, which the lead changes itself
        it["status"] = (r or {}).get("status") or "failed"
        if r and r.get("screens"):
            # add, never replace: the lead names screens on the list to explain the compare (LMS v3: Reports on
            # R-3.18), which the fixer's report does not know about
            it["screens"] = list(dict.fromkeys((it.get("screens") or []) + r["screens"]))
        if r and r.get("note"):
            it["note"] = r["note"]
        if not r:
            it["note"] = "no fixer reported this item"
    # "done" is what the screens show, not what a fixer said (PROTOTYPE-REVIEW-COMMENTS-DESIGN-2026-12-20)
    ver = (jread(root / CHANGES / str(n) / "verify.json", {}) or {}).get("items", {})
    look_n = 0
    for it in lst.get("items", []):
        if it.get("action") != "apply" or not it.get("done_when"):
            continue
        scripted = [c for c in it["done_when"] if c.get("type") in ("absent", "present")]
        look = [c.get("what") for c in it["done_when"] if c.get("type") == "person"]
        if it.get("status") == "done" and scripted:
            v = ver.get(it.get("id"))
            if not v:
                it["status"], it["note"] = "failed", "not verified: changes.py verify did not run for it"
            elif not v.get("ok"):
                bad = [c for c in v.get("checks", []) if not c.get("ok")]
                it["status"] = "failed"
                it["note"] = "a check failed: " + "; ".join(c.get("said", "") for c in bad)[:400]
        if look:
            it["look"] = look                        # done by the script's word, still for a person to look at
            look_n += it.get("status") == "done"
    st = {i.get("id"): i.get("status") for i in lst.get("items", [])}
    for c in lst.get("comments", []):
        c["status"] = st.get(c.get("item")) if c.get("outcome") in ("change", "hold") else c.get("outcome")
    cmp = jread(root / CHANGES / str(n) / "compare.json")
    if cmp:
        lst["unexplained"], lst["compare"] = cmp.get("unexplained", []), cmp.get("page")
        lst["layout"] = (cmp.get("hides") or []) + [f"{k} now scrolls sideways" for k in cmp.get("sideways") or []]
    lst["finished_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    jwrite(p, lst)
    write_js(root, proto)
    snapshot(root)
    c = Counter(i["status"] for i in lst.get("items", []))
    cc = Counter(x.get("status") or "?" for x in lst.get("comments", []))
    print(f"{'OK' if not c.get('failed') else 'FAILED ITEMS'} update {n}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(c.items()))
          + (f"; comments {len(lst.get('comments', []))} (" + ", ".join(f"{k} {v}" for k, v in sorted(cc.items())) + ")"
             if lst.get("comments") else "")
          + (f"; {look_n} done items need a person's look" if look_n else "")
          + (f"; screens changed with no item: {', '.join(lst['unexplained'])}" if lst.get("unexplained") else "")
          + (f"; layout to look at: {'; '.join(lst['layout'])}" if lst.get("layout") else ""))
    return 0 if not c.get("failed") else 1


# ---------------------------------------------------------------- checking from the outside
def _pages(text: dict, role=None, screens=None) -> dict:
    return {k: v for k, v in text.items() if (not role or k.split("|")[0] == role)
            and (not screens or k.split("|")[2] in screens)}


def _visible(v: dict) -> str:
    return "\n".join((v.get(f) or "") for f in ("h1", "main", "menu"))


def run_check(text: dict, ch: dict) -> dict:
    """One done_when check against the visible text. A screen in scope that did not draw fails the check: an
    'absent' must never pass on a page that showed nothing."""
    pages = _pages(text, ch.get("role"), ch.get("screens"))
    if not pages:
        return {**ch, "ok": False, "said": f"no page opens for {ch.get('role') or 'any role'} on "
                                          f"{', '.join(ch.get('screens') or []) or 'any screen'}"}
    broken = [k for k, v in pages.items() if v.get("error") or not (v.get("main") or "").strip()]
    if broken:
        return {**ch, "ok": False, "said": f"did not draw: {', '.join(broken[:5])}"}
    needle = ch["text"]
    hit = [k for k, v in pages.items()
           if (re.search(needle, _visible(v)) if ch.get("regex") else needle in _visible(v))]
    ok = not hit if ch["type"] == "absent" else bool(hit)
    said = (f'"{needle}" still on {len(hit)} page(s): {", ".join(hit[:5])}' if ch["type"] == "absent" and hit else
            f'"{needle}" on no page of {len(pages)}' if ch["type"] == "present" and not hit else
            f'{ch["type"]} "{needle}": ok on {len(pages)} page(s)')
    return {**ch, "ok": ok, "said": said, "found": hit[:10]}


def verify(root: Path, proto: Path, n: int) -> int:
    import look
    lst = jread(root / CHANGES / f"{n}.json")
    if not lst:
        print(f"FAIL no change list .prototype/changes/{n}.json")
        return 1
    text = look.text(proto)
    jwrite(root / CHANGES / str(n) / "after-text.json", text)
    out, bad = {}, 0
    for it in lst.get("items", []):
        if it.get("action") != "apply" or not it.get("done_when"):
            continue
        checks = [run_check(text, c) for c in it["done_when"] if c.get("type") in ("absent", "present")]
        look_at = [c.get("what") for c in it["done_when"] if c.get("type") == "person"]
        ok = all(c["ok"] for c in checks)
        bad += not ok
        out[it["id"]] = {"ok": ok, "checks": checks, "look": look_at}
        print(f"{'PASS' if ok else 'FAIL'} {it['id']}: " + ("; ".join(c["said"] for c in checks) or "no scripted check")
              + (f" | for a person: {'; '.join(look_at)}" if look_at else ""))
    jwrite(root / CHANGES / str(n) / "verify.json",
           {"at": datetime.datetime.now().isoformat(timespec="seconds"), "pages": len(text), "items": out})
    print(f"{'OK' if not bad else 'FAILED'} verify {n}: {len(out) - bad} of {len(out)} items pass, on {len(text)} pages")
    return 0 if not bad else 1


def names(root: Path) -> tuple:
    """({screen id: title}, {persona id: name}), for pages a customer reads: never "tpl-workflow" or "crew"."""
    scr = {x.get("id"): x.get("title") for x in live_screens(root) if x.get("id") and x.get("title")}
    ppl = {x.get("id"): x.get("name") for x in (jread(root / ".prototype" / "people.json", []) or [])
           if isinstance(x, dict) and x.get("id") and x.get("name")}
    return scr, ppl


def reviewers_words(root: Path) -> dict:
    """(project, comment id) -> the comment as the review service exported it (reviewer, screen, text)."""
    said = {}
    for f in sorted((root / REVIEW_DIR).glob("*.md")):
        ex = parse_export(f.read_text(errors="replace"))
        for c in ex["comments"]:
            said[(ex["project"], c["id"])] = c
    return said


def summary(root: Path, lst: dict, n: int, shown: list) -> str:
    """The top of the compare page, so the page is the update's whole report for the customer (Bharath, 20 Dec): the
    counts, then every comment that changed no screen, in the order the customer must act on them (the questions,
    then the held ones and what blocks each, then looks good and declined), then the changes a person must still look
    at, each linked to its screen below. Every comment of the update is on the page: as a change above its screen,
    or here."""
    import html as _html
    esc = lambda t: _html.escape(str(t or ""))
    said = reviewers_words(root)
    title, _ = names(root)
    comments = lst.get("comments") or []
    items = {i["id"]: i for i in lst.get("items", [])}
    apply = [i for i in lst.get("items", []) if i.get("action") == "apply"]
    ver = (jread(root / CHANGES / str(n) / "verify.json", {}) or {}).get("items", {})
    by = {}
    for c in comments:
        by.setdefault(c.get("outcome"), []).append(c)

    def words(c):
        m = said.get((c.get("project") or "", c.get("id"))) or {}
        t = m.get("text") or ""
        return (f"<b>{esc(c.get('id'))}</b> · {esc(m.get('reviewer') or '?')} · {esc(m.get('screen') or '')}"
                + (f": “{esc(t[:400])}{'…' if len(t) > 400 else ''}”" if t else ""))

    def section(title, note, rows):
        return (f"<h2>{title} ({len(rows)})</h2><p class=small>{note}</p><ol class=sum>{''.join(rows)}</ol>"
                if rows else "")

    q = [f"<li>{words(c)}<p><b>Our proposed answer:</b> {esc(c.get('why'))}</p></li>" for c in by.get("question", [])]
    h = []
    for c in by.get("hold", []):
        it = items.get(c.get("item")) or {}
        h.append(f"<li>{words(c)}<p><b>{esc(it.get('id'))}</b> {esc(it.get('what'))}</p>"
                 f"<p><b>Waits for:</b> {esc(it.get('why') or c.get('why'))}</p></li>")
    rest = [f"<li>{words(c)}<p><b>{'Already as asked' if c.get('outcome') == 'looks good' else 'Declined'}:</b> "
            f"{esc(c.get('why'))}</p></li>" for c in by.get("looks good", []) + by.get("declined", [])]
    look = []
    for i in apply:
        what = [c.get("what") for c in i.get("done_when") or [] if c.get("type") == "person"]
        if not what:
            continue
        on = next((x for x in i.get("screens") or [] if x in shown), None)
        look.append(f"<li><b>{esc(i['id'])}</b> {esc(i.get('what'))}<p>{'; '.join(esc(w) for w in what)}"
                    + (f" <a href='#s-{esc(on)}'>see {esc(title.get(on, on))}</a>" if on else "") + "</p></li>")
    # a change whose screens have no picture below (the menu on every screen, "*"; a step inside a form; a screen
    # whose text did not change): listed here with its comments, so every comment of the update is on the page
    other = []
    for i in apply:
        if any(x in shown for x in i.get("screens") or []):
            continue
        cs = [c for c in comments if c.get("item") == i["id"]]
        v = ver.get(i["id"])
        res = ("" if not v else " <span class=ok>check passed</span>" if v["ok"] and v.get("checks")
               else " <span class=bad>check failed</span>" if not v["ok"] else "")
        where = ("every screen" if "*" in (i.get("screens") or [])
                 else ", ".join(title.get(x, x) for x in i.get("screens") or []) or "?")
        other.append(f"<li><b>{esc(i['id'])}</b>{res} {esc(i.get('what'))} <span class=small>(on: {esc(where)})</span>"
                     + (f"<ul class=small>{''.join(f'<li>{words(c)}</li>' for c in cs)}</ul>" if cs else "") + "</li>")
    scripted = [i for i in apply if any(c.get("type") in ("absent", "present") for c in i.get("done_when") or [])]
    passed = sum(1 for i in scripted if (ver.get(i["id"]) or {}).get("ok"))
    from_c = len(by.get("change", []))
    head = (f"<p class=counts><b>{len(comments)} review comments</b>: {from_c} became {len(apply)} changes "
            f"({passed} of {len(scripted)} with a scripted check pass it on the screens; {len(look)} for a person to look "
            f"at), {len(by.get('question', []))} questions, "
            f"{len(by.get('hold', []))} held, {len(by.get('looks good', []))} already as asked, "
            f"{len(by.get('declined', []))} declined.</p>") if comments else ""
    return (head
            + section("Questions for you", "Nothing changes on the screens until you answer. Answer as a comment on "
                      "the screen in the review site; the next update applies the answer.", q)
            + section("Held until the requirements change", "A real change, but the requirements (BRD) say "
                      "otherwise or say nothing; it comes back at every update until they change.", h)
            + section("Already as asked, and declined", "", rest)
            + section("Other changes, with no picture below", "Made once to a part every screen shares (the menu, "
                      "the top bar) or inside a step of a form; open the prototype to see them.", other)
            + section("For a person to look at", "Changes a script cannot judge (layout, wording, feel); please look "
                      "at each.", look))


def embed(png: Path) -> str:
    """A picture inside the page (JPEG), so the page is one file that can be sent on its own."""
    import base64
    import io
    try:
        from PIL import Image
        im = Image.open(png).convert("RGB")
        if im.width > 1100:                      # half the page's width at most: sharp enough, a third of the size
            im = im.resize((1100, round(im.height * 1100 / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        return "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()


def modified(root: Path, lst: dict, screen: str, ids: list, n: int) -> str:
    """What was changed on one screen, for the compare page, above its pictures: per item naming the screen, what it
    changes, where on this screen, its check result, what a person must look at, and the reviewers' own words that
    asked for it (from the exports in inputs/prototype-review), so the pictures can be read against what was asked."""
    import html as _html
    esc = lambda t: _html.escape(str(t or ""))
    if not ids:
        return "<p class=bad><b>No item names this screen</b>: the change here was not asked for.</p>"
    said = reviewers_words(root)
    checked = (jread(root / CHANGES / str(n) / "verify.json", {}) or {}).get("items", {})
    by_id = {it["id"]: it for it in lst.get("items", [])}
    out = []
    for i in ids:
        it = by_id.get(i) or {}
        v = checked.get(i)
        res = ("" if not v else "<span class=ok>check passed</span>" if v["ok"] and v.get("checks")
               else "<span class=bad>check failed</span>" if not v["ok"] else "<span class=look>no scripted check</span>")
        # a where line starts with the screens it is on: "me, library: ..." or "documents (crew view): ..."
        on = lambda w: screen.lower() in [re.sub(r"\s*\(.*\)$", "", x).strip().lower()
                                          for x in w.split(":", 1)[0].split(",")]
        # only the lines for this screen (the others may name a file, which the customer does not need), shown
        # without the screen-list prefix: the heading above already names the screen
        here = [w.split(":", 1)[1].strip() if ":" in w else w for w in it.get("where") or [] if on(w)]
        here = [re.sub(r"\s*\((?:changed |made )?(?:by )?(?:the )?lead\b[^)]*\)", "", w) for w in here]   # a note to us
        asked = []
        for c in it.get("comments") or []:
            m = said.get((it.get("project") or "", c))
            words = (m or {}).get("text") or ""
            asked.append(f"<li><b>{esc(c)}</b>" + (f" · {esc(m.get('reviewer'))}" if m and m.get("reviewer") else "")
                         + (f": “{esc(words[:400])}{'…' if len(words) > 400 else ''}”" if words else "") + "</li>")
        look_at = [c.get("what") for c in it.get("done_when") or [] if c.get("type") == "person"]
        out.append(f"<div class=item><p><b>{esc(i)}</b> {res} {esc(it.get('what'))}</p>"
                   + (f"<p class=small>Where: {'; '.join(esc(w) for w in here)}</p>" if here else "")
                   + (f"<p class=small>For a person to look at: {'; '.join(esc(w) for w in look_at)}</p>" if look_at else "")
                   + (f"<p class=small>Asked for by:</p><ul class=small>{''.join(asked)}</ul>" if asked else "")
                   + "</div>")
    return "<p>Modified here:</p>" + "".join(out)


def compare(root: Path, proto: Path, n: int, limit: int = 24) -> int:
    """Every screen whose visible text changed since version n-1, the items naming it, and the ones no item names;
    the changed screens before and after, side by side, in changes/<n>/compare/index.html."""
    import html as _html
    import look
    before_dir = root / VERSIONS / str(n - 1) / "prototype"
    if not before_dir.is_dir():
        print(f"FAIL no frozen version {n - 1} to compare with ({before_dir.relative_to(root)})")
        return 1
    lst = jread(root / CHANGES / f"{n}.json", {}) or {}
    after = jread(root / CHANGES / str(n) / "after-text.json") or look.text(proto)
    before = look.text(before_dir)
    named = {}
    for it in lst.get("items", []):
        if it.get("action") != "apply":
            continue
        scr = it.get("screens") or []
        for s in scr:
            named.setdefault(s, []).append(it["id"])
    changed = {}
    for k in sorted(set(before) | set(after)):
        if (before.get(k) or {}).get("main") != (after.get(k) or {}).get("main"):
            changed.setdefault(k.split("|")[2], []).append(k)
    # only the page's own text is compared, so a change to the menu or the top bar ("*") explains no screen: a screen
    # whose page changed is explained only by an item that names it (the LMS trial: sample data added for one item
    # moved a count on Reports, which no item named)
    unexplained = [s for s in changed if s not in named]
    sideways = [k for k, v in after.items() if v.get("sideways") and not (before.get(k) or {}).get("sideways")]
    # a table that grew past its frame hides columns behind a sideways scroll: the LMS trial's Actions column. A few
    # pixels are common and harmless; 40 more than before is a column
    hides = [f"{k} ({(before.get(k) or {}).get('hidden') or 0}px to {v['hidden']}px)" for k, v in after.items()
             if (v.get("hidden") or 0) >= 40 and (v.get("hidden") or 0) > ((before.get(k) or {}).get("hidden") or 0) + 20]
    out = root / CHANGES / str(n) / "compare"
    flagged = {h.split("|")[2].split(" ")[0] for h in hides}
    show = sorted(changed, key=lambda s: (s not in unexplained and s not in flagged, s))[:limit]
    first = [changed[s][0] for s in show]
    look.pictures(before_dir, [k for k in first if k in before], out, "before")
    look.pictures(proto, [k for k in first if k in after], out, "after")
    title, ppl = names(root)
    projs = sorted({i.get("project") for i in lst.get("items", []) if i.get("project")})
    proj = projs[0] if len(projs) == 1 else ""
    rows = []
    for s, k in zip(show, first):
        role, dev, _ = k.split("|")
        why = modified(root, lst, s, named.get(s, []), n)
        img = lambda tag: (f"<img src='{embed(out / f'{s}.{role}.{dev}.{tag}.png')}'>"
                           if (out / f"{s}.{role}.{dev}.{tag}.png").is_file() else "<p>(not on this side)</p>")
        rows.append(f"<h3 id='s-{_html.escape(s)}'>{_html.escape(title.get(s, s))} · {_html.escape(ppl.get(role, role))}"
                    f" · {dev}</h3>{why}"
                    f"<div class=r><figure><figcaption>Version {n - 1}</figcaption>{img('before')}</figure>"
                    f"<figure><figcaption>Version {n}</figcaption>{img('after')}</figure></div>")
    (out / "index.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>Version {0} against {1}</title><style>body{{font:14px system-ui;"
        "margin:20px}}.r{{display:flex;gap:16px;align-items:flex-start}}figure{{margin:0;flex:1}}img{{width:100%;"
        "border:1px solid #ccc}}.item{{border-left:3px solid #36c;padding:2px 10px;margin:6px 0;background:#f6f8fc}}"
        ".item p{{margin:4px 0}}.small{{font-size:13px;color:#444}}.ok{{color:#070}}.bad{{color:#b00}}.look{{color:#a60}}"
        ".sum li{{margin:8px 0}}.sum p{{margin:3px 0}}.counts{{font-size:15px}}h3{{margin-top:28px}}"
        "</style>".format(n, n - 1)
        + f"<h1>{_html.escape(proj + ': ') if proj else ''}Version {n}: what changed since version {n - 1}</h1>"
        + summary(root, lst, n, show)
        + "<h2>The screens, before and after</h2><p>{0} screens changed; shown: {1}. Changed with no item: {2}. "
        "Pages that now scroll sideways: {3}. Tables that now hide a column behind a sideways scroll: {4}.</p>".format(
            len(changed), len(show), ", ".join(title.get(x, x) for x in unexplained) or "none",
            ", ".join(sideways) or "none",
            _html.escape(", ".join(hides)) or "none")
        + "".join(rows))
    page = (out / "index.html").relative_to(root).as_posix()
    jwrite(root / CHANGES / str(n) / "compare.json",
           {"at": datetime.datetime.now().isoformat(timespec="seconds"), "page": page, "unexplained": unexplained,
            "sideways": sideways, "hides": hides, "changed": {s: {"pages": len(v), "items": named.get(s, [])} for s, v in changed.items()}})
    print(f"OK compare {n}: {len(changed)} screens changed; with no item: {', '.join(unexplained) or 'none'}; "
          f"sideways now: {len(sideways)}; a column now hidden: {', '.join(hides) or 'none'}; pictures in {page}")
    return 0


def scope(item: dict) -> str:
    """'shared' when the change was made once to a part many screens use (a chart, the cards, the top bar), so the
    footer folds it into one line; 'screen' when it belongs to the screens it names. The update writes it; a list
    from before 16 Dec has none: a design change was made in the shared files (SKILL.md, update step 3), the others
    on their screens."""
    s = item.get("scope")
    if s in ("shared", "screen"):
        return s
    return "shared" if item.get("source") == "design" else "screen"


def write_js(root: Path, proto: Path) -> None:
    """Every version's changes, newest first: this project's, then those a brought-in prototype carried from the
    Elixa it was made in (.prototype/changes/brought-in/<project>/<v>.json), labelled with that project."""
    def one(q: Path, label: str) -> dict:
        d = jread(q, {}) or {}
        return {"n": int(q.stem), "label": label, "at": (d.get("finished_at") or d.get("at") or "")[:10],
                "items": [{**{k: i.get(k) for k in ("id", "source", "what", "screens", "status", "why")},
                           "scope": scope(i)} for i in d.get("items", [])]}
    ups = [one(q, f"Version {q.stem}") for q in reversed(updates(root))]
    for proj in sorted((root / CHANGES / "brought-in").glob("*")):
        ups += [one(q, f"{proj.name}, version {q.stem}") for q in
                sorted((q for q in proj.glob("*.json") if q.stem.isdigit()), key=lambda q: -int(q.stem))]
    (proto / "changes.js").write_text(
        "/* Written by changes.py from .prototype/changes/: the footer \"Changes on this screen\". Never edit by hand; "
        "prototype-only, never part of the product. */\nwindow.CHANGES = "
        + json.dumps(ups, indent=1, ensure_ascii=False) + ";\n")


# ---------------------------------------------------------------- versions
def version_inputs(root: Path) -> list:
    """Every input a version is made from, as paths relative to the planning folder (PROTOTYPING-DESIGN section 5)."""
    rel, _ = read_requirements(root)
    files = [rel] if rel else []
    disc = root / "inputs" / "discovery"
    if disc.is_dir():
        files += [p.relative_to(root).as_posix() for p in sorted(disc.rglob("*"))
                  if p.is_file() and not p.name.startswith(".")]
    files += design_files(root)
    for d in (REVIEW_DIR,):
        if (root / d).is_dir():
            files += [p.relative_to(root).as_posix() for p in sorted((root / d).glob("*.md"))]
    for f in (TYPED, ".prototype/people.json"):
        if (root / f).is_file():
            files.append(f)
    seen, out = set(), []
    for f in files:
        if f not in seen and (root / f).is_file():
            seen.add(f)
            out.append(f)
    return out


def freeze(root: Path, proto: Path, v: int, kind: str, extra: dict = None) -> int:
    """Keep version v for good: .prototype/versions/<v>/{prototype/, inputs/, records/, version.json, package.json}.
    An existing version is never touched."""
    dst = root / VERSIONS / str(v)
    if dst.exists():
        print(f"KEPT version {v} exists; a version is never changed")
        return 0
    if not (proto / "index.html").is_file():
        print(f"NO prototype in {proto}")
        return 2
    if kind == "update" and (root / VERSIONS / str(v - 1) / "prototype" / "index.html").is_file():
        # the frame (menus, home pages, screen names and addresses) moves only when a change asks for it (frame.py)
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("frame.py")), "check", "--root", str(root),
                            "--v", str(v), "--proto", str(proto)], capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            print(f"REFUSED version {v} is not kept: put the frame back, or make the change a question")
            return 1
    tmp = root / VERSIONS / f".{v}.tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(proto, tmp / "prototype", ignore=shutil.ignore_patterns(".DS_Store", "node_modules"))
    for rel in version_inputs(root):
        out = tmp / "inputs" / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, out)
    rec = tmp / "records"
    rec.mkdir(parents=True)
    for f in ("decisions.json", "coverage-after.json", "people.json", "manifest.json"):
        if (root / ".prototype" / f).is_file():
            shutil.copy2(root / ".prototype" / f, rec / f)
    # the requirements this version was made from: the copy its update compared against (sources/, kept by `finish`),
    # else the run's own normalised copy (the baseline)
    made_from = (jread(root / SOURCES / "requirements.json", {}) or {}).get("data")
    if made_from:
        jwrite(rec / "requirements.json", made_from)
    elif (root / ".prototype" / "requirements.json").is_file():
        shutil.copy2(root / ".prototype" / "requirements.json", rec / "requirements.json")
    for q in updates(root):
        if int(q.stem) <= v:
            (rec / "changes").mkdir(exist_ok=True)
            shutil.copy2(q, rec / "changes" / q.name)
    if (root / CHANGES / "brought-in").is_dir():
        shutil.copytree(root / CHANGES / "brought-in", rec / "changes" / "brought-in")
    lst = jread(root / CHANGES / f"{v}.json", {}) or {}
    counts = Counter(i.get("source") for i in lst.get("items", []))
    held = sum(1 for i in lst.get("items", []) if i.get("status") == "held" or i.get("action") == "hold")
    screens = len(list((proto / "screens").glob("*.js"))) if (proto / "screens").is_dir() else None
    info = {"v": v, "kind": kind, "made_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "screen_files": screens, "changes": dict(counts), "held": held, "approved": None, **(extra or {})}
    jwrite(tmp / "version.json", info)
    files = {p.relative_to(tmp).as_posix(): sha(p) for p in sorted(tmp.rglob("*")) if p.is_file()}
    jwrite(tmp / "package.json", {"format": "elixa-prototype-version/1", "version": info, "files": files})
    tmp.rename(dst)
    print(f"OK version {v} kept ({kind}): {len(files)} files")
    return 0


def aside_run_files(root: Path, v: int, aside: Path) -> None:
    """What update v's run left beside its change list: the fixers' results (.prototype/changes/<v>/) and their
    decision logs (.prototype/decisions/u<v>-*.json). The next update has the same number, so left in place they
    would read as its own work."""
    if (root / CHANGES / str(v)).is_dir():
        shutil.move(str(root / CHANGES / str(v)), str(aside / f"changes-{v}"))
    for f in sorted((root / ".prototype" / "decisions").glob(f"u{v}-*.json")):
        (aside / "decisions").mkdir(exist_ok=True)
        shutil.move(str(f), str(aside / "decisions" / f.name))


def rollback(root: Path, v: int) -> int:
    """Take back the newest version v when it is not approved and not the build's: it is moved aside, kept for the
    record (.prototype/rolled-back/<v>-<time>/), and the working prototype, the manifest and the "before" of the next
    update are put back to version v-1, so v's changes are waiting again and the next update makes version v anew."""
    vers = sorted(int(p.name) for p in (root / VERSIONS).glob("*") if p.name.isdigit())
    if not vers or vers[-1] != v or v < 2:
        print(f"REFUSED only the newest version, and never the baseline, is rolled back (newest: {vers[-1] if vers else None})")
        return 1
    if str(v) in (jread(root / VERSIONS / "approvals.json", {}) or {}):
        print(f"REFUSED version {v} is approved: withdraw the approval first")
        return 1
    if (jread(root / ".prototype" / "build-input.json", {}) or {}).get("version") == v:
        print(f"REFUSED the build uses version {v}: choose another version for the build first")
        return 1
    prev = root / VERSIONS / str(v - 1)
    man = jread(root / ".prototype" / "manifest.json", {}) or {}
    proto = root / (man.get("prototype") or "prototype-generated")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    aside = root / ".prototype" / "rolled-back" / f"{v}-{stamp}"
    aside.mkdir(parents=True)
    shutil.move(str(root / VERSIONS / str(v)), str(aside / "version"))
    if (root / CHANGES / f"{v}.json").is_file():
        shutil.move(str(root / CHANGES / f"{v}.json"), str(aside / f"changes-{v}.json"))
    aside_run_files(root, v, aside)
    # the working prototype back to v-1 (its frozen copy is the truth)
    if proto.is_dir():
        shutil.rmtree(proto)
    shutil.copytree(prev / "prototype", proto)
    # the "before" of the next update: v-1's design files and the requirements it was made from
    design = root / SOURCES / "design"
    if design.is_dir():
        shutil.rmtree(design)
    kept = prev / "inputs"
    std = (jread(root / "inputs" / "standards" / "resolved.json", {}) or {}).get("design_md")
    for f in sorted(kept.rglob("*")) if kept.is_dir() else []:
        rel = f.relative_to(kept).as_posix()
        if f.is_file() and (any(rel.startswith(d.rstrip("/") + "/") for d in DESIGN_DIRS) or rel == std):
            (design / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, design / rel)
    reqs = jread(prev / "records" / "requirements.json", None)
    rel, _ = read_requirements(root)
    if reqs is not None and rel:
        jwrite(root / SOURCES / "requirements.json", {"source": rel, "data": reqs})
    if (prev / "records" / "manifest.json").is_file():
        shutil.copy2(prev / "records" / "manifest.json", root / ".prototype" / "manifest.json")
    write_js(root, proto)
    jwrite(aside / "rolled-back.json", {"v": v, "at": datetime.datetime.now().isoformat(timespec="seconds"),
                                        "back_to": v - 1})
    print(f"OK version {v} rolled back to version {v - 1}; kept in {aside.relative_to(root)}")
    return 0


def snapshot(root: Path, design_only: bool = False) -> None:
    """Keep what the prototype is now made from: the next update compares against it. design_only: when a prototype
    made before versions existed is recorded as version 1, its design becomes the "before"; its requirements keep the
    copy it was made from (.prototype/requirements.json), so edits since then still show."""
    src = root / SOURCES
    design = src / "design"
    if design.is_dir():
        shutil.rmtree(design)
    for rel in design_files(root):
        dst = design / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dst)
    if design_only:
        return
    rel, data = read_requirements(root)
    if data:
        jwrite(src / "requirements.json", {"source": rel, "data": data})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["detect", "check", "finish", "verify", "compare", "js", "snapshot", "freeze",
                                    "rollback"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--proto")
    ap.add_argument("--n", type=int)
    ap.add_argument("--v", type=int)
    ap.add_argument("--kind", default="update", choices=["baseline", "update", "brought-in"])
    ap.add_argument("--print", action="store_true", help="detect: print the pending JSON, write nothing")
    ap.add_argument("--design-only", action="store_true", help="snapshot: keep only the design as the 'before'")
    ap.add_argument("--note", help="freeze: a note kept in version.json (e.g. recorded later than made)")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    if a.cmd == "detect":
        return detect(root, a.print)
    if a.cmd == "check":
        return check(root, a.n)
    if a.cmd == "rollback":
        return rollback(root, a.v)
    if a.cmd == "snapshot":
        snapshot(root, a.design_only)
        print("OK sources kept")
        return 0
    proto = Path(a.proto).resolve() if a.proto else None
    if not proto:
        print("FAIL --proto is needed")
        return 2
    if a.cmd == "finish":
        return finish(root, proto, a.n)
    if a.cmd == "verify":
        return verify(root, proto, a.n)
    if a.cmd == "compare":
        return compare(root, proto, a.n)
    if a.cmd == "freeze":
        return freeze(root, proto, a.v, a.kind, {"note": a.note} if a.note else None)
    write_js(root, proto)
    print("OK changes.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
