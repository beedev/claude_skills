#!/usr/bin/env python3
"""A second increment on a code folder whose whole build has finished: the finished build is archived, the new one
starts clean beside it (Bharath approved 15 Dec 2026; the decision agent's corrections are the spec).

Why. The Cowork build keeps its memory in `.elixa/build/state.json` and its records in `.elixa/sprints/BUILD/`, and
`build_run.py plan` keeps an existing state (a resume must never put merged stories back in the queue). So when the
planner added stories after a build had finished, nothing could build them: the old state was kept, the old board,
the three spent rounds (sprint_test.py refuses a fourth) and the old process-end were reused, and Elixa (one record
per project, BUILD and name) mixed the old rounds with the new.

What it does, called first by `process_check.py start BUILD`, before the board is fetched and anything is written:

  finished   every story of the state (outside ones included) merged or parked; `sprints/BUILD/process-end.json`
             passed (ok true); no conductor alive (run.pid is not a live build_run.py); and build-waves.json holds
             stories the state never had. Anything less: nothing is archived (a build in progress is resumed, and its
             new stories wait until it ends).
  refused    a new story whose board row has no slice: no approval could ever be recorded for it. Nothing is moved
             and the start check stops with the stories named.
  archived   `.elixa/sprints/BUILD` -> `.elixa/sprints/BUILD-<n>` (n the next free number; a tracked folder is moved
             with `git mv` and committed alone, so main stays clean), and the conductor's files `.elixa/build/
             state.json`, `lead-journal.md`, `decisions/`, `helpers/`, `checks/`, `run.*` (and an earlier
             `increment.json`) -> `.elixa/build/BUILD-<n>/`; then `git worktree prune`. Kept where they are:
             `.elixa/build/services.json` (the outside services' state is the app's, not the build's) and
             `tests/acceptance/` (the earlier stories' tests stay and still run). The new lead journal's first line
             points at the archive, and `.elixa/build/increment.json` says when the increment started (Elixa shows
             only the records after it).

The new build then builds only the stories the archive never had (`build_run.py plan` copies every archived story's
status as it was), the blind tester writes tests only for them (`blind-scope.json`), and the rows the old build left
parked are not run in the rounds (sprint_test.py: "N parked in BUILD-1, not run").
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import titles  # noqa: E402 - which requirement a test file is for

BUILD = "BUILD"
STATE = Path(".elixa/build/state.json")
BUILD_DIR = Path(".elixa/build")
SPRINTS = Path(".elixa/sprints")
MARK = BUILD_DIR / "increment.json"
MOVED = ("state.json", "lead-journal.md", "decisions", "helpers", "checks", "run.pid", "run.log", "run.exit",
         "increment.json", "handoff.json")
SCOPE = "blind-scope.json"
ARCHIVE = re.compile(r"^BUILD-(\d+)$")
DONE = ("merged", "parked")


class Refused(Exception):
    """The increment cannot start: the message says why, in plain words; nothing was moved."""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def waves_ids(code: Path) -> List[str]:
    """The stories of the planner's build waves, in plan order ([] when there is no waves file)."""
    prof = _load(code / ".elixa" / "builder.json") or {}
    w = _load(Path(prof.get("planningRoot") or ".").expanduser() / "docs" / "deliverables" / "build-waves.json")
    return [s["id"] for s in (w or {}).get("stories") or [] if isinstance(s, dict) and s.get("id")]


def archives(code: Path) -> List[int]:
    """The numbers of the archived builds, oldest first (from `.elixa/build/BUILD-<n>` and `.elixa/sprints/BUILD-<n>`)."""
    out = set()
    for d in (code / BUILD_DIR, code / SPRINTS):
        for p in d.glob("BUILD-*") if d.is_dir() else []:
            m = ARCHIVE.match(p.name)
            if m and p.is_dir():
                out.add(int(m.group(1)))
    return sorted(out)


def archived_state(code: Path, n: Optional[int] = None) -> dict:
    """The state of archived build n (default the newest), or {} when there is none."""
    ns = archives(code)
    if not ns:
        return {}
    n = ns[-1] if n is None else n
    return _load(code / BUILD_DIR / f"BUILD-{n}" / "state.json") or {}


def archived_ids(code: Path) -> set:
    """Every story any archived build had."""
    out = set()
    for n in archives(code):
        out.update((archived_state(code, n).get("stories") or {}).keys())
    return out


def increment(code: Path) -> dict:
    """The current increment's mark ({archive, n, at, new}), or {} when the current build is the first."""
    return _load(code / MARK) or {}


