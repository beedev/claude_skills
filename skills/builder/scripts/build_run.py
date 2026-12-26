#!/usr/bin/env python3
"""The conductor of a whole build in the Cowork shape: several helpers build stories at the same time, one mind
judges what goes in (Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md, approved by Bharath 14 Dec).

    python3 build_run.py plan              read the planner's build waves, fetch the rows from Elixa, write the state
    python3 build_run.py run [--helpers N] build every story: a ready queue, N helpers (default builder.json
                                           "helpers", else 3), each in its own git worktree; merge one at a time
    python3 build_run.py start / wait      `run` detached / wait for it (a tool call times out; the build does not)
    python3 build_run.py status            one line per story
    python3 build_run.py retry KEY --why "what changed" [--by NAME]
                                           a parked or flagged story back to the queue, within the build's try limit

Run from the code folder, on its main branch, with a clean working tree.

Why a script runs the timeline (the decision agent's condition, agreed by Bharath): one lead session living three
hours would have its memory summarised halfway and could be stopped by a usage limit, losing the whole build. Here
the timeline lives on disk (`.elixa/build/state.json`), every event is written before the next, and `run` again
resumes: a story that was building with no helper alive goes back to the queue. The lead is called fresh only for a
decision (a flagged merge), and reads the lead journal (`.elixa/build/lead-journal.md`) and Elixa's running memory.

What a helper is: today's proven one-story session (`run_session.py row <KEY> BUILD i/n`, prompts/build-row.md),
started in the helper's worktree. It keeps every machine guard of a row session: Edit denied on the acceptance
tests, the row guard Stop hook, the standards gate. Helpers run unit tests only, never the shared test stack.

The order (Bharath: the dependencies are the delivery plan's job): `docs/deliverables/build-waves.json` in the
planning folder, written by the planner's pack_sprints.py. A story starts as soon as every story it needs is merged
(it never waits for its whole wave); a story marked outside connects a GATE (an enterprise sign-in, single sign-on:
a service that blocks access to the app) and starts only when every other story is merged, and what needs it was
built against the foundation's stand-in. An ENABLER (an AI model, web search, payments: one feature) is not outside:
the first story that uses it (build-waves.json `wires`) connects it for real behind the foundation's seam, and its
merge runs service_check.py degraded (the app must stay up with the enabler's key empty, or it has become a gate);
before that story starts, a key it needs that is empty is said in the journal and in Elixa (built against the
stand-in, not proven), never a stop (design section 4, Bharath 14 Dec). A helper takes a story of the area it built
last when one is ready: stories of one area touch the same files.

Merging, one story at a time (design section 3.2 step 4):
  1. rebase the story onto main as it is now (it holds the earlier merges); a conflict sends the story back once,
     to be built again from the new main, then flags it;
  2. the checks on the rebased code: builder.json "unitTest" (a shell command, optional) and the standards gate;
  3. the flags: a change to a contract file (builder.json "contractFiles", default the API definitions and the
     schema), to the acceptance tests, or to a file a story merged while this one was building also changed; a
     second client for an enabler (a line naming one of its builder.json "markers" added outside its "home");
  4. clean: fast-forward main. Flagged: a fresh lead session judges (`run_session.py lead <KEY> BUILD`) and writes
     `.elixa/build/decisions/<KEY>.json` {"verdict": "merge" | "send-back" | "park", "why"}.

Exit 0 every story merged or parked with a reason, 1 something needs a person (listed), 3 a person asked the run to
stop in Elixa (running helpers finish their story; nothing new starts), 5 the foundation fails the standards gate as
committed, 6 the test stack does not work (sprintTest.start or "stackSmoke"), 2 bad use.

Test hook: BUILDER_HELPER_CMD replaces the helper and lead command (a scenario test stands in for the model only).
"""
from __future__ import annotations

import fnmatch
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import handoff  # noqa: E402 - what stories leave for each other; it never holds the build
import increment  # noqa: E402 - a second increment on a finished build (one definition with process_check.py)
RUN_SESSION = SKILL / "scripts" / "run_session.py"
GATE = SKILL / "scripts" / "standards_gate.py"
SPRINT = "BUILD"
STATE = Path(".elixa/build/state.json")
JOURNAL = Path(".elixa/build/lead-journal.md")
TREES = ".elixa-worktrees"
CONTRACT_DEFAULT = ["**/openapi*.yaml", "**/openapi*.yml", "**/openapi*.json", "**/*-api.yaml", "**/schema.sql",
                    "docs/deliverables/api/**"]
SHARED_DEPS = ["node_modules", "frontend/node_modules", "web/node_modules", "ui/node_modules"]
TICK = float(os.environ.get("BUILDER_TICK") or 5)
NOTE_EVERY = 60
PLAN_EVERY = float(os.environ.get("BUILDER_PLAN_EVERY") or 300)        # did a finished planner run change a document this build uses?
STORY_MINUTES = 60      # a helper on one story longer than this is stuck: stopped, the story goes back once
MAX_TRIES = 4           # tries of one story over the whole build; `retry` never resets the count (CRM rerun 6)
UNION_DEFAULT = ["docs/changes/*.md", "CHANGELOG.md"]       # append-only logs every story writes: keep both sides
MIGRATION_DEFAULT = "**/db/migration/V*__*.sql"             # Flyway: a version below main's newest is refused
WAITING, BUILDING, BUILT, MERGED, PARKED, FLAGGED = "waiting", "building", "built", "merged", "parked", "flagged"


# ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────────
def git(cwd: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def profile(code: Path) -> dict:
    return json.loads((code / ".elixa" / "builder.json").read_text())


def load(code: Path) -> dict:
    return json.loads((code / STATE).read_text())


def save(code: Path, st: dict) -> None:
    f = code / STATE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1) + "\n")
    tmp.replace(f)


