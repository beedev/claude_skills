#!/usr/bin/env python3
"""The process check: are the agreed decisions in force for this sprint? Run at sprint start and end; fails loudly.

Why (Elixa tasks/todo.md 5a item 23, Bharath 2026-11-24: "how do we ensure that what we found and modified will still be
implemented"). In v3 the rules were written in the skill and still dropped out: Context7 never connected in 400
sessions, Java moved from 25 to 21, the prototype was "assumed". A rule a script checks cannot quietly drop out, and
it costs the agents no reading. Each check names the decision (item number) it guards.

    python3 process_check.py start S-n      before any row is built
    python3 process_check.py end S-n        after the sprint test, before approval

Run from the code folder. Reads `.elixa/builder.json`, the planning folder's `.elixa/stack.json`, the sprint's board
from Elixa (codeloom_board_get; this script writes it to `.elixa/sprints/<S-n>/board.json`, the model never does), and
the files the sprint writes there (expected.json from the blind
tester, round-N.json from sprint_test.py), the planner's design index (a design per story) and, at the end, the layer list
(layer_check.py), the blind tester's commits (blind.json, written by run_session.py blind) and, over MCP, the test
changes a person recorded in Elixa (codeloom_builder_test_changes); and the approved version (builder.json `deploy` at the end; at the start,
the last finished sprint's deploy-N.json from deploy_local.py). Writes `process-<phase>.json` there. Exit 0 all pass, 1 a check failed.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_test  # noqa: E402 - the round limit, one rule for both scripts
MAX_ROUNDS = 3


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def context7_answers() -> tuple:
    """Item 22: ask a fresh headless Claude Code session to call Context7 and Elixa, started exactly the way row
    sessions are (run_session.lean_args), so this proves what a row will have."""
    sys.path.insert(0, str(HERE))
    import run_session  # noqa: E402
    prompt = ("Call the Context7 resolve-library-id tool with libraryName 'React' and query 'versions', then the "
              "codeloom_list_projects tool. Reply with exactly one line: OK, or FAIL and which tool failed and why.")
    mcp_file = None
    try:
        lean, mcp_file = run_session.lean_args(Path.cwd())
        r = subprocess.run(["claude", "-p", prompt, "--model", "haiku", "--allowedTools",
                            "mcp__context7__resolve-library-id,mcp__codeloom__codeloom_list_projects"] + lean,
                           capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
        line = (r.stdout.strip().splitlines() or [""])[-1]
        return line.startswith("OK"), line or r.stderr.strip()[-300:]
    except (OSError, subprocess.TimeoutExpired, SystemExit) as e:
        return False, str(e)
    finally:
        if mcp_file:
            mcp_file.unlink(missing_ok=True)


def stack_versions(planning: Path, code: Path) -> list:
    """Item 21: versions come from the stack decision, never the machine. A version that differs from the catalog
    default needs `decidedBy` (the person) or `decidedIn` (a locked architecture answer, 5e item 17); every place
    the code states a version must hold the manifest's (the stack catalog's `rules.pins`, read by
    stack_check.pin_problems: Java in pom.xml and Dockerfiles, .NET in csproj and global.json, Python in
    pyproject.toml). Returns the problems as printable lines.

    planning: the planning folder (its .elixa/stack.json). code: the code folder.
    """
    sys.path.insert(0, str(HERE))
    import stack_check  # noqa: E402
    problems = []
    man = load(planning / ".elixa" / "stack.json")
    if not man:
        return [f"no stack manifest at {planning}/.elixa/stack.json (run stack_check.py --init)"]
    today = date.today()
    chosen = {}
    for c in man.get("components", []):
        v = str(c.get("version") or "")
        if c.get("policy") == "managed":
            chosen[c.get("name")] = v
            continue
        default = c.get("default") or stack_check.resolve_default(c, today, chosen)
        chosen[c.get("name")] = v
        if default and v and v != str(default) and not (c.get("decidedBy") or c.get("decidedIn")):
            problems.append(f"{c.get('name')} is {v}, the catalog default is {default}, and no person decided the "
                            f"change (add \"decidedBy\": \"<name>\" after asking; \"why\": {c.get('why')!r})")
    return problems + stack_check.pin_problems(man, code)


def quality_problems(sdir: Path, profile: dict, done_rows: set = None) -> list:
    """5e items 18 and 19: the sprint's code quality was checked after its last test round (quality_check.py slice),
    every coverage part was measured (the number is reported, never judged) and static analysis found nothing.

    sdir: the sprint's folder under .elixa/sprints. profile: builder.json. Returns the problems as printable lines.
    """
    q = profile.get("quality") or {}
    probs = []
    if q.get("deferred_to"):
        # the plan wires the gates in that row (the CRM App: RQ-100 in SL-15, last, so they are fixed once on the
        # code that stays; 2026-12-02); passed while it is open, enforced once it is done
        if done_rows is None:
            return [f"quality is deferred to {q['deferred_to']}, but the board could not be read to confirm it is open"]
        if q["deferred_to"] not in done_rows:
            return []
        return [f"quality was deferred to {q['deferred_to']}, which is done: wire builder.json quality "
                "(coverage, static) and remove deferred_to"]
    if not q.get("coverage"):
        probs.append("builder.json quality.coverage is not set (coverage is wired in sprint zero, from the stack "
                     "file's practice)")
    if not q.get("static"):
        probs.append("builder.json quality.static is not set (static analysis is wired in sprint zero)")
    recs = sorted(sdir.glob("quality-*.json"), key=lambda f: int(re.sub(r"\D", "", f.stem) or 0))
    if not recs:
        return probs + ["no quality check ran this sprint (quality_check.py slice)"]
    rounds = list(sdir.glob("round-*.json"))
    if rounds and recs[-1].stat().st_mtime < max(r.stat().st_mtime for r in rounds):
        probs.append(f"{recs[-1].name} is older than the last sprint test round: run quality_check.py slice again")
    last = load(recs[-1], {})
    probs += [f"coverage of {c.get('part')} not measured: {c.get('why')}" for c in last.get("coverage") or []
              if not c.get("measured")]
    probs += [f"{s.get('name')} found problems (exit {s.get('exit')}); fix them, then run quality_check.py slice"
              for s in last.get("static") or [] if s.get("status") != "pass"]
    return probs


PACK_REFS = ("operations", "tables", "screen")


def _changed(r: dict) -> str:
    """The story a change row changes ("changes" in codeloom_board_get; "changes_key" in other Elixa answers)."""
    return r.get("changes") or r.get("changes_key") or ""


def changed_refs(rows: list, read=None) -> tuple:
    """{story key: its refs} for the stories the sprint's change rows change, followed down a chain (a change of a
    change: RQ-013 changes RQ-001, which changes DR-011). The sprint's own rows answer first; only when a changed
    story is not among them is the whole board read from Elixa, once (`read` is elixa_send.read_tool bound to the
    code folder; it raises when Elixa cannot answer). Returns (stories, error): error is the reason the board could
    not be read, or "" (the sprint's own rows are still used then)."""
    by_key = {r.get("key"): r for r in rows}
    need = [r for r in rows if _changed(r) and not all((r.get("refs") or {}).get(k) for k in PACK_REFS)]
    if not need:
        return {}, ""
    error = ""
    if read is not None:
        # Only the changed stories are read, by key, one level at a time down the chain: the whole board is too long
        # for one answer (CRM App 2026-12-03: "payload_too_large" made SL-16's start check fail on RQ-106 and RQ-107).
        wanted = {_changed(r) for r in need} - set(by_key)
        for _ in range(6):
            if not wanted:
                break
            try:
                some = read("codeloom_board_get", {"keys": sorted(wanted)})
            except Exception as e:  # noqa: BLE001 - the rows that needed it fail as before; the caller names the reason
                error = str(e) or type(e).__name__
                break
            got = (some or {}).get("rows") or []
            for r in got:
                by_key.setdefault(r.get("key"), r)
            wanted = {_changed(r) for r in got if _changed(r)} - set(by_key)
            if not got:
                break
    out = {}
    for r in need:
        seen, key = set(), _changed(r)
        while key and key in by_key and key not in seen and len(seen) < 6:
            seen.add(key)
            out.setdefault(key, by_key[key].get("refs") or {})
            key = _changed(by_key[key])
    return {k: {"refs": v, "changes": _changed(by_key[k])} for k, v in out.items()}, error


def effective_refs(r: dict, stories: dict) -> tuple:
    """(refs, where): the row's own refs, with operations, tables and screen the row does not name taken from the
    story it changes (5c item 22, 2026-11-28), down the chain. `where` names the stories that supplied a value."""
    refs, where, key, seen = dict(r.get("refs") or {}), [], _changed(r), set()
    while key and key in stories and key not in seen:
        seen.add(key)
        theirs = stories[key]["refs"]
        took = [k for k in PACK_REFS if not refs.get(k) and theirs.get(k)]
        for k in took:
            refs[k] = theirs[k]
        if took:
            where.append(key)
        key = stories[key]["changes"]
    return refs, where


def fetch_board(sdir: Path, sprint: str, read) -> tuple:
    """(board, error). The script, not the model, saves the sprint's board (5c item 22 follow-up, 2026-11-28): the
    CRM App's SL-03 board.json was retyped by the builder model and lost "changes" and "kind" on 16 of 17 rows, though
    Elixa's answer had them. A check must not rest on a file the model retypes. So codeloom_board_get sprint SPRINT is
    read here and written to board.json exactly as returned (run_session.py and later steps read that file). When Elixa
    cannot answer, nothing is written, any old board.json is not used, and the error is returned."""
    try:
        board = read("codeloom_board_get", {"sprint": sprint})
        if not isinstance(board, dict):
            raise RuntimeError(f"the answer is not a board: {str(board)[:120]}")
    except Exception as e:  # noqa: BLE001 - the check fails with the reason
        return {}, str(e) or type(e).__name__
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "board.json").write_text(json.dumps(board, indent=2) + "\n")
    return board, ""


