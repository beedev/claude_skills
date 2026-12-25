#!/usr/bin/env python3
"""Release this app to a customer's own platform: Kubernetes, kept by Argo CD from a repository of files.

    python3 release/release.py check [--base <commit>|released]   settings, tests, the files, database changes, scan
    python3 release/release.py build [--version <v>]          build the images once, scan them, publish them
    python3 release/release.py preview <environment>          what would change in the platform's repository; changes nothing
    python3 release/release.py prepare <environment> [--version <v>] [--again] [--push]     the change, for a pull request
    python3 release/release.py verify <environment>           does the cluster run exactly these images?
    python3 release/release.py rollback <environment> [--version <v>] [--anyway] [--push]
    python3 release/release.py status <environment>
    python3 release/release.py destroy test [--push]

Nothing here changes the cluster. A person approves the pull request in the platform's repository, and Argo CD brings it in. Without
--push the change stays on this computer, as release/results/<command>-<environment>.patch. With it, it becomes a branch there.
<environment> is test or production; <v> is the commit by default. Production takes only the images that run in test.

The record of a release is release.json, beside the files in the platform's repository. Signing in to the image registry, the platform's
repository and (for verify) the cluster is done before, by the person or the CI tool: nothing here holds a key.

Every command writes one result, release/results/<command>-<environment>.json. Exit 0 done, 1 failed, 2 refused or a
usage error. Needs Python 3.9+, PyYAML, Docker and git; kubectl for verify, when the cluster may be read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import migrations  # noqa: E402
import templating  # noqa: E402
from common import Failed, Refused, Run, accepted, commit, open_facts, scan_findings, secret_name, secret_values, sh, stand_ins, trivy  # noqa: E402

ENVIRONMENTS = ("test", "production")
LIMIT = int(os.environ.get("RELEASE_VERIFY_SECONDS", "600"))        # how long the platform may take to bring a version in
STEADY = int(os.environ.get("RELEASE_STEADY_SECONDS", "20"))        # and how long it must then keep serving
RETRIES = int(os.environ.get("RELEASE_RETRY_SECONDS", "240"))       # how long Argo CD tries a failed database change again
POLL = 3
NAME = r"[a-z][a-z0-9-]*[a-z0-9]"


# ------------------------------------------------------------------------------------------------ settings

def load_settings() -> Dict[str, Any]:
    """Return settings.json, or refuse with every problem in it, so one run shows them all."""
    path = HERE / "settings.json"
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{path} cannot be read: {e}")
    bad: List[str] = []

    def need(where: Any, keys: Dict[str, Any], label: str) -> None:
        for k, kind in keys.items():
            v = where.get(k) if isinstance(where, dict) else None
            if templating.is_open(v):
                bad.append(f"{label}{k}: nobody has said it")
            elif not isinstance(v, kind) or isinstance(v, bool) != (kind is bool):
                bad.append(f"{label}{k} is not {kind.__name__}")
    bad += open_facts(s) + secret_values(s)
    need(s, {"name": str, "registry": str, "parts": list, "platform": dict, "stand_in": dict, "environments": dict}, "")
    if not re.fullmatch(NAME, str(s.get("name"))) or len(str(s.get("name"))) > 30:
        bad.append("name must be 2 to 30 small letters, digits or dashes, starting with a letter")
    parts = [p for p in s.get("parts") or [] if isinstance(p, dict)]
    ids = [str(p.get("id")) for p in parts]
    for p in parts:
        at = f"parts.{p.get('id')}."
        need(p, {"id": str, "context": str, "dockerfile": str, "port": int, "health": str, "tests": str, "paths": list, "run_as": int}, at)
        if not re.fullmatch(NAME, str(p.get("id"))) or p.get("id") in ("ingress", "migrate", "secrets"):
            bad.append(f"{at}id must be small letters, digits or dashes, and not ingress, migrate or secrets")
        if len(str(p.get("id"))) > 30:
            bad.append(f"{at}id is longer than 30 letters")
        if p.get("run_as") == 0:
            bad.append(f"{at}run_as is 0: the image would run as an administrator")
    if not parts or len(set(ids)) != len(ids):
        bad.append("parts: at least one, each with its own id")
    movers = [str(p.get("id")) for p in parts if p.get("migrate")]
    if len(movers) > 1:
        bad.append(f"only one part changes the database, not {', '.join(movers)}")
    if movers and not s.get("migrations"):
        bad.append("migrations: the folder of the database changes is not named")
    if s.get("architecture", "X86_64") not in ("X86_64", "ARM64"):
        bad.append("architecture is X86_64 or ARM64")
    pl = s.get("platform") or {}
    need(pl, {"repository": str, "branch": str, "folder": str, "application": str, "argo": dict}, "platform.")
    if "{environment}" not in str(pl.get("folder")):
        bad.append("platform.folder must hold {environment}, or test and production would share their files")
    st = s.get("stand_in") or {}
    if not st.get("none") and not (st.get("variable") and st.get("value")):
        bad.append('stand_in must name the variable and value that switch the stand-in login on, or say {"none": "why"}')
    for e in ENVIRONMENTS:
        env = (s.get("environments") or {}).get(e)
        if not isinstance(env, dict):
            bad.append(f"environments.{e} is missing")
            continue
        need(env, {"host": str, "namespace": str, "ingress": dict, "parts": dict, "secrets": dict}, f"environments.{e}.")
        how = env.get("secrets") or {}
        if any(p.get("secrets") for p in parts):
            if how.get("how") not in ("external-secrets", "existing"):
                bad.append(f'environments.{e}.secrets.how is "external-secrets" (from the secret store) or "existing" (the platform team makes it)')
            need(how, {"name": str, **({"store": str, "store_kind": str, "key": str} if how.get("how") == "external-secrets" else {})}, f"environments.{e}.secrets.")
        for p in parts:
            size = (env.get("parts") or {}).get(p.get("id")) or {}
            need(size, {"copies": int, "cpu": str, "memory": str}, f"environments.{e}.parts.{p.get('id')}.")
            most = size.get("max_copies")
            if not isinstance(size.get("copies"), int):
                pass                                                   # said above
            elif size["copies"] < 1:
                bad.append(f"environments.{e}.parts.{p.get('id')}.copies is less than 1: nothing would run")
            elif most is not None and (not isinstance(most, int) or most < size["copies"]):
                bad.append(f"environments.{e}.parts.{p.get('id')}.max_copies is less than copies")
            values = {**(p.get("environment") or {}), **(env.get("environment") or {}), **(size.get("environment") or {})}
            for k, v in values.items():
                if templating.is_open(v):
                    bad.append(f"environments.{e}: {k}: nobody has said it")
                elif secret_name(k):
                    bad.append(f"environments.{e}: {k} looks like a secret. Put its name in the part's secrets; the value lives in the secret store")
            if e == "production":
                if size.get("copies") == 1 and not size.get("one_copy_because"):
                    bad.append(f"environments.production.parts.{p.get('id')}: one copy means it is away at every change. Use 2, or write one_copy_because")
                var = st.get("variable")
                if var and var in {**values, **{k: "" for k in (p.get("environment") or {})}} and (values.get(var) is None or plain(values[var]) == plain(st.get("value"))):
                    bad.append(f"production must set {var} to its real sign-in, not to the stand-in login")
        if e == "production" and st.get("variable") and not any(
                st["variable"] in {**(p.get("environment") or {}), **(env.get("environment") or {}),
                                   **(((env.get("parts") or {}).get(p.get("id")) or {}).get("environment") or {})} for p in parts):
            bad.append(f"production must set {st['variable']} to its real sign-in (it is not set)")
    envs = [x for x in (s.get("environments") or {}).values() if isinstance(x, dict)]
    if len(envs) == 2 and envs[0].get("namespace") == envs[1].get("namespace") and argo(s, "test").get("server") == argo(s, "production").get("server"):
        bad.append("test and production have the same namespace on the same cluster: a test release would replace production. Give each its own")
    if len(envs) == 2 and envs[0].get("host") == envs[1].get("host"):
        bad.append("test and production have the same host")
    if bad:
        raise Refused("settings.json has problems:\n  - " + "\n  - ".join(dict.fromkeys(bad)))
    return s


def argo(s: Dict[str, Any], env: str) -> Dict[str, Any]:
    """Argo CD's settings. An environment on a cluster of its own says what differs in environments.<name>.argo."""
    return {**((s.get("platform") or {}).get("argo") or {}), **(((s.get("environments") or {}).get(env) or {}).get("argo") or {})}


