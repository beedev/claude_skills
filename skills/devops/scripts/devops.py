#!/usr/bin/env python3
"""The /devops skill's own work: everything a model must not judge.

    python3 devops.py facts           which writer fits; the answers beside each setting; the settings file with every fact OPEN
    python3 devops.py settings        is every value in release/settings.json backed by an answer or by the code?
    python3 devops.py build           put the release files into the repository
    python3 devops.py check           run the kit's check, and say what a release to test would change
    python3 devops.py status          read which version runs where
    python3 devops.py send            send results to Elixa that it does not have yet

Run from the code folder. None of these releases anything. Exit 0 done, 1 failed, 2 refused. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "kit"
SKILLS = HERE.parents[1]
sys.path[:0] = [str(KIT), str(SKILLS / "builder" / "scripts")]
CODE = Path.cwd()
RELEASE = CODE / "release"                       # the part in hand: release/, or release/web/ for a web app hosted on its own
OPEN = "OPEN"
EXAMPLES = {"kubernetes": KIT / "kubernetes/settings.example.json", "aws": KIT / "release/settings.example.json", "amplify": KIT / "amplify/settings.example.json"}
WEB_HOSTING = "the cloud's web hosting"             # as Elixa's K19 says it
# the kit has a safe meaning for these, or they are only our own label, so nobody needs to say them
KIT_DECIDES = ("id", "start_seconds", "architecture", "scheme", "how", "fallback")
PATHS = ("context", "dockerfile", "migrations")
COMMANDS = ("tests", "migrate", "install", "build", "output")
FILLED_IN = re.compile(r"\{(db_host|db_port|db_name|db_user|files_bucket|region)\}")
WORDS = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
NO_PLACE = "No writer fits this customer: {}. Nothing was written. A new writer is made once, tested, and then serves every customer like this one."


class Refused(Exception):
    pass


def _json(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def same_elixa(root: Path, tmp: Path) -> Dict[str, str]:
    """The planning folder asks the Elixa of this code folder. Without this, a run by hand asked the user-level server,
    which can be another, older Elixa (the CRM, 26 Dec 2026: "Unknown tool")."""
    own = ((_json(Path.home() / ".claude.json", {}) or {}).get("projects") or {})
    servers = {str(f): (own.get(str(f)) or {}).get("mcpServers") or {} for f in (CODE, root)}
    if os.environ.get("ELIXA_MCP_CONFIG") or (root / ".mcp.json").is_file() or "codeloom" in servers[str(root)] or "codeloom" not in servers[str(CODE)]:
        return {}
    f = tmp / "mcp.json"
    f.touch(mode=0o600)
    f.write_text(json.dumps({"mcpServers": servers[str(CODE)]}), encoding="utf-8")
    return {"ELIXA_MCP_CONFIG": str(f)}


def answers() -> Dict[str, Any]:
    """The deployment facts Elixa sent to the planning folder, brought up to date first when Elixa answers."""
    prof = _json(CODE / ".elixa/builder.json")
    if not prof:
        raise Refused("this is not a code folder Elixa knows (.elixa/builder.json is missing)")
    root = Path(prof.get("planningRoot") or ".").expanduser()
    if os.environ.get("ELIXA_SEND", "").lower() not in ("off", "0", "no"):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, str(SKILLS / "planner/scripts/elixa_upload.py"), "architecture"], cwd=root, capture_output=True, text=True,
                               env={**os.environ, **same_elixa(root, Path(tmp))})
        if r.returncode:
            print("(Elixa did not answer, so these are the answers of the last planning run)")
    d = (_json(root / ".elixa/architecture.json", {}) or {}).get("deployment")
    if not d:
        raise Refused("Elixa has not sent the deployment answers yet. Start Elixa, then run this again")
    return d


def places(d: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """{test: environment, production: environment}: the two the kits release to."""
    envs = d.get("environments") or []
    out = {"production": next((e for e in envs if e.get("production")), None),
           "test": next((e for e in envs if e["id"] == "test"), None) or next((e for e in envs if not e.get("production")), None)}
    missing = [k for k, v in out.items() if v is None]
    if missing:
        raise Refused(f"the environments (K2) name no {' and no '.join(missing)} environment")
    return out


def _answer(env: Dict[str, Any], qid: str) -> Optional[Dict[str, Any]]:
    return next((a for a in env["answers"] if a["id"].split("@")[0] == qid), None)


def writer(d: Dict[str, Any]) -> str:
    """kubernetes | aws, from what people said. A default is no answer: it would build for a platform nobody chose."""
    kinds = {}
    how = " ".join(str(x.get("value") or "") for x in d.get("release") or [] if x["status"] == "answered")
    for name, env in places(d).items():
        where, runs = _answer(env, "K1"), _answer(env, "K5")
        for q, a in (("where it runs (K1)", where), ("the runtime platform (K5)", runs)):
            if a is None or a["status"] != "answered":
                raise Refused(f"nobody has said {q} for {env['name']}. Answer it in Elixa: Setup, Architecture")
        k1, k5 = str(where["value"]), str(runs["value"])
        if "kubernetes" in (k1 + " " + k5).lower():
            if not re.search(r"\bargo", how, re.I):
                raise Refused(NO_PLACE.format(f"{env['name']} runs on Kubernetes, and no answer (K3, K18) says that Argo CD brings changes in"))
            kinds[name] = "kubernetes"
        elif k1 == "cloud: AWS" and k5 == "the cloud's container service":
            kinds[name] = "aws"
        else:
            raise Refused(NO_PLACE.format(f"{env['name']} runs on {k1}, {k5}"))
    if len(set(kinds.values())) > 1:
        raise Refused(NO_PLACE.format("test and production run on different kinds of platform"))
    return kinds["production"]


def web_writer(d: Dict[str, Any]) -> Optional[str]:
    """The writer of the web app when it is hosted apart from the backend; None when it is one more container there."""
    own = {}
    for name, env in places(d).items():
        a, where = _answer(env, "K19"), _answer(env, "K1")
        if a is None or a["value"] != WEB_HOSTING:
            own[name] = None
        elif a["status"] != "answered":
            raise Refused(f"nobody has confirmed where the web app runs (K19) for {env['name']}. Answer it in Elixa: Setup, Architecture")
        elif where["value"] == "cloud: AWS":
            own[name] = "amplify"
        else:
            raise Refused(NO_PLACE.format(f"the web app of {env['name']} is on the web hosting of {where['value']}"))
    if len(set(own.values())) > 1:
        raise Refused(NO_PLACE.format("the web app is hosted in another way in test than in production"))
    return own["production"]


def parts(d: Dict[str, Any]) -> Iterator[str]:
    """Each part that is released on its own, by its writer; RELEASE is its folder meanwhile."""
    global RELEASE
    todo = [(writer(d), CODE / "release")] + ([(web, CODE / "release/web")] if (web := web_writer(d)) else [])
    for kind, folder in todo:
        RELEASE = folder
        yield kind


def leaves(v: Any, at: str = "") -> Iterator[Tuple[str, Any]]:
    if isinstance(v, dict):
        for k, x in v.items():
            yield from leaves(x, f"{at}.{k}" if at else k)
    elif isinstance(v, list) and any(isinstance(x, dict) for x in v):
        for i, x in enumerate(v):
            yield from leaves(x, f"{at}[{x.get('id', i) if isinstance(x, dict) else i}]")
    else:
        yield at, v


def _opened(v: Any, key: str = "") -> Any:
    """The example with every fact taken out: its shape shows what is needed, and not one of its values can stay by mistake."""
    if isinstance(v, dict):
        return {} if key == "environment" else v if key == "headers" else {k: _opened(x, k) for k, x in v.items()}
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return [_opened(v[0])]
    return v if key in KIT_DECIDES else OPEN


def every_answer(d: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """{id as the source names it: {text, status, about}}; an environment's own answer is K17@test or K17@production."""
    out = {}
    for name, env in places(d).items():
        for a in env["answers"]:
            out[f"{a['id'].split('@')[0]}@{name}"] = {**a, "about": f"{a['question']} ({env['name']})"}
        for s in d.get("services") or []:
            for a in s.get("address") or []:
                if a["env"] == env["id"]:
                    out[f"G7:{s['id']}@{name}"] = {**a, "about": f"{s['name']}: address and secret name ({env['name']})"}
    for a in d.get("release") or []:
        out[a["id"]] = {**a, "about": a["question"]}
    return out