def rows_problems(board: dict, profile: dict, phase: str, stories: dict = None) -> list:
    """Items 4, 9, 13, 14: every row has exact refs; with a frontend every row names its prototype screen (or
    "none" for a row with no screen); at the end no row is still todo or building. A change row may rely on the
    refs of the story it changes (`stories`, from changed_refs), the way design_problems relies on its design, and
    Elixa's story pack gives the row those refs the same way."""
    out = []
    rows = board.get("rows") or []
    if not rows:
        return ["the sprint has no rows (codeloom_board_get returned none)"]
    for r in rows:
        refs, _ = effective_refs(r, stories or {})
        also = f", nor does the story it changes ({_changed(r)})" if _changed(r) in (stories or {}) else (
            f", and the story it changes ({_changed(r)}) could not be read" if _changed(r) else "")
        if not refs:
            out.append(f"{r['key']} has no pack refs (the planner names operations, tables, screen){also}")
        if profile.get("frontend") and not refs.get("screen"):
            out.append(f"{r['key']} names no prototype screen (a path, or \"none\" when it has no screen){also}")
        if phase == "end" and r.get("status") in ("todo", "building"):
            out.append(f"{r['key']} is still {r.get('status')} at sprint end (build it, park it or carry it over)")
        if phase == "end" and r.get("status") == "done" and not r.get("evidence"):
            out.append(f"{r['key']} is done without evidence")
    return out