def journal(code: Path, line: str) -> None:
    """The lead journal: the build's one memory, read by every lead session (design: the journal is the mind)."""
    f = code / JOURNAL
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text("# Lead journal\n\nEvery event of the build, in order. A lead session reads it before it judges.\n\n")
    with f.open("a") as fh:
        fh.write(f"- {now()} {line}\n")


def note(code: Path, text: str) -> bool:
    """Heartbeat to Elixa; True when a person asked the run to stop. Elixa unreachable never stops the build."""
    try:
        sys.path.insert(0, str(SKILL.parent / "planner" / "scripts"))
        import elixa_run
        return elixa_run.check(code, text[:99]) == elixa_run.STOP
    except Exception:  # noqa: BLE001
        return False


# ── plan ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def waves_file(code: Path) -> Path:
    root = Path(profile(code).get("planningRoot") or "")
    return root / "docs" / "deliverables" / "build-waves.json"


def fetch_rows(code: Path, keys: list) -> list:
    sys.path.insert(0, str(SKILL / "scripts"))
    from elixa_send import read_tool
    got = read_tool(code, "codeloom_board_get", {"keys": keys}) or {}
    return got.get("rows") or []


class PlanRefused(Exception):
    """`plan` will not write a state: the message says why and what to run instead."""


def plan(code: Path, rows: list = None) -> dict:
    """The state of a new build: every story of the waves with its needs, area and board status. A story the board
    already holds as done is merged from the start (an earlier build made it). A build already in progress keeps its
    state: the skill runs `plan` again on every resume, and a fresh state from the board saved at the build's start
    would put merged stories back in the queue (CRM rerun 6, 14 Dec).

    An increment (Bharath 15 Dec: a second increment on a code folder whose build finished; `process_check.py start
    BUILD` archived the finished build first, scripts/increment.py): every story the archive had keeps its status
    exactly as it was there (merged stays merged with its times, parked stays parked: the board's "parked" never puts
    an old story back in the queue); the board decides only for the stories the archive never had (done: merged,
    ready: waiting, else parked). New stories in the waves while a build is still going are said and wait for it to end;
    new stories on a finished build that was never archived are refused (PlanRefused)."""
    if rows is None and (code / STATE).is_file():
        st = load(code)
        new = increment.new_ids(code, st)
        if new and not increment.unfinished(code, st):
            raise PlanRefused(
                f"The build is finished and the waves add {len(new)} stories it never had ({', '.join(new)}): they "
                "are not added to a finished build. Run `process_check.py start BUILD` first: it archives the "
                "finished build as BUILD-<n>, and plan then builds only the new stories.")
        if new:
            line = (f"{len(new)} stories not in this build; they are built after it ends: {', '.join(new)} "
                    "(the planner added them to the waves while this build was going)")
            journal(code, line)
            note(code, line)
        journal(code, "plan: the build in progress is kept (resume)")
        return st
    waves = json.loads(waves_file(code).read_text())
    ids = [s["id"] for s in waves["stories"]]
    board = code / ".elixa" / "sprints" / SPRINT / "board.json"
    if rows is None and board.is_file():        # process_check.py start BUILD saved it from Elixa: use it as is
        rows = json.loads(board.read_text()).get("rows") or []
    elif rows is None:
        rows = fetch_rows(code, ids)
    if not board.is_file():
        board.parent.mkdir(parents=True, exist_ok=True)
        board.write_text(json.dumps({"sprint": SPRINT, "rows": rows}, indent=1) + "\n")
    by_key = {r.get("key"): r for r in rows}
    mark = increment.increment(code)
    before = (increment.archived_state(code).get("stories") or {}) if mark else {}
    stories = {}
    for s in waves["stories"]:
        shape = {"wave": s.get("wave"), "area": s.get("area") or "", "needs": s.get("needs") or [],
                 "outside": bool(s.get("outside")), "wires": list(s.get("wires") or [])}
        if s["id"] in before:
            # verbatim from the archive: its status, why, times, tries and files; only the plan's shape is today's
            stories[s["id"]] = {**before[s["id"]], **shape, "helper": None, "from": mark.get("archive")}
            continue
        r = by_key.get(s["id"]) or {}
        done = r.get("status") == "done"
        if mark:
            # a story the archive never had: the board alone decides, and a row parked there stays parked
            ok = r.get("ready", True) and r.get("status") != "parked"
            status = MERGED if done else WAITING if ok else PARKED
            why = "" if done or ok else ("parked on the board" if r.get("status") == "parked"
                                         else "not ready on the board")
        else:
            status = MERGED if done else WAITING if (r.get("ready", True)) else PARKED
            why = "" if done or r.get("ready", True) else "not ready on the board"
        stories[s["id"]] = {**shape, "status": status, "why": why,
                            "tries": 0, "helper": None, "since_head": None, "files": []}
    st = {"started": now(), "order": ids, "stories": stories, "helpers": {}, "merges": [], "longest_chain":
          waves.get("longest_chain") or [], "services": waves.get("services") or []}
    if mark:
        st["increment"] = {k: mark.get(k) for k in ("archive", "n", "at", "new")}
    save(code, st)
    journal(code, f"plan: {len(ids)} stories in {len(waves.get('waves') or [])} waves; "
                  f"{sum(1 for s in stories.values() if s['status'] == MERGED)} already done"
                  + (f"; an increment after {mark.get('archive')}: "
                     f"{sum(1 for k in stories if k not in before)} new, "
                     f"{sum(1 for k, s in stories.items() if k in before)} kept as they were there"
                     if mark else ""))
    return st


# ── the ready queue ─────────────────────────────────────────────────────────────────────────────────────────────────
def ready(st: dict) -> list:
    """Stories that may start now, in plan order: waiting, every need merged; an outside story only when every other
    story is merged or parked."""
    s = st["stories"]
    others_done = all(v["status"] in (MERGED, PARKED) for v in s.values() if not v["outside"])
    out = []
    for k in st["order"]:
        v = s[k]
        if v["status"] != WAITING:
            continue
        if v["outside"] and not others_done:
            continue
        if all(s.get(n, {"status": MERGED})["status"] == MERGED for n in v["needs"]):
            out.append(k)
    return out