def facts() -> str:
    d, kinds = answers(), []
    for kind in parts(d):
        RELEASE.mkdir(parents=True, exist_ok=True)
        s, at = RELEASE / "settings.json", RELEASE.relative_to(CODE)
        if not s.exists():
            s.write_text(json.dumps(_opened(_json(EXAMPLES[kind])), indent=2) + "\n")
            (RELEASE / "sources.json").write_text(json.dumps({"writer": kind, "values": {}}, indent=2) + "\n")
        elif (_json(RELEASE / "sources.json", {}) or {}).get("writer") != kind:
            raise Refused(f"{at}/settings.json was written for another platform, and the answers now say {kind}. Move the folder {at} away first")
        kinds.append(kind)
        print(f"writer: {kind}, settings in {at}/settings.json")
    if len(kinds) == 1:
        print("The web app is released with the backend (K19): it is one of its parts")
    print("\nWhat people said (use only these ids as a source):")
    for k, a in every_answer(d).items():
        said = a["value"] if a["status"] == "answered" else None
        print(f"  {k:22} {a['about']}: {json.dumps(said, ensure_ascii=False) if said not in (None, '', []) else 'OPEN, nobody has said it'}")
    more = [e["name"] for e in d["environments"] if e not in places(d).values()]
    if more:
        print(f"\nNot covered: {', '.join(more)}. The kit releases to test and production.")
    return f"settings are there for {' and '.join(kinds)}; fill them from these answers and from the code"