def _names_story(md: str, key: str) -> bool:
    """True when the Markdown has a `##`..`####` heading naming the story (the section the pack cuts out)."""
    return bool(re.search(rf"^#{{2,4}} .*\b{re.escape(key)}\b", md, re.M))


def design_problems(planning: Path, board: dict, stories: dict = None) -> list:
    """Item 18 of 5c (2026-11-28), on top of 5a item 20 (c): every row is built from a written design. The planner's
    feature-designs deliverable writes a design for every story (index.json "stories": one section per story, in one
    file per epic) and a fuller one for each complex feature ("designs"). A ready row (to do or building, with criteria
    and no open blocking question) must carry its story's design in refs "design" ("<file>#<story>"), and the section
    must exist. A change row may instead rely on the design of the story it changes (Elixa's pack falls back to it the
    same way). A row of a complex feature also carries the feature design in refs "docs". Parked, done and failed rows
    are not checked. No index at all means nobody designed anything."""
    idx_path = planning / "docs" / "deliverables" / "feature-designs" / "index.json"
    idx = load(idx_path)
    if not isinstance(idx, dict) or not isinstance(idx.get("designs"), list):
        return [f"no design index at {idx_path} (the planner's feature-designs deliverable: a design for every story, "
                "and {\"designs\": []} when no feature is complex)"]
    out, of_story = [], {}
    for d in idx["designs"]:
        f = d.get("file") or ""
        if not f or not (planning / f).is_file():
            out.append(f"feature design {d.get('id')} names a file that does not exist: {f!r}")
        for s in d.get("stories") or []:
            of_story[s] = d
    story_file = {e["story"]: e.get("file") or "" for e in idx.get("stories") or []
                  if isinstance(e, dict) and e.get("story")}
    texts: dict = {}

    def has_section(rel: str, key: str) -> bool:
        if rel not in texts:
            p = planning / rel
            texts[rel] = p.read_text(errors="replace") if rel and p.is_file() else None
        return texts[rel] is not None and _names_story(texts[rel], key)

    for r in board.get("rows") or []:
        key, target = r.get("key"), r.get("changes")
        if r.get("status") not in (None, "todo", "building") or r.get("ready") is False:
            continue
        refs = r.get("refs") or {}
        ref, story = refs.get("design") or "", key
        # a carried row of a carried row (RQ-114 changes RQ-113, which changes RQ-109) takes the first design down the
        # changes chain, as Elixa's readiness does (CRM App 2026-12-03: SL-17 could not start on four such rows)
        seen, hop = set(), target
        while not ref and hop and hop not in seen and len(seen) < 6:
            seen.add(hop)
            if story_file.get(hop):
                ref, story, target = f"{story_file[hop]}#{hop}", hop, hop
                break
            hop = ((stories or {}).get(hop) or {}).get("changes")
        if not ref:
            out.append(f"{key} has no story design (refs \"design\"): run the planner's story designs and board refs "
                       "(feature-designs deliverable), or park the row with that question")
            continue
        rel, _, head = ref.partition("#")
        if not has_section(rel, head or story):
            out.append(f"{key}: its design {ref!r} does not exist in the planning folder (no file, or no heading "
                       f"naming {head or story})")
        d = of_story.get(key) or of_story.get(target)
        # a change row with no feature design of its own inherits the one of the story it changes: Elixa's story pack
        # gives it that story's refs "docs" (5c item 22; SL-04 parked RQ-039 and RQ-040 on this, 2026-11-28)
        inherited = of_story.get(key) is None and target is not None and not refs.get("docs")
        if d and not inherited and d.get("file") not in (refs.get("docs") or []) and d.get("file") != rel:
            out.append(f"{key} belongs to complex feature {d.get('id')} ({d.get('title')}) but its refs \"docs\" do not "
                       f"name the feature design {d.get('file')} (planner board-refs), so it is parked until they do")
    return out