def pick(st: dict, helper: str) -> str:
    """The next story for a helper: one of the area it built last when ready, else the first ready."""
    r = ready(st)
    if not r:
        return ""
    last = (st["helpers"].get(helper) or {}).get("area")
    return next((k for k in r if st["stories"][k]["area"] == last), r[0])


def blocked(st: dict) -> list:
    """Stories that can never start: a need parked or flagged, at any depth (a story behind a story behind a parked
    one is blocked too; one level only left DR-021 and DR-022 waiting in CRM rerun 6)."""
    s = st["stories"]
    bad = {k for k, v in s.items() if v["status"] in (PARKED, FLAGGED)}
    out = []
    grew = True
    while grew:
        grew = False
        for k, v in s.items():
            if k not in out and v["status"] == WAITING and any(n in bad for n in v["needs"]):
                out.append(k)
                bad.add(k)
                grew = True
    return out


def max_tries(code: Path) -> int:
    return int(profile(code).get("maxTries") or MAX_TRIES)


# ── worktrees ───────────────────────────────────────────────────────────────────────────────────────────────────────
def main_branch(code: Path) -> str:
    return git(code, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"


def ensure_merge_rule(code: Path) -> None:
    """`.elixa/row.json` is per-session state every helper writes: a merge keeps main's copy, never a conflict."""
    git(code, "config", "merge.ours.driver", "true")
    attrs = code / ".git" / "info" / "attributes"
    attrs.parent.mkdir(parents=True, exist_ok=True)
    # the day's change log is append-only and every story writes it: union keeps both sides' lines, no conflict
    # (CRM rerun 6: 43% of first merge attempts conflicted, mostly here). In .git/info, never the customer's repo.
    have = attrs.read_text() if attrs.exists() else ""
    lines = [".elixa/row.json merge=ours"] + [f"{p} merge=union" for p in
                                               (profile(code).get("unionFiles") or UNION_DEFAULT)]
    with attrs.open("a") as fh:
        for line in lines:
            if line not in have:
                fh.write(line + "\n")
    # the conductor's own files and the helpers' worktrees are never part of the code
    exclude = code / ".git" / "info" / "exclude"
    have = exclude.read_text() if exclude.exists() else ""
    with exclude.open("a") as fh:
        for p in (".elixa/build/", f"{TREES}/"):
            if p not in have:
                fh.write(p + "\n")


def tree_of(code: Path, helper: str) -> Path:
    return code / TREES / helper


def prepare_tree(code: Path, helper: str, key: str, base: str) -> Path:
    """The helper's worktree on a fresh branch story/<KEY> at main; installed packages shared from the main folder by
    link (a worktree holds no gitignored files)."""
    wt = tree_of(code, helper)
    branch = f"story/{key}"
    # a story built again may go to another helper: the worktree that still holds its branch lets it go
    path = None
    for line in git(code, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line == f"branch refs/heads/{branch}" and path and Path(path).resolve() != wt.resolve():
            git(Path(path), "checkout", "-q", "--detach")
    if not wt.exists():
        wt.parent.mkdir(parents=True, exist_ok=True)
        git(code, "worktree", "add", "-B", branch, str(wt), base, check=True)
    else:
        git(wt, "reset", "--hard", check=True)
        git(wt, "clean", "-fdq", "-e", "node_modules")
        git(wt, "checkout", "-B", branch, base, check=True)
    (wt / handoff.HANDED).unlink(missing_ok=True)       # git-excluded, so a clean keeps the last story's
    for d in profile(code).get("sharedDeps") or SHARED_DEPS:
        src, dst = code / d, wt / d
        if src.is_dir() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(src)
    return wt


def helper_cmd(mode: str, key: str, place: str) -> list:
    stub = os.environ.get("BUILDER_HELPER_CMD")
    if stub:
        return shlex.split(stub) + [mode, key, SPRINT, place]
    return [sys.executable, str(RUN_SESSION), mode, key, SPRINT] + ([place] if place else [])


def start_helper(code: Path, st: dict, helper: str, key: str, n: int) -> subprocess.Popen:
    base = main_branch(code)
    wt = prepare_tree(code, helper, key, base)
    v = st["stories"][key]
    # why the last try did not merge, for the helper to read first (a retry told nothing repeats the same failure)
    prev = wt / ".elixa" / "build" / "previous-try.md"
    prev.parent.mkdir(parents=True, exist_ok=True)
    if v.get("why"):
        prev.write_text(f"# Why the last try of {key} did not merge\n\n{v['why']}\n"
                        + (f"\nFull output: {v['check_log']}\n" if v.get("check_log") else ""))
    else:
        prev.unlink(missing_ok=True)
    wiring(code, st, key, wt)
    handoff.hand(code, key, wt)
    v.update(status=BUILDING, helper=helper, since_head=git(code, "rev-parse", "HEAD").stdout.strip(),
             started=now(), tries=v["tries"] + 1, attempts=v.get("attempts", 0) + 1)
    done = sum(1 for x in st["stories"].values() if x["status"] == MERGED)
    log = code / ".elixa" / "build" / "helpers" / f"{helper}-{key}-{datetime.now():%H%M%S}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    fh = open(log, "w")
    p = subprocess.Popen(helper_cmd("row", key, f"{done + 1}/{len(st['order'])}"), cwd=wt, stdout=fh,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    st["helpers"][helper] = {"story": key, "pid": p.pid, "area": v["area"], "log": str(log.relative_to(code)),
                             "since": now()}
    save(code, st)
    journal(code, f"{helper} builds {key} (wave {v['wave']}, try {v['tries']})")
    return p


def wiring(code: Path, st: dict, key: str, wt: Path) -> None:
    """The enablers this story connects for real, for the helper (`.elixa/build/wires.json` in its copy), and the
    key schedule: an empty key is said, never a stop (the story is built against the stand-in, not proven)."""
    from service_check import env_file_of, key_set
    f = wt / ".elixa" / "build" / "wires.json"
    names = st["stories"][key].get("wires") or []
    if not names:
        f.unlink(missing_ok=True)
        return
    planned = {v.get("name"): v for v in st.get("services") or []}
    own = {v.get("name"): v for v in profile(code).get("services") or [] if isinstance(v, dict)}
    out = []
    env_file = env_file_of(profile(code))
    for n in names:
        keys = (own.get(n) or {}).get("keyEnv") or (planned.get(n) or {}).get("keys") or []
        standin = (own.get(n) or {}).get("standinValues")
        empty = [k for k in keys if not key_set(code, k, env_file, standin)]
        out.append({"name": n, "keys": keys, "empty": empty})
        if empty:
            line = (f"{key} wires {n} now, and {', '.join(empty)} is empty: built against the stand-in, recorded "
                    f"not proven until a person puts the key in {env_file or 'the test stack env file'}")
            journal(code, line)
            note(code, line)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"story": key, "wires": out}, indent=1) + "\n")


