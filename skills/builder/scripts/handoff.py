#!/usr/bin/env python3
"""The handoff record: which version of the plan a build is made from, and what one story left for another (Elixa
docs/elixa/HANDOFF-RECORD-DESIGN-2026-12-26.md, approved by Bharath 26 Dec 2026).

    python3 handoff.py show                    the record in plain words (the build's report uses it)
    python3 handoff.py given <id> "<how>"      something left for the release has been given

Why: a CRM story built the check that opens production and wrote "for the submit form to call"; the form was built one
wave later and never called it, so production refused every introduction. The note was there; nobody read it.

The record is `.elixa/build/handoff.json` beside the conductor's state, written only by this script:
  documents   the planning documents the build uses: path, sha256, planning run, who approved it and when
  readiness   the start check's results
  outputs     per merged story: its code files and tests
  takes       per started story: a mark of what its story pack took from each document
  changes     documents that changed during the build, and the stories they touch
  items       what was left: {id, from, for, owner, state, what, why, note, file, test}
              state: open | settled | unsettled | release | lasting; owner: the requirement not accepted while unsettled

**It informs the build and never holds it** (Bharath: "Full auto should not break in this design"). Every function the
conductor calls returns quietly whatever goes wrong; without a record the build works as before it existed. Nothing here
flags or parks a story, uses one of its tries, asks a question or fails a check.
"""
from __future__ import annotations

import functools
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

RECORD = Path(".elixa/build/handoff.json")
HANDED = Path(".elixa/build/left-for-you.json")        # in a story's own copy of the code
OPEN, SETTLED, UNSETTLED, RELEASE, LASTING = "open", "settled", "unsettled", "release", "lasting"
PLAN = "the plan"
ASK_SEC, SILENT_SEC = 30, 600       # an Elixa that does not answer is not asked again for ten minutes
_silent_until = 0.0


def harmless(default):
    """The build goes on whatever this script does: a failure is one line in the journal."""
    def wrap(f):
        @functools.wraps(f)
        def call(code, *a, **k):
            try:
                return f(code, *a, **k)
            except Exception as e:  # noqa: BLE001 - the one rule of this file
                try:
                    from build_run import journal
                    journal(code, f"handoff record: {f.__name__} did not work ({type(e).__name__}: {e}); the build goes on")
                except Exception:  # noqa: BLE001
                    pass
                return default() if callable(default) else default
        return call
    return wrap


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load(code: Path) -> dict:
    """The record, or {} when there is none or it cannot be read."""
    try:
        d = json.loads((code / RECORD).read_text())
    except (OSError, ValueError):
        return {}
    return d if sound(d) else {}


def sound(d) -> bool:
    """Whether every entry has what the functions here read. One damaged entry makes the whole record "not recorded": the
    build then works as before the record existed, instead of stopping on it."""
    def all_have(name, *keys):
        rows = d.get(name)
        return isinstance(rows, list) and all(isinstance(r, dict) and all(isinstance(r.get(k), str) for k in keys) for r in rows)
    return (isinstance(d, dict) and all_have("items", "id", "from", "for", "owner", "state", "what")
            and all(i["state"] in (OPEN, SETTLED, UNSETTLED, RELEASE, LASTING) for i in d["items"])
            and ("documents" not in d or all_have("documents", "path", "sha256")) and ("changes" not in d or all_have("changes")))


def save(code: Path, rec: dict) -> None:
    f = code / RECORD
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=1) + "\n")
    tmp.replace(f)


def say(code: Path, line: str) -> None:
    from build_run import journal
    journal(code, line)


def ask(code: Path, tool: str, args: dict):
    """One read from Elixa, or None. The first failure is the last for ten minutes, so a silent Elixa costs seconds."""
    global _silent_until
    if time.monotonic() < _silent_until:
        return None
    try:
        from elixa_send import read_tool
        return read_tool(code, tool, args, timeout=ASK_SEC)
    except Exception as e:  # noqa: BLE001
        _silent_until = time.monotonic() + SILENT_SEC
        say(code, f"handoff record: Elixa did not answer {tool} ({str(e)[:200]}); the build goes on")
        return None