# what only the blind tester or a person changes; Python's compiled caches under tests/ are not tests (the CRM App's
# a0121ab only removed them)
GUARDED = ["tests/acceptance", ".elixa/sprints/*/expected.json",
           ":(exclude,glob)**/__pycache__/**", ":(exclude,glob)**/*.pyc"]


def blind_commits(code: Path) -> set:
    """The commits the blind tester's sessions made, as run_session.py blind recorded them from git after each session
    (`.elixa/sprints/<S>/blind.json` "sessions"[].commits, full hashes). Every sprint's file counts: the history check
    looks at every commit that ever changed the tests."""
    out = set()
    for f in (code / ".elixa" / "sprints").glob("*/blind.json"):
        for s in (load(f, {}) or {}).get("sessions") or []:
            out.update(str(c).lower() for c in s.get("commits") or [] if isinstance(c, str))
    return out


def person_changes(code: Path) -> list:
    """The test changes a person recorded in Elixa, signed in (Build tab; HTTP only, there is no MCP tool that writes
    one), read over MCP from the server builder.json names. Raises RuntimeError when Elixa cannot answer. (No test
    switch to feed it a file: it would be one more thing a session could set.)"""
    sys.path.insert(0, str(HERE))
    from elixa_send import read_tool  # noqa: E402
    out = read_tool(code, "codeloom_builder_test_changes", {})
    return [c for c in (out or {}).get("changes") or [] if isinstance(c, dict) and c.get("commit")]