def outcome(wt: Path, key: str) -> dict:
    try:
        return json.loads((wt / ".elixa" / "rows" / f"{key}.json").read_text())
    except (OSError, ValueError):
        return {}


# ── merging ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def changed_files(wt: Path, base: str) -> list:
    return [f for f in git(wt, "diff", "--name-only", f"{base}...HEAD").stdout.splitlines() if f]


def flags(code: Path, st: dict, key: str, files: list) -> list:
    prof = profile(code)
    contract = prof.get("contractFiles") or CONTRACT_DEFAULT
    out = []
    c = [f for f in files if any(fnmatch.fnmatch(f, p) or fnmatch.fnmatch("/" + f, "*/" + p.lstrip("*/"))
                                 for p in contract)]
    if c:
        out.append("changes a contract file (only the lead may): " + ", ".join(c[:5]))
    t = [f for f in files if f.startswith("tests/acceptance/") or f.endswith(("expected.json", "blind.json"))]
    if t:
        out.append("changes the blind tester's files: " + ", ".join(t[:5]))
    v = st["stories"][key]
    since = [m for m in st["merges"] if m["at_order"] > v.get("merges_seen", 0)]
    mine = set(f for f in files if not f.startswith(".elixa/"))
    clash = sorted({f for m in since for f in m["files"] if f in mine})
    if clash:
        out.append("changes files a story merged while it was building also changed: " + ", ".join(clash[:5]))
    out += second_clients(code, prof, key, v)
    return out


def second_clients(code: Path, prof: dict, key: str, v: dict) -> list:
    """An enabler has one client, behind the foundation's seam: a line naming one of its markers (the provider's
    host, its SDK's import) added outside its home folders is a second client (design section 4.2 item 3)."""
    out = []
    wt = tree_of(code, v["helper"]) if v.get("helper") else None
    if not wt or not wt.exists():
        return out
    diff = git(wt, "diff", "-U0", f"{main_branch(code)}...HEAD").stdout
    added, path = [], None
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and path:
            added.append((path, line[1:]))
    for s in prof.get("services") or []:
        if not isinstance(s, dict) or s.get("kind") != "enabler" or not s.get("markers"):
            continue
        home = s.get("home") or []
        bad = sorted({p for p, text in added if any(m in text for m in s["markers"])
                      and not any(fnmatch.fnmatch(p, h) for h in home)
                      and not p.startswith((".elixa/", "docs/", "tests/"))})
        if bad:
            out.append(f"a second client for {s['name']} outside its seam ({', '.join(home) or 'no home set'}): "
                       + ", ".join(bad[:5]))
    return out


NOISE = ("OpenJDK 64-Bit Server VM warning", "WARNING: A terminally deprecated", "WARNING: sun.misc",
         "Picked up JAVA_TOOL_OPTIONS")


def failing_tests(text: str) -> str:
    """What failed, from the test runners' own summaries, not the output's last line (CRM rerun 6: the last line was
    always a JVM warning, so neither the helper nor a person could tell which test failed)."""
    lines = [l.rstrip() for l in text.splitlines() if l.strip() and not l.strip().startswith(NOISE)]
    keep = []
    for l in lines:
        t = l.strip()
        if (t.startswith("[ERROR]") and ("Tests run:" in t or "FAIL" in t or ":" in t and "»" in t
                                         or t.startswith("[ERROR]   "))) \
                or t.startswith(("FAIL ", "× ", "✗ ", "❯ ")) or " FAIL " in t \
                or "AssertionError" in t or "expected:" in t or t.startswith(("Tests ", "Test Files ")) and "fail" in t:
            if t not in keep:
                keep.append(t)
    if not keep:
        keep = lines[-20:]
    return " | ".join(keep[:12])[:900]