def plan_documents(code: Path) -> list:
    got = ask(code, "codeloom_builder_plan_documents", {}) or {}
    return [d for d in got.get("documents") or [] if isinstance(d, dict) and d.get("path") and d.get("sha256")]


def takes(code: Path, key: str) -> dict:
    got = ask(code, "codeloom_builder_story_pack", {"story": key}) or {}
    return got.get("takes") or {}


# ── the plan the build is made from ─────────────────────────────────────────────────────────────────────────────────
@harmless(None)
def start(code: Path, st: dict) -> None:
    """Record the plan before the first story. A build already going when this feature came has no record and gets none."""
    if (code / RECORD).exists():
        if not load(code):
            say(code, "handoff record: it cannot be read; the build goes on without it")
        return
    if any(v.get("attempts") for v in st["stories"].values() if not v.get("from")):
        return
    docs = plan_documents(code)
    try:
        ready = json.loads((code / ".elixa/sprints/BUILD/process-start.json").read_text()).get("checks") or []
    except (OSError, ValueError):
        ready = []
    save(code, {"at": now(), "documents": docs, "why": "" if docs else "Elixa gave no list of approved planning documents",
                "readiness": [{"check": c.get("check"), "ok": c.get("ok")} for c in ready], "outputs": {}, "takes": {},
                "changes": [], "items": []})
    say(code, f"handoff record: built from {len(docs)} planning documents" if docs else "handoff record: which plan is built is not recorded")


@harmless(None)
def refresh(code: Path, st: dict) -> None:
    """A finished planner run changed documents during the build: stories not started get the new version; a started story
    that uses a changed part gets an open item, done after the last wave."""
    rec = load(code)
    if not rec.get("documents"):
        return
    new = plan_documents(code)
    had = {d["path"]: d["sha256"] for d in rec["documents"]}
    moved = sorted(d["path"] for d in new if had.get(d["path"]) != d["sha256"])
    if not moved:
        return
    rec["documents"] = new + [d for d in rec["documents"] if d["path"] not in {n["path"] for n in new}]
    save(code, rec)                     # from here Elixa gives the new version
    from build_run import BUILDING, BUILT, MERGED
    touched, unknown = [], []
    for key, v in st["stories"].items():
        if v["status"] not in (BUILDING, BUILT, MERGED) or v.get("from") or not v.get("attempts"):
            continue
        before, after = (rec.get("takes") or {}).get(key), takes(code, key)
        if not before or not after:
            unknown.append(key)
            continue
        parts = sorted(p for p in {*before, *after} if before.get(p) != after.get(p))
        if parts:
            touched.append(key)
            rec["takes"][key] = after
            add(rec, PLAN, key, f"Bring it up to date with the changed {', '.join(parts)}", "The document changed after this story started")
    rec["changes"].append({"at": now(), "documents": moved, "stories": touched, "not_known": unknown})
    save(code, rec)
    say(code, f"the plan changed ({', '.join(moved)[:300]}): stories not started use the new version; brought up to date after the last wave: "
              f"{', '.join(touched) or 'none'}" + (f"; could not be compared: {', '.join(unknown)}" if unknown else ""))


# ── what stories leave for each other ───────────────────────────────────────────────────────────────────────────────
def add(rec: dict, frm: str, target: str, what: str, why: str, state: str = OPEN) -> None:
    if any(i["from"] == frm and i["what"] == what and i["for"] == target and i["state"] != SETTLED for i in rec["items"]):
        return
    rec["items"].append({"id": f"H-{len(rec['items']) + 1}", "from": frm, "for": target, "state": state, "owner": target or frm,
                         "what": what, "why": why, "note": "", "file": "", "test": "", "at": now()})


def departures(res: dict) -> list:
    d = (res.get("asBuilt") or {}).get("departures") if isinstance(res.get("asBuilt"), dict) else None
    return [x for x in d if isinstance(x, dict) and x.get("what")] if isinstance(d, list) else []


