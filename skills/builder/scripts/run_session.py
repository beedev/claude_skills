#!/usr/bin/env python3
"""Start one short, fresh headless Claude Code session for one board row, a fix, or the blind acceptance tester.

Why (Elixa tasks/todo.md 5a items 3, 5, 9, 12): v3 spawned 361 agents and its long sessions re-sent their whole
history on every call. One fresh session per row, built from the project memory file and the row's pack, keeps each
context small; the board, not a long chat, carries memory from row to row.

    python3 run_session.py row  <KEY> <S-n> [i/n]   build one row (prompts/build-row.md), Stop hook: row_guard.py;
                                                    in a whole build, a helper (build_run.py) runs this in its worktree
    python3 run_session.py fix  <KEY> <S-n> [i/n]   fix one failing row after a full-test round
(The slice and slicefix modes, one session for a whole slice, went with the Cowork shape on 2026-12-14; their last
version is the tag builder-slice-mode-final.)
    python3 run_session.py blind <S-n>              the blind tester (prompts/blind-tester.md); it may not read the code
    python3 run_session.py tidy <S-n>               the blind tester fixes static-analysis findings in its own tests
                                                    (prompts/blind-tidy.md), same limits and record as blind
    python3 run_session.py review <S-n>             the blind tester reviews the tests the builder questions
                                                    (.elixa/sprints/<S-n>/questioned-tests.md) against the
                                                    requirements, never the code (prompts/blind-review.md)
    python3 run_session.py lead <KEY> <S-n>         the lead judges one flagged merge of a whole build (build_run.py;
                                                    prompts/lead-merge.md); it writes .elixa/build/decisions/<KEY>.json
    python3 run_session.py stubs <S-n>              write the stand-ins of the outside services (prompts/stub-writer.md); it may
                                                    not read the code; its files are recorded in .elixa/stubs.json
    python3 run_session.py adopt <S-n>              full auto: the blind tester keeps or undoes each test commit
                                                    nobody accounts for (the end check's item 9t), instead of a
                                                    person recording it (prompts/blind-adopt.md; Bharath 2026-12-13)

After every blind tester session the no-loosening guard (test_guard.py) runs on its commits: a commit that drops an
assertion or a test, adds a skip or deletes a test file is reverted by this script, and every outcome is appended
to `.elixa/test-changes.md`, the list a person reviews afterwards instead of gating each change.

`i/n` is the row's place in the sprint (3/5): Elixa's Build tab then shows "Now: building RQ-038 (3 of 5)".

    python3 run_session.py testlead SPRINT plan|check   the testers' lead, blind like them (crew.py starts it)
    python3 run_session.py causes SPRINT                the build's lead names what the failures have in common (crew.py)

Run from the code folder. Model: "rowModel" in builder.json (default sonnet). The blind tester runs with Read, Grep
and Glob denied on the project's "sourceDirs", by the harness, so it cannot look at the code even by mistake. Row and
fix sessions run with Edit/Write denied on tests/acceptance, expected.json and blind.json (5c item 19, 2026-11-28);
after a blind session this script records the commits it made in `.elixa/sprints/<S-n>/blind.json`, the end check's
proof that the blind tester made them.

Before every session it sends Elixa a heartbeat for the run (`../planner/scripts/elixa_run.py check`, Elixa 5c
item 20) whose note names the step: "building RQ-038 (3 of 5)", "fixing RQ-038 (1 of 2)", "writing the blind tests"
(Elixa's Now line, 5c item 25). When a person asked in Elixa to stop, it starts no session and exits 3. Elixa being
unreachable never stops a row.

While the session runs, this script follows what it does (5c item 25 fix 1): the session is started with
`--output-format stream-json --verbose`, and its tool calls become short notes on the same heartbeat, at most one a
minute and sooner on a change of step ("blind tests: wrote 7 test files", "RQ-043: editing frontend/src/App.tsx",
"RQ-043: running test_RQ_043.py (6 min)"). Each note is sent by a separate `elixa_run.py check` process, one at a
time, so a slow or absent Elixa never holds the session up; a Stop seen then is left to the main session. The session
log keeps what it held before: the session's final answer and anything it wrote to stderr, not the event stream.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ALLOWED = "Bash,Read,Write,Edit,Glob,Grep,ToolSearch,TodoWrite,mcp__codeloom,mcp__context7"
CONTEXT7 = {"type": "http", "url": "https://mcp.context7.com/mcp"}


def codeloom_server(code: Path) -> dict:
    """The `codeloom` MCP entry a child session uses: ELIXA_MCP_CONFIG first (the Elixa that launched this run; the
    planner's upload script and elixa_send.py read it first too), then builder.json "mcp", then the folder's .mcp.json,
    then the entry `claude mcp add --scope local` wrote in ~/.claude.json. None when there is none.
    Why ELIXA_MCP_CONFIG first (CRM rerun 3, 13 Dec): the code folder's local entry had been copied from the user-scope
    entry, the shared server, which does not hold a laptop project; every row session ran without its story packs
    and board, and all 12 rows of SL-01 were parked while the lead's own (correct) connection answered."""
    own = os.environ.get("ELIXA_MCP_CONFIG")
    if own:
        try:
            found = json.loads(Path(own).read_text()).get("mcpServers", {}).get("codeloom")
        except (OSError, ValueError):
            found = None
        if found:
            return found
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    if (profile.get("mcp") or {}).get("codeloom"):
        return profile["mcp"]["codeloom"]
    for f, pick in ((code / ".mcp.json", lambda d: d.get("mcpServers", {})),
                    (Path.home() / ".claude.json",
                     lambda d: next((v.get("mcpServers", {}) for p, v in d.get("projects", {}).items()
                                     if Path(p).resolve() == code.resolve()), {}))):
        try:
            found = pick(json.loads(f.read_text())).get("codeloom")
        except (OSError, ValueError):
            found = None
        if found:
            return found
    return None


def lean_args(code: Path) -> tuple:
    """What every headless builder session starts with: the code folder's codeloom server and Context7, nothing else.
    Why (2026-11-26): a session started with the person's whole user setup - their CLAUDE.md and portrait, 180 skills
    and commands, the explanatory output style, Gmail, Drive and Atlassian - began each call with 35,644 tokens;
    this way 24,279, and an unattended row session cannot reach the person's mail. Project settings of the code folder
    still apply, and so does --settings (the hook and the denies). Returns (args, the temporary MCP file)."""
    cl = codeloom_server(code)
    if not cl:
        raise SystemExit(f"no codeloom MCP entry for {code}: run `claude mcp add codeloom --scope local ...` there "
                         "(see /builder init step 1), or put it under \"mcp\" in .elixa/builder.json")
    fh = tempfile.NamedTemporaryFile("w", suffix=".mcp.json", delete=False)
    json.dump({"mcpServers": {"codeloom": cl, "context7": CONTEXT7}}, fh)
    fh.close()
    return (["--setting-sources", "project,local", "--disable-slash-commands", "--strict-mcp-config",
             "--mcp-config", fh.name], Path(fh.name))


STUBS = ("stubs/**", ".elixa/stubs.json")              # only `run_session.py stubs` writes these ("serviceRule" projects)
PROTECTED = ("tests/acceptance/**", ".elixa/sprints/*/expected.json", ".elixa/sprints/*/blind.json")


def protected_denies(code: Path) -> list:
    """Edit denies, anchored at the code folder by absolute path, for what only the blind tester writes. Elixa's
    launcher gives the orchestrator the same list (codeloom/core/skills/launcher.py BUILDER_PROTECTED)."""
    root = str(code.resolve()).rstrip("/")
    try:
        rule = json.loads((code / ".elixa" / "builder.json").read_text()).get("serviceRule")
    except (OSError, ValueError):
        rule = None
    return [f"Edit(/{root}/{p})" for p in PROTECTED + (STUBS if rule else ())]


def _git(code: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=code, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def record_blind(code: Path, sprint: str, head_before: str, started: datetime, log: Path, reviewed: list = None) -> list:
    """After a blind session: write the commits it made (git, from the HEAD before it to the HEAD after) into
    `.elixa/sprints/<S>/blind.json`. This script writes it, not the model; builder sessions are denied Edit/Write on
    it. process_check.py end accepts a test-changing commit as the blind tester's only when a file like this names
    it, whatever its message says (5c item 19)."""
    rng = f"{head_before}..HEAD" if head_before else "HEAD"
    commits = [c for c in _git(code, "rev-list", rng).splitlines() if c]
    f = code / ".elixa" / "sprints" / sprint / "blind.json"
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        data = {"sprint": sprint, "sessions": []}
    data.setdefault("sessions", []).append({"started": started.isoformat(timespec="seconds"),
                                            "ended": datetime.now().isoformat(timespec="seconds"),
                                            "headBefore": head_before or None, "commits": commits,
                                            "log": str(log.relative_to(code)),
                                            **({"reviewed": reviewed} if reviewed else {})})
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2) + "\n")
    return commits