def test_change_problems(code: Path) -> list:
    """Item 9 and 5c item 19 (2026-11-28): only the blind tester or a person changes the acceptance tests, and that
    must be provable. A commit that changed tests/acceptance (or an expected.json) passes when the blind tester's
    sessions made it (blind.json) or a person's record in Elixa names it (full or short hash). The commit message is
    not read: "(blind)" or "(person)" is text any session can write (a6b7b1c of the CRM App did)."""
    log = subprocess.run(["git", "log", "--format=%H %s", "--", *GUARDED], capture_output=True, text=True,
                         cwd=code).stdout.splitlines()
    blind = blind_commits(code)
    todo = [ln.split(" ", 1) + [""] for ln in log if ln.strip() and ln.split(" ", 1)[0].lower() not in blind]
    if not todo:
        return []
    try:
        recorded = [str(c["commit"]).lower() for c in person_changes(code)]
    except Exception as e:  # noqa: BLE001 - no answer means nothing is proved
        return [f"{len(todo)} commit(s) changed the acceptance tests outside the blind tester's sessions, and Elixa's "
                f"record of a person's test changes could not be read ({e}); nothing is proved: "
                + ", ".join(h[:7] for h, *_ in todo)]
    out = []
    for h, subject, *_ in todo:
        if not any(len(r) >= 7 and h.lower().startswith(r) for r in recorded):
            out.append(f"commit {h[:7]} {subject} changed the acceptance tests, and neither the blind tester's record "
                       "(.elixa/sprints/*/blind.json) nor a person's record in Elixa names it (only the blind tester "
                       "or a person may; a person who made or adopted it records it, signed in, in the Build tab)")
    return out


# a test switched off in its own file: Playwright/Jest/Mocha, pytest, JUnit, NUnit/MSTest, xUnit
SKIP_MARK = re.compile(r"(\b(?:test|it|describe)\.(?:skip|fixme)\b|\bx(?:it|describe|test)\s*\(|"
                       r"@pytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.skip\s*\(|@Disabled\b|@Ignore\b|"
                       r"\[Ignore\b|\bSkip\s*=)")
CRITERION_ID = re.compile(r"\bAC-(\d+)\b")
ROW_FILE = re.compile(r"^([A-Z]{2,3}-\d{1,4})\b")


def _row_of(path: str) -> str:
    m = ROW_FILE.match(Path(path).name)
    return m.group(1) if m else ""