def answered(wt: Path, res: dict) -> dict:
    """{item id: answer} for each item the story says it settled, when the code file and the test it names exist."""
    out = {}
    for s in res.get("settled") if isinstance(res.get("settled"), list) else []:
        if isinstance(s, dict) and s.get("id") and all(
                s.get(k) and (wt / str(s[k]).split("::", 1)[0]).is_file() for k in ("file", "test")):
            out[str(s["id"])] = s
    return out


def yours(i: dict, key: str) -> bool:
    """Open for this story; or not settled only because this story was parked, and a retry builds it now."""
    return i["owner"] == key and i["state"] == OPEN or i["for"] == key and i["state"] == UNSETTLED


@harmless(None)
def hand(code: Path, key: str, wt: Path, only: bool = False) -> None:
    """Give a story what others left for it. `only`: a fix story, which does this and nothing else."""
    f = wt / HANDED
    f.unlink(missing_ok=True)
    rec = load(code)
    if not rec:
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"story": key, "only": only, "items": [{k: i[k] for k in ("id", "from", "what", "why")}
                             for i in rec["items"] if yours(i, key)]}, indent=1) + "\n")
    if not only:
        got = takes(code, key)
        if got:
            rec.setdefault("takes", {})[key] = got
            save(code, rec)


@harmless(str)
def not_answered(code: Path, key: str, wt: Path, res: dict) -> str:
    """What was handed to this story and is not settled, in words for its next try; "" when nothing is."""
    if not load(code):
        return ""
    given = json.loads((wt / HANDED).read_text())["items"]
    done = answered(wt, res)
    left = [i for i in given if i["id"] not in done]
    return "; ".join(f"{i['id']}, left by {i['from']}, is not settled: {i['what']}" for i in left)[:1500]


@harmless(None)
def merged(code: Path, st: dict, key: str, wt: Path, res: dict, fixed: bool = False) -> None:
    """A story is in: close what it settled, take in what it left. A fix story leaves no new fix story."""
    rec = load(code)
    if not rec:
        return
    done = answered(wt, res)
    for i in rec["items"]:
        if yours(i, key) and i["id"] in done:
            s = done[i["id"]]
            i.update(state=SETTLED, file=str(s["file"]), test=str(s["test"]), note=str(s.get("note") or ""), settled_at=now())
    rows = [c for c in (res.get("asBuilt") or {}).get("criteria") or [] if isinstance(c, dict)] if isinstance(res.get("asBuilt"), dict) else []
    rec.setdefault("outputs", {})[key] = {k: sorted({str(x) for c in rows for x in c.get(k) or []}) for k in ("files", "tests")}
    known = {i["what"] for i in rec["items"] if i["from"] == key}
    for d in departures(res):
        what, by = str(d["what"]), str(d.get("settledBy") or "").strip()
        if what in known:
            continue
        if by.lower() in ("nobody", "release"):
            add(rec, key, "", what, str(d.get("why") or ""), LASTING if by.lower() == "nobody" else RELEASE)
            continue
        target = next((k for k in st["stories"] if k.upper() == by.upper()), "")
        add(rec, key, target or key, what, str(d.get("why") or ""), UNSETTLED if fixed else OPEN)
        if not target:
            rec["items"][-1]["note"] = f"It named {by}, which is not a story of this build" if by else "It did not say who settles it"
    save(code, rec)


# ── after the last wave ─────────────────────────────────────────────────────────────────────────────────────────────
@harmless(list)
def to_fix(code: Path, st: dict) -> list:
    """The stories that get one small fix story each. An item whose story was never built falls back to the story that left it."""
    rec = load(code)
    out = []
    for i in rec.get("items") or []:
        if i["state"] != OPEN:
            continue
        if (st["stories"].get(i["owner"]) or {}).get("status") != "merged" and i["from"] in st["stories"]:
            i.update(owner=i["from"], note=f"{i['for']} was not built")
        if (st["stories"].get(i["owner"]) or {}).get("status") != "merged":
            i.update(state=UNSETTLED, note=f"{i['owner']} was not built")
        elif i["owner"] not in out:
            out.append(i["owner"])
    if rec:
        save(code, rec)
    return out