def _holds(quote: str, v: Any) -> bool:
    """The quote says this value itself, not only the same letters: 80 is not in 8080, nor example.com in shop.example.com. "one copy" says 1."""
    if type(v) is int and 0 < v < len(WORDS) and re.search(rf"(?i)\b{WORDS[v]}\b", quote):
        return True
    return re.search(r"(?<![\w.-])" + re.escape(str(v)) + r"(?![\w-]|\.\w)", quote) is not None


def _in_repo(v: Any) -> bool:
    p = (CODE / str(v)).resolve()
    return p.exists() and (p == CODE.resolve() or CODE.resolve() in p.parents)


def _text(origin: str, said: Dict[str, Dict[str, Any]]) -> str:
    """What a source says: the answer's own words, or a file of the code. Never a file of secrets, and never our own release files."""
    if origin in said:
        v = said[origin]["value"] if said[origin]["status"] == "answered" else ""
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    f = (CODE / origin).resolve()
    ok = CODE.resolve() in f.parents and (CODE / "release").resolve() not in f.parents and not f.name.startswith(".env") and f.is_file()
    return f.read_text(encoding="utf-8", errors="replace") if ok else ""


def problems() -> Tuple[List[str], List[str], List[str]]:
    """(what is wrong, which facts are still open, what a person must read because no script can judge it). A value counts only when its source
    really holds it."""
    s, src = _json(RELEASE / "settings.json"), (_json(RELEASE / "sources.json", {}) or {}).get("values") or {}
    if s is None:
        raise Refused(f"{RELEASE.relative_to(CODE)}/settings.json is missing or cannot be read: run /devops design")
    said, wrong, still, read = every_answer(answers()), [], [], []
    flat = lambda t: re.sub(r"\s+", " ", t)                                                                          # noqa: E731
    for at, v in leaves(s):
        key = at.split(".")[-1]
        if v == OPEN:
            still.append(at)
            continue
        if key in KIT_DECIDES or v in ({}, []) or at.startswith("web.headers."):
            continue
        if at == "stand_in.none":
            read.append(f"there is no stand-in login: {v}")
            continue
        if isinstance(v, str) and FILLED_IN.fullmatch(v):               # Terraform puts the real one there
            continue
        if key in PATHS or at == "web.folder":                                                # the proof of a path is that it is there
            if not _in_repo(v):
                wrong.append(f"{at}: {v} is not in this repository")
            continue
        x = src.get(at) or {}
        origin, quote = str(x.get("from") or ""), flat(str(x.get("quote") or ""))
        if origin.startswith("person:"):
            read.append(f"{at} = {json.dumps(v)}, said by {origin[7:].strip() or 'nobody named'}")
            continue
        if not origin or not quote.strip():
            wrong.append(f"{at}: no source. Write where it is said, or {OPEN}")
            continue
        text = flat(_text(origin, said))
        if not text or quote not in text:
            wrong.append(f"{at}: {origin} does not say {quote!r}")
        elif key in COMMANDS:                                           # a choice, proven when it runs
            read.append(f"{at} = {json.dumps(v)}")
        elif isinstance(v, bool):
            words = {w.lower() for w in re.findall(r"(?i)\b(?:true|false)\b", quote)}
            if words != {str(v).lower()} and (words or origin not in said):
                wrong.append(f"{at}: {str(v).lower()} is not what {quote!r} says")
        else:
            # a folder named for each environment: the words must hold it as it is for test, and for production
            want = v if isinstance(v, list) else [v]
            if isinstance(v, str) and not _holds(quote, v) and "{environment}" in v:
                want = [v.replace("{name}", str(s.get("name"))).replace("{environment}", e) for e in ("test", "production")]
            if any(not _holds(quote, p) for p in want):
                wrong.append(f"{at}: {v!r} is not in the words it is said to come from ({quote!r})")
    return wrong, still, read