GUARD = SKILL / "scripts" / "test_guard.py"


def test_log(code: Path, line: str) -> None:
    """One line in `.elixa/test-changes.md`: every test change made without a person, for their review afterwards."""
    f = code / ".elixa" / "test-changes.md"
    if not f.exists():
        f.write_text("# Test changes made without a person (full auto)\n\nEach was judged by the blind tester against "
                     "the requirement and passed the no-loosening guard, or was reverted. Review them here.\n\n")
    with f.open("a") as fh:
        fh.write(f"- {datetime.now():%Y-%m-%d %H:%M} {line}\n")


def scope_file(code: Path, sprint: str):
    """An increment's blind scope (.elixa/sprints/<S>/blind-scope.json, written by process_check.py start), or None."""
    f = code / ".elixa" / "sprints" / sprint / "blind-scope.json"
    return f if f.is_file() else None


def loosened(code: Path, commit: str, scope: Path = None) -> list:
    """What a tester commit did that it may not: weakened the tests (LOOSENED) or, in an increment, touched a test
    outside its blind scope (OUT OF SCOPE)."""
    p = subprocess.run([sys.executable, str(GUARD), "--code", str(code), "--commit", commit]
                       + (["--scope", str(scope)] if scope else []), capture_output=True, text=True)
    return [l.split(" ", 1)[1] if l.startswith("LOOSENED ") else "out of scope: " + l[len("OUT OF SCOPE "):]
            for l in p.stdout.splitlines() if l.startswith(("LOOSENED ", "OUT OF SCOPE "))]