def plain(v: Any) -> str:
    """A value as the app reads it: true, not Python's True."""
    return json.dumps(v) if isinstance(v, bool) else str(v)


def shapes(s: Dict[str, Any]) -> Dict[str, Any]:
    """The customer's file shapes, or the kit's own: templates.json with its folder."""
    d = REPO / s["platform"]["templates"] if s["platform"].get("templates") else HERE / "templates"
    try:
        return {**json.loads((d / "templates.json").read_text(encoding="utf-8")), "at": d}
    except (OSError, ValueError) as e:
        raise Refused(f"{d / 'templates.json'} cannot be read: {e}")


def facts(s: Dict[str, Any], env: str, version: str, images: Dict[str, str], migrate: bool = True) -> Dict[str, Any]:
    """Everything a template may ask for, for one environment and one version."""
    e, pl = s["environments"][env], s["platform"]
    put = lambda t: t.format(environment=env, name=s["name"])                                                       # noqa: E731
    parts, paths = [], []
    for p in s["parts"]:
        size = e["parts"][p["id"]]
        parts.append({**{k: v for k, v in p.items() if k not in ("tests", "context", "dockerfile")}, **{k: v for k, v in size.items() if k != "environment"},
                      "image": images[p["id"]], "many": size["copies"] > 1 or bool(size.get("max_copies")), "secrets": p.get("secrets") or [],
                      "start_tries": max(5, int(p.get("start_seconds", 60)) // 2),
                      "writable": [{"path": w, "name": re.sub(r"\W+", "-", w).strip("-")} for w in ["/tmp", *(p.get("writable") or [])]],
                      "environment": {k: plain(v) for k, v in {**(p.get("environment") or {}), **(e.get("environment") or {}), **(size.get("environment") or {})}.items()}})
        paths += [{"path": x, "part": p["id"]} for x in p["paths"]]
    mover = next((p for p in parts if p.get("migrate")), None)
    how = e["secrets"]
    secret = list(dict.fromkeys(k for p in parts for k in p["secrets"]))
    for p in parts:                                    # everything that makes this part what it is: a running copy is compared by it, not by its image alone
        p["mark"] = hashlib.sha256(json.dumps([p, version, how.get("name"), e.get("pull_secret")], sort_keys=True).encode()).hexdigest()[:16]
    ingress = {**e["ingress"], **({"annotations": {k: plain(v) for k, v in e["ingress"]["annotations"].items()}} if e["ingress"].get("annotations") else {})}
    cd, scaled = argo(s, env), [{"id": p["id"]} for p in parts if p.get("max_copies")]
    options = (["CreateNamespace=true"] if cd.get("create_namespace") else []) + (["RespectIgnoreDifferences=true"] if scaled else [])
    return {"name": s["name"], "environment": env, "scaled": scaled, "sync_options": options, "version": version, "host": e["host"], "namespace": e["namespace"], "ingress": ingress,
            "parts": parts, "paths": sorted(paths, key=lambda x: -len(x["path"])), "pull_secret": e.get("pull_secret"), "secrets": secret,
            "secret_name": how.get("name"), "external_secrets": bool(secret) and how.get("how") == "external-secrets",
            "secret_store": {"kind": how.get("store_kind"), "name": how.get("store"), "key": how.get("key")},
            "migrate": {**mover, "command": mover["migrate"]} if mover and migrate else None, "repository": pl["repository"], "branch": pl["branch"],
            "folder": put(pl["folder"]), "application": put(pl["application"]), "argo": cd, "removable": env == "test", "customer": s.get("customer") or {}}


def files(s: Dict[str, Any], env: str, version: str, images: Dict[str, str], migrate: bool = True) -> Dict[str, str]:
    """{path in the platform's repository: text}. Refuses with every fact the shapes ask for and nobody gave."""
    f, sh_, out, gone = facts(s, env, version, images, migrate), shapes(s), {}, []
    for t in sh_["files"]:
        if t.get("if") and not templating.look(f, t["if"]):
            continue
        text = (sh_["at"] / t["template"]).read_text(encoding="utf-8")
        for part in (f["parts"] if t.get("each") == "parts" else [None]):
            to = t["to"].format(folder=f["folder"], application=f["application"], name=s["name"], environment=env, part=(part or {}).get("id"))
            if Path(to).is_absolute() or ".." in Path(to).parts:
                raise Refused(f"{t['template']}: {to} is outside the platform's repository")
            try:
                out[to] = templating.fill(text, {**f, "part": part} if part else f)
            except templating.Open as e:
                gone.append(f"{e.name} (for {to})")
            except ValueError as e:
                raise Refused(f"{t['template']}: {e}")
    if gone:
        raise Refused("nobody has said:\n  - " + "\n  - ".join(gone))
    import yaml
    for to, text in out.items():
        if to.endswith((".yaml", ".yml")):
            try:
                list(yaml.safe_load_all(text))
            except yaml.YAMLError as e:
                raise Refused(f"{to} is not good YAML: {e}")
    return out


# ------------------------------------------------------------------------------------------------ the platform's repository

class Platform:
    """A copy of the platform's repository in a folder of its own, thrown away afterwards."""

    def __init__(self, s: Dict[str, Any], folder: str):
        self.s, self.d = s, Path(folder) / "platform"
        # the whole history: going back reads the versions before. A person or the CI tool has signed in
        sh(["git", "clone", "-q", "--branch", s["platform"]["branch"], s["platform"]["repository"], str(self.d)])

    def git(self, *a: str, ok: tuple = (0,)) -> str:
        return sh(["git", *a], cwd=self.d, ok=ok)

    def record_path(self, env: str) -> str:
        return self.s["platform"]["folder"].format(environment=env, name=self.s["name"]) + "/release.json"

    def record(self, env: str, at: Optional[str] = None) -> Optional[Dict[str, Any]]:
        p = self.record_path(env)
        if at is None:
            f = self.d / p
            return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
        r = subprocess.run(["git", "show", f"{at}:{p}"], cwd=self.d, capture_output=True, text=True)
        return json.loads(r.stdout) if r.returncode == 0 else None

    def history(self, env: str) -> List[Dict[str, Any]]:
        """The released versions, newest first, each once, as it last was; "at" is the commit that holds its files."""
        seen: List[Dict[str, Any]] = []
        for c in self.git("log", "--format=%H", "--", self.record_path(env)).split():
            r = self.record(env, c)
            if r and r["version"] not in [x["version"] for x in seen]:
                seen.append({**r, "at": c})
        return seen

    def write(self, env: str, new: Dict[str, str]) -> None:
        """The environment's files become exactly these; what an earlier version had and this one has not goes away."""
        had = (self.record(env) or {}).get("files") or []
        other = next(e for e in ENVIRONMENTS if e != env)
        both = sorted(set(new) & {*((self.record(other) or {}).get("files") or []), self.record_path(other)})
        if both:
            raise Refused(f"{other} has the same files: {', '.join(both)}. A release to {env} would change {other}. Put {{environment}} in their names (templates.json)")
        for p in had:
            if p not in new:
                (self.d / p).unlink(missing_ok=True)
        for p, text in new.items():
            f = self.d / p
            if f.is_file() and p not in had and f.name != "release.json" and f.read_text(encoding="utf-8") != text:
                raise Refused(f"{p} is already in the platform's repository and was not written by this kit. Someone made it by hand: agree with the platform team first")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        self.git("add", "-A")


def propose(r: Run, p: Platform, what: str, branch: str, title: str, body: List[str], push: bool) -> str:
    """The staged change as a patch, and as a branch in the platform's repository when asked."""
    r.proposed = True
    diff = p.git("diff", "--cached")
    if not diff.strip():
        return "nothing to change: the platform's repository already asks for this"
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / f"{what}.patch").write_text(diff, encoding="utf-8")
    (out / f"{what}.md").write_text("# " + title + "\n\n" + "\n".join(body) + "\n", encoding="utf-8")
    n = len(p.git("diff", "--cached", "--name-only").split())
    if not push:
        return f"{title}: {n} files, in release/results/{what}.patch. Not sent: --push makes the branch"
    who = ["-c", f"user.name={os.environ.get('RELEASE_BY') or 'release'}", "-c", "user.email=release@localhost"]
    p.git("checkout", "-q", "-b", branch)
    p.git(*who, "commit", "-qm", title + "\n\n" + "\n".join(body))
    p.git("push", "-q", "origin", branch)
    r.steps.append({"name": "branch", "ok": True, "seconds": 0, "detail": branch})
    return f"{title}: {n} files on the branch {branch}. Open the pull request with release/results/{what}.md; the platform's people approve it"