def every_problem() -> Tuple[List[str], List[str], List[str]]:
    """problems() of each part, the web app's own marked with its folder."""
    out: Tuple[List[str], List[str], List[str]] = ([], [], [])
    for kind in parts(answers()):
        for all_, new in zip(out, problems()):
            all_ += [f"web app: {x}" if kind == "amplify" else x for x in new]
    return out


def settings() -> str:
    wrong, still, read = every_problem()
    if still:
        print("Open, for a person to answer:\n" + "\n".join(f"  - {x}" for x in still))
    if read:
        print("No script can judge these. Show them to the person:\n" + "\n".join(f"  - {x}" for x in read))
    if wrong:
        raise Refused("values without a true source:\n  - " + "\n  - ".join(wrong))
    return f"every value has its source; {len(still)} facts are open"


def build() -> str:
    from install import install
    d = answers()
    wrong, still, _ = every_problem()
    if wrong:
        raise Refused("values without a true source:\n  - " + "\n  - ".join(wrong))
    kinds = list(parts(d))
    for kind in kinds:
        install(kind, CODE)
    ignore = CODE / ".gitignore"
    have = ignore.read_text() if ignore.is_file() else ""
    lines = [x for x in ("release/results/", *(["release/web/results/"] if len(kinds) > 1 else [])) if x not in have.splitlines()]
    if lines:
        ignore.write_text(have + ("" if have.endswith("\n") or not have else "\n") + "\n".join(lines) + "\n")
    ci = next((str(x["value"]) for x in d["release"] if x["id"] == "K3" and x["status"] == "answered"), "")
    said = " ".join(_pipeline(kind, ci) for kind in kinds)
    return f"the release files are written: {', '.join(k + (' in release/web/' if k == 'amplify' else ' in release/') for k in kinds)}. {said}" + (f" {len(still)} facts are still open, so check will refuse" if still else "")


PIPELINES = (("github", r"git\s?hub", ".github/workflows/release{}.yml"), ("gitlab", r"git\s?lab", ".gitlab/release{}.yml"))


def _pipeline(kind: str, ci: str) -> str:
    """Write the pipeline file of one part for the customer's CI tool. A file somebody made or changed is never touched."""
    for tool, words, to in PIPELINES:
        src = KIT / "ci" / (f"{tool}-release.yml" if kind == "aws" else f"{tool}-{kind}.yml")
        if not re.search(words, ci, re.I) or not src.is_file():
            continue
        to = to.format("-web" if kind == "amplify" else "")
        t = CODE / to
        if t.is_file() and t.read_bytes() != src.read_bytes():
            return f"{to} exists and differs from ours, so it was left as it is."
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, t)
        said = f"The pipeline is {to}; its first lines say what must be set up once."
        if tool == "gitlab":                                            # GitLab reads one file, and that one is the project's own
            main, line = CODE / ".gitlab-ci.yml", f"include:\n  - local: {to}\n"
            have = main.read_text(encoding="utf-8") if main.is_file() else ""
            if f"local: {to}" not in have.replace('"', "").replace("'", ""):
                ours = not have.strip() or re.fullmatch(r"include:\n(  - local: \.gitlab/release(-web)?\.yml\n)+", have)
                if ours:
                    main.write_text(have + line[len("include:\n"):] if have.strip() else line, encoding="utf-8")
                else:
                    said += f" Add it to .gitlab-ci.yml, under include: \"- local: {to}\"."
        return said
    where = "release/web/release.py" if kind == "amplify" else "release/release.py"
    return "No pipeline file is written for " + (f"\"{ci}\"" if ci else "the CI tool, which nobody has named (K3)") + f": it must call the commands of {where}."