def account(code: Path, sprint: str, key: str, commits: list) -> None:
    """Add commits to blind.json's `adopted` (kept after the guard, or a revert this script made) or `undone` (an
    original whose change was reverted): the end check counts both as accounted for."""
    if not commits:
        return
    b = code / ".elixa" / "sprints" / sprint / "blind.json"
    data = json.loads(b.read_text()) if b.exists() else {"sprint": sprint, "sessions": []}
    data.setdefault(key, []).extend(c for c in commits if c not in data[key])
    b.parent.mkdir(parents=True, exist_ok=True)
    b.write_text(json.dumps(data, indent=2) + "\n")


def revert(code: Path, sprint: str, commit: str) -> bool:
    verdicts = f".elixa/sprints/{sprint}/verdicts.json"      # the tester's reasons outlive a change that is thrown out
    said = _git(code, "show", f"{commit}:{verdicts}")
    r = subprocess.run(["git", "-C", str(code), "revert", "--no-edit", commit], capture_output=True, text=True)
    if r.returncode != 0:
        subprocess.run(["git", "-C", str(code), "revert", "--abort"], capture_output=True)
        return False
    if said and not (code / verdicts).exists():
        (code / verdicts).parent.mkdir(parents=True, exist_ok=True)
        (code / verdicts).write_text(said + "\n")
    account(code, sprint, "adopted", [_git(code, "rev-parse", "HEAD")])
    account(code, sprint, "undone", [commit])
    return True


def asked_for(code: Path, sprint: str, why: str) -> bool:
    """True for an "out of scope" finding about a test this review was asked to judge (questioned-tests.md), or about a helper beside one.
    CRM, 26 Dec 2026: 12 right corrections were thrown out, because an increment's scope is about writing its own tests and says nothing
    about correcting one that was questioned. A LOOSENED finding is never excused here."""
    m = re.match(r"out of scope: (\S+?):? ", why + " ")
    if not m:
        return False
    try:
        questioned = (code / ".elixa" / "sprints" / sprint / "questioned-tests.md").read_text()
    except OSError:
        return False
    f = Path(m[1])
    names = set(re.findall(r"[\w.-]+\.spec\.\w+", questioned))
    return f.name in names or (".spec." not in f.name and any((code / f).parent.joinpath(n).is_file() for n in names))


def guard_session(code: Path, sprint: str, mode: str, made: list) -> None:
    """Revert any commit of this tester session that weakened the tests, or in an increment touched a test outside
    its blind scope; log every commit's outcome."""
    scope = scope_file(code, sprint)
    for c in reversed(made):                         # newest first, so each revert applies cleanly
        why = [w for w in loosened(code, c, scope) if not (mode == "review" and asked_for(code, sprint, w))]
        what = "weakened the tests" if any(not w.startswith("out of scope") for w in why) else "changed tests outside its scope"
        subject = _git(code, "log", "-1", "--format=%s", c)
        if why:
            ok = revert(code, sprint, c)
            test_log(code, f"{sprint} {mode}: {c[:7]} {subject} {what} ({'; '.join(why)}): "
                           + ("reverted" if ok else "could NOT be reverted automatically: a person must look"))
            print(f"{mode} {sprint}: {c[:7]} {what} and was " + ("reverted" if ok else "NOT reverted"))
        else:
            test_log(code, f"{sprint} {mode}: {c[:7]} {subject}")


def unaccounted_test_commits(code: Path) -> list:
    """The test commits neither the blind tester's record nor a person's names (the end check's item 9t)."""
    sys.path.insert(0, str(SKILL / "scripts"))
    import process_check
    return [{"commit": l.split()[1], "subject": l.split(" ", 2)[2].split(" changed the acceptance tests")[0]}
            for l in process_check.test_change_problems(code) if l.startswith("commit ")]