def checks(code: Path, wt: Path, key: str = "") -> list:
    """The unit tests and the standards gate on the rebased story; the failures, as lines. The full output is kept
    in .elixa/build/checks/ and named in the reason."""
    prof = profile(code)
    out = []
    unit = prof.get("unitTest")
    if unit:
        r = subprocess.run(unit, shell=True, cwd=wt, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            log = code / ".elixa" / "build" / "checks" / f"{key or 'story'}-{datetime.now():%H%M%S}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(r.stdout + "\n" + r.stderr)
            what = failing_tests(r.stdout + "\n" + r.stderr) or f"exit {r.returncode}"
            out.append(f"unit tests fail ({unit}): {what} (full output {log.relative_to(code)})")
    if GATE.exists() and prof.get("planningRoot"):          # no standards pack: the gate passes
        r = subprocess.run([sys.executable, str(GATE), "--code", str(wt), "--planning", prof["planningRoot"],
                            "--committed", "--name", code.name],
                           cwd=wt, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            out.append("the standards gate fails: " + " | ".join(l for l in r.stdout.splitlines()
                                                                     if "BREACH" in l)[:300])
    return out


def _version(name: str) -> tuple:
    try:
        return tuple(int(x) for x in name.split("__", 1)[0].lstrip("V").replace("_", ".").split("."))
    except ValueError:
        return ()


def renumber_migrations(code: Path, wt: Path, base: str, key: str) -> list:
    """Stories built at the same time each add a database migration from the same main: after a rebase, one may sort
    below a version another story merged first, which Flyway refuses (CRM rerun 6, DR-024's V1.2 after V1.3). The
    conductor hands out the next free version at merge time and commits the rename on the story branch."""
    pattern = profile(code).get("migrationGlob") or MIGRATION_DEFAULT
    added = [f for f in git(wt, "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD").stdout.splitlines()
             if fnmatch.fnmatch(f, pattern) or fnmatch.fnmatch("/" + f, "*/" + pattern.lstrip("*/"))]
    if not added:
        return []
    on_main = [f for f in git(code, "ls-tree", "-r", "--name-only", base).stdout.splitlines()
               if fnmatch.fnmatch(f, pattern) or fnmatch.fnmatch("/" + f, "*/" + pattern.lstrip("*/"))]
    top = max((_version(Path(f).name) for f in on_main if _version(Path(f).name)), default=())
    moved = []
    for f in sorted(added, key=lambda x: _version(Path(x).name)):
        ver = _version(Path(f).name)
        if not ver or not top or ver > top:
            top = max(top, ver) if ver else top
            continue
        new = top[:-1] + (top[-1] + 1,)
        name = "V" + ".".join(str(n) for n in new) + "__" + Path(f).name.split("__", 1)[1]
        dest = str(Path(f).parent / name)
        git(wt, "mv", f, dest, check=True)
        moved.append(f"{Path(f).name} -> {name}")
        top = new
    if moved:
        git(wt, "commit", "-qm", f"BUILD: {key} migration renumbered after main moved ({'; '.join(moved)})",
            check=True)
        journal(code, f"{key}: migration renumbered after main moved: {'; '.join(moved)}")
    return moved


def merge_story(code: Path, st: dict, key: str) -> str:
    """Rebase, check, flag, merge. Returns the new status of the story."""
    v = st["stories"][key]
    wt = tree_of(code, v["helper"])
    base = main_branch(code)
    # a record the worker's scripts touched after its last commit is no conflict: git refused five good fixes for it (CRM, 26 Dec 2026)
    r = git(wt, "rebase", "--autostash", base)
    if r.returncode != 0:
        git(wt, "rebase", "--abort")
        if v["tries"] < 2:
            journal(code, f"{key}: conflicts with the new main; built again from it")
            v.update(status=WAITING, why="rebuilt after a conflict with main")
            return WAITING
        return flag(code, st, key, ["conflicts with main twice"])
    renumber_migrations(code, wt, base, key)
    files = changed_files(wt, base)
    problems = checks(code, wt, key)
    if problems:
        logs = [p.rsplit("(full output ", 1)[1].rstrip(")") for p in problems if "(full output " in p]
        v["check_log"] = logs[0] if logs else ""
        if v["tries"] < 2:
            journal(code, f"{key}: after rebasing, {'; '.join(problems)}: built again")
            v.update(status=WAITING, why="; ".join(problems))
            return WAITING
        return flag(code, st, key, problems)
    found = flags(code, st, key, files)
    if found:
        return lead_decides(code, st, key, found, files)
    return land_and_check(code, st, key, files)


def land_and_check(code: Path, st: dict, key: str, files: list) -> str:
    """Land; for a story that wires an enabler, the degraded check on main right after: the app must stay up with
    the enabler's key empty. When it does not, main goes back to before the merge (the merge was a fast-forward by
    this conductor alone) and the story is built again, once, then flagged."""
    v = st["stories"][key]
    before = git(code, "rev-parse", "HEAD").stdout.strip()
    status = land(code, st, key, files)
    if status != MERGED or not v.get("wires"):
        return status
    r = subprocess.run([sys.executable, str(SKILL / "scripts" / "service_check.py"), "degraded",
                        *(["stubs"] if profile(code).get("serviceRule") else [])], cwd=code,
                       capture_output=True, text=True, timeout=3600)
    if r.returncode == 0:
        journal(code, f"{key}: wires {', '.join(v['wires'])}; the app stays up with the key empty")
        return MERGED
    rule = "stubs" if "degraded: ok" in r.stdout else ""
    why = (f"{', '.join(v['wires'])} against its stand-in: " if rule else
           "with the key of " + ", ".join(v["wires"]) + " empty the app does not stay up: ") + \
          " | ".join(l.strip() for l in r.stdout.splitlines() if l.strip().startswith("-"))[:500]
    git(code, "reset", "--hard", before)
    st["merges"] = [m for m in st["merges"] if m["key"] != key]
    v.update(status=WAITING, merged=None)
    if v["tries"] < 2:
        journal(code, f"{key}: merge undone, {why}: built again")
        v.update(why=why)
        return WAITING
    return flag(code, st, key, [why])


def land(code: Path, st: dict, key: str, files: list) -> str:
    v = st["stories"][key]
    r = git(code, "merge", "--ff-only", f"story/{key}")
    if r.returncode != 0:
        return flag(code, st, key, ["main moved during the merge: " + r.stderr.strip()[:200]])
    st["merges"].append({"key": key, "files": files, "at": now(), "at_order": len(st["merges"]) + 1})
    v.update(status=MERGED, merged=now(), files=files, why="")
    journal(code, f"{key} merged ({len(files)} files)")
    return MERGED


def flag(code: Path, st: dict, key: str, why: list) -> str:
    st["stories"][key].update(status=FLAGGED, why="; ".join(why))
    journal(code, f"{key} FLAGGED for a person: {'; '.join(why)}")
    return FLAGGED


def lead_decides(code: Path, st: dict, key: str, found: list, files: list) -> str:
    """A fresh lead session judges a flagged merge, from the journal, the plan and the diff."""
    v = st["stories"][key]
    d = code / ".elixa" / "build" / "decisions"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{key}.flags.json").write_text(json.dumps({"story": key, "branch": f"story/{key}", "flags": found,
                                                     "files": files, "worktree": str(tree_of(code, v["helper"]))},
                                                    indent=1) + "\n")
    journal(code, f"{key}: merge flagged ({'; '.join(found)}): the lead judges")
    subprocess.run(helper_cmd("lead", key, ""), cwd=code, stdin=subprocess.DEVNULL, capture_output=True)
    try:
        verdict = json.loads((d / f"{key}.json").read_text())
    except (OSError, ValueError):
        return flag(code, st, key, found + ["the lead wrote no decision"])
    what = verdict.get("verdict")
    journal(code, f"{key}: the lead says {what}: {verdict.get('why', '')}")
    if what == "merge":
        return land_and_check(code, st, key, files)
    if what == "send-back" and v["tries"] < 2:
        v.update(status=WAITING, why=verdict.get("why", "sent back by the lead"))
        return WAITING
    if what == "park":
        v.update(status=PARKED, why=verdict.get("why", "parked by the lead"))
        return PARKED
    return flag(code, st, key, found + [f"the lead: {verdict.get('why', what)}"])


