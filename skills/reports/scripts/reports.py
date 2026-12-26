#!/usr/bin/env python3
"""The three reports at the end of a build, written by a script from the records of the test runs: does the app do
what was asked (functional tests), how much of the code is tested (coverage), does it hold known weaknesses
(Elixa docs/elixa/THREE-REPORTS-DESIGN-2026-12-26.md).

    python3 reports.py [functional|coverage|vulnerability|all]   write docs/reports/{functional-test,code-coverage,vulnerability}-report.html
                                       and docs/reports/reports.json (the counts the end review copies)
    python3 reports.py fixes           docs/reports/fix-list.html: the causes, the fixes and what came of them, for the team (also part of "all")
    python3 reports.py results         only the result for Elixa's Full test step (.elixa/results/: results.json and the pictures of
                                       what failed); the test scripts do this after every test
    python3 reports.py --pdf           also a PDF of each, made from the same page
    python3 reports.py --title "CRM"   the app's name on the first page (default: builder.json "title", else the folder)

Run from the code folder. Every number is counted here, none is written by an AI: on 15 Dec 2026 an end review
reported 34 tests stopped at sign-in where the log holds 17 (each failure prints the line twice).

What counts. The newest full test (a round of scope "full", "confirm" or a full run) gives every test's result; a later round that
reran only the failures replaces those. A test that stops anywhere, also at sign-in, failed. A requirement is
  met          every check passed
  partly met   some checks passed and at least one failed
  not met      no check passed and at least one failed
  not proven   nothing failed, but at least one check did not run (its reason is written beside it)
A check replaced by an approved change does not count. A result from before the last change to the app is marked.
Exit 0 written, 2 nothing to report on. Standard library only; --pdf uses the Playwright the screen check uses.
"""
from __future__ import annotations

import base64
import html
import json
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

OUT = Path("docs") / "reports"
RESULTS = Path(".elixa") / "results"
SPRINTS = Path(".elixa") / "sprints"
FILES = {"functional": "functional-test-report", "coverage": "code-coverage-report", "vulnerability": "vulnerability-report", "fixes": "fix-list"}
ROW = re.compile(r"^([A-Z]{2,3}-\d{1,4})\b")
CRITERION = re.compile(r"\bAC-(\d+)\b")
TAGS = re.compile(r"\s*@needs-[\w-]+")
FULL = ("full", "confirm")
# one line of Playwright's list: "  ✘  12 [chromium] › acceptance/BUILD/DR-1.spec.ts:3:1 › DR-1 › AC-1 title (1.2s)"
LISTED = re.compile(r"^\s+([✓✘✗x-]|ok)\s+\d+\s+(?:\[[^\]]*\] › )?(\S+?):\d+:\d+ › (.+?)(?: \([\d.]+(?:ms|s|m|h)\))?\s*$")
FAILED = re.compile(r"^  \d+\) (?:\[[^\]]*\] › )?(\S+?):\d+:\d+ › (.+?)(?: ─+)?\s*$", re.M)