def adopt_verdicts(code: Path, sprint: str, unrecorded: list) -> None:
    """Read the tester's verdicts; a kept commit is recorded as adopted only when the guard passes on it, else it is
    reverted. An undone commit was reverted by the tester itself (its revert is recorded as its own commit)."""
    f = code / ".elixa" / "sprints" / sprint / "adopt-verdicts.json"
    try:
        verdicts = json.loads(f.read_text())
    except (OSError, ValueError):
        verdicts = {}
    listed = {u["commit"][:7]: u for u in unrecorded}
    adopted = []
    for short, u in listed.items():
        v = next((x for k, x in verdicts.items() if str(k)[:7] == short), None) or {}
        full = _git(code, "rev-parse", short)
        if v.get("verdict") == "keep":
            why = loosened(code, full)
            if why:
                ok = revert(code, sprint, full)
                test_log(code, f"{sprint} adopt: {short} {u['subject']} kept by the tester but LOOSENED the tests "
                               f"({'; '.join(why)}): " + ("reverted" if ok else "NOT reverted: a person must look"))
                continue
            adopted.append(full)
            test_log(code, f"{sprint} adopt: {short} {u['subject']} kept — {v.get('why', '')}")
        elif v.get("verdict") == "undo":
            account(code, sprint, "undone", [full])         # the tester's own revert is recorded as its commit
            test_log(code, f"{sprint} adopt: {short} {u['subject']} undone by the tester — {v.get('why', '')}")
        else:
            test_log(code, f"{sprint} adopt: {short} {u['subject']} has no verdict: still waits for a person")
    if adopted:
        account(code, sprint, "adopted", adopted)
        print(f"adopt {sprint}: {len(adopted)} commit(s) adopted after the guard")


def stop_asked(code: Path, note: str) -> bool:
    """Heartbeat for this run in Elixa; True when a person asked it to stop (never True when Elixa is unreachable)."""
    try:
        sys.path.insert(0, str(SKILL.parent / "planner" / "scripts"))
        import elixa_run
        return elixa_run.check(code, note) == elixa_run.STOP
    except Exception:  # noqa: BLE001 - reporting never stops a row
        return False


def now_note(mode: str, key: str, place: str = "") -> str:
    """The step as Elixa's Now line shows it: "building RQ-038 (3 of 5)", "writing the blind tests"."""
    if mode == "blind":
        return "writing the blind tests"
    if mode == "stubs":
        return "writing the stand-ins of the outside services"
    if mode == "tidy":
        return "the blind tester tidies its tests"
    if mode == "review":
        return "the blind tester reviews questioned tests"
    if mode == "slice":
        return f"building {key}" + (f" ({place} rows)" if place else "")
    if mode == "slicefix":
        return f"fixing {key}" + (f" ({place} rows)" if place else "")
    i, _, n = place.partition("/")
    where = f" ({i} of {n})" if i.isdigit() and n.isdigit() else ""
    return f"{'building' if mode == 'row' else 'fixing'} {key}{where}"


NOTE_EVERY = 60     # seconds between notes while a step goes on
NOTE_GAP = 15       # the least time between two notes, even on a change of step
NOTE_MAX = 99