def database(rec: Optional[Dict[str, Any]]) -> List[str]:
    """The changes this environment's database has and an older version may not be able to live with. "one_way" is what the version's own code knows."""
    return (rec or {}).get("database", (rec or {}).get("one_way")) or []


def body(s: Dict[str, Any], env: str, rec: Dict[str, Any], before: Optional[Dict[str, Any]]) -> List[str]:
    shape = shapes(s)
    out = [f"Version {rec['version']} of {s['name']} for {env}" + (f", in place of {before['version']}." if before else ", the first one."), ""]
    if not shape.get("approved_by"):
        out += ["**These files were drafted from a sample and never used.** Please review their shape, not only the values.", ""]
    out += ["Images:", *[f"- {k}: `{v}`" for k, v in rec["images"].items()], ""]
    new = [x for x in rec["one_way"] if x not in database(before)]
    out += [f"This version changes the database in a way the one before cannot live with: {', '.join(new)}. Going back needs a person's check.", ""] if new else []
    out += ["When this is merged, Argo CD brings it in: the database change first, then the new version, one copy at a time. If the database change "
            "fails, or a new copy never becomes ready, the copies that serve now keep serving."]
    return out


# ------------------------------------------------------------------------------------------------ the commands

DUMMY = "sha256:" + "0" * 64