def conductor_alive(code: Path) -> bool:
    """True when `.elixa/build/run.pid` names a live build_run.py (a pid alone may have been reused by another
    program since: rerun 7's run.pid named a pid long gone)."""
    try:
        pid = int((code / BUILD_DIR / "run.pid").read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    except OSError:
        return True                     # cannot tell: a live pid counts as the conductor, the safe side
    return "build_run" in cmd


def new_ids(code: Path, st: Optional[dict] = None) -> List[str]:
    """The stories of the waves the current state never had, in plan order."""
    st = st if st is not None else (_load(code / STATE) or {})
    have = set((st.get("stories") or {}).keys())
    return [i for i in waves_ids(code) if i not in have]


def unfinished(code: Path, st: dict) -> List[str]:
    """Why the build in `st` is not finished ([] when it is): stories still moving, no passed end check, a live
    conductor. New stories are not asked about here."""
    why = []
    moving = sorted(k for k, v in (st.get("stories") or {}).items() if (v or {}).get("status") not in DONE)
    if moving:
        why.append(f"{len(moving)} stories are not merged or parked ({', '.join(moving[:8])})")
    end = _load(code / SPRINTS / BUILD / "process-end.json")
    if end is None:
        why.append("its end check has not run (no .elixa/sprints/BUILD/process-end.json)")
    elif end.get("ok") is not True:
        why.append("its end check did not pass (process-end.json ok is not true)")
    if conductor_alive(code):
        why.append("its conductor is still running (.elixa/build/run.pid)")
    return why


def _slice_of(read: Optional[Callable], keys: List[str]) -> dict:
    """{key: the board row's slice} for the new stories, read from Elixa. Raises Refused when Elixa cannot answer:
    a row with no slice can never be approved, so the increment must not start on a guess."""
    if not keys:
        return {}
    if read is None:
        raise Refused("the board rows of the new stories could not be read (no Elixa reader given)")
    try:
        got = read("codeloom_board_get", {"keys": list(keys)}) or {}
    except Exception as e:  # noqa: BLE001 - the reason goes to the person
        raise Refused(f"the board rows of the new stories could not be read from Elixa ({e})")
    return {r.get("key"): r.get("slice") for r in got.get("rows") or [] if isinstance(r, dict)}


def _git(code: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=code, capture_output=True, text=True)


def _move_sprint_folder(code: Path, n: int) -> str:
    """`.elixa/sprints/BUILD` -> `BUILD-<n>`. Tracked files go with `git mv` and one commit of only that rename, so
    main stays clean for the conductor and the end check sees a pure rename. Returns the commit ("" when the folder
    was not tracked)."""
    src, dst = SPRINTS / BUILD, SPRINTS / f"BUILD-{n}"
    tracked = _git(code, "ls-files", "--", str(src)).stdout.strip()
    if not tracked:
        (code / src).rename(code / dst)
        return ""
    r = _git(code, "mv", str(src), str(dst))
    if r.returncode != 0:
        raise Refused(f"git could not move {src} to {dst}: {(r.stderr or r.stdout).strip()[:300]}")
    r = _git(code, "commit", "-q", "-m", f"BUILD: the finished build archived as BUILD-{n} before the next increment",
             "--", str(src), str(dst))
    if r.returncode != 0:
        _git(code, "mv", str(dst), str(src))               # back as it was: nothing moved
        _git(code, "reset", "-q", "--", str(src), str(dst))
        raise Refused(f"the archive could not be committed: {(r.stderr or r.stdout).strip()[:300]}")
    return _git(code, "rev-parse", "HEAD").stdout.strip()


def archive_if_finished(code: Path, read: Optional[Callable] = None) -> Optional[int]:
    """Archive the finished build when the waves add stories it never had. Returns the archive's number, or None when
    nothing was archived (no state, not finished, or nothing new). Raises Refused (nothing moved) when a new story's
    board row has no slice, or the move could not be made.

    code: the code folder. read: elixa_send.read_tool bound to it (read(tool, args)), for the new rows' slices.
    """
    st = _load(code / STATE)
    if not st or not isinstance(st.get("stories"), dict):
        return None
    new = new_ids(code, st)
    if not new or unfinished(code, st):
        return None
    slices = _slice_of(read, new)
    none = [k for k in new if not slices.get(k)]
    if none:
        raise Refused(f"{len(none)} new stories have no slice on the board ({', '.join(none)}): the build's one "
                      "approval is recorded on each slice, so a story in no slice could never be approved. Give each "
                      "a slice (the planner's board slices), then start again. Nothing was moved.")
    n = (archives(code) or [0])[-1] + 1
    commit = _move_sprint_folder(code, n)
    dest = code / BUILD_DIR / f"BUILD-{n}"
    dest.mkdir(parents=True, exist_ok=True)
    for name in MOVED:
        p = code / BUILD_DIR / name
        if p.exists():
            shutil.move(str(p), str(dest / name))
    _git(code, "worktree", "prune")
    at = now()
    mark = {"archive": f"BUILD-{n}", "n": n, "at": at, "new": new, "archived": sorted(st["stories"]),
            "commit": commit or None}
    (code / MARK).write_text(json.dumps(mark, indent=1) + "\n")
    (code / BUILD_DIR / "lead-journal.md").write_text(
        f"# Lead journal: an increment after BUILD-{n} (the finished build is archived in .elixa/build/BUILD-{n}/ "
        f"and .elixa/sprints/BUILD-{n}/; its journal is .elixa/build/BUILD-{n}/lead-journal.md)\n\n"
        "Every event of the build, in order. A lead session reads it before it judges.\n\n"
        f"- {at} increment: BUILD-{n} finished ({len(st['stories'])} stories, its end check passed) and is archived; "
        f"this build adds {len(new)} stories it never had: {', '.join(new)}\n")
    return n


def write_scope(code: Path) -> Optional[List[str]]:
    """In an increment, `.elixa/sprints/BUILD/blind-scope.json`: the rows the blind tester writes tests for, the new
    stories and any story of the waves with no test file of its own (`tests/acceptance/BUILD/<KEY>.*`). The others'
    tests are kept as they are. Returns the scope, or None (and writes nothing) in a first build."""
    mark = increment(code)
    if not mark:
        return None
    old = archived_ids(code)
    acc = code / "tests" / "acceptance" / BUILD
    tested = {titles.row_of(p.name) for p in acc.glob("*")}
    scope = [k for k in waves_ids(code) if k not in old or k not in tested]
    f = code / SPRINTS / BUILD / SCOPE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"sprint": BUILD, "archive": mark.get("archive"), "at": now(), "rows": scope,
                             "why": "an increment: the blind tester writes tests only for these rows; every other "
                                    "row's tests stay as they are"}, indent=1) + "\n")
    return scope