# ── the run ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def recover(code: Path, st: dict) -> None:
    """Resume: a story building with no helper alive goes back to the queue."""
    for k, v in st["stories"].items():
        if v["status"] == BUILDING:
            pid = (st["helpers"].get(v["helper"]) or {}).get("pid")
            alive = False
            if pid:
                try:
                    os.kill(pid, 0)
                    alive = True
                except OSError:
                    pass
            if not alive:
                v.update(status=WAITING, tries=max(0, v["tries"] - 1), attempts=max(0, v.get("attempts", 1) - 1))
                journal(code, f"resume: {k} was building with no helper alive; back in the queue")
    st["helpers"] = {}
    save(code, st)


def stack_problems(code: Path):
    """builder.json sprintTest.start, then "stackSmoke" (written in sprint zero: a page without a trailing slash, one
    upload, one AI call, the app started with the real .env.test). None when the project names neither (nothing to
    check); else the failures, as lines ([] when it works)."""
    prof = profile(code)
    cmds = [("start", (prof.get("sprintTest") or {}).get("start")), ("stack smoke", prof.get("stackSmoke"))]
    cmds = [(n, c) for n, c in cmds if c]
    if not cmds:
        return None
    out = []
    log = code / ".elixa" / "build" / "checks" / f"stack-{datetime.now():%H%M%S}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as fh:
        for name, cmd in cmds:
            r = subprocess.run(cmd, shell=True, cwd=code, capture_output=True, text=True,
                               timeout=int((prof.get("sprintTest") or {}).get("timeoutSec", 1800)))
            fh.write(f"$ {cmd}\n{r.stdout}\n{r.stderr}\n")
            if r.returncode != 0:
                tail = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()][-8:]
                out.append(f"{name} fails ({cmd}, exit {r.returncode}): " + " | ".join(tail)[:500]
                           + f" (full output {log.relative_to(code)})")
                break
    return out


def settle(code: Path, st: dict, names: list, limit: float) -> bool:
    """After the last wave: one small fix story, with one try, for each story something was left to (handoff.py). It is
    merged by the same rules on a state of its own, so a failed one is left out and never flags or parks a built story.
    True when a person asked the run to stop."""
    queue = handoff.to_fix(code, st)
    if not queue:
        return False
    journal(code, f"what stories left for each other: {', '.join(queue)} get one small fix story each")
    live = {}
    try:
        return settle_each(code, st, names, limit, queue, live)
    finally:
        for _, p, _ in live.values():           # it broke: no fix session goes on while the full test runs
            p.kill()
            p.wait()


def settle_each(code: Path, st: dict, names: list, limit: float, queue: list, live: dict) -> bool:
    own = {"stories": {}, "merges": []}
    stop, last_note = False, 0.0
    while True:
        for h, (key, p, began) in list(live.items()):
            if p.poll() is None and time.monotonic() - began > limit * 60:
                p.kill()
                p.wait()
            if p.poll() is None:
                continue
            del live[h]
            before = git(code, "rev-parse", "HEAD").stdout.strip()
            try:
                wt, v = tree_of(code, h), own["stories"][key]
                res, files = outcome(wt, key), changed_files(wt, main_branch(code))
                why = "the fix story did not settle it"
                if files and res.get("status") != "done":
                    why = f"the fix story did not finish: {res.get('reason') or res.get('note') or res.get('status') or 'no outcome'}"
                elif files and merge_story(code, own, key) != MERGED:
                    why = f"the fix was not merged: {v['why']}"
                else:
                    handoff.merged(code, st, key, wt, res, fixed=True)
            except Exception as e:  # noqa: BLE001 - one fix story that breaks costs only itself (a check that timed out)
                why = f"the fix story broke: {type(e).__name__}: {e}"
                if git(code, "rev-parse", "HEAD").stdout.strip() != before:
                    git(code, "reset", "--hard", before)        # merged, and its last check never answered
            handoff.close(code, key, why)
            journal(code, f"the fix story of {key} ended ({why}); the build goes on" if "broke" in why else
                    f"the fix story of {key} ended; the build goes on")
        if time.monotonic() - last_note > NOTE_EVERY:
            stop = note(code, "settling what stories left for each other: "
                              + (", ".join(k for k, *_ in live.values()) or ", ".join(queue))) or stop
            last_note = time.monotonic()
        for h in names:
            if stop or not queue or h in live:
                continue
            key = queue.pop(0)
            try:
                wt = prepare_tree(code, h, key, main_branch(code))
                handoff.hand(code, key, wt, only=True)
                for f in (wt / ".elixa/build/previous-try.md", wt / ".elixa/build/wires.json",
                          code / ".elixa/build/decisions" / f"{key}.json"):       # of the story's own build
                    f.unlink(missing_ok=True)
                own["stories"][key] = {**st["stories"][key], "status": BUILT, "helper": h, "tries": 2, "why": "",
                                       "merges_seen": len(own["merges"])}
                log = code / ".elixa" / "build" / "helpers" / f"{h}-{key}-fix-{datetime.now():%H%M%S}.log"
                log.parent.mkdir(parents=True, exist_ok=True)
                with open(log, "w") as fh:
                    live[h] = (key, subprocess.Popen(helper_cmd("fix", key, ""), cwd=wt, stdout=fh, stderr=subprocess.STDOUT,
                                                     stdin=subprocess.DEVNULL), time.monotonic())
            except Exception as e:  # noqa: BLE001 - as above
                handoff.close(code, key, f"the fix story did not start: {type(e).__name__}: {e}")
                journal(code, f"the fix story of {key} did not start ({type(e).__name__}: {e}); the build goes on")
        if not live:
            return stop
        time.sleep(TICK)