def image_name(s: Dict[str, Any], part: str) -> str:
    return f"{s['registry'].rstrip('/')}/{s['name']}-{part}"


def check(r: Release, base: Optional[str]) -> str:
    """Everything that can be known before anything is built. Runs every check, then reports them together."""
    def tests() -> str:
        for p in r.s["parts"]:
            sh(["sh", "-c", p["tests"]])
        return "passed"

    def written() -> str:
        """Both environments' files, and what the security scan says about them."""
        with tempfile.TemporaryDirectory(dir=HERE) as t:                # under the repository: Docker on a Mac shares it
            n = 0
            seen_: Dict[str, str] = {}
            for env in ENVIRONMENTS:
                for to, text in files(r.s, env, "check", {p["id"]: f"{image_name(r.s, p['id'])}@{DUMMY}" for p in r.s["parts"]}).items():
                    if seen_.setdefault(to, env) != env:
                        raise Refused(f"test and production would write the same file, {to}. Put {{environment}} in its name (templates.json)")
                    f = Path(t) / env / to
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(text, encoding="utf-8")
                    n += 1
            found = scan_findings(trivy("config", "--skip-check-update", "--format", "json", *accepted(Path(t)), "/src", folder=Path(t)))
            if found:
                raise Failed("\n  - ".join(["the files would be unsafe:", *found]))
            return f"{n} files"

    def changes() -> str:
        if not r.s.get("migrations"):
            return "no database"
        since = base
        if base == "released":
            with tempfile.TemporaryDirectory() as t:
                cur = Platform(r.s, t).record("test")
            if not cur:
                return "nothing is released in test, so no running version can break"
            since = cur["commit"]
        found = migrations.check(REPO / r.s["migrations"], since)
        bad = [f"{x['file']}: {f}" for x in found if not x["allowed"] for f in x["findings"]]
        if bad:
            raise Failed("the version running now could not live with these database changes:\n  - " + "\n  - ".join(bad)
                         + "\nAdd now, remove in a later release; or a person writes 'release-allow: <reason>' in the file")
        return "; ".join(f"{x['file']} ALLOWED: {x['allowed']}" for x in found) or "safe to go back"

    def scan() -> str:
        found = scan_findings(trivy("fs", "--scanners", "vuln,secret,misconfig", "--skip-check-update", "--format", "json",
                                    "--skip-dirs", "**/node_modules", "--skip-dirs", "release/templates", *accepted(REPO), "/src", folder=REPO))
        if found:
            raise Failed("\n  - ".join(["the security scan found:", *found]))
        return "nothing to fix"

    failed = []
    for name, fn in (("unit tests", tests), ("the platform's files", written), ("database changes", changes), ("security scan", scan)):
        try:
            r.step(name, fn)
        except (Failed, Refused, ValueError) as e:
            failed.append(name)
            print(f"  NOT OK: {e}", flush=True)
    if failed:
        raise Failed(f"not ready: {', '.join(failed)}")
    return "ready to release"