def scope(code: Path) -> Optional[List[str]]:
    """The blind tester's rows in an increment (blind-scope.json), or None when every row is in scope."""
    d = _load(code / SPRINTS / BUILD / SCOPE)
    return list(d.get("rows") or []) if isinstance(d, dict) else None


def out_of_scope_files(code: Path) -> List[str]:
    """The test files the blind tester may not change in an increment: every existing `tests/acceptance/BUILD/<KEY>.*`
    of a row outside the scope, and every existing key-flow test (`tests/acceptance/regression/`: it may only gain
    new flows). Paths relative to the code folder; [] when every row is in scope."""
    rows = scope(code)
    if rows is None:
        return []
    keep = set(rows)
    out = []
    acc = code / "tests" / "acceptance"
    for f in sorted((acc / BUILD).glob("*")) if (acc / BUILD).is_dir() else []:
        row = titles.row_of(f.name)
        if f.is_file() and row and row not in keep:
            out.append(str(f.relative_to(code)))
    for f in sorted((acc / "regression").rglob("*")) if (acc / "regression").is_dir() else []:
        if f.is_file() and "node_modules" not in f.parts and "__pycache__" not in f.parts:
            out.append(str(f.relative_to(code)))
    return out


def parked_before(code: Path) -> dict:
    """{key: "BUILD-<n>"}: the rows parked on the current board that an archived build had, whose tests are known to
    fail and are not run in this increment's rounds, unless a change row of this build changes the story (its new
    criteria bring the story's tests back; the criteria it supersedes stay retired by Elixa), the fix list says a test
    of the row was put right since, or a full test of this build ran the row by name: from then on it is tested like
    any other (the CRM, 26 Dec 2026: rows that had passed by name lost their proof in the next full test)."""
    if not increment(code):
        return {}
    board = _load(code / SPRINTS / BUILD / "board.json") or {}
    rows = [r for r in board.get("rows") or [] if isinstance(r, dict)]
    changed = {r.get("changes") or r.get("changes_key") for r in rows} - {None, ""}
    fixes = (_load(code / SPRINTS / BUILD / "fix-list.json") or {}).get("items") or []
    changed |= {str(t).split(".spec")[0] for i in fixes if i.get("state") == "changed" for t in i.get("tests") or []}
    for f in (code / SPRINTS / BUILD).glob("full-run-*.json"):
        changed |= set((_load(f) or {}).get("only") or [])
    where = {}
    for n in archives(code):
        for k in (archived_state(code, n).get("stories") or {}):
            where[k] = f"BUILD-{n}"
    return {r["key"]: where[r["key"]] for r in rows
            if r.get("status") == "parked" and r.get("key") in where and r["key"] not in changed}


def parked_line(parked: dict) -> str:
    if not parked:
        return ""
    by = {}
    for k, a in parked.items():
        by.setdefault(a, []).append(k)
    return "; ".join(f"{len(v)} parked in {a}, not run" for a, v in sorted(by.items()))