@harmless(None)
def close(code: Path, key: str, why: str) -> None:
    """A fix story had its one try: what it did not settle stays not settled, and the build goes on."""
    rec = load(code)
    for i in rec.get("items") or []:
        if i["state"] == OPEN and i["owner"] == key:
            i.update(state=UNSETTLED, note=why[:500])
    if rec:
        save(code, rec)


@harmless(None)
def finish(code: Path, st: dict, why: str) -> None:
    """After the fix stories, whatever became of them: nothing stays open. What nobody settled is not settled, so full
    auto cannot accept its requirement (a crash in this step once left it open, which read as fine)."""
    to_fix(code, st)                    # an item of a story that was never built falls back to the story that left it
    rec = load(code)
    left = [i for i in rec.get("items") or [] if i["state"] == OPEN]
    for i in left:
        i.update(state=UNSETTLED, note=why[:500])
    if left:
        save(code, rec)


# ── for the end check, the report and the release ───────────────────────────────────────────────────────────────────
NOT_RECORDED = "The handoff from the plan was not recorded."


@harmless(lambda: [NOT_RECORDED])
def lines(code: Path) -> list:
    """The record in plain words, one fact a line."""
    rec = load(code)
    if not rec:
        return [NOT_RECORDED]
    docs = rec.get("documents") or []
    last = max(docs, key=lambda d: str(d.get("approved_at") or ""), default={})
    out = [f"Built from {len(docs)} planning documents, run {last.get('run')}, approved by {last.get('approved_by') or 'nobody named'}"
           f"{' on ' + str(last['approved_at'])[:10] if last.get('approved_at') else ''}." if docs else f"Which plan was built is not recorded: {rec.get('why')}."]
    for c in rec.get("changes") or []:
        out.append(f"The plan changed during the build ({', '.join(c.get('documents') or [])}); stories touched: {', '.join(c.get('stories') or []) or 'none'}"
                   + (f"; could not be compared: {', '.join(c['not_known'])}" if c.get("not_known") else "") + ".")
    word = {UNSETTLED: "Not settled", OPEN: "Still open", RELEASE: "For the release", SETTLED: "Settled", LASTING: "A lasting difference"}
    for state, w in word.items():
        for i in rec["items"]:
            if i["state"] == state:
                to = f" for {i['for']}" if i["for"] else ""
                out.append(f"{w}: {i['id']}, left by {i['from']}{to}: {i['what']}" + (f" ({i['note']})" if i.get("note") else ""))
    return out


@harmless(lambda: [NOT_RECORDED])
def warnings(code: Path) -> list:
    return [x for x in lines(code) if x.startswith(("Not settled", "Still open", "The handoff", "Which plan"))]


def for_release(code: Path) -> list:
    """What the stories of this build and of earlier increments left for the release and nobody has given."""
    old = sorted((code / ".elixa/build").glob("BUILD-*/handoff.json"), key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0))
    out = []
    for f in [*old, code / RECORD]:
        try:
            items = json.loads(f.read_text()).get("items") or []
        except (OSError, ValueError, AttributeError):
            continue
        out += [f"{i.get('what')} (left by {i.get('from')})" for i in items if isinstance(i, dict) and i.get("state") == RELEASE and not i.get("given")]
    return out


def main(argv: list) -> int:
    code = Path.cwd()
    if argv == ["show"]:
        print("\n".join(lines(code)))
        return 0
    if len(argv) == 3 and argv[0] == "given":
        rec = load(code)
        i = next((x for x in rec.get("items") or [] if x["id"] == argv[1] and x["state"] == RELEASE), None)
        if not i:
            print(f"{argv[1]} is not something left for the release")
            return 2
        i.update(given=now(), note=argv[2])
        save(code, rec)
        print(f"{argv[1]} is given: {argv[2]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
