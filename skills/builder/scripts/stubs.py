#!/usr/bin/env python3
"""The stand-ins of the outside services: who wrote each description, whether it is still theirs, whether the service's page changed since
(Elixa docs/elixa/CONNECTORS-AND-STUBS-DESIGN-2026-12-25.md).

    python3 stubs.py            each service: its stand-in, and what is wrong with it. Exit 1 when something is

A description (`stubs/<id>.json`) is written only by `run_session.py stubs`, whose session cannot read the app's code: the connector and its
stand-in must not come from the same guess. That script records in `.elixa/stubs.json` each description's fingerprint and the
fingerprint of the service's page it was written from. The rule holds for projects whose builder.json has "serviceRule": 1 (written by
/builder init since 25 Dec 2026); an older project goes on as it was.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "kit" / "stubs"
RECORD = Path(".elixa/stubs.json")
PAGE = ("exchange", "sign_in", "when_down")


def _json(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def server():
    spec = importlib.util.spec_from_file_location("elixa_stub_server", KIT / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def pages(prof: dict) -> dict:
    """{id: the service as its page in Elixa says it}, from the planning folder's answers; {} when it has none."""
    d = _json(Path(prof.get("planningRoot") or ".").expanduser() / ".elixa" / "architecture.json", {})
    return {s["id"]: s for s in (d.get("deployment") or {}).get("services") or []}


def page_sha(page: dict) -> str:
    """What the stand-in was made from. An address, an owner or a note may change without making it wrong."""
    made = {k: (page.get(k) or {}).get("value") for k in PAGE}
    if (page.get("calls") or {}).get("value"):     # only when somebody wrote them: a stand-in made before this question existed stays right
        made["calls"] = page["calls"]["value"]
    return sha(json.dumps(made, sort_keys=True).encode())


def entries(prof: dict) -> dict:
    return {s["id"]: s for s in prof.get("services") or [] if isinstance(s, dict) and s.get("id")}


def needs_stub(entry: dict) -> bool:
    """A gate has the stand-in login; a service that is not reached over HTTP says so in {"none": why}."""
    return entry.get("kind") != "gate" and not (entry.get("stub") or {}).get("none")


def install(code: Path) -> None:
    (code / "stubs").mkdir(exist_ok=True)
    for f in KIT.iterdir():
        if f.is_file():
            shutil.copy2(f, code / "stubs" / f.name)


def recorded(code: Path, sid: str) -> dict:
    return _json(code / RECORD, {}).get("services", {}).get(sid)


def file_sha(code: Path, sid: str) -> str:
    f = code / "stubs" / f"{sid}.json"
    return sha(f.read_bytes()) if f.is_file() else ""


def set_aside(code: Path, ids: list) -> None:
    """Before a stub session: a description somebody else changed is moved away (.elixa/build/stubs-set-aside/), so a session that
    leaves it alone cannot make it look like its own."""
    for sid in ids:
        r = recorded(code, sid)
        if file_sha(code, sid) and (not r or r.get("sha") != file_sha(code, sid)):
            to = code / ".elixa/build/stubs-set-aside" / f"{sid}-{datetime.now():%Y%m%d-%H%M%S}.json"
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(code / "stubs" / f"{sid}.json"), to)
            print(f"stubs {sid}: a description changed outside its own session was moved to {to.relative_to(code)}")


def record(code: Path, page: dict, changed: list, log: str) -> dict:
    """After a stub session that ended well: the fingerprints of what it wrote. Only the script calls this, never a model.
    page: the services' pages as they were when the session started."""
    rec = _json(code / RECORD, {"services": {}})
    for f in changed:
        d = _json(f, {})
        answers = [a for r in d.get("routes") or [] for a in r.get("answers") or []] + (d.get("calls_us") or [])
        rec["services"][f.stem] = {"sha": sha(f.read_bytes()), "page": page_sha(page.get(f.stem) or {}), "log": log,
                                   "guesses": sum(a.get("basis") == "guess" for a in answers), "answers": len(answers),
                                   "at": datetime.now().isoformat(timespec="seconds")}
    (code / RECORD).write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def page_changed(code: Path, prof: dict, sid: str) -> bool:
    r, p = _json(code / RECORD, {}).get("services", {}).get(sid), pages(prof).get(sid)
    return bool(r and p and r.get("page") != page_sha(p))


def file_problems(code: Path, sid: str) -> list:
    f = code / "stubs" / f"{sid}.json"
    if not f.is_file():
        return [f"{sid}: no stand-in (stubs/{sid}.json): run_session.py stubs"]
    r = _json(code / RECORD, {}).get("services", {}).get(sid)
    if not r or r.get("sha") != sha(f.read_bytes()):
        return [f"{sid}: stubs/{sid}.json was changed outside the stand-in's own session: run_session.py stubs {'' if r else '(it was never recorded)'}".rstrip()]
    return [f"{sid}: {p}" for p in server().problems(_json(f, None))]


def problems(code: Path, prof: dict) -> list:
    """For the end check: every service the app talks to has a connector, a stand-in made apart from it, and the two were run together."""
    if not prof.get("serviceRule"):
        return []
    own, page, out = entries(prof), pages(prof), []
    out += [f"{p['name']}: Elixa names this service, builder.json `services` has no entry with id \"{sid}\"" for sid, p in page.items() if sid not in own]
    out += [f"{s.get('name')}: its entry in builder.json has no `id` (the service's id in Elixa's list, or a short name of its own)"
            for s in prof.get("services") or [] if isinstance(s, dict) and s.get("kind") != "gate" and not s.get("id")]
    with_stub = [sid for sid, e in own.items() if needs_stub(e)]
    for sid in with_stub:
        out += file_problems(code, sid)
    if with_stub:
        for f in KIT.iterdir():
            mine = code / "stubs" / f.name
            if f.name == "server.py" and (not mine.is_file() or sha(mine.read_bytes()) != sha(f.read_bytes())):
                out.append("stubs/server.py is not the builder's own: run_session.py stubs copies it")
        rec = _json(code / ".elixa/build/services.json", {})
        ran = rec.get("stubs") or {}
        for sid in with_stub:
            r = ran.get(sid)
            if not r:
                out.append(f"{sid}: its connector was never run against its stand-in (service_check.py stubs)")
            elif r.get("sha") != file_sha(code, sid):
                out.append(f"{sid}: its stand-in was written again after the last test (service_check.py stubs)")
            elif not r.get("ok"):
                out += [f"{sid}: {p}" for p in r.get("problems") or ["the check against its stand-in failed"]]
        if not (rec.get("production") or {}).get("ok"):
            out.append("nothing proves that production refuses to start on a stand-in: " +
                       ((rec.get("production") or {}).get("why") or "builder.json has no productionCheck, or service_check.py stubs did not run"))
    return out


def main() -> int:
    code = Path.cwd()
    prof = _json(code / ".elixa" / "builder.json", {})
    rec = _json(code / RECORD, {}).get("services", {})
    for sid, e in entries(prof).items():
        r = rec.get(sid) or {}
        print(f"{sid}: " + ("no stand-in needed" if not needs_stub(e) else f"{r.get('answers', 0)} answers, {r.get('guesses', 0)} guessed"
                            + ("; its page changed since" if page_changed(code, prof, sid) else "") if r else "no stand-in yet"))
    bad = problems(code, prof)
    print("\n".join(f"  - {b}" for b in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