def retired_problems(code: Path, board: dict) -> list:
    """Elixa design 2026-12-06 section 9.6: an acceptance test is switched off only when an approved change story
    retired it (board.json `retired_tests`, written by Elixa). Fails each acceptance test (tests/acceptance/<sprint>/
    <ROW KEY>.*, each test named by its criterion AC-n) that is
    - skipped or disabled in its file (test.skip, xit, @pytest.mark.skip, @Disabled, ...) and not retired;
    - deleted: a criterion id the file's history once tested and the file no longer names, or a row's file removed,
      and not retired.
    Disabling a failing test is the oldest way to cheat one; retiring is only ever mechanical, from Elixa."""
    acc = code / "tests" / "acceptance"
    if not acc.is_dir():
        return []
    gone = {(t.get("story"), t.get("criterion")) for t in (board or {}).get("retired_tests") or [] if isinstance(t, dict)}
    out = []

    def ok(row: str, crit: str) -> bool:
        return (row, crit) in gone

    for f in sorted(p for p in acc.rglob("*") if p.is_file() and _row_of(p.name) and "__pycache__" not in p.parts):
        row, rel = _row_of(f.name), str(f.relative_to(code))
        try:
            lines = f.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines):
            if not SKIP_MARK.search(line):
                continue
            near = " ".join(lines[i:i + 4])           # a decorator names its test on the next lines
            crits = [f"AC-{n}" for n in CRITERION_ID.findall(near)]
            if not crits:
                out.append(f"{rel}:{i + 1} switches a test off and names no criterion (AC-n): only a test Elixa "
                           "retired may be skipped")
            for c in crits:
                if not ok(row, c):
                    out.append(f"{rel}:{i + 1} skips {row} {c}, which no approved change retired")
        now = {f"AC-{n}" for n in CRITERION_ID.findall("\n".join(lines))}
        hist = subprocess.run(["git", "log", "--format=", "-p", "--", rel], capture_output=True, text=True,
                              cwd=code).stdout
        once = {f"AC-{n}" for ln in hist.splitlines() if ln.startswith("+") for n in CRITERION_ID.findall(ln)}
        for c in sorted(once - now, key=lambda x: int(x[3:])):
            if not ok(row, c):
                out.append(f"{rel} no longer tests {row} {c}, which no approved change retired (a test is retired by "
                           "Elixa, never deleted)")
    deleted = subprocess.run(["git", "log", "--diff-filter=D", "--name-only", "--format=", "--", "tests/acceptance"],
                             capture_output=True, text=True, cwd=code).stdout.splitlines()
    for rel in sorted({d.strip() for d in deleted if d.strip()}):
        row = _row_of(rel)
        if not row or (code / rel).exists() or "__pycache__" in rel:
            continue
        if any((code / "tests" / "acceptance").rglob(f"{row}.*")):
            continue                                     # moved or renamed: the file still exists
        hist = subprocess.run(["git", "log", "--format=", "-p", "--", rel], capture_output=True, text=True,
                              cwd=code).stdout
        crits = sorted({f"AC-{n}" for ln in hist.splitlines() if ln.startswith("+") for n in CRITERION_ID.findall(ln)},
                       key=lambda x: int(x[3:]))
        left = [c for c in crits if not ok(row, c)]
        if left or not crits:
            out.append(f"{rel} was deleted; {', '.join(left) if left else 'its tests'} of {row} were not retired by an "
                       "approved change")
    return out


def deploy_problems(code: Path, profile: dict, sprint: str, phase: str) -> list:
    """The approved version runs (Elixa docs/planner/WORKSTATION-AND-RUNNER-DESIGN.md, "The app's deployment step";
    Bharath 2026-12-01: make it a check, not a line the builder may skip). The deploy happens after approval, which is
    after this script's `end`, so the two phases check different things:

      end:   builder.json `deploy` names a command and an address to wait for (sprint zero writes it);
      start: the last sprint that finished before this one (its process-end.json passed) has its approved version
             running: its newest `deploy-N.json` (scripts/deploy_local.py) is ok and newer than that process-end.
    """
    cfg = profile.get("deploy") or {}
    if phase == "end":
        probs = []
        if not cfg.get("command"):
            probs.append("builder.json has no \"deploy\" command (the approved version's own compose project and "
                         "ports, beside the test stack; sprint zero writes it, see the skill's step for it)")
        if not (cfg.get("health") or cfg.get("url")):
            probs.append("builder.json \"deploy\" names no \"health\" or \"url\" to wait for")
        return probs
    sprints = code / ".elixa" / "sprints"
    done = []
    for f in sprints.glob("*/process-end.json"):
        if f.parent.name != sprint and (load(f, {}) or {}).get("ok"):
            done.append((f.stat().st_mtime, f.parent.name, f))
    if not done:
        return []                       # the first sprint: nothing approved yet
    _, last, end_file = max(done)
    deploys = [p for p in (sprints / last).glob("deploy-*.json") if p.stem.split("-")[-1].isdigit()]
    if not deploys:
        return [f"sprint {last} finished, and its approved version was never started: after its approval run "
                f"`python3 SKILL_DIR/scripts/deploy_local.py {last}` from the code folder"]
    newest = max(deploys, key=lambda p: int(p.stem.split("-")[-1]))
    data = load(newest, {}) or {}
    if not data.get("ok"):
        return [f"sprint {last}: the last start of the approved version ({newest.name}) failed: "
                f"{data.get('summary') or 'no reason recorded'}"]
    if newest.stat().st_mtime < end_file.stat().st_mtime:
        return [f"sprint {last}: {newest.name} is older than the sprint's end check, so it is not the approved "
                f"version: run deploy_local.py {last} again"]
    return []