def kit(*a: str) -> int:
    if not (RELEASE / "release.py").is_file():
        raise Refused("the release files are not written yet: run /devops build")
    return subprocess.run([sys.executable, str((RELEASE / "release.py").relative_to(CODE)), *a], cwd=CODE).returncode


def check() -> str:
    wrong, *_ = every_problem()
    if wrong:
        raise Refused("values without a true source:\n  - " + "\n  - ".join(wrong))
    d = answers()
    import handoff
    for x in handoff.for_release(CODE):
        print(f"NOTE  left for the release by the build: {x}")
    codes = [kit("check") for _ in parts(d)]
    print(send())
    if any(codes):
        raise SystemExit(max(codes))
    unseen = [kind for kind in parts(d) if kit("preview", "test")]
    if unseen:
        return "the release files are good. What a release to test would change cannot be seen from here (above)"
    return "the release files are good; results/preview.txt beside each shows what a release to test would change"


def from_pipeline(to: Path) -> str:
    """The results of the pipeline's newest runs on GitHub, read with the person's own sign-in."""
    if not (CODE / ".github/workflows/release.yml").is_file() or not shutil.which("gh"):
        return ""
    r = subprocess.run(["gh", "run", "list", "--workflow", "release.yml", "--limit", "10", "--json", "databaseId,event"], cwd=CODE, capture_output=True, text=True)
    if r.returncode:
        return "(the pipeline's runs could not be read: " + (r.stderr.strip().splitlines() or ["no answer"])[-1][:200] + ")"
    for x in json.loads(r.stdout):
        if x["event"] != "pull_request":
            subprocess.run(["gh", "run", "download", str(x["databaseId"]), "--name", "release-results", "--dir", str(to / str(x["databaseId"]))], cwd=CODE, capture_output=True)
    return ""


def status() -> str:
    codes = [kit("status", e) for _ in parts(answers()) for e in ("test", "production")]
    print(send())
    if all(codes):
        raise SystemExit(1)
    return "read"


def send() -> str:
    """Each result once, under the time it was made and what made it: the name is the same on every computer, so nothing is counted twice and
    nothing is refused. .elixa/release/ remembers what was sent."""
    from elixa_send import send_check
    kept = CODE / ".elixa/release"
    kept.mkdir(parents=True, exist_ok=True)
    new, failed = 0, 0
    with tempfile.TemporaryDirectory() as t:
        note = from_pipeline(Path(t))
        if note:
            print(note)
        found = [x for f in [*(CODE / "release/results").glob("*.json"), *(CODE / "release/web/results").glob("*.json"), *Path(t).rglob("*.json")] if isinstance(x := _json(f), dict) and x.get("command") and x.get("at")]
    for data in sorted(found, key=lambda x: x["at"]):
        name = f"release-{re.sub(r'[^0-9]', '', data['at'])[:14]}-{data['command']}" + (f"-{data['environment'][:4]}" if data.get("environment") else "") + ("-web" if data.get("part") == "web" else "")
        if (kept / f"{name}.json").exists():
            continue
        data["kind"] = "release"
        if not send_check(CODE, "RELEASE", name, data):
            failed += 1
            continue
        new += 1
        (kept / f"{name}.json").write_text(json.dumps(data, indent=1))
    return f"{new} new results sent to Elixa" + (f"; {failed} not sent (the reason is above); /devops status sends them again" if failed else "")


def main() -> int:
    todo = {"facts": facts, "settings": settings, "build": build, "check": check, "status": status, "send": send}
    if len(sys.argv) != 2 or sys.argv[1] not in todo:
        print(__doc__)
        return 2
    try:
        print("DONE  " + todo[sys.argv[1]]())
        return 0
    except Refused as e:
        print(f"Refused: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