def published(name: str, version: str) -> Optional[str]:
    """The fingerprint the registry holds for this version, or None."""
    x = subprocess.run(["docker", "buildx", "imagetools", "inspect", f"{name}:{version}", "--format", "{{json .Manifest}}"], capture_output=True, text=True)
    if x.returncode == 0:
        return json.loads(x.stdout)["digest"]
    if re.search(r"(?i)not found|manifest unknown|does not exist", x.stderr):
        return None
    raise Failed(f"the registry does not say whether {name}:{version} is there: {x.stderr.strip()[-300:]}")


def build(r: Release) -> str:
    """Build each image once, scan it, publish it. A version that is there already is used as it is."""
    platform = {"X86_64": "linux/amd64", "ARM64": "linux/arm64"}[r.s.get("architecture", "X86_64")]
    todo = [p for p in r.s["parts"] if not published(image_name(r.s, p["id"]), r.version)]
    if not todo:
        return f"{r.version} was already built; the same images are used"

    def make() -> str:
        for p in todo:
            sh(["docker", "build", "--platform", platform, "--provenance=false", "--sbom=false", "-t", f"{image_name(r.s, p['id'])}:{r.version}",
                "-f", str(REPO / p["dockerfile"]), str(REPO / p["context"])])
        return platform

    def scan() -> str:
        for p in todo:
            with tempfile.TemporaryDirectory(dir=HERE) as t:
                sh(["docker", "save", "-o", f"{t}/image.tar", f"{image_name(r.s, p['id'])}:{r.version}"])
                found = scan_findings(trivy("image", "--input", "/src/image.tar", "--scanners", "vuln,secret", "--format", "json", *accepted(Path(t)), folder=Path(t)))
            if found:
                raise Failed("\n  - ".join([f"the image of {p['id']} has:", *found]) + "\nUpdate the base image or the package. If that must wait, a person "
                             "accepts it in release/accepted-risks.yaml, with a reason and an end date")
        return "nothing to fix"

    def publish() -> str:
        for p in todo:
            sh(["docker", "push", "-q", f"{image_name(r.s, p['id'])}:{r.version}"])
        return ", ".join(p["id"] for p in todo)

    r.step("build the images", make)
    r.step("scan the images", scan)
    r.step("publish the images", publish)
    return f"built {r.version}"


def new_record(r: Release, images: Dict[str, str], commit_: str) -> Dict[str, Any]:
    one_way = [x["file"] for x in migrations.check(REPO / r.s["migrations"])] if r.s.get("migrations") else []
    return {"version": r.version, "commit": commit_, "images": images, "one_way": one_way}


def planned(r: Release, p: Platform) -> Dict[str, Any]:
    """The record of the version this environment would get."""
    if r.env == "test":
        images = {}
        for x in r.s["parts"]:
            name = image_name(r.s, x["id"])
            d = published(name, r.version)
            if not d:
                raise Refused(f"{r.version} is not built: release.py build --version {r.version}")
            images[x["id"]] = f"{name}@{d}"
        return new_record(r, images, sh(["git", "rev-parse", "HEAD"]).strip())
    seen = p.record("test")
    if not seen or seen["version"] != r.version:
        raise Refused(f"production takes the version that is in test, and that is {seen['version'] if seen else 'none'}, not {r.version}")
    if sorted(seen["images"]) != sorted(x["id"] for x in r.s["parts"]):
        raise Refused("the parts changed since the version in test: release to test first")
    return {k: seen[k] for k in ("version", "commit", "images", "one_way")}