def main(argv: list) -> int:
    if len(argv) != 2 or argv[0] not in ("start", "end"):
        print(__doc__)
        return 2
    phase, sprint = argv
    code = Path.cwd()
    profile = load(code / ".elixa" / "builder.json", {})
    sdir = code / ".elixa" / "sprints" / sprint
    checks = []

    def check(item: str, name: str, problems: list, person: bool = False) -> None:
        # person: only a person may clear it (Elixa's full auto then waits for that person instead of failing the
        # sprint again and again; the check itself is exactly as strict)
        checks.append({"item": item, "check": name, "ok": not problems, "problems": problems,
                       **({"person": True} if person else {})})

    if not profile:
        check("init", "builder.json", ["no .elixa/builder.json: run /builder init"])
    planning = Path(profile.get("planningRoot") or ".").expanduser()
    if phase == "start":
        sys.path.insert(0, str(HERE.parent.parent / "planner" / "scripts"))
        import elixa_compat  # noqa: E402 - the skills/Elixa check (Elixa design: checked when they connect)
        try:
            misfit = elixa_compat.problems(code)
        except RuntimeError as e:
            misfit = [f"Elixa could not be asked whether these skills fit it ({e})"]
        check("compat", "the skills and this Elixa fit", misfit)
        ok, said = context7_answers()
        check("22", "Context7 answers in a headless session", [] if ok else [f"Context7 did not answer: {said}"])
        check("21", "versions from the stack decision", stack_versions(planning, code))
        check("1", "persistent stack", [] if profile.get("environment") == "persistent" else
              ["builder.json \"environment\" is not \"persistent\" (one stack stays up; no rebuild per round)"])
        st = profile.get("sprintTest") or {}
        need = [k for k in ("start", "acceptance", "architecture") if not st.get(k)]
        check("2/20", "sprint test configured", [f"sprintTest.{k} is not set" for k in need]
              + ([] if "criticalFlows" in profile else ["criticalFlows is not set (the project's own; [] if none)"]))
        if profile.get("frontend"):
            check("13", "prototype screens configured", [] if profile.get("screens") else
                  ["frontend project with no \"screens\" (prototype URL vs app URL per screen)"])
        mem = code / ".elixa" / "memory.md"
        check("9", "project memory file", [] if mem.is_file() and mem.stat().st_size > 200 else
              [".elixa/memory.md is missing or empty (project facts, platform layer, critical flows)"])
    sys.path.insert(0, str(HERE))
    from elixa_send import read_tool  # noqa: E402
    board, fetch_error = fetch_board(sdir, sprint, lambda tool, args: read_tool(code, tool, args))
    if fetch_error:
        check("9/14", "board rows", [f"the sprint's board could not be read from Elixa ({fetch_error}); nothing is "
                                     "checked against a board.json written by hand: make Elixa answer, then run the "
                                     "check again"])
    else:
        stories, unread = changed_refs(board.get("rows") or [], lambda tool, args: read_tool(code, tool, args))
        probs = rows_problems(board, profile, phase, stories)
        check("9/14", "board rows", probs + ([f"the board could not be read from Elixa ({unread}), so the refs of a "
                                              "changed story outside this sprint are unknown; such a row fails until "
                                              "they can be read"] if probs and unread else []))
    if phase == "start":
        check("18/20", "every ready row has its design",
              design_problems(planning, board, stories if not fetch_error else None))
    check("deploy", "the approved version runs" if phase == "start" else "the approved version can be started",
          deploy_problems(code, profile, sprint, phase))
    if phase == "end":
        done_rows = None            # the board's done rows, for deferred standards (read only when one is deferred)
        if (profile.get("quality") or {}).get("deferred_to") or any(
                b.get("deferred_to") for b in profile.get("layers") or [] if isinstance(b, dict)):
            wanted = [k for k in [(profile.get("quality") or {}).get("deferred_to")]
                      + [b.get("deferred_to") for b in profile.get("layers") or [] if isinstance(b, dict)] if k]
            try:
                some = read_tool(code, "codeloom_board_get", {"keys": wanted}) or {}
                done_rows = {r.get("key") for r in some.get("rows") or [] if r.get("status") == "done"}
            except Exception:  # noqa: BLE001 - unread board: a deferral does not count
                done_rows = None
        rounds = sorted(sdir.glob("round-*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
        probs = [] if rounds else ["no sprint test round ran (sprint_test.py)"]
        limit = sprint_test.rounds_limit(profile)
        if len(rounds) > limit:
            probs.append(f"{len(rounds)} rounds ran; the limit is {limit}")
        if rounds:
            last = load(rounds[-1], {})
            kinds = {r["kind"]: r for r in last.get("results", [])}
            for k in ["start", "acceptance", "architecture"] + (["screens"] if profile.get("frontend") else []):
                if k not in kinds:
                    probs.append(f"the last round did not run {k}")
                elif kinds[k].get("status") not in ("pass", "fail"):
                    probs.append(f"{k} was {kinds[k].get('status')} (skipped or assumed is not done)")
        check("2/13/20", "sprint test", probs)
        exp = sdir / "expected.json"
        r1 = sdir / "round-1.json"
        probs = [] if exp.is_file() else ["the blind tester wrote no expected.json"]
        if exp.is_file() and r1.is_file() and exp.stat().st_mtime > r1.stat().st_mtime:
            probs.append("expected.json was written after round 1 (expected results come before looking)")
        check("9", "blind acceptance tester", probs)
        # its own check, which only a person can clear (Bharath 2026-12-05: SL-14 of the CRM App waited 7h41 overnight
        # for this record and stopped everything else; Elixa now goes on and queues it for the person)
        check("9t", "test changes recorded by a person", test_change_problems(code), person=True)
        # Elixa design 2026-12-06 section 9.6: only a test an approved change retired may be off
        check("9r", "acceptance tests off only when retired",
              retired_problems(code, board if not fetch_error else {}))
        sys.path.insert(0, str(HERE))
        import layer_check  # noqa: E402
        check("20", "cross-cutting layers: code, test, rule", layer_check.problems(code, profile, done_rows))
        guards = sorted((code / ".elixa" / "rows").glob("*.guard-failed"))
        check("18/19", "coverage measured, static analysis clean", quality_problems(sdir, profile, done_rows))
        check("23", "every row session recorded its outcome",
              [f"{g.stem} ended without its outcome: {g.read_text().strip()}" for g in guards])
    failed = [c for c in checks if not c["ok"]]
    out = {"phase": phase, "sprint": sprint, "ok": not failed, "checks": checks}
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / f"process-{phase}.json").write_text(json.dumps(out, indent=2) + "\n")
    for c in checks:
        print(f"{'PASS' if c['ok'] else 'FAIL'}  item {c['item']:6s} {c['check']}")
        for p in c["problems"]:
            print(f"        - {p}")
    print(f"\nprocess check {phase} {sprint}: {'OK' if not failed else f'{len(failed)} FAILED'}")
    # Elixa's Build tab shows the check (tasks/todo.md 5c item 1); sending never changes the check's result
    try:
        sys.path.insert(0, str(HERE))
        from elixa_send import send_check  # noqa: E402
        send_check(code, sprint, f"process-{phase}", out)
    except Exception as e:  # noqa: BLE001
        print(f"Elixa: process-{phase} not sent ({e}); it is kept in the code folder.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
