#!/usr/bin/env python3
"""The outside services check: an enabler never becomes a gate, and each enabler says plainly whether a real call
was proven (Bharath 14 Dec 2026; Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md section 4).

    python3 service_check.py degraded      the stack with every enabler's key empty: it starts, the stack smoke
                                           passes, and each enabler's feature gives its plain "unavailable" answer
    python3 service_check.py real          each enabler's real-call check, where its key is set
    python3 service_check.py stubs         each connector against its stand-in: working, slow, down, access refused, a bad answer;
                                           and that production refuses to start on a stand-in
    python3 service_check.py all           all three (the first word may be several: `stubs real`) (the full test runs this; the conductor runs `degraded` at the merge
                                           of every story that wires an enabler)

Why. A gate (an enterprise sign-in) blocks access to the app and is connected last; an enabler (an AI model, web
search, payments) makes one feature work and is wired by the first story that uses it. If the app refuses to start
without a web search key, web search has quietly become a gate. So this starts the stack with the enablers' keys
empty and checks that the app is still up and the feature says it is unavailable (the FD-05 503 pattern), never a
500 and never a silent answer from the test stand-in.

`stubs` (Elixa docs/elixa/CONNECTORS-AND-STUBS-DESIGN-2026-12-25.md) reads, in a service's entry: "id" (its id in Elixa),
"stub": {"url": "http://localhost:8091"} (where the check reaches the stand-in; {"none": "<why>"} when it is not reached over HTTP),
"stubCheck" (the connector's own test: every call it can make, against the stand-in; the foundation writes it) and "degradedCheck"
(the story that wires the service; the other four behaviours run once its status is "wired"); and builder.json
"productionCheck" (exits 0 when the app, in its production profile with a stand-in's address, refuses to start). The states go to Elixa.

Reads `.elixa/builder.json`:
  "services": [{"name": "OpenAI", "kind": "enabler", "keyEnv": ["AI_API_KEY"],
                "degradedCheck": "a command that exits 0 when the feature answers its plain unavailable answer",
                "realCheck": "a command that makes one real call and exits 0 when it answers"}]
  (the foundation writes the entry with its seam; the story that wires the enabler fills in the two checks),
  "sprintTest".start (how the stack starts) and "stackSmoke".
The keys are blanked by the process environment only: the start command must let the environment win over the env
files (docker compose substitution does); an env file is never read for its values here beyond "is it set", never
written, never printed.

Whether a key is set (Bharath approved 15 Dec 2026): the process environment, else ONLY the test stack's own env
file: builder.json sprintTest.envFile (sprint zero writes it), else the file `--env-file X` in sprintTest.start. A key
in `.env` or `.env.local` alone is not one the test stack has, so it never counts (rerun 7: a key a person put in
`.env` made the real-AI tests look runnable while the stack ran without it). A value the service entry names in
`standinValues` (default ["standin-key"], what a project's make-env writes) counts as unset: a stand-in is not a key.
`real_ai_ready` says whether the tests tagged @needs-real-ai can run: every AI enabler (the entries with "realAi":
true, else every enabler) has a real key.

Writes `.elixa/build/services.json`: one entry per service {name, kind, status, why, at}. Status of an enabler:
"seam" (no real wiring yet), "wired-not-proven-no-key", "proven", "real call failed"; and the last degraded result.
The approval and the end review read it, so "not proven" is never read as a pass.
Exit 0 all checks that could run passed, 1 one failed, 2 bad use.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stubs as stubs_mod  # noqa: E402

OUT = Path(".elixa/build/services.json")
STANDIN = ("standin-key",)        # what a project's make-env writes for a key nobody has given yet


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def profile(code: Path) -> dict:
    return json.loads((code / ".elixa" / "builder.json").read_text())


def enablers(prof: dict) -> list:
    return [s for s in prof.get("services") or [] if isinstance(s, dict) and s.get("kind") == "enabler"]


def env_file_of(prof: dict):
    """The test stack's env file: builder.json sprintTest.envFile, else the `--env-file X` of sprintTest.start, else
    None (then only the process environment counts)."""
    st = prof.get("sprintTest") or {}
    if st.get("envFile"):
        return str(st["envFile"])
    m = re.search(r"--env-file[= ]\s*(['\"]?)([^\s'\"]+)\1", str(st.get("start") or ""))
    return m.group(2) if m else None


def _real(value, standin) -> bool:
    v = (value or "").strip().strip('"').strip("'")
    return bool(v) and v not in set(standin or STANDIN)


def key_set(code: Path, name: str, env_file=None, standin=None) -> bool:
    """Whether a key has a real value for the test stack: the process environment, else the test stack's env file
    (`env_file`, relative to the code folder; None: read builder.json for it). A stand-in value (`standin`, the service
    entry's standinValues, default ["standin-key"]) is unset. The value is never returned."""
    if name in os.environ:
        return _real(os.environ.get(name), standin)
    if env_file is None:
        try:
            env_file = env_file_of(profile(code))
        except (OSError, ValueError):
            env_file = None
    if not env_file:
        return False
    try:
        lines = (code / env_file).read_text().splitlines()
    except OSError:
        return False
    for line in lines:
        k, _, v = line.partition("=")
        if k.strip().removeprefix("export ").strip() == name:
            return _real(v, standin)
    return False


def real_ai_ready(code: Path, prof: dict) -> bool:
    """True when the tests tagged @needs-real-ai can run: the AI enablers (entries with "realAi": true, else every
    enabler) exist and each of their keys has a real value for the test stack."""
    ens = enablers(prof)
    ai = [s for s in ens if s.get("realAi")] or ens
    env_file = env_file_of(prof)
    return bool(ai) and all(key_set(code, k, env_file, s.get("standinValues"))
                            for s in ai for k in (s.get("keyEnv") or []))


def sh(cmd: str, code: Path, env: dict, timeout: int) -> tuple:
    try:
        r = subprocess.run(cmd, shell=True, cwd=code, env=env, capture_output=True, text=True, timeout=timeout)
        out, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired:
        out, rc = f"timed out after {timeout}s", 124
    tail = " | ".join([l for l in out.splitlines() if l.strip()][-6:])[:400]
    return rc, tail


def degraded(code: Path, prof: dict) -> dict:
    """Start the stack with every enabler key empty, check, then start it again as it was (always)."""
    ens = enablers(prof)
    if not ens:
        return {"ok": True, "skipped": "no enablers in builder.json services"}
    start = (prof.get("sprintTest") or {}).get("start")
    if not start:
        return {"ok": False, "problems": ["builder.json sprintTest.start is not set: the stack cannot be started"]}
    timeout = int((prof.get("sprintTest") or {}).get("timeoutSec") or 1800)
    blank = {k: "" for s in ens for k in (s.get("keyEnv") or [])}
    env = {**os.environ, **blank}
    problems, checked = [], []
    try:
        rc, tail = sh(start, code, env, timeout)
        if rc != 0:
            problems.append(f"the stack does not start with the enablers' keys empty ({', '.join(blank) or 'none'}):"
                            f" an enabler has become a gate. {tail}")
        else:
            if prof.get("stackSmoke"):
                rc, tail = sh(prof["stackSmoke"], code, env, timeout)
                if rc != 0:
                    problems.append(f"the stack smoke fails with the enablers' keys empty: {tail}")
            for s in ens:
                if not s.get("degradedCheck"):
                    if s.get("status", "seam") != "seam":
                        problems.append(f"{s['name']}: wired, but builder.json names no degradedCheck")
                    continue
                rc, tail = sh(s["degradedCheck"], code, env, 300)
                checked.append(s["name"])
                if rc != 0:
                    problems.append(f"{s['name']}: with its key empty the feature does not give its plain "
                                    f"unavailable answer: {tail}")
    finally:
        rc, tail = sh(start, code, dict(os.environ), timeout)      # back as it was, whatever happened
        if rc != 0:
            problems.append(f"the stack did not start again with its keys after the check: {tail}")
    return {"ok": not problems, "problems": problems, "blanked": sorted(blank), "checked": checked}


def real(code: Path, prof: dict, before: dict) -> list:
    """Each enabler's real call. A call that reached the stand-in proves nothing, whatever key is set."""
    rows = []
    env_file = env_file_of(prof)
    for s in enablers(prof):
        keys = s.get("keyEnv") or []
        row = {"name": s["name"], "kind": "enabler", "at": now()}
        unset = [k for k in keys if not key_set(code, k, env_file, s.get("standinValues"))]
        if not s.get("realCheck"):
            row.update(status=before.get(s["name"], {}).get("status") or "seam",
                       why="no realCheck yet: the story that uses it first wires it")
        elif unset:
            row.update(status="wired-not-proven-no-key",
                       why=f"not proven: no key ({', '.join(unset)} empty or a stand-in in "
                           f"{env_file or 'the process environment'})")
        else:
            url = (s.get("stub") or {}).get("url")
            stand_in = lambda: len(ask(url, "calls")["calls"])  # noqa: E731
            try:
                before_ = stand_in() if url else 0
            except (OSError, ValueError, KeyError):
                url = None                                  # no stand-in runs: whoever answers is not it
            rc, tail = sh(s["realCheck"], code, dict(os.environ), 300)
            row.update(status="proven" if rc == 0 else "real call failed", why="" if rc == 0 else tail)
            if url and stand_in() != before_:
                row.update(status="wired-not-proven-stand-in", why="not proven: the app still has the stand-in's address")
        rows.append(row)
    return rows


def ask(url: str, path: str, body=None) -> dict:
    """The stand-in's own addresses; it runs on this computer, never behind a proxy."""
    req = urllib.request.Request(url.rstrip("/") + "/_stub/" + path, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json"}, method="GET" if body is None else "POST")
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as a:
        return json.loads(a.read())


def one_stub(code: Path, s: dict) -> list:
    """One connector against its stand-in, in its five behaviours: what went wrong, [] when nothing did."""
    url, out = (s.get("stub") or {}).get("url"), []
    if not url:
        return ["builder.json names no stub.url"]
    wired = s.get("status", "seam") != "seam"          # until its first story, only the connector's own test can run
    if not s.get("stubCheck") or (wired and not s.get("degradedCheck")):
        return [f"builder.json names no {'stubCheck' if not s.get('stubCheck') else 'degradedCheck'}"]
    try:
        if ask(url, "health").get("stub") != s["id"]:
            return [f"{url} is not this service's stand-in"]
        ask(url, "reset", {})
        rc, tail = sh(s["stubCheck"], code, dict(os.environ), 300)
        calls = [c for c in ask(url, "calls")["calls"] if "path" in c]
        if rc != 0:
            why = "; ".join(f"{c['method']} {c['path']}: {c['why']}" for c in calls if c.get("why"))
            out.append(f"the connector does not work against its stand-in. {'The stand-in refused: ' + why if why else tail}")
        elif not calls:
            out.append("stubCheck passed but the stand-in was never asked: the connector does not use the address it was given")
        for mode in ("slow", "down", "refuse", "bad") if wired else ():
            ask(url, "reset", {})
            ask(url, "mode", {"mode": mode})
            rc, tail = sh(s["degradedCheck"], code, dict(os.environ), 300)
            if rc != 0:
                said = {"slow": "is slow", "down": "is down", "refuse": "refuses access", "bad": "answers badly"}[mode]
                out.append(f"when the service {said}, the feature does not give its plain unavailable answer: {tail}")
            elif not [c for c in ask(url, "calls")["calls"] if "path" in c] and mode != "slow":
                out.append(f"degradedCheck passed in mode {mode} but the stand-in was never asked")
    except (OSError, ValueError, KeyError) as e:
        out.append(f"the stand-in at {url} does not answer: {e}")
    finally:
        try:
            ask(url, "reset", {})
        except (OSError, ValueError):
            pass
    return out


def against_stubs(code: Path, prof: dict) -> tuple:
    """({id: {ok, problems, at}}, production: {ok, why}) for the services that have a stand-in."""
    todo = {sid: s for sid, s in stubs_mod.entries(prof).items() if stubs_mod.needs_stub(s)}
    ran = {}
    for sid, s in todo.items():
        bad = stubs_mod.file_problems(code, sid) or one_stub(code, s)
        ran[sid] = {"sha": stubs_mod.file_sha(code, sid), "ok": not bad, "problems": bad, "at": now(), "behaviours": 5 if s.get("status", "seam") != "seam" else 1}
    if not todo:
        return ran, {"ok": True, "why": "no stand-ins", "at": now()}
    if not prof.get("productionCheck"):
        return ran, {"ok": False, "why": "builder.json has no productionCheck", "at": now()}
    rc, tail = sh(prof["productionCheck"], code, dict(os.environ), 600)
    return ran, {"ok": rc == 0, "why": "" if rc == 0 else f"the app started, or failed for another reason: {tail}", "at": now()}


def states(code: Path, prof: dict, rec: dict) -> list:
    """Each service's state for Elixa: assumed | tested-with-stub | tested-with-real | failed. A person sets the other two there."""
    rows, out = {r["name"]: r for r in rec.get("services") or []}, []
    for sid, s in stubs_mod.entries(prof).items():
        real_, stub = rows.get(s["name"]) or {}, (rec.get("stubs") or {}).get(sid) or {}
        changed = stubs_mod.page_changed(code, prof, sid)
        if real_.get("status") == "real call failed":
            state, why = "failed", real_.get("why")
        elif stub and not stub["ok"]:
            state, why = "failed", "; ".join(stub["problems"])
        elif real_.get("status") == "proven":
            state, why = "tested-with-real", ""
        elif stub and not changed and stub.get("sha") == stubs_mod.file_sha(code, sid):
            state, why = "tested-with-stub", ""
        else:
            state = "assumed"
            why = ("its page changed after the stand-in was written" if changed else (s.get("stub") or {}).get("none") or "nothing has run yet")
        out.append({"id": sid, "name": s["name"], "state": state, "why": str(why or "")[:600],
                    # which page the stand-in was made from: Elixa compares it with the answers it holds now
                    "page": (stubs_mod.recorded(code, sid) or {}).get("page")})
    return out


def send_states(code: Path, prof: dict, rec: dict) -> None:
    """The states to Elixa, as the next services-N of the build, when they differ from the last."""
    now_ = {"kind": "services", "states": states(code, prof, rec), "production": rec.get("production")}
    if not now_["states"]:
        return
    folder = code / ".elixa" / "sprints" / "BUILD"
    old = sorted(folder.glob("services-*.json"), key=lambda f: int(re.sub(r"\D", "", f.stem) or 0))
    last = json.loads(old[-1].read_text()) if old else {}
    strip = lambda d: (d.get("states"), (d.get("production") or {}).get("ok"))  # noqa: E731
    from elixa_send import send_check
    unsent = folder / "services-unsent"                 # the newest record did not reach Elixa: the same file is sent again
    if strip(last) == strip(now_):
        if unsent.exists() and send_check(code, "BUILD", old[-1].stem, last):
            unsent.unlink()
        return
    n = int(re.sub(r"\D", "", old[-1].stem)) + 1 if old else 1
    folder.mkdir(parents=True, exist_ok=True)
    data = {**now_, "sprint": "BUILD", "at": now()}
    (folder / f"services-{n}.json").write_text(json.dumps(data, indent=1) + "\n")
    if send_check(code, "BUILD", f"services-{n}", data):
        unsent.unlink(missing_ok=True)
    else:
        unsent.write_text("")


def main(argv: list) -> int:
    if not argv or not set(argv) <= {"degraded", "real", "stubs", "all"}:
        print(__doc__)
        return 2
    code = Path.cwd()
    try:
        prof = profile(code)
    except (OSError, ValueError) as e:
        print(f"Cannot read .elixa/builder.json: {e}")
        return 2
    out = code / OUT
    try:
        rec = json.loads(out.read_text())
    except (OSError, ValueError):
        rec = {}
    before = {r["name"]: r for r in rec.get("services") or []}
    ok = True
    # first, because it starts the stack again: what follows must meet the code as it is now, not what was running
    if {"degraded", "all"} & set(argv):
        d = degraded(code, prof)
        rec["degraded"] = {**d, "at": now()}
        ok = ok and d["ok"]
        print("degraded: " + ("ok" if d["ok"] else "FAIL") + (f" ({d['skipped']})" if d.get("skipped") else "")
              + "".join(f"\n  - {p}" for p in d.get("problems") or []))
    if {"stubs", "all"} & set(argv):
        rec["stubs"], rec["production"] = against_stubs(code, prof)
        ok = ok and all(r["ok"] for r in rec["stubs"].values()) and rec["production"]["ok"]
        for sid, r in rec["stubs"].items():
            print(f"{sid} against its stand-in: " + ("ok" if r["ok"] else "FAIL") + "".join(f"\n  - {p}" for p in r["problems"]))
        if rec["stubs"]:
            print("production refuses a stand-in: " + ("ok" if rec["production"]["ok"] else f"FAIL\n  - production starts on a stand-in: {rec['production']['why']}"))
    if {"real", "all"} & set(argv):
        rows = real(code, prof, before)
        gates = [{"name": s["name"], "kind": "gate", "status": "connected last", "at": now()}
                 for s in prof.get("services") or [] if isinstance(s, dict) and s.get("kind") == "gate"]
        rec["services"] = rows + gates
        ok = ok and all(r["status"] != "real call failed" for r in rows)
        for r in rows:
            print(f"{r['name']}: {r['status']}" + (f" ({r['why']})" if r.get("why") else ""))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1) + "\n")
    if prof.get("serviceRule") and {"stubs", "all"} & set(argv):
        send_states(code, prof, rec)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