def put(r: Release, p: Platform, rec: Dict[str, Any]) -> None:
    """Write a version's files, and the record of it."""
    new = files(r.s, r.env, rec["version"], rec["images"])
    without, before = files(r.s, r.env, rec["version"], rec["images"], migrate=False), p.record(r.env) or {}
    marks = {x["id"]: x["mark"] for x in facts(r.s, r.env, rec["version"], rec["images"])["parts"]}
    rec = {**rec, "files": sorted(new), "written_by": "elixa release kit", "database": sorted({*database(before), *rec["one_way"]}),
           "left": [x for x in before.get("left") or [] if x != rec["version"]],
           # a customer's own shape may leave the mark out: then only the image can be compared
           "marks": {k: m for k, m in marks.items() if any(m in t for t in new.values())},
           # what differs when these files come back later without their database change; None: the file is left out
           "way_back": {f: without.get(f) for f in new if without.get(f) != new[f]}}
    p.write(r.env, {**new, p.record_path(r.env): json.dumps(rec, indent=1) + "\n"})


def preview(r: Release) -> str:
    with tempfile.TemporaryDirectory() as t:
        p = Platform(r.s, t)
        images = {x["id"]: f"{image_name(r.s, x['id'])}@{DUMMY}" for x in r.s["parts"]}
        now = p.record(r.env)
        put(r, p, {"version": "preview", "commit": "", "images": images, "one_way": []})
        diff = p.git("diff", "--cached")
        (HERE / "results").mkdir(exist_ok=True)
        (HERE / "results" / "preview.txt").write_text(diff, encoding="utf-8")
        n = p.git("diff", "--cached", "--name-only").split()
    return f"{len(n)} files would change in the platform's repository ({'now ' + now['version'] if now else 'the first release'}); see release/results/preview.txt"


def branch_name(r: Release, what: str) -> str:
    """Each proposal has a branch of its own: one that is still open, or was never deleted, is not in the way."""
    return f"release/{r.s['name']}-{what}-{datetime.now(timezone.utc):%m%d-%H%M%S}"


def prepare(r: Release, push: bool, again: bool = False) -> str:
    with tempfile.TemporaryDirectory() as t:
        p = Platform(r.s, t)
        rec = planned(r, p)
        tries = (p.record(r.env) or {}).get("tries", 1) if (p.record(r.env) or {}).get("version") == rec["version"] else 1
        if tries + again > 1:                                          # a new commit is what makes Argo CD start over
            rec["tries"] = tries + again
        if r.env == "production":
            r.step("test runs it", lambda: serving(r, "test", p.record("test")))
            e = r.s["environments"]["production"]
            r.step("no stand-in for an outside service", lambda: stand_ins({k: v for x in r.s["parts"] for k, v in {
                **(x.get("environment") or {}), **(e.get("environment") or {}), **(e["parts"][x["id"]].get("environment") or {})}.items()}))
        before = p.record(r.env)
        put(r, p, rec)
        return propose(r, p, f"prepare-{r.env}", branch_name(r, f"{r.env}-{rec['version']}"), f"{r.s['name']} {rec['version']} to {r.env}",
                       body(r.s, r.env, rec, before), push)


def rollback(r: Release, anyway: bool, push: bool) -> str:
    with tempfile.TemporaryDirectory() as t:
        p = Platform(r.s, t)
        past = p.history(r.env)
        if not past:
            raise Refused(f"{r.env} has no release")
        now = past[0]
        left = now.get("left") or []                               # versions somebody already went back from are not offered again
        old = next((x for x in past[1:] if (x["version"] == r.version if r.version else x["version"] not in left)), None)
        if old is None:
            raise Refused(f"{r.version} was never released in {r.env}" if r.version else f"{r.env} has no earlier version to go back to"
                          + (f". Somebody already went back from {', '.join(left)}; name one with --version if you want it" if left else ""))
        blocked = [x for x in database(now) if x not in old["one_way"]]
        if blocked and not anyway:
            raise Refused(f"{old['version']} cannot read the database any more: {', '.join(blocked)}. Release a repaired version instead. If a person has "
                          "checked that it can, add --anyway")
        r.version = old["version"]
        # the files it ran with, not today's settings with the old image. The database keeps what the newer version added, so the old
        # version's change must not run, and what cannot be undone stays written down
        back = old.get("way_back") or {}
        new = {f: back[f] if f in back else p.git("show", f"{old['at']}:{f}") for f in old["files"]}
        new = {f: x for f, x in new.items() if x is not None}
        rec = {**{k: v for k, v in old.items() if k not in ("at", "tries")}, "files": sorted(new), "way_back": {}, "database": database(now),
               "left": [*[x for x in left if x != old["version"]], now["version"]]}
        p.write(r.env, {**new, p.record_path(r.env): json.dumps(rec, indent=1) + "\n"})
        text = [f"Back from {now['version']} to {old['version']} in {r.env}, with the settings it ran with then.", "", "The database is not changed."]
        return propose(r, p, f"rollback-{r.env}", branch_name(r, f"{r.env}-back-to-{old['version']}"), f"{r.s['name']} back to {old['version']} in {r.env}", text, push)


def destroy(r: Release, push: bool) -> str:
    if r.env != "test":
        raise Refused("production is removed by hand, by the platform's people, or not at all")
    with tempfile.TemporaryDirectory() as t:
        p = Platform(r.s, t)
        now = p.record("test")
        if not now:
            return "test has no files in the platform's repository"
        p.write("test", {})
        (p.d / p.record_path("test")).unlink(missing_ok=True)
        p.git("add", "-A")
        return propose(r, p, "destroy-test", branch_name(r, "remove-test"), f"Remove {r.s['name']} from test",
                       ["Argo CD then deletes everything it made for this environment. The database and the secrets in the store are not touched."], push)