def summary(st: dict) -> str:
    c = {}
    for v in st["stories"].values():
        c[v["status"]] = c.get(v["status"], 0) + 1
    return ", ".join(f"{n} {s}" for s, n in sorted(c.items()))


def run(code: Path, helpers: int) -> int:
    dirty = [l for l in git(code, "status", "--porcelain", "--untracked-files=no").stdout.splitlines()
             if not l[3:].startswith(".elixa/build/")]      # the conductor's own records change as it runs
    if dirty:
        print("the code folder has uncommitted changes: commit or stash them first")
        return 2
    ensure_merge_rule(code)
    st = load(code)
    recover(code, st)
    # the foundation, as committed, before any helper builds on it (CRM rerun 6, 14 Dec: an empty dto/ folder made
    # the foundation pass on disk and fail in every helper's copy): one fix in main, not one park per story
    prof = profile(code)
    if not st.get("foundation_ok") and GATE.exists() and prof.get("planningRoot"):
        r = subprocess.run([sys.executable, str(GATE), "--code", str(code), "--planning", prof["planningRoot"],
                            "--committed"], cwd=code, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            breaches = [l for l in r.stdout.splitlines() if "BREACH" in l] or r.stdout.splitlines()[-5:]
            journal(code, "the foundation fails the standards gate as committed: " + " | ".join(breaches)[:400])
            print("FOUNDATION FAILS the standards gate as committed:\n" + "\n".join(breaches))
            return 5
        st["foundation_ok"] = now()
        save(code, st)
        journal(code, "the foundation passes the standards gate as committed")
    # the test stack works, before any story is built on it (CRM rerun 6, 14 Dec: the web redirect dropped the port,
    # the file store was not writable, no AI was reachable and a setting was missing from .env.test; the merge check
    # runs unit tests only, so all of it surfaced at the final full test and cost two of its three rounds)
    if not st.get("stack_ok"):
        bad = stack_problems(code)
        if bad:
            journal(code, "the test stack does not work: " + " | ".join(bad)[:600])
            print("TEST STACK FAILS:\n" + "\n".join(bad))
            return 6
        if bad is not None:
            st["stack_ok"] = now()
            save(code, st)
            journal(code, "the test stack works: it starts and the stack smoke passes")
    handoff.start(code, st)
    live = {}                                    # helper -> Popen
    names = [f"h{i + 1}" for i in range(helpers)]
    stop, last_note, plan_seen = False, 0.0, time.monotonic()
    limit = float(profile(code).get("storyMinutes") or os.environ.get("BUILDER_STORY_MINUTES") or STORY_MINUTES)
    while True:
        # a stuck helper (the watcher sees one heartbeat for the build, so the conductor watches each helper itself)
        for h, p in list(live.items()):
            began = datetime.fromisoformat(st["helpers"][h]["since"])
            if p.poll() is None and (datetime.now() - began).total_seconds() > limit * 60:
                p.kill()
                p.wait()
                key = st["helpers"][h]["story"]
                journal(code, f"{h} on {key} passed {limit:g} minutes: stopped as stuck")
                st["stories"][key]["stuck"] = True
        # finished helpers: merge their story, one at a time
        for h, p in list(live.items()):
            if p.poll() is None:
                continue
            del live[h]
            key = st["helpers"].pop(h)["story"]
            v = st["stories"][key]
            res = outcome(tree_of(code, h), key)
            status = res.get("status")
            if status == "done":
                v["status"] = BUILT
                v["merges_seen"] = v.get("merges_seen", 0)
                wt = tree_of(code, h)
                left = handoff.not_answered(code, key, wt, res)
                if left and v["tries"] < 2 and not v.get("handed_back"):
                    # once, and not one of its tries: a conflict afterwards must still have its second try
                    v.update(status=WAITING, why=left, handed_back=True, tries=v["tries"] - 1)
                    journal(code, f"{key}: sent back once: {left}")
                elif merge_story(code, st, key) == MERGED:
                    handoff.merged(code, st, key, wt, res)
            elif status == "parked":
                v.update(status=PARKED, why=res.get("note") or res.get("why") or "parked by its helper")
                journal(code, f"{key} parked by {h}: {v['why']}")
            else:
                v.update(status=WAITING if v["tries"] < 2 else FLAGGED,
                         why=f"the helper ended with no outcome (exit {p.returncode})")
                journal(code, f"{key}: {h} ended with no outcome (exit {p.returncode})")
            save(code, st)
        # a person asked to stop: nothing new starts; running helpers finish their story
        if time.monotonic() - last_note > NOTE_EVERY:
            busy = ", ".join(f"{h} {st['helpers'][h]['story']} (wave {st['stories'][st['helpers'][h]['story']]['wave']})"
                             for h in live) or "none"
            merged = sum(1 for v in st["stories"].values() if v["status"] == MERGED)
            stop = note(code, f"{merged} of {len(st['order'])} merged; building {busy}") or stop
            last_note = time.monotonic()
        if time.monotonic() - plan_seen > PLAN_EVERY:
            handoff.refresh(code, st)
            plan_seen = time.monotonic()
        if not stop:
            for h in names:
                if h in live:
                    continue
                key = pick(st, h)
                if not key:
                    break
                st["stories"][key]["merges_seen"] = len(st["merges"])
                live[h] = start_helper(code, st, h, key, len(st["order"]))
        save(code, st)
        if not live:
            break
        time.sleep(TICK)
    for k in blocked(st):
        st["stories"][k].update(status=PARKED, why="a story it needs was parked or flagged")
    save(code, st)
    if not stop:
        handoff.refresh(code, st)
        try:
            stop = settle(code, st, names, limit)
        except Exception as e:  # noqa: BLE001 - the record informs the build and never holds it
            journal(code, f"handoff record: the fix stories did not work ({type(e).__name__}: {e}); the build goes on")
        if not stop:            # stopped by a person: the next run goes on with what is open
            handoff.finish(code, st, "the step that settles it did not finish")
    left = [k for k, v in st["stories"].items() if v["status"] in (WAITING, FLAGGED)]
    journal(code, f"run ends: {summary(st)}" + (" (stopped by a person)" if stop else ""))
    print(f"build: {summary(st)}")
    for k in left:
        print(f"NEEDS A PERSON {k}: {st['stories'][k].get('why') or st['stories'][k]['status']}")
    return 3 if stop else 1 if left else 0


def main(argv: list) -> int:
    code = Path.cwd()
    if argv and argv[0] == "retry":
        # a decision by a person or the build session: a story parked or flagged goes back to the queue, with the
        # reason given (`--why`) and within the build's try limit, which retry never resets (CRM rerun 6: retry set
        # the tries to 0 and logged "its cause is fixed" whatever the cause, so DR-024 went round seven times)
        if len(argv) < 2 or "--why" not in argv or not argv[argv.index("--why") + 1:]:
            print('usage: build_run.py retry KEY --why "what changed since the last try" [--by NAME]')
            return 2
        why = argv[argv.index("--why") + 1]
        by = argv[argv.index("--by") + 1] if "--by" in argv and argv[argv.index("--by") + 1:] else "the build session"
        pidf = code / ".elixa" / "build" / "run.pid"
        try:
            os.kill(int(pidf.read_text()), 0)
            print("the build is running: stop it first (its next save would undo the retry)")
            return 2
        except (OSError, ValueError):
            pass
        st = load(code)
        v = st["stories"].get(argv[1])
        if not v or v["status"] not in (PARKED, FLAGGED):
            print(f"{argv[1]} is not parked or flagged")
            return 2
        limit = max_tries(code)
        if v.get("attempts", v.get("tries", 0)) >= limit:
            print(f"{argv[1]} has used {v.get('attempts', v.get('tries', 0))} of {limit} tries: it needs a person "
                  f"(builder.json \"maxTries\" raises the limit for this build)")
            journal(code, f"retry {argv[1]} refused: {limit} tries used ({by}: {why})")
            return 2
        v.update(status=WAITING, why=f"retried by {by}: {why}; last failure: {v.get('why', '')}"[:1200], tries=0)
        freed = [k for k, x in st["stories"].items() if x["status"] == PARKED
                 and x.get("why") == "a story it needs was parked or flagged" and argv[1] in (x.get("needs") or [])]
        for k in freed:
            st["stories"][k].update(status=WAITING, why="")
        if freed:
            journal(code, f"waiting again with {argv[1]}: {', '.join(freed)}")
        save(code, st)
        journal(code, f"{argv[1]} back to the queue by {by} (try {v.get('attempts', 0) + 1} of {limit}): {why}")
        print(f"{argv[1]} waits again")
        return 0
    if not argv or argv[0] not in ("plan", "run", "start", "wait", "status"):
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "plan":
        try:
            st = plan(code)
        except PlanRefused as e:
            print(str(e))
            journal(code, f"plan refused: {e}")
            return 2
        print(f"plan: {len(st['order'])} stories; {summary(st)}")
        return 0
    if cmd == "status":
        st = load(code)
        for k in st["order"]:
            v = st["stories"][k]
            print(f"{k} wave {v['wave']} {v['status']}" + (f" ({v['why']})" if v.get("why") else ""))
        print(summary(st))
        return 0
    n = profile(code).get("helpers") or 3
    if "--helpers" in argv:
        n = int(argv[argv.index("--helpers") + 1])
    if cmd == "run":
        rc = run(code, n)
        # the conductor runs detached: `wait` reads its exit from here (3 a person's stop, 5 the foundation fails)
        (code / ".elixa" / "build" / "run.exit").write_text(str(rc))
        return rc
    log = code / ".elixa" / "build" / "run.log"
    if cmd == "start":
        log.parent.mkdir(parents=True, exist_ok=True)
        (code / ".elixa" / "build" / "run.exit").unlink(missing_ok=True)
        p = subprocess.Popen([sys.executable, __file__, "run", "--helpers", str(n)], cwd=code,
                             stdout=open(log, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             start_new_session=True)
        (code / ".elixa" / "build" / "run.pid").write_text(str(p.pid))
        print(f"build started (pid {p.pid}); `build_run.py wait` until it ends")
        return 0
    # wait: up to 9 minutes, then say it still runs (call wait again)
    pid = int((code / ".elixa" / "build" / "run.pid").read_text())
    end = time.monotonic() + 540
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            print(log.read_text()[-3000:])
            ex = code / ".elixa" / "build" / "run.exit"
            if ex.exists() and ex.read_text().strip().isdigit():
                return int(ex.read_text().strip())
            st = load(code)
            left = [k for k, v in st["stories"].items() if v["status"] in (WAITING, FLAGGED)]
            return 1 if left else 0
        time.sleep(10)
    print(f"still running: {summary(load(code))}; call `build_run.py wait` again")
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