def e(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def load(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def git(code: Path, *a: str) -> str:
    r = subprocess.run(["git", *a], cwd=code, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def day(at: Any) -> str:
    try:
        d = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        return f"{d.day} {d:%B %Y}"
    except ValueError:
        return str(at or "")


# -------------------------------------------------------------------------------------------- the test results

class Age:
    """Whether the app changed after a commit: commits that touch the app's own folders (builder.json sourceDirs)."""

    def __init__(self, code: Path, profile: dict):
        self.code, self.known = code, {}
        dirs = [d for d in profile.get("sourceDirs") or [] if (code / d).exists()]
        self.paths = dirs or [".", ":(exclude)tests", ":(exclude)docs", ":(exclude).elixa"]

    def older(self, commit: Optional[str]) -> Optional[bool]:
        """True when the app changed since, False when not, None when the commit is not known."""
        if not commit or not git(self.code, "cat-file", "-t", commit):
            return None
        if commit not in self.known:
            self.known[commit] = bool(git(self.code, "log", "-1", "--format=%h", f"{commit}..HEAD", "--", *self.paths))
        return self.known[commit]


def runs(code: Path) -> List[dict]:
    """Every test round and full run that reached its tests, oldest first: {label, at, full, commit, suites, ...}."""
    out = []
    for p in (code / SPRINTS).glob("*/*.json"):
        m = re.match(r"(round|full-run)-\d+$", p.stem)
        d = load(p) if m else None
        if not isinstance(d, dict) or d.get("blocker"):
            continue
        is_round = m.group(1) == "round"
        suites = [(r.get("kind") or r.get("name"), r) for r in d.get("results" if is_round else "suites") or []]
        if not is_round:
            suites = [("regression" if k == "regression" else "acceptance", {**r, "folder": r.get("name")}) for k, r in suites
                      if not str(k).startswith(("refresh", "start before ")) and k not in ("start", "services")]
        suites = [(k, r) for k, r in suites if k in ("acceptance", "regression") and r.get("status") in ("pass", "fail")]
        if suites:
            out.append({"label": p.stem, "sprint": p.parent.name, "dir": p.parent, "at": str(d.get("at") or ""), "record": d,
                        "full": not d.get("only") if not is_round else (d.get("scope") or "full") in FULL, "commit": d.get("commit"), "suites": suites})
    return sorted(out, key=lambda r: r["at"])


def key_of(file: str, title: str) -> Tuple[str, str]:
    return Path(file).name, title.split(" › ")[-1].strip()


def tests_of(run: dict) -> Dict[tuple, dict]:
    """One run's tests, by (file name, title). The proof the helper kept wins; a test without it (an older test, or
    another test tool's) is read from the runner's own list, so none is left out."""
    got: Dict[tuple, dict] = {}
    for kind, r in run["suites"]:
        base = {"kind": kind, "run": run["label"], "at": run["at"], "commit": run["commit"], "checks": None, "pictures": []}
        log = Path(r.get("log") or "")
        if not log.is_file():               # the folder was moved or copied: the log is beside its record
            log = run["dir"] / "evidence" / log.name
        text = log.read_text(errors="replace") if log.is_file() else str(r.get("tail") or "")
        for line in text.splitlines():
            m = LISTED.match(line)
            if m:
                got[key_of(m[2], m[3])] = {**base, "file": m[2], "title": m[3].split(" › ")[-1].strip(), "path": m[3],
                                           "status": "passed" if m[1] in "✓ok" else "skipped" if m[1] == "-" else "failed"}
        blocks = list(FAILED.finditer(text))
        for i, m in enumerate(blocks):
            t = got.get(key_of(m[1], m[2])) or next((v for k, v in got.items() if k[0] == Path(m[1]).name
                                                     and k[1].startswith(key_of(m[1], m[2])[1][:60])), None)
            if t is not None and "error" not in t:
                t["error"] = text[m.end():blocks[i + 1].start() if i + 1 < len(blocks) else m.end() + 3000][:3000].strip()
        root = run["dir"] / "evidence" / "proof" / run["label"] / re.sub(r"[^A-Za-z0-9_.-]", "_", r.get("folder") or kind)
        for p in sorted(root.glob("*/proof.json")):
            d = load(p)
            if not isinstance(d, dict):
                continue
            ok = d.get("status") == d.get("expectedStatus")
            got[key_of(d["file"], d["title"])] = {
                **base, "file": d["file"], "title": d["title"], "path": " › ".join(d.get("titlePath") or [d["title"]]),
                "status": "skipped" if d.get("status") == "skipped" else "passed" if ok else "failed",
                "error": "\n".join(d.get("errors") or []), "checks": d.get("checks") or [],
                "pictures": [{**x, "path": p.parent / x["file"]} for x in d.get("pictures") or []]}
    return got


def still_there(code: Path, t: dict, texts: dict) -> bool:
    """False when the test's file no longer holds its title: it was renamed or removed after this result."""
    name = Path(t["file"]).name
    if name not in texts:
        found = [p for p in (code / "tests").rglob(name) if "node_modules" not in p.parts]
        texts[name] = "\n".join(p.read_text(errors="replace") for p in found) if found else None
    s = texts[name]
    return s is not None and ("${" in s or t["title"] in s.replace("\\'", "'").replace('\\"', '"').replace("\\`", "`"))


def newest_results(code: Path, all_runs: Optional[List[dict]] = None) -> Tuple[List[dict], List[dict]]:
    """(each test's newest result, the runs it was taken from). all_runs: only these, for the result as it stood earlier."""
    all_runs = runs(code) if all_runs is None else all_runs
    start = max((i for i, r in enumerate(all_runs) if r["full"]), default=0)
    used, got = all_runs[start:], {}
    for r in used:
        got.update(tests_of(r))
    texts: dict = {}
    return [t for t in got.values() if still_there(code, t, texts)], used


# ------------------------------------------------------------------------------------------------ requirements

def boards(code: Path) -> Tuple[List[dict], List[dict]]:
    """(every requirement row, newest copy; the retired tests) of the boards Elixa sent."""
    rows, retired = {}, []
    for p in sorted((code / SPRINTS).glob("*/board.json"), key=lambda p: p.stat().st_mtime):
        d = load(p, {}) or {}
        for r in d.get("rows") or []:
            if r.get("key") and r.get("criteria"):
                rows[r["key"]] = r
        retired = d.get("retired_tests") or retired
    return sorted(rows.values(), key=lambda r: r["key"]), retired


def area_of(row: dict) -> str:
    """The part of the app a requirement belongs to: its story document's name ("SD-EP-04-administration.md")."""
    m = re.search(r"SD-[A-Z]+-\d+-([\w-]+)\.md", str((row.get("refs") or {}).get("design") or ""))
    return m.group(1).replace("-", " ").capitalize() if m else "Requirements"


REASON = {"production": "needs the real production setup", "real-ai": "needs a real AI model"}


def judge(code: Path, all_runs: Optional[List[dict]] = None) -> dict:
    """Every requirement with its checks, its tests and its result, and the tests that name no requirement."""
    tests, used = newest_results(code, all_runs)
    rows, retired = boards(code)
    last = used[-1]["record"] if used else {}
    gone = {(t.get("story"), t.get("criterion")): t.get("retired_by") for t in retired}
    parked = {**{k: "set aside by an earlier build" for k in last.get("parked_before") or []},
              **{k: f"parked: {v}" for k, v in (last.get("parked_tests") or {}).items()}}
    by: Dict[tuple, List[dict]] = defaultdict(list)
    loose = []
    keys = {r["key"]: len(r["criteria"]) for r in rows}
    for t in tests:
        k, c = ROW.match(Path(t["file"]).name), CRITERION.search(t["path"])
        if t["kind"] == "regression":
            continue
        if k and c and 0 < int(c[1]) <= keys.get(k[1], 0):
            by[(k[1], int(c[1]))].append(t)
        else:
            loose.append(t)
    for n in last.get("needs") or []:
        f, _, title = str(n.get("test") or "").partition("::")
        k, c = ROW.match(Path(f).name), CRITERION.search(title)
        if k and c:
            by[(k[1], int(c[1]))].append({"title": title, "status": "not run", "why": REASON.get(n.get("needs"), "needs " + str(n.get("needs")))})
    out = []
    for r in rows:
        checks = []
        for i, text in enumerate(r["criteria"], 1):
            replaced = gone.get((r["key"], f"AC-{i}"))
            mine = by.get((r["key"], i)) or [{"title": "", "status": "not run", "why": parked.get(f"{r['key']} AC-{i}") or parked.get(r["key"], "no test was run for this")}]
            checks.append({"n": i, "text": re.sub(r"^\(assumed\)\s*", "", str(text)), "replaced": replaced,
                           "tests": [] if replaced else sorted(mine, key=lambda t: t["title"])})
        state = [t["status"] for c in checks for t in c["tests"]]
        result = ("not run" if not state else
                  ("partly" if "passed" in state else "not met") if "failed" in state else
                  "met" if all(s == "passed" for s in state) else "not proven")
        out.append({"key": r["key"], "title": r.get("title"), "area": area_of(r), "checks": checks,
                    "result": "replaced" if result == "not run" else result})
    return {"requirements": out, "tests": tests, "loose": loose, "used": used, "last": last,
            "flows": sorted((t for t in tests if t["kind"] == "regression"), key=lambda t: t["title"])}


# --------------------------------------------------------------------------------------------------- the pages

CSS = """:root{--bg:#f5f6f3;--card:#fff;--ink:#1b211a;--muted:#5a6355;--rule:#dde1d8;--accent:#3f5f33;--soft:#e8efe3;--ok:#2f6b2a;--okb:#e3f1e0;--part:#7a5200;--partb:#fbf0d4;--bad:#a3261b;--badb:#fbe6e3;--no:#4a5568;--nob:#e9edf2}
*{box-sizing:border-box}body{background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"Segoe UI","Helvetica Neue",Arial,sans-serif;margin:0}.wrap{max-width:1000px;margin:0 auto;padding:0 16px}a{color:var(--accent)}
header{background:var(--card);border-bottom:1px solid var(--rule);padding:26px 0 16px}.app{color:var(--muted)}h1{font-size:1.9rem;line-height:1.25;margin:.1rem 0 .5rem}h2{font-size:1.35rem;margin:2.2rem 0 .5rem;padding-top:.6rem;border-top:1px solid var(--rule)}h3{font-size:1.05rem;margin:0}
.meta{display:flex;flex-wrap:wrap;gap:4px 22px;color:var(--muted);font-size:.9rem;margin-bottom:.8rem}.meta b{color:var(--ink)}p{max-width:76ch;margin:0 0 .8rem}.note{color:var(--muted);font-size:.86rem}.warn{background:var(--partb);color:var(--part);border-left:3px solid var(--part);padding:8px 12px;max-width:none}
.tw{overflow-x:auto;border:1px solid var(--rule);border-radius:6px;background:var(--card);margin:.5rem 0 1rem}table{border-collapse:collapse;width:100%;font-size:.88rem}th,td{text-align:left;vertical-align:top;padding:7px 10px;border-bottom:1px solid var(--rule);overflow-wrap:anywhere}th{font-size:.78rem;color:var(--muted);background:var(--bg);overflow-wrap:normal}tr:last-child td{border-bottom:0}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;padding:1px 10px;border-radius:99px;font-size:.8rem;font-weight:600;white-space:nowrap;border:1px solid currentColor}.ok{color:var(--ok);background:var(--okb)}.part{color:var(--part);background:var(--partb)}.bad{color:var(--bad);background:var(--badb)}.no{color:var(--no);background:var(--nob)}
article{background:var(--card);border:1px solid var(--rule);border-radius:8px;padding:16px 18px 10px;margin:1rem 0}.head{display:flex;gap:12px;justify-content:space-between;align-items:flex-start;margin-bottom:.6rem}.key{color:var(--accent);margin-right:8px}.asked{border-top:1px solid var(--rule);padding:12px 0 2px}.asked>p{margin-bottom:.5rem}
.test{display:flex;gap:10px;align-items:baseline;margin:.3rem 0;font-size:.92rem}.why{color:var(--bad);margin:.2rem 0 .5rem}details{margin:.2rem 0 .8rem}summary{cursor:pointer;color:var(--muted);font-size:.88rem}.shots{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px;margin:.5rem 0 1rem}figure{margin:0;break-inside:avoid}figure img{display:block;width:100%;max-height:520px;object-fit:contain;object-position:top left;background:var(--bg);border:1px solid var(--rule);border-radius:4px}figcaption{color:var(--muted);font-size:.83rem;margin-top:3px}.shots figure:only-child{max-width:640px}
.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:.6rem 0;max-width:640px}.pick button{font:inherit;font-size:.86rem;border:1px solid var(--rule);background:var(--card);color:var(--ink);border-radius:4px;padding:4px 12px;margin:0 6px 6px 0;cursor:pointer}.pick button[aria-pressed=true]{background:var(--soft);border-color:var(--accent)}button:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
footer{border-top:1px solid var(--rule);color:var(--muted);font-size:.86rem;padding:16px 0 30px;margin-top:30px}@media(max-width:640px){.head{flex-direction:column}h1{font-size:1.5rem}}@media print{.pick{display:none}body{background:#fff;font-size:12px}h2{break-after:avoid}.head{break-after:avoid}tr{break-inside:avoid}figure img{max-height:300px}article{border-color:#bbb}}"""


def page(app: str, title: str, meta: list, intro: str, body: str) -> str:
    m = "".join(f"<span>{e(k)} <b>{e(v)}</b></span>" for k, v in meta if v not in (None, ""))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}: {e(app)}</title><style>{CSS}</style></head><body><header><div class="wrap"><div class="app">{e(app)}</div>'
            f'<h1>{e(title)}</h1><div class="meta">{m}</div><p>{intro}</p></div></header><main class="wrap">{body}</main>'
            f'<footer><div class="wrap">Written by Elixa\'s report script from the records of the test runs on {day(datetime.now().isoformat())}. '
            f'Every number is counted by the script.</div></footer></body></html>\n')


def table(heads: list, rows: list) -> str:
    """heads: names, a leading "#" makes a number column; rows: lists of ready HTML."""
    cls = [' class="n"' if h.startswith("#") else "" for h in heads]
    return ('<div class="tw"><table><thead><tr>' + "".join(f"<th{c}>{e(h.lstrip('#'))}</th>" for h, c in zip(heads, cls)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td{c}>{v}</td>" for v, c in zip(r, cls)) + "</tr>" for r in rows) + "</tbody></table></div>")


def pill(cls: str, word: str) -> str:
    return f'<span class="pill {cls}">{e(word)}</span>'


RESULT = {"met": ("ok", "Met", "#2f6b2a"), "partly": ("part", "Partly met", "#c98a00"), "not met": ("bad", "Not met", "#a3261b"),
          "not proven": ("no", "Not proven", "#8a96a5"), "replaced": ("no", "Replaced", "#c9cfd6")}
STATUS = {"passed": ("ok", "Passed"), "failed": ("bad", "Failed"), "not run": ("no", "Not run"), "skipped": ("no", "Not run")}
UUIDS = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{22}")


SECRETS = ((re.compile(r"eyJ[\w-]+(?:\.[\w-]*){0,2}"), "[token]"), (re.compile(r"(bearer\s+)[\w.~+/=-]+", re.I), r"\1[token]"),
           (re.compile(r'("[^"]*(?:password|secret|token|api_?key)[^"]*"\s*:\s*)"[^"]*"?', re.I), r'\1"[hidden]"'),
           (re.compile(r"(?:/Users|/home)/[^\s/]+(?:/[^\s\"',)]*)*/"), ""))        # a folder of this computer: only the file's name is kept
DATA = re.compile(r'[{\[]\s*["{\[]')                      # where the raw answer of a server starts inside a text
CODES = {"200": "accepted", "201": "created", "202": "accepted", "204": "done", "400": "not accepted", "401": "not signed in", "403": "refused",
         "404": "not found", "409": "conflict", "412": "out of date", "422": "not accepted", "429": "too many requests", "500": "the app broke",
         "502": "a service did not answer", "503": "not available"}
OWN_FAULT = re.compile(r"^\s*(?:Error:\s*)?((?:Type|Reference|Syntax|Range)Error: .+)$", re.M)


def hide(v: Any) -> str:
    """Text without sign-in tokens and other secrets: the report goes to a customer (also for records of an older helper)."""
    s = "" if v is None else str(v)
    for pat, put in SECRETS:
        s = pat.sub(put, s)
    return s


def said(what: Any) -> Tuple[str, bool]:
    """(what a check looked at, in words; whether it has words at all). A raw server answer becomes its own message or nothing."""
    s = re.sub(r"\s+", " ", hide(what)).strip()
    m = DATA.search(s)
    if m:
        lead, body = s[:m.start()].strip(" :"), s[m.start():]
        title = re.search(r'"(?:title|message|error)"\s*:\s*"([^"]+)', body)
        s = ": ".join(x for x in (lead, f'the app answered "{title[1]}"' if title else "") if x)
    s = re.sub(r"getByRole\('(\w+)', \{ name: ['/](.+?)['/]i?(?:, exact: \w+)? \}\)", r'\1 "\2"', s)
    s = re.sub(r"getBy(?:Text|Label|Placeholder|TestId)\(['/](.+?)['/]i?(?:, \{.*?\})?\)", r'"\1"', s).replace(".first()", "")
    s = re.sub(r"\\[bBdDsSwW][+*]?|\\(?=\W)|\^|\$$", "", s) if "\\" in s or "^" in s else s      # a pattern's own signs mean nothing to a reader
    return s[:240], bool(s)


def shown(v: Any) -> str:
    """An expected or seen value for a reader: a status code with its meaning, a list as its size, raw data as such."""
    s = re.sub(r"\s+", " ", hide(v)).strip()
    s = s[1:-1] if len(s) > 2 and s[0] == s[-1] == '"' else s
    ids = UUIDS.findall(s)
    if len(ids) > 1:
        return f"{len(ids)} records"
    if len(ids) == 1 and len(s) < 60:
        return UUIDS.sub("the record", s)
    if s in ("[]", "{}", "null", "undefined", '""'):
        return "nothing"
    if s in CODES:
        return f"{s} ({CODES[s]})"
    return "a record" if re.match(r'\{\s*"', s) else {"true": "yes", "false": "no"}.get(s, s[:200])


def plain_error(err: str) -> str:
    """Why a test failed, in one line, from its message: what was expected and seen, or where it stopped."""
    err = hide(re.sub(r"\x1b\[[\d;]*m", "", err or ""))
    own = OWN_FAULT.search(err)
    if own:
        return f"The test itself stopped before it could check this ({own[1].strip()[:160]}). Look at the test first: this says nothing sure about the app."
    want, got = (re.search(rf"^\s*{w}[^:\n]*:\s+(.+)$", err, re.M) for w in ("Expected", "Received"))
    if re.search(r"browserType\.launch: Executable doesn't exist", err):
        return "Stopped: the test computer does not have this browser. It says nothing about the app."
    if want and got:
        if len(UUIDS.findall(got[1])) > 1:
            return f"The expected record was not among the {len(UUIDS.findall(got[1]))} returned"
        return f"Expected {shown(want[1])[:160]}, saw {shown(got[1])[:160]}"
    wait = re.search(r"waiting for (.+)", err)
    if wait:
        return f"Stopped: the app did not show {said(wait[1])[0][:160]}"
    lines = [l.strip() for l in err.splitlines() if l.strip()]
    return re.sub(r"^Error:\s*", "", next((l for l in lines if l.startswith("Error:")), lines[0] if lines else "No message was kept"))[:240]


def check_table(checks: List[dict]) -> str:
    return table(["What was checked", "Expected", "Seen", "Result"],
                 [[e(said(c.get("what"))[0] or "The answer of the app"), e(shown(c.get("expected"))), e(shown(c.get("seen"))),
                   pill("ok", "Agrees") if c["ok"] else pill("bad", "Differs")] for c in checks])


def test_html(t: dict, asked: str, age: Age) -> str:
    cls, word = STATUS[t["status"]]
    name = TAGS.sub("", CRITERION.sub("", t["title"], 1)).strip(" :›-") or asked
    side = f' <span class="note">({e(t["why"])})</span>' if t.get("why") else ""
    if t.get("run") and age.older(t["commit"]):
        side += ' <span class="note">(tested before the last change to the app)</span>'
    s = f'<div class="test">{pill(cls, word)}<span>{e(name)}{side}</span></div>'
    if t.get("checks"):
        # what differs comes first and open; what agreed is evidence, folded; steps without words only prepared the data and are counted
        bad = [c for c in t["checks"] if not c["ok"]]
        good = [c for c in t["checks"] if c["ok"]]
        told = [c for c in good if said(c.get("what"))[1]]
        steps = len(good) - len(told)
        if t["status"] == "failed":
            s += f'<p class="why">{e(plain_error(t.get("error") or ""))}</p>' + (check_table(bad) if bad else "")
        elif bad:
            s += check_table(bad)
        prep = f"{steps} step{'s' * (steps != 1)} that prepared the data went as expected" if steps else ""
        if t["status"] == "failed" and told:
            s += f'<details><summary>What agreed before it: {len(told)} check{"s" * (len(told) != 1)}</summary>{check_table(told)}</details>'
        elif told:
            s += check_table(told)
        s += f'<p class="note">{prep}.</p>' if prep else ""
    elif t["status"] == "failed":
        s += f'<p class="why">{e(plain_error(t.get("error") or ""))}</p>'
    if t.get("checks") is None and t["status"] in ("passed", "failed"):
        s += '<p class="note">Values not recorded for this test.</p>'
    if t.get("pictures"):
        shots = ""
        for x in t["pictures"]:
            try:
                data = base64.b64encode(Path(x["path"]).read_bytes()).decode()
            except OSError:
                continue
            shots += f'<figure><img alt="{e(x["caption"])}" src="data:image/jpeg;base64,{data}"><figcaption>{e(x["caption"])}</figcaption></figure>'
        s += f'<div class="shots">{shots}</div>' if shots else ""
    return s


def checks_beside(code: Path, used: list) -> str:
    """The screen comparison and the accessibility check of the newest round that ran them."""
    rows = []
    for name, find in (("Screens like the prototype", lambda r: load(r["dir"] / "screens" / f"r{r['label'].split('-')[-1]}-results.json")),
                       ("Accessibility of the screens", lambda r: (load(r["dir"] / f"a11y-{r['label'].split('-')[-1]}.json") or {}).get("screens"))):
        for r in reversed(used):
            got = find(r) if r["label"].startswith("round-") else None
            if got:
                bad = [str(x.get("screen") or x.get("name")) for x in got if not x.get("ok")]
                rows.append([name, f"{len(got) - len(bad)} of {len(got)} pass", e(", ".join(bad)) or "none"])
                break
    return "<h2>Checks of every screen</h2>" + table(["Check", "Result", "Not passing"], rows) if rows else ""


def stand_ins(profile: dict, record: dict) -> List[str]:
    """The outside services this test ran without: a stand-in answered for them, so a failure there may not be the app's."""
    s = profile.get("services") or {}
    out = [str(v.get("name") or k) for k, v in s.items() if isinstance(v, dict) and v.get("stub")] if isinstance(s, dict) else \
        [str(v.get("name")) for v in s if isinstance(v, dict) and v.get("kind") == "gate" and v.get("status") != "connected"]
    if record.get("real_ai") is False:
        out.append("the AI model")
    return sorted(set(out))


def services_table(code: Path, profile: dict) -> str:
    """The outside services the app uses, and whether the newest test used the real one."""
    all_runs = runs(code)
    fake = stand_ins(profile, all_runs[-1]["record"] if all_runs else {})
    sv = profile.get("services") or []
    items = [{**v, "name": v.get("name") or k} for k, v in sv.items() if isinstance(v, dict)] if isinstance(sv, dict) else [v for v in sv if isinstance(v, dict)]
    ai_off = "the AI model" in fake
    return table(["Service", "In the newest test"], [[e(v["name"]), pill("no", "A stand-in") if v["name"] in fake or (ai_off and v.get("kind") == "enabler")
                                                     else pill("ok", "The real service")] for v in items if v.get("name")]) if items and all_runs else ""


def functional(code: Path, profile: dict, app: str) -> Tuple[Optional[str], dict]:
    j, age = judge(code), Age(code, profile)
    reqs, tests = j["requirements"], j["tests"]
    if not reqs or not tests:
        return None, {"ok": None, "summary": "no test round with requirements to report on"}
    count = Counter(r["result"] for r in reqs)
    ran = Counter(t["status"] for t in tests if t["kind"] == "acceptance")
    old = [age.older(t["commit"]) for t in tests if t["status"] == "passed"]
    n_old, unknown = sum(o is True for o in old), sum(o is None for o in old)
    words = ", ".join(f"{count[k]} {RESULT[k][1].lower()}" for k in RESULT if count[k])
    b = f"<h2>Summary</h2><p>{len(reqs)} requirements: <b>{words}</b>.</p>"
    b += '<div class="bar" aria-hidden="true">' + "".join(f'<i style="flex:{count[k]};background:{RESULT[k][2]}"></i>' for k in RESULT if count[k]) + "</div>"
    if n_old:
        b += f'<p class="warn"><b>{n_old} passed tests ran before the last change to the app.</b> They are marked below. A new full test run brings them up to date.</p>'
    if unknown:
        b += f'<p class="warn">For {unknown} passed tests it is not known which version of the code they ran on.</p>'
    mean = [("met", "Every check passed."), ("partly", "Some checks passed and at least one failed."), ("not met", "No check passed and at least one failed."),
            ("not proven", "Nothing failed, but at least one check did not run. It is not counted as met."), ("replaced", "An approved change replaced every check.")]
    b += table(["Result", "What it means"], [[pill(*RESULT[k][:2]), t] for k, t in mean if k != "replaced" or count[k]])
    areas: Dict[str, list] = defaultdict(list)
    for r in reqs:
        areas[r["area"]].append(r)
    cols = [k for k in RESULT if k != "replaced" or count[k]]
    link = {a: f"part-{i}" for i, a in enumerate(areas, 1)}
    b += table(["Part of the app", "#Requirements"] + ["#" + RESULT[k][1] for k in cols],
               [[f'<a href="#{link[a]}">{e(a)}</a>', len(l)] + [sum(r["result"] == k for r in l) for k in cols] for a, l in areas.items()])
    b += (f"<p>Behind these are {ran['passed'] + ran['failed']} tests that ran: {ran['passed']} passed and {ran['failed']} failed.</p>")
    failing = [(r, [t for c in r["checks"] for t in c["tests"] if t["status"] == "failed"]) for r in reqs if r["result"] in ("not met", "partly")]
    if failing:
        failing.sort(key=lambda x: (x[0]["result"] != "not met", x[0]["key"]))
        own = sum(all(OWN_FAULT.search(t.get("error") or "") for t in ts) for _, ts in failing)
        b += f"<h2>What did not pass ({len(failing)})</h2>"
        b += f'<p class="warn">For {own} of them the test itself stopped, so they say nothing sure about the app.</p>' if own else ""
        b += table(["Requirement", "Result", "Failed checks", "The first reason"],
                   [[f'<a href="#{e(r["key"])}">{e(r["key"])}</a> {e(r["title"])}', pill(*RESULT[r["result"]][:2]), f'{len(ts)} of {sum(t["status"] in ("passed", "failed") for c in r["checks"] for t in c["tests"])}',
                     e(plain_error(ts[0].get("error") or ""))] for r, ts in failing])
    if j["flows"]:
        b += "<h2>Key journeys</h2><p>Each one walks through the app from start to end.</p>"
        b += "".join(f"<article>{test_html(t, '', age)}</article>" for t in j["flows"])
    outside = services_table(code, profile)
    b += outside and "<h2>Outside services</h2><p>We test our side of each connection. Where a stand-in answered, a failure may come from it and not from the app.</p>" + outside
    b += checks_beside(code, j["used"])
    b += '<h2>Requirement by requirement</h2><div class="pick" role="group" aria-label="Show">' + "".join(
        f'<button type="button" aria-pressed="{str(k == "all").lower()}" data-k="{k}">{w}</button>' for k, w in [("all", "All")] + [(k, RESULT[k][1]) for k in cols if count[k]]) + "</div>"
    for a, l in areas.items():
        b += f'<section><h2 id="{link[a]}">{e(a)}</h2>'
        for r in l:
            b += f'<article id="{e(r["key"])}" data-r="{r["result"]}"><div class="head"><h3><span class="key">{e(r["key"])}</span>{e(r["title"])}</h3>{pill(*RESULT[r["result"]][:2])}</div>'
            for c in sorted(r["checks"], key=lambda c: not any(t["status"] == "failed" for t in c["tests"])):      # what failed comes first
                b += f'<div class="asked"><p><b>Asked:</b> {e(c["text"])}</p>'
                b += f'<p class="note">Replaced by an approved change: see {e(c["replaced"])}.</p>' if c["replaced"] else "".join(test_html(t, c["text"], age) for t in c["tests"])
                b += "</div>"
            b += "</article>"
        b += "</section>"
    if j["loose"]:
        b += f"<h2>Tests that name no requirement ({len(j['loose'])})</h2>" + table(["Test", "Result"], [[e(f"{Path(t['file']).name}: {t['title']}"), pill(*STATUS[t["status"]])] for t in j["loose"]])
    b += """<script>document.querySelectorAll('.pick button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.pick button').forEach(x=>x.setAttribute('aria-pressed',x===b));document.querySelectorAll('article[data-r]').forEach(a=>a.hidden=b.dataset.k!=='all'&&a.dataset.r!==b.dataset.k);document.querySelectorAll('section').forEach(s=>s.hidden=!s.querySelector('article:not([hidden])'))})</script>"""
    last = j["used"][-1]
    head = git(code, "rev-parse", "--short", "HEAD")
    meta = [("Tested", day(last["at"])), ("Version of the code", (last["commit"] or "")[:7] or "not recorded"), ("Now at", head if last["commit"] and age.older(last["commit"]) else ""),
            ("Where", "test setup, with test data"), ("Stand-ins, not the real service", ", ".join(stand_ins(profile, last["record"])))]
    out = page(app, "Functional test report", meta, "Each requirement: what was asked, what the app showed, and the result. The tests are written from the requirements by a tester that is not given the code.", b)
    return out, {"ok": count["met"] + count["replaced"] == len(reqs), "summary": f"{len(reqs)} requirements: {words}", "requirements": len(reqs),
                 "results": {k: count[k] for k in RESULT}, "tests": {"passed": ran["passed"], "failed": ran["failed"], "passed_before_last_change": n_old},
                 "journeys": {"passed": sum(t["status"] == "passed" for t in j["flows"]), "failed": sum(t["status"] == "failed" for t in j["flows"])},
                 "pictures": sum(len(t["pictures"]) for t in tests), "loose": len(j["loose"])}


def problem(t: dict, asked: str, pictures: List[Path]) -> dict:
    """One failed test as the screen shows it: what was asked, expected and seen, and the picture of the moment it failed."""
    bad = next((c for c in t.get("checks") or [] if not c.get("ok")), None)
    out = {"asked": asked or t["title"], "why": plain_error(t.get("error") or ""), "expected": None, "seen": None, "picture": None}
    if bad:
        out.update(what=said(bad.get("what"))[0] or None, expected=shown(bad.get("expected")), seen=shown(bad.get("seen")))
    if t.get("pictures"):
        pictures.append(Path(t["pictures"][-1]["path"]))
        out["picture"] = len(pictures) - 1
    return out


def fixes(code: Path, tests: List[dict], sprint: str) -> List[dict]:
    """The fix list (builder fix_list.py) as it stands after the newest test: each cause with what came of it.
    `outcome`: solved (its tests pass now), still (they ran and fail), or the list's own state. A cause a later cycle took over is not repeated."""
    items = [i for i in (load(code / SPRINTS / sprint / "fix-list.json", {}) or {}).get("items") or [] if isinstance(i, dict)]
    now = {f"{Path(t['file']).name}::{t['title']}": t for t in tests}
    out, seen = [], set()
    for i in sorted(items, key=lambda i: -(i.get("cycle") or 0)):
        mine = [now[t] for t in i.get("tests") or [] if t in now]
        failing = [t for t in mine if t["status"] == "failed"]
        ids = {f"{Path(t['file']).name}::{t['title']}" for t in failing}
        if failing and ids <= seen:
            continue
        seen |= ids
        ran_since = any(str(t["at"]) > str(i.get("at")) for t in mine)
        rows = sorted({m[1] for t in i.get("tests") or [] if (m := ROW.match(t))})
        out.append({**{k: i.get(k) for k in ("id", "cycle", "kind", "row", "where", "do", "size", "sure")}, "cause": hide(i.get("cause")), "note": hide(i.get("note")),
                    "requirements": rows, "tests": len(i.get("tests") or []), "failing": len(failing),
                    "outcome": "solved" if mine and not failing else "still" if failing and ran_since and i.get("state") == "changed" else i.get("state") or "open"})
    rank = {"open": 0, "still": 1, "left": 2, "changed": 3, "parked": 4, "solved": 5}
    return sorted(out, key=lambda i: (rank.get(i["outcome"], 9), -i["tests"], i["id"]))


WHO = {"app": "The app", "test": "The test", "setup": "The test setup"}
CAME = {"open": ("bad", "Nothing done yet"), "still": ("bad", "Changed, still fails"), "left": ("part", "Not fixed"), "parked": ("no", "Parked, outside our control"), "changed": ("no", "Changed, not tested yet"), "solved": ("ok", "Solved")}


def fix_page(code: Path, profile: dict, app: str) -> Tuple[Optional[str], dict]:
    """The fix list as a page for the team: one entry per cause, not per failing requirement."""
    j = judge(code)
    got = fixes(code, j["tests"], j["used"][-1]["sprint"]) if j["used"] else []
    if not got:
        return None, {"ok": None, "summary": "no fix list: no fix cycle has run"}
    count = Counter(i["outcome"] for i in got)
    b = '<p class="warn"><b>For the team, not for the customer.</b> The causes and the fixes are a judgement made from the code and the failures; the results beside them are counted.</p>'
    for key, (cls, word) in CAME.items():
        mine = [i for i in got if i["outcome"] == key]
        if mine:
            b += f"<h2>{word} ({len(mine)})</h2>"
        for i in mine:
            facts = [("Who must change", WHO.get(i["kind"], "")), ("What to do", i["do"]), ("Where", ", ".join(i["where"] or [])), ("What was done, or why not", i["note"]),
                     ("Requirements it holds back", ", ".join(i["requirements"]) or "a key journey"), ("How big", {"small": "Small", "large": "Large"}.get(i["size"], "")),
                     ("How sure", {"shown": "Shown in the code", "likely": "Likely, not shown"}.get(i["sure"], ""))]
            b += (f'<article><div class="head"><h3><span class="key">{e(i["id"])}</span>{e(i["cause"])}</h3>{pill(cls, word)}</div>'
                  + table(["", ""], [[f"<b>{e(k)}</b>", e(hide(v))] for k, v in facts if v]) + "</article>")
    words = ", ".join(f"{count[k]} {CAME[k][1].lower()}" for k in CAME if count[k])
    return page(app, "Fix list", [("After the test of", day(j["used"][-1]["at"]))], "Why each test failed, who must change what, and what came of it. One entry per cause: one cause often fails many tests.", b), {
        "ok": count["solved"] + count["parked"] == len(got), "summary": f"{len(got)} causes: {words}", "outcomes": dict(count)}


def write_results(code: Path) -> Optional[dict]:
    """The result of the newest test for Elixa's Full test step, in .elixa/results/: every number is the functional report's own.
    The folder holds all it needs, so it can be shown for a test that ran in a copy. None when there is nothing to show."""
    all_runs = runs(code)
    j = judge(code, all_runs)
    if not j["requirements"] or not j["tests"]:
        return None
    last = j["used"][-1]
    # how the result moved from test to test, for the tests of this build only
    mine = [i for i, r in enumerate(all_runs) if r["sprint"] == last["sprint"]]
    history = []
    for i in mine:
        then = j if i == mine[-1] else judge(code, all_runs[:i + 1])
        history.append({"test": all_runs[i]["label"], "at": all_runs[i]["at"], "counts": Counter(r["result"] for r in then["requirements"])})
    profile = load(code / ".elixa" / "builder.json", {}) or {}
    cycles = int((profile.get("testing") or {}).get("sprintRounds") or 3)
    pictures: List[Path] = []
    reqs = []
    for r in j["requirements"]:
        ts = [(c, t) for c in r["checks"] for t in c["tests"]]
        reqs.append({"key": r["key"], "title": r["title"], "area": r["area"], "result": r["result"],
                     "passed": sum(t["status"] == "passed" for _, t in ts), "failed": sum(t["status"] == "failed" for _, t in ts),
                     "not_run": sorted({t.get("why") or "it did not run" for _, t in ts if t["status"] in ("not run", "skipped")}),
                     "problems": [problem(t, c["text"], pictures) for c, t in ts if t["status"] == "failed"]})
    rec = {"at": last["at"], "commit": last["commit"], "test": last["label"], "counts": history[-1]["counts"], "total": len(reqs),
           # nothing follows: no requirement fails, or the fix cycles are used
           "final": not any(r["result"] in ("partly", "not met") for r in reqs) or len(history) > cycles,
           "history": history, "stand_ins": stand_ins(profile, last["record"]), "fixes": fixes(code, j["tests"], last["sprint"]), "requirements": reqs,
           "journeys": {"passed": sum(t["status"] == "passed" for t in j["flows"]), "failed": [
               {"title": t["title"], **problem(t, "", pictures)} for t in j["flows"] if t["status"] == "failed"]}}
    out = code / RESULTS
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (out / ".gitignore").write_text("*\n")            # the pictures show test data: they stay on this computer
    for n, p in enumerate(pictures):
        if p.is_file():
            shutil.copyfile(p, out / f"{n}.jpg")
    (out / "results.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def newest(code: Path, kind: str) -> Optional[dict]:
    got = [d for d in (load(p) for p in (code / SPRINTS).glob(f"*/{kind}-*.json")) if isinstance(d, dict) and d.get("kind") == kind]
    return max(got, key=lambda d: str(d.get("at"))) if got else None


def pct(c: int, n: int) -> str:
    return f"{100 * c / n:.1f}%" if n else ""


def coverage(code: Path, profile: dict, app: str) -> Tuple[Optional[str], dict]:
    q = newest(code, "quality")
    if not q:
        return None, {"ok": None, "summary": "coverage was not measured"}
    parts = q.get("coverage") or []
    b = "<h2>Summary</h2>"
    if Age(code, profile).older(q.get("commit")):
        b += '<p class="warn"><b>The app changed after this was measured.</b></p>'
    b += table(["Part of the app", "#Lines run by tests", "#All lines", "#Coverage"],
               [[e(str(p.get("part") or "").capitalize()), p["covered"], p["lines"], f"<b>{pct(p['covered'], p['lines'])}</b>"] if p.get("measured")
                else [e(str(p.get("part") or "").capitalize()), "", "", "not measured"] for p in parts])
    b += "<p>Coverage says which lines of code ran while the developers' tests ran. It does not say that the app does what was asked: the functional test report says that.</p>"
    if q.get("static"):
        b += "<h2>Automatic code checks</h2>" + table(["Check", "Result"], [[e(s["name"]), pill("ok", "No findings") if s["status"] == "pass" else pill("bad", "Has findings")] for s in q["static"]])
    for p in parts:
        if p.get("folders"):
            b += f"<h2>{e(str(p['part']).capitalize())}, least tested first</h2>" + table(["Folder", "#Lines run by tests", "#All lines", "#Coverage"],
                [[e(f["folder"]), f["covered"], f["lines"], pct(f["covered"], f["lines"])] for f in sorted(p["folders"], key=lambda f: (f["covered"] / f["lines"], f["folder"]))])
    words = ", ".join(f"{p['part']} {pct(p['covered'], p['lines'])}" for p in parts if p.get("measured")) or "not measured"
    return page(app, "Code coverage report", [("Measured", day(q.get("at"))), ("Version of the code", str(q.get("commit") or "")[:7] or "not recorded")],
                "How much of the code the developers' tests run, for each part of the app. No target is set.", b), {
        "ok": bool(q.get("ok")), "summary": words, "parts": {p["part"]: {"covered": p["covered"], "lines": p["lines"]} for p in parts if p.get("measured")}}


SEVERITY = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")


def vulnerability(code: Path, profile: dict, app: str) -> Tuple[Optional[str], dict]:
    s = newest(code, "scan")
    if not s:
        return None, {"ok": None, "summary": "no security scan was run"}
    age, targets = Age(code, profile), s.get("targets") or []
    named = s.get("images_from", "settings") == "settings"
    rows, holes = [], 0
    for t in targets:
        repo = t["target"] == "repository"
        what = "The code and its libraries" if repo else e(", ".join(t.get("services") or []) or t["target"])
        old = not repo and t.get("built") and age.older(t.get("ran")) or repo and age.older(s.get("commit"))
        good = t.get("scanned") and not old and (repo or not named)
        holes += not good
        note = ("" if repo else e(t["target"]) + (", a ready-made image" if t.get("built") is False else ""))
        if not t.get("scanned"):
            why = re.sub(r"\s+", " ", str(t.get("why") or ""))[:160]
            note += (". " if note else "") + e(why)
        elif old:
            note += (". " if note else "") + "The app changed after this was made"
        elif not good:
            note += ". The name comes from the settings, not from the app that was tested"
        rows.append([what, pill("ok", "Scanned") if good else pill("part", "Not up to date" if old else "Not confirmed") if t.get("scanned") else pill("bad", "Not scanned"), note])
    finds = s.get("findings")
    listed = finds if finds is not None else (s.get("upgrade") or []) + (s.get("nofix") or [])
    count = {x: int((s.get("counts") or {}).get(x, 0)) for x in SEVERITY}
    total, secrets, setup = sum(count.values()), s.get("secrets") or [], s.get("setup")
    worst = lambda sev: SEVERITY.index(sev) if sev in SEVERITY else 9
    # our own code first: what this build wrote and can change
    static = (newest(code, "quality") or {}).get("static") or []
    guards = [x for x in static if x.get("security") and x.get("status") != "notrun"]
    whole = next((x for x in guards if x.get("whole")), None)       # one check that reads every part of the code (code_scan.py)
    blind = [f"files of the kind {', '.join(whole['unread'])}"] if whole and whole.get("unread") else [] if whole else \
        [f"the part read by {x['name']}" for x in static if not x.get("security")]
    hard = [x for x in setup or [] if x["severity"] in ("CRITICAL", "HIGH")]
    own = [["The code we wrote", *((pill("ok", "No findings") if all(x["status"] == "pass" for x in guards) else pill("bad", "Has findings"),
                                   "Checked with security rules by " + e(", ".join(x["name"] for x in guards))
                                   + (f". Not checked for security: {e(', '.join(blind))}" if blind else "")
                                   + (f". Read only in part by {e(whole['name'])}: {e(', '.join(Path(f).name for f in whole['partly']))}" if whole and whole.get("partly") else "")) if guards else
                                  (pill("part", "Not checked"), "No check with security rules is set up for this code"))],
           ["Passwords or keys in the code", pill("bad", f"{len(secrets)} found") if secrets else pill("ok", "None"), "Every file git does not ignore"],
           ["Our setup files", pill("part", "Not checked") if setup is None else pill("bad" if hard else "part", f"{len(setup)} findings") if setup else pill("ok", "No findings"), "How the app's containers are built and started"]]
    # packages: one line per package that a newer version repairs; the rest is only listed
    fixable, waiting = defaultdict(list), defaultdict(list)
    for v in listed:
        (fixable if v.get("fixed") else waiting)[(v["package"], v["installed"], v.get("target") or "")].append(v)
    serious = [v for v in listed if v.get("fixed") and v["severity"] in ("CRITICAL", "HIGH")]
    name_of = {t["target"]: "our app's libraries" if t["target"] == "repository" else e(t["target"]) + (" (ready-made)" if t.get("built") is False else "") for t in targets}

    def packages(groups: dict, fix: bool) -> str:
        out = []
        for (name, have, where), vs in sorted(groups.items(), key=lambda kv: (kv[0][2] != "repository", min(worst(v["severity"]) for v in kv[1]), str(kv[0][0]))):
            top = min((v["severity"] for v in vs), key=worst)
            ids = sorted({str(v["id"]) for v in sorted(vs, key=lambda v: worst(v["severity"]))}, key=lambda i: min(worst(v["severity"]) for v in vs if str(v["id"]) == i))
            out.append([f"{e(name)} {e(have)}"] + ([e(", ".join(sorted({v["fixed"] for v in vs}))[:120])] if fix else [])
                       + [name_of.get(where, e(where)), pill("bad" if top in ("CRITICAL", "HIGH") else "no", top.capitalize()), len(vs), e(", ".join(ids[:3]) + (f" and {len(ids) - 3} more" if len(ids) > 3 else ""))])
        return table(["Package"] + (["Repaired in"] if fix else []) + ["Where", "Worst", "#Weaknesses", "Which"], out)

    b = "<h2>Our own code</h2>"
    if holes:
        b = f'<p class="warn"><b>This scan is not complete.</b> {holes} of {len(targets)} parts were not scanned, or not in the version that was tested.</p>' + b
    b += "<p>What this build wrote, and so what it can put right itself.</p>" + table(["Part", "Result", "How it was checked"], own)
    found = [f for x in guards for f in x.get("findings") or []]
    for title, note, part in (("Findings in the code we wrote", "", [f for f in found if not f.get("helper")]),
                              ("In helper scripts, not in the app", "<p>Small programs used to build and test the app. They are not in what people use, so they do not count against it.</p>",
                               [f for f in found if f.get("helper")])):
        if part:
            b += f"<h3>{title}</h3>{note}" + table(["File", "What was found", "Rule", "Weight"], [
                [f"{e(f['file'])}, line {f['line']}", e(f["what"].split(". ")[0]), e(f["rule"]), pill("bad" if f["weight"] == "ERROR" else "part", {"ERROR": "High", "WARNING": "Medium"}.get(f["weight"], "Low"))]
                for f in sorted(part, key=lambda f: (f["weight"] != "ERROR", f["file"]))])
    if secrets:
        b += "<h3>Passwords or keys in the code</h3>" + table(["File", "#Line", "Kind"], [[e(x["file"]), x.get("line") or "", e(x.get("title") or x.get("rule"))] for x in secrets])
    if setup:
        b += "<h3>Findings in our setup files</h3>" + table(["File", "What was found", "What repairs it", "Weight"], [
            [e(x["file"]) + (f", line {x['line']}" if x.get("line") else ""), e(x.get("title")), e(x.get("fix")), pill("bad" if x["severity"] in ("CRITICAL", "HIGH") else "no", x["severity"].capitalize())]
            for x in sorted(setup, key=lambda x: (worst(x["severity"]), str(x["file"])))])
    b += "<h2>Packages made by others</h2>"
    b += (f"<p>{total} known weaknesses are in packages the app uses but this build did not write. "
          f"{len(serious)} critical or high ones have a repaired version: choosing it is ours to do.</p>" if total else "<p>No known weakness was found in the packages.</p>")
    up = {g: vs for g, vs in fixable.items() if any(v["severity"] in ("CRITICAL", "HIGH") for v in vs)}
    rest = {g: vs for g, vs in fixable.items() if g not in up}
    if up:
        b += "<h3>Upgrade these</h3>" + packages(up, True)
    if rest:
        b += f"<details><summary>Medium and low, with a repaired version ({len(rest)} packages)</summary>{packages(rest, True)}</details>"
    if waiting:
        b += f"<details><summary>No repaired version yet, listed only ({len(waiting)} packages)</summary>{packages(waiting, False)}</details>"
    if finds is None and count["MEDIUM"] + count["LOW"]:
        b += '<p class="note">This scan only counted the medium and low ones.</p>'
    b += "<h2>What was scanned</h2>" + table(["Part", "Result", "Image"], rows)
    if len(targets) == 1 and not named:
        b += '<p class="note">The app runs without container images, so there are none to scan.</p>'
    outside = services_table(code, profile)
    b += outside and "<h2>Outside services</h2><p>Run by others, so not scanned here. The app's side of each connection is part of our own code above.</p>" + outside
    b += "<h2>What this report does not cover</h2><p>It is not a penetration test: nobody tried to break into the running app.</p>"
    clean = not secrets and not hard and all(x["status"] == "pass" for x in guards)
    unseen = not guards or bool(blind) or any(x.get("status") == "notrun" for x in static) or setup is None
    words = "our own code: " + ("no finding" if clean else ", ".join(x for x in (
        "security findings" if any(x["status"] != "pass" for x in guards) else "", f"{len(secrets)} passwords or keys" if secrets else "", f"{len(hard)} serious setup findings" if hard else "") if x))
    words += " (not all of it checked)" if unseen else ""
    words += f"; packages: {len(up)} to upgrade" if up else "; packages: none to upgrade"
    return page(app, "Vulnerability report", [("Scanned", day(s.get("at"))), ("Version of the code", str(s.get("commit") or "")[:7] or "not recorded"), ("Tool", str(s.get("tool") or "").replace("aquasec/trivy:", "Trivy "))],
                "Our own code first, then the packages made by others.", b), {
        "ok": not holes and clean and not unseen and not serious, "complete": not holes, "counts": count, "secrets": len(secrets), "setup": len(setup or []), "to_upgrade": len(up),
        "summary": ("not complete; " if holes else "") + words}


def pdf(files: List[Path]) -> List[Path]:
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for f in files:
            g = b.new_page()
            g.goto(f.resolve().as_uri())
            g.pdf(path=str(f.with_suffix(".pdf")), format="A4", print_background=True, margin={k: "12mm" for k in ("top", "bottom", "left", "right")})
            g.close()
            out.append(f.with_suffix(".pdf"))
        b.close()
    return out


def main(argv: List[str]) -> int:
    if argv == ["results"]:
        got = write_results(Path.cwd())
        print(f"results: {got['counts'].get('met', 0)} of {got['total']} requirements met" if got else "results: nothing to show yet")
        return 0 if got else 2
    want_pdf = "--pdf" in argv
    argv = [a for a in argv if a != "--pdf"]
    which = argv.pop(0) if argv and argv[0] in (*FILES, "all") else "all"
    if argv and (argv[0] != "--title" or len(argv) != 2):
        print(__doc__)
        return 2
    code = Path.cwd()
    profile = load(code / ".elixa" / "builder.json", {}) or {}
    app = argv[1] if argv else profile.get("title") or code.name
    (code / OUT).mkdir(parents=True, exist_ok=True)
    earlier = (load(code / OUT / "reports.json", {}) or {}).get("reports") or {}
    rec: Dict[str, Any] = {"at": datetime.now().isoformat(timespec="seconds"), "commit": git(code, "rev-parse", "HEAD") or None,
                           "reports": {} if which == "all" else earlier}
    if which in ("all", "functional"):
        write_results(code)                 # the screen and the report always show the same test
    files = []
    for name, make in (("functional", functional), ("coverage", coverage), ("vulnerability", vulnerability), ("fixes", fix_page)):
        if which not in ("all", name):
            continue
        text, facts = make(code, profile, app)
        f = code / OUT / f"{FILES[name]}.html"
        if text is None:
            f.unlink(missing_ok=True)       # never leave an earlier build's report standing as this one's
            f.with_suffix(".pdf").unlink(missing_ok=True)
        else:
            f.write_text(text)
            files.append(f)
            facts["file"] = str(f.relative_to(code))
        rec["reports"][name] = facts
        print(f"{name}: {facts['summary']}" + (f" -> {facts['file']} ({f.stat().st_size // 1024} KB)" if text else ""))
    if want_pdf and files:
        for f in pdf(files):
            print(f"pdf: {f.relative_to(code)} ({f.stat().st_size // 1024} KB)")
    (code / OUT / "reports.json").write_text(json.dumps(rec, indent=2) + "\n")
    return 0 if files else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