# ------------------------------------------------------------------------------------------------ what really runs

def cluster(r: Release, env: str, *a: str) -> Any:
    x = r.s["environments"][env].get("kube_context")
    return json.loads(sh(["kubectl", "--context", x, "--namespace", r.s["environments"][env]["namespace"], "--request-timeout=20s", *a, "-o", "json"]))


class ChangeFailed(Failed):
    """The database change failed, so Argo CD did not start the new version."""


def least(r: Release, env: str, name: str) -> int:
    """The fewest copies its autoscaler allows. A new part starts with one, and the autoscaler adds the others only some seconds later."""
    found = cluster(r, env, "get", "hpa", "--field-selector", f"metadata.name={name}")["items"]
    return max([h["spec"].get("minReplicas", 1) for h in found], default=0)


def runs(r: Release, env: str, rec: Dict[str, Any]) -> List[str]:
    """What does not yet run as asked, [] when everything does. Reads only."""
    wrong = []
    for part, image in rec["images"].items():
        name = f"{r.s['name']}-{part}"
        try:
            d = cluster(r, env, "get", "deployment", name)
        except Failed as e:
            if "not found" in str(e).lower():
                wrong.append(f"{part}: not there yet")
                continue
            raise
        asked = d["spec"]["template"]["spec"]["containers"][0]["image"]
        st, want = d.get("status") or {}, max(d["spec"].get("replicas", 1), least(r, env, name))
        mark = (d["metadata"].get("annotations") or {}).get("elixa.release/mark")
        if asked == image and (rec.get("marks") or {}).get(part, mark) != mark:
            wrong.append(f"{part}: the image is right, but it still has another version's settings, or older ones")
        elif asked != image:
            wrong.append(f"{part}: still asks for {asked.rsplit('@', 1)[-1][:19]}, not {image.rsplit('@', 1)[-1][:19]}")
        elif st.get("observedGeneration", 0) < d["metadata"]["generation"] or st.get("updatedReplicas", 0) < want or st.get("availableReplicas", 0) < want \
                or st.get("replicas", 0) != want:
            why = ""
            for pod in cluster(r, env, "get", "pods", "-l", f"app.kubernetes.io/name={name}")["items"]:
                for c in (pod.get("status") or {}).get("containerStatuses") or []:
                    w = (c.get("state") or {}).get("waiting") or (c.get("lastState") or {}).get("terminated") or {}
                    if w.get("reason") not in (None, "ContainerCreating", "Completed"):
                        why = f" ({w['reason']}: {(w.get('message') or '').strip()[:200]})"
            wrong.append(f"{part}: {st.get('availableReplicas', 0)} of {want} copies ready, {st.get('updatedReplicas', 0)} of the new version{why}")
    if wrong:
        for j in cluster(r, env, "get", "jobs")["items"]:
            if j["metadata"]["name"] == f"{r.s['name']}-migrate" and (j["metadata"].get("labels") or {}).get("app.kubernetes.io/version") == rec["version"] and any(c["type"] == "Failed" and c["status"] == "True" for c in (j.get("status") or {}).get("conditions") or []):
                raise ChangeFailed(f"the database change of {rec['version']} failed; the version before keeps serving")
    return wrong


def seen(r: Release, env: str, parts: List[str]) -> Optional[str]:
    """The one version every part runs, with every copy ready; None when it is a mix, or not all there."""
    found = set()
    for p in parts:
        items = cluster(r, env, "get", "deployment", "--field-selector", f"metadata.name={r.s['name']}-{p}")["items"]
        for d in items:
            st, want = d.get("status") or {}, d["spec"].get("replicas", 1)
            whole = want > 0 and st.get("observedGeneration", 0) >= d["metadata"]["generation"] \
                and all(st.get(k, 0) == want for k in ("replicas", "updatedReplicas", "availableReplicas"))
            found.add(d["metadata"]["labels"].get("app.kubernetes.io/version") if whole else None)
        if not items:
            found.add(None)
    return found.pop() if len(found) == 1 else None


def answers(r: Release, env: str) -> str:
    """The address people use: is it up, and is it no stand-in?"""
    e = r.s["environments"][env]
    p = r.s["parts"][0]
    url = f"{e.get('scheme', 'https')}://{e['host']}{e.get('health_path') or p['health']}"
    try:
        with urllib.request.urlopen(url, timeout=15, context=ssl.create_default_context()) as a:
            if a.headers.get("X-Elixa-Stub"):
                raise Failed(f"{url} is a stand-in, not the app")
            return f"{url} answers {a.status}"
    except (urllib.error.URLError, OSError) as x:
        raise Failed(f"{url} does not answer: {x}")