def send_note(code: Path, note: str):
    """One heartbeat note, in its own process so it never holds up the session; returns that process (or None)."""
    try:
        return subprocess.Popen([sys.executable, str(SKILL.parent / "planner" / "scripts" / "elixa_run.py"), "check",
                                 note], cwd=code, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001 - reporting never stops a row
        return None


def _short_path(code: Path, p: str) -> str:
    try:
        p = str(Path(p).resolve().relative_to(code.resolve()))
    except (ValueError, OSError):
        pass
    parts = p.split("/")
    while len(p) > 60 and len(parts) > 1:
        parts = parts[1:]
        p = ".../" + "/".join(parts)
    return p[-60:]


TEST_WORDS = ("pytest", "playwright", "vitest", "jest", "mvn test", "gradle test", "gradlew test", "npm test", "npm run test",
              "dotnet test", "go test")


def _program(cmd: str) -> str:
    """The program a shell command runs, never its arguments (they may hold a secret): "git", "mvn"."""
    for seg in re.split(r"&&|\|\||;|\|", cmd):
        try:
            words = shlex.split(seg)
        except ValueError:
            words = seg.split()
        words = [w for w in words if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", w)
                 and w not in ("sudo", "env", "time", "exec")]
        if words and words[0] not in ("cd", "pushd", "source", ".", "export", "set"):
            return Path(words[0]).name[:30]
    return "a command"


def describe(code: Path, name: str, inp: dict) -> tuple:
    """A tool call as (kind, words, file written): ("edit", "editing src/App.tsx", "/abs/src/App.tsx"),
    ("test", "running test_RQ_043.py", ""), ("test", "running the SL-05 tests", "")."""
    inp = inp if isinstance(inp, dict) else {}
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        f = inp.get("file_path") or inp.get("notebook_path") or ""
        return ("edit", f"{'writing' if name == 'Write' else 'editing'} {_short_path(code, f)}", f)
    if name == "Bash":
        cmd = str(inp.get("command") or "")
        low = cmd.lower()
        if any(w in low for w in TEST_WORDS):
            files = re.findall(r"[\w./-]*test[\w-]*\.(?:py|ts|tsx|js|java|cs)\b", cmd)
            target = Path(files[0]).name if len(files) == 1 else ""
            folder = re.search(r"tests/acceptance/([\w.-]+)", cmd)
            what = target or (f"the {folder.group(1)} tests" if folder else "the tests")
            return ("test", f"running {what}", "")
        if re.search(r"\bgit\s+commit\b", low):
            return ("commit", "committing", "")
        return ("shell", f"running {_program(cmd)}", "")
    if name in ("Read", "Grep", "Glob"):
        return ("read", "reading the code" if name != "Read" or not inp.get("file_path")
                else f"reading {_short_path(code, inp['file_path'])}", "")
    if name.startswith("mcp__codeloom__"):
        what = name[len("mcp__codeloom__"):]
        what = what[len("codeloom_"):] if what.startswith("codeloom_") else what
        return ("elixa", "asking Elixa: " + what.replace("_", " ")[:40], "")
    if name.startswith("mcp__"):
        return ("docs", "reading library docs", "")
    return ("other", "", "")


class Activity:
    """What the sub-session does now, from its stream events, and the notes about it (5c item 25 fix 1)."""

    def __init__(self, code: Path, prefix: str, sender=None, every: float = None, gap: float = None,
                 tick: float = 5.0, rows: list = None):
        self.code, self.prefix, self.sender = code, prefix, sender or send_note
        self.rows = list(rows or [])     # a slice session's rows: the prefix follows the row being built
        self.every = NOTE_EVERY if every is None else every
        self.gap = NOTE_GAP if gap is None else gap
        self.tick = min(tick, self.gap or tick)
        self.lock = threading.Lock()
        self.kind, self.words, self.since = "", "", time.monotonic()
        self.tests_written = set()
        self.last_sent, self.last_note, self.changed = time.monotonic(), "", False
        self.proc = None
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.done.set()
        self.thread.join(self.tick + 1)

    def event(self, ev: dict) -> None:
        if ev.get("type") != "assistant":
            return
        for part in (ev.get("message") or {}).get("content") or []:
            if not isinstance(part, dict) or part.get("type") != "tool_use":
                continue
            inp = part.get("input") if isinstance(part.get("input"), dict) else {}
            if (self.rows and str(part.get("name") or "").endswith("codeloom_board_update")
                    and inp.get("status") == "building" and inp.get("key") in self.rows):
                # a slice session moved on to its next row: the notes name that row (5e item 23)
                with self.lock:
                    i = self.rows.index(inp["key"]) + 1
                    self.prefix = f"{inp['key']} ({i} of {len(self.rows)})"
                    self.changed, self.since = True, time.monotonic()
            kind, words, path = describe(self.code, str(part.get("name") or ""), part.get("input") or {})
            if not words:
                continue
            with self.lock:
                if kind == "edit" and self.prefix == "blind tests" and "test" in Path(path).name.lower():
                    self.tests_written.add(path)
                    kind, words = "tests", (f"wrote {len(self.tests_written)} test file"
                                            f"{'' if len(self.tests_written) == 1 else 's'}")
                if kind != self.kind:
                    self.changed, self.since = True, time.monotonic()
                elif words != self.words and kind not in ("tests",):
                    self.since = time.monotonic()
                self.kind, self.words = kind, words

    def note(self) -> str:
        with self.lock:
            if not self.words:
                return ""
            mins = int((time.monotonic() - self.since) // 60)
            n = f"{self.prefix}: {self.words}" + (f" ({mins} min)" if mins >= 1 else "")
        return n if len(n) <= NOTE_MAX else n[:NOTE_MAX - 3] + "..."

    def _loop(self):
        while not self.done.wait(self.tick):
            self.maybe_send()

    def maybe_send(self) -> None:
        now = time.monotonic()
        n = self.note()
        if not n or n == self.last_note:
            return
        wait = self.gap if self.changed else self.every
        if now - self.last_sent < wait:
            return
        if self.proc is not None and getattr(self.proc, "poll", lambda: 0)() is None:
            return  # the last note is still on its way; never more than one at a time
        self.proc = self.sender(self.code, n)
        with self.lock:
            self.last_sent, self.last_note, self.changed = now, n, False


def run_streamed(cmd: list, code: Path, log: Path, activity: Activity) -> int:
    """Run the session with stream-json output; follow its events; write the log as plain `claude -p` would have
    (its final answer, plus stderr). A line that is not an event goes to the log as it came."""
    cmd = cmd + ["--output-format", "stream-json", "--verbose"]
    with open(log, "w") as out:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=out, stdin=subprocess.DEVNULL, cwd=code, text=True,
                             bufsize=1)
        activity.start()
        result = None
        try:
            for line in p.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    out.write(line)
                    out.flush()
                    continue
                if not isinstance(ev, dict):
                    continue
                if ev.get("type") == "result":
                    result = ev
                else:
                    try:
                        activity.event(ev)
                    except Exception:  # noqa: BLE001 - reporting never stops a row
                        pass
        finally:
            rc = p.wait()
            activity.stop()
        if result is not None:
            text = result.get("result")
            out.write((text if isinstance(text, str) and text else f"(no answer: {result.get('subtype')})") + "\n")
    return rc


# a large slice is a warning, never a refusal (5e item 24); the same limits as Elixa's codeloom/core/builder/slice_size.py
MAX_ROWS, MAX_CRITERIA = 12, 40
TO_BUILD = ("todo", "building")   # "building": a row an earlier, interrupted session started


def slice_rows(code: Path, sprint: str) -> list:
    """The sprint's rows a slice session builds, in board order: ready, and todo or building.

    code: the code folder. sprint: the sprint key. Reads the board.json that process_check.py start saved from Elixa.
    Returns the rows as the board gives them.
    """
    try:
        rows = json.loads((code / ".elixa" / "sprints" / sprint / "board.json").read_text()).get("rows") or []
    except (OSError, ValueError):
        raise SystemExit(f"no .elixa/sprints/{sprint}/board.json: run process_check.py start {sprint} first")
    return [r for r in rows if r.get("ready") and r.get("status") in TO_BUILD]


def fix_rows(code: Path, sprint: str, keys: str) -> list:
    """The sprint's rows a slicefix session fixes: the board rows named (comma separated), in board order."""
    want = {k.strip().upper() for k in keys.split(",") if k.strip()}
    try:
        rows = json.loads((code / ".elixa" / "sprints" / sprint / "board.json").read_text()).get("rows") or []
    except (OSError, ValueError):
        raise SystemExit(f"no .elixa/sprints/{sprint}/board.json: run process_check.py start {sprint} first")
    return [r for r in rows if r.get("key") in want]


def last_round(code: Path, sprint: str) -> int:
    """The number of the sprint's newest test round (0 when none ran)."""
    nums = [int(re.sub(r"\D", "", f.stem) or 0) for f in (code / ".elixa" / "sprints" / sprint).glob("round-*.json")]
    return max(nums or [0])


def size_warning(rows: list) -> str:
    """Return the large-slice warning for these rows, or "" when the slice is within the limits.

    rows: the board rows the session builds.
    """
    n, crit = len(rows), sum(len(r.get("criteria") or []) for r in rows)
    if n <= MAX_ROWS and crit <= MAX_CRITERIA:
        return ""
    return (f"large slice: {n} rows, {crit} criteria (over {MAX_ROWS} rows or {MAX_CRITERIA} criteria); one session "
            "may run long; rows it does not finish are built one by one after it")


def main(argv: list) -> int:
    # tidy: the blind tester fixes the static-analysis findings in its own tests; nobody else may edit them
    # (Bharath 2026-12-06: "The tester fixes its own", after Study Anchors SL-01 stopped on Ruff findings there)
    # review: the blind tester judges a test the builder says is wrong, from the requirement (Bharath 2026-12-06:
    # "Tester reviews its own", after Study Anchors SL-04 carried two rows on a test helper that edits nothing)
    base = 2 if argv[:1] in (["blind"], ["slice"], ["tidy"], ["review"], ["adopt"], ["stubs"], ["testlead"], ["causes"]) else 3
    fixed_len = ("blind", "slice", "tidy", "review", "adopt", "slicefix", "stubs", "causes")
    if not argv or argv[0] not in ("row", "fix", "blind", "tidy", "review", "adopt", "lead", "stubs", "testlead", "causes") or \
            len(argv) not in (base, base + (argv[0] not in fixed_len)):
        print(__doc__)
        return 2
    mode = argv[0]
    # testlead: the testers' lead, blind like them (plan | check); causes: the build's lead reads all failures together.
    # Both are started by functional-test/scripts/crew.py
    tester = mode in ("blind", "tidy", "review", "adopt", "testlead")  # the blind tester's sessions: no code, its commits recorded
    code = Path.cwd()
    rows = slice_rows(code, argv[1]) if mode == "slice" else fix_rows(code, argv[1], argv[2]) if mode == "slicefix" else []
    if mode in ("slice", "slicefix") and not rows:
        print(f"{mode} {argv[1]}: no row to {'build' if mode == 'slice' else 'fix'}")
        return 0
    warn = size_warning(rows) if mode == "slice" else ""
    if warn:
        print(f"WARNING {argv[1]}: {warn}")
    if stop_asked(code, warn or now_note(mode, argv[1].upper(), str(len(rows)) if mode in ("slice", "slicefix")
                                         else argv[3] if len(argv) > 3 else "")):
        print(f"{mode} {argv[1] if mode in ('blind', 'slice', 'tidy', 'review', 'adopt', 'stubs', 'testlead', 'causes') else argv[1].upper()}: not started; a person asked "
              "this run to stop in Elixa")
        return 3
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    key, sprint = ((None, argv[1]) if mode in ("blind", "slice", "tidy", "review", "adopt", "slicefix", "stubs", "testlead", "causes")
                   else (argv[1].upper(), argv[2]))
    to_review = []
    if mode == "review":
        import questioned as qmod
        to_review = qmod.write_for_review(code, sprint)
    if mode == "review" and not (code / ".elixa" / "sprints" / sprint / "questioned-tests.md").is_file():
        print(f"review {sprint}: no .elixa/sprints/{sprint}/questioned-tests.md: write the questioned tests first")
        return 2
    unrecorded = []
    if mode == "adopt":
        unrecorded = unaccounted_test_commits(code)
        if not unrecorded:
            print(f"adopt {sprint}: every test commit is accounted for; nothing to adopt")
            return 0
        (code / ".elixa" / "sprints" / sprint).mkdir(parents=True, exist_ok=True)
        (code / ".elixa" / "sprints" / sprint / "unrecorded-tests.json").write_text(json.dumps(unrecorded, indent=1) + "\n")
    prompt_file = SKILL / "prompts" / {"blind": "blind-tester.md", "tidy": "blind-tidy.md", "review": "blind-review.md",
                                       "adopt": "blind-adopt.md", "stubs": "stub-writer.md",
                                       "slice": "build-slice.md", "slicefix": "build-slice-fix.md",
                                       "lead": "lead-merge.md", "testlead": "test-lead.md", "causes": "failure-lead.md"}.get(mode, "build-row.md")
    prompt = prompt_file.read_text()
    todo = []
    if mode == "stubs":
        import stubs
        todo = [sid for sid, e in stubs.entries(profile).items() if stubs.needs_stub(e)
                and (stubs.file_problems(code, sid) or stubs.page_changed(code, profile, sid) or (code / ".elixa/stub-questions.md").is_file())]
        if not todo:
            print(f"stubs {sprint}: every service has its stand-in, and no page changed")
            return 0
        stubs.set_aside(code, todo)
        stubs.install(code)
        its_pages = stubs.pages(profile)
        prompt = prompt.replace("{SERVICES}", ", ".join(todo))
    listed = ", ".join(f"{r['key']} ({str(r.get('title') or '')[:60]})" for r in rows)
    for k, v in {"{KEY}": key or "", "{SPRINT}": sprint, "{PROJECT_ID}": profile.get("elixaProjectId", ""),
                 "{MODE}": mode, "{PLANNING}": profile.get("planningRoot", ""), "{SKILL_DIR}": str(SKILL),
                 "{ROWS}": listed, "{PHASE}": argv[2] if mode == "testlead" and len(argv) > 2 else "plan", "{ROUND}": str(last_round(code, sprint))}.items():
        prompt = prompt.replace(k, v)
    group = os.environ.get("TEST_GROUP") if mode == "blind" else None
    if group:
        # one tester of several (crew.py): its rows only; the script merges, records and guards its commits
        prompt += (f"\n\n**You are one of several testers working at the same time.** Your group is `{group}` in "
                   f"`.elixa/sprints/{sprint}/test-plan.json`: write tests for its `rows` and its `journeys` only, and follow its `shared` "
                   f"text. Use the helpers in `tests/support/` as they are; one you need besides goes into `tests/support/{group}.ts`. Write "
                   f"your expected results into `.elixa/sprints/{sprint}/expected/{group}.json`, not expected.json, and commit that file "
                   f"instead. Change no other file.\n")
    lean, mcp_file = lean_args(code)
    model = profile.get("leadModel", "opus") if mode in ("lead", "testlead", "causes") else profile.get("rowModel", "sonnet")
    cmd = ["claude", "-p", prompt, "--model", model, "--allowedTools", ALLOWED] + lean
    if profile.get("planningRoot") and Path(profile["planningRoot"]).is_dir():
        # the planning documents (requirements, designs, the standards pack) are every session's to read, the blind
        # tester's included (blind-tester.md step 1 reads the pack's architecture.md and DESIGN.md)
        cmd += ["--add-dir", profile["planningRoot"]]
    settings = {}
    if tester:
        deny = []
        for d in profile.get("sourceDirs") or []:
            deny += [f"Read(./{d}/**)", f"Grep(./{d}/**)", f"Glob(./{d}/**)"]
        if group:       # a worktree lies inside the code folder: the folder's own code is closed to it too
            main_root = str(Path(_git(code, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent).rstrip("/")
            deny += [f"{t}(/{main_root}/{d}/**)" for d in profile.get("sourceDirs") or [] for t in ("Read", "Grep", "Glob")]
        # an increment: the earlier rows' tests and the existing key flows are not the tester's to change (the blind
        # scope, scripts/increment.py); anchored by absolute path like protected_denies, so a `cd` cannot move them
        import increment
        root = str(code.resolve()).rstrip("/")
        deny += [f"Edit(/{root}/{f})" for f in increment.out_of_scope_files(code)]
        settings["permissions"] = {"deny": deny}
    elif mode == "stubs":
        # the app's code is closed to it, and so is every file but the descriptions (the two sides are made apart)
        dirs = profile.get("sourceDirs") or []
        settings["permissions"] = {"deny": [f"{t}(./{d}/**)" for d in dirs for t in ("Read", "Grep", "Glob", "Edit")]
                                   + [p for p in protected_denies(code) if "/stubs/**" not in p]
                                   + [f"Edit(/{str(code.resolve()).rstrip('/')}/stubs/{f.name})" for f in stubs.KIT.iterdir()]}
    elif mode in ("lead", "causes"):
        # the lead judges and writes its decision; it changes no code and no test
        settings["permissions"] = {"deny": protected_denies(code)}
    else:
        # the blind tester's tests, expected results and record of its commits are not the row's to change (5c item
        # 19). `Edit(...)` covers Edit, Write and NotebookEdit; a `Write(path)` rule never matches (Claude Code
        # permissions docs), and the path is absolute (`//...`): in a --settings file `/path` would mean the temp
        # file's own folder
        settings["permissions"] = {"deny": protected_denies(code)}
        state = code / ".elixa" / "row.json"
        started = datetime.now().timestamp()
        # the commit the row starts from and the planning folder: the Stop hook runs the standards gate on what the
        # row changed since then (standards design section 4.3 rule 4)
        base = subprocess.run(["git", "-C", str(code), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        gate = {"base": base or None, "planning": profile.get("planningRoot", "")}
        if mode in ("slice", "slicefix"):
            # every row of the slice, with its criteria count, so the Stop hook asks for each row's outcome
            state.write_text(json.dumps({"keys": [r["key"] for r in rows], "sprint": sprint, "mode": "slice",
                                         "criteria": {r["key"]: len(r.get("criteria") or []) for r in rows},
                                         "started": started, **gate}) + "\n")
        else:
            # the row's criteria count, from the sprint's saved board, so the Stop hook can ask for one as-built entry
            # per criterion (5c item 18); unknown (no board.json) leaves the count out and the hook asks for one
            try:
                board = json.loads((code / ".elixa" / "sprints" / sprint / "board.json").read_text()).get("rows") or []
                criteria = next((len(r.get("criteria") or []) for r in board if r.get("key") == key), None)
            except (OSError, ValueError):
                criteria = None
            state.write_text(json.dumps({"key": key, "sprint": sprint, "mode": mode, "criteria": criteria,
                                         "started": started, **gate}) + "\n")
        settings["hooks"] = {"Stop": [{"hooks": [{"type": "command",
                                                  "command": f"python3 {SKILL / 'hooks' / 'row_guard.py'}"}]}]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(settings, fh)
    cmd += ["--settings", fh.name]
    who = sprint if mode in ("slice", "slicefix") else key or mode
    log = code / ".elixa" / "sprints" / sprint / "sessions" / f"{mode}-{who}-{datetime.now():%H%M%S}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    if tester and not group:
        import proof
        proof.install(code, commit=True)        # the test helper, in place before the tester starts
    head_before, started_at = _git(code, "rev-parse", "HEAD"), datetime.now()
    prefix = "blind tests" if tester else "stand-ins" if mode == "stubs" else sprint if mode in ("slice", "slicefix") else key
    rc = run_streamed(cmd, code, log, Activity(code, prefix, rows=[r["key"] for r in rows]))
    Path(fh.name).unlink(missing_ok=True)
    mcp_file.unlink(missing_ok=True)
    if mode == "stubs":
        stubs.install(code)                     # the program is the builder's, whatever the session did to it
        here = [f for f in (code / "stubs" / f"{sid}.json" for sid in todo) if f.is_file()]
        if rc == 0:
            stubs.record(code, its_pages, here, str(log.relative_to(code)))
            (code / ".elixa/stub-questions.md").unlink(missing_ok=True)
            subprocess.run(["git", "add", "stubs", ".elixa/stubs.json"], cwd=code, capture_output=True)
            subprocess.run(["git", "commit", "-qm", f"{sprint}: the stand-ins' record", "--", "stubs", ".elixa/stubs.json"], cwd=code, capture_output=True)
        else:
            print(f"stubs {sprint}: the session did not end well, so nothing it wrote counts; run it again")
        for sid in todo if rc == 0 else ():
            r = stubs.recorded(code, sid)
            print(f"stubs {sid}: " + (f"{r['answers']} answers, {r['guesses']} guessed" if r else "NOT WRITTEN"))
            for p in stubs.file_problems(code, sid):
                print(f"  - {p}")
        rc = rc or int(any(stubs.file_problems(code, sid) for sid in todo))
    if tester and not group:
        made = record_blind(code, sprint, head_before, started_at, log, reviewed=to_review if mode == "review" else None)
        print(f"{mode} {sprint}: {len(made)} commit(s) recorded in .elixa/sprints/{sprint}/blind.json")
        if mode not in ("blind", "testlead") or scope_file(code, sprint):
            # the first writing adds tests; every later change is guarded, and in an increment the first writing too
            # (it may not touch the earlier rows' tests)
            guard_session(code, sprint, mode, made)
        if mode == "adopt":
            adopt_verdicts(code, sprint, unrecorded)
    if mode in ("slice", "slicefix"):
        left = [r["key"] for r in rows if not _outcome_written(code, r["key"], started_at)]
        what = "build each with run_session.py row" if mode == "slice" else "fix each with run_session.py fix"
        print(f"{mode} {sprint}: {len(rows) - len(left)} of {len(rows)} rows recorded"
              + (f"; not recorded: {', '.join(left)} ({what})" if left else ""))
    tail = log.read_text().strip().splitlines()[-5:]
    print(f"{mode} {key or sprint}: exit {rc}; log {log}")
    print("\n".join(tail))
    return rc


def _outcome_written(code: Path, key: str, since: datetime) -> bool:
    """Return True when the row's outcome file was written during this session.

    code: the code folder. key: the row. since: when the session started.
    """
    f = code / ".elixa" / "rows" / f"{key}.json"
    return f.is_file() and f.stat().st_mtime >= since.timestamp()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