def serving(r: Release, env: str, rec: Optional[Dict[str, Any]]) -> str:
    if not rec:
        raise Refused(f"{env} has no release in the platform's repository")
    if not r.s["environments"][env].get("kube_context"):
        said = answers(r, env)
        raise Failed(f"{said}, but nobody gave access to read the cluster (environments.{env}.kube_context), so whether it is {rec['version']} is not known")
    end, good_since, wrong, failed_since = time.time() + LIMIT, None, [], None
    while True:
        try:
            wrong, failed = runs(r, env, rec), None
        except ChangeFailed as x:
            wrong, failed = [str(x)], x
            failed_since = failed_since or time.time()
        if failed and time.time() - failed_since > RETRIES:            # Argo CD tries again by itself, and the database may be back by then
            raise failed
        if wrong:
            good_since = None
            if time.time() > end:
                raise Failed(f"{rec['version']} does not serve in {env}:\n  - " + "\n  - ".join(wrong + (["its database change failed; Argo CD may still be trying it again"] if failed_since and not failed else [])))
        else:
            good_since = good_since or time.time()
            if time.time() - good_since >= STEADY:
                break
        time.sleep(POLL)
    said = "" if r.s["environments"][env].get("address_check") is False else "; " + answers(r, env)
    if env == r.env:                                                # production is prepared after a look at test
        r.serving = rec["version"]
    whole = "the released image and settings" if len(rec.get("marks") or {}) == len(rec["images"]) else "the released image (these files carry no mark, so the settings were not compared)"
    return f"{rec['version']} serves in {env}: every copy runs {whole}{said}"


def verify(r: Release) -> str:
    with tempfile.TemporaryDirectory() as t:
        rec = Platform(r.s, t).record(r.env)
    r.version = (rec or {}).get("version")
    return r.step("verify", lambda: serving(r, r.env, rec)) or ""


def status(r: Release) -> str:
    with tempfile.TemporaryDirectory() as t:
        p = Platform(r.s, t)
        past = p.history(r.env) if p.record(r.env) else []
    if not past:
        return f"{r.env}: not released"
    r.version = past[0]["version"]
    line = f"{r.env}: the platform's repository asks for {past[0]['version']}" + (f" (before: {', '.join(x['version'] for x in past[1:4])})" if past[1:] else "")
    if not r.s["environments"][r.env].get("kube_context"):
        return line + "; what runs is not known: no access to read the cluster"
    try:
        wrong = runs(r, r.env, past[0])
    except ChangeFailed as e:
        wrong = [str(e)]
    r.serving = seen(r, r.env, list(past[0]["images"])) if wrong else r.version
    if wrong and r.serving:
        wrong.append(f"{r.serving} runs")
    return line + ("; not all of it runs: " + "; ".join(wrong) if wrong else "; it runs")


class Release(Run):
    def __init__(self, command: str, environment: Optional[str]):
        super().__init__(command, environment)
        self.s = load_settings()


def main(argv: Optional[List[str]] = None) -> int:
    a_ = argparse.ArgumentParser(prog="release.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a_.add_argument("command", choices=["check", "build", "preview", "prepare", "deploy", "verify", "rollback", "status", "destroy"])
    a_.add_argument("environment", nargs="?", choices=ENVIRONMENTS)
    a_.add_argument("--version")
    a_.add_argument("--base", help="check: read only the database changes added since this commit; 'released': since the version now in test")
    a_.add_argument("--anyway", action="store_true", help="rollback: a person has checked that the old version can read the database")
    a_.add_argument("--again", action="store_true", help="prepare: the same version once more, after Argo CD gave up on it")
    a_.add_argument("--push", action="store_true", help="prepare, rollback, destroy: send the change to the platform's repository as a branch")
    a = a_.parse_args(argv)
    if (a.command in ("check", "build")) == bool(a.environment):
        a_.error(f"{a.command} takes {'no' if a.environment else 'an'} environment: test or production")
    r = None
    try:
        r = Release(a.command, a.environment)
        if a.command == "deploy":
            raise Refused("the platform deploys, not this kit: prepare makes the pull request, and Argo CD brings it in when it is approved")
        if a.version and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,30}[a-z0-9]", a.version):
            raise Refused("a version is 2 to 32 small letters, digits, dots and dashes")
        r.version = a.version or (commit() if a.command in ("build", "prepare") else None)
        summary = {"check": lambda: check(r, a.base), "build": lambda: build(r), "preview": lambda: preview(r), "prepare": lambda: prepare(r, a.push, a.again),
                   "verify": lambda: verify(r), "rollback": lambda: rollback(r, a.anyway, a.push), "status": lambda: status(r),
                   "destroy": lambda: destroy(r, a.push)}[a.command]()
        res, code = r.result(True, summary), 0
    except Refused as e:
        res, code = (r or Run(a.command, a.environment)).result(False, f"Refused: {e}"), 2
    except Exception as e:
        text = str(e) if isinstance(e, (Failed, ValueError)) else f"{type(e).__name__}: {e}"
        res, code = (r or Run(a.command, a.environment)).result(False, f"Failed: {text}"), 1
    print(("DONE  " if code == 0 else "") + res["summary"])
    return code


if __name__ == "__main__":
    sys.exit(main())
