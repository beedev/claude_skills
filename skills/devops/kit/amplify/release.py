#!/usr/bin/env python3
"""Release this app's web part (finished files) to AWS Amplify Hosting. The backend has release files of its own.

    python3 release/web/release.py check                     settings, tests, both environments' build, Terraform, scan
    python3 release/web/release.py build [--version <v>]     build once for each environment from this commit, and keep the files
    python3 release/web/release.py preview <environment>     what a release would change in AWS; changes nothing
    python3 release/web/release.py deploy <environment> [--version <v>]
    python3 release/web/release.py verify <environment>      does the released version really serve?
    python3 release/web/release.py rollback <environment> [--version <v>]
    python3 release/web/release.py status <environment>
    python3 release/web/release.py destroy test

<environment> is test or production; <v> is the commit by default. Production takes only a version that passed in test. A web app's
addresses are fixed into its files when it is built, so each environment has files of its own, from the same commit.

Signing in to AWS is done before, by the person or the CI tool. Every command writes one result, release/web/results/<command>-<environment>.json.
Exit 0 done, 1 failed, 2 refused or a usage error. Needs Python 3.9+, boto3, Terraform 1.11+, git and Docker (for the scan).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ipaddress
import json
import os
import re
import sys
import tarfile
import tempfile
import time
import subprocess
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
INFRA = HERE / "infra"
sys.path.insert(0, str(HERE))
from common import REPO, Failed, Refused, Run, accepted, commit, open_facts, scan_findings, secret_name, secret_values, sh, stand_ins, trivy  # noqa: E402

ENVIRONMENTS = ("test", "production")
LIMIT = int(os.environ.get("RELEASE_VERIFY_SECONDS", "300"))
VERSION_FILE = "release-version.txt"


# ------------------------------------------------------------------------------------------------ settings

def values(s: Dict[str, Any], env: str) -> Dict[str, str]:
    """What the build of this environment is told."""
    return {k: json.dumps(v) if isinstance(v, bool) else str(v) for k, v in {**(s["web"].get("environment") or {}), **(s["environments"][env].get("environment") or {})}.items()}


def load_settings() -> Dict[str, Any]:
    """Return settings.json, or refuse with every problem in it, so one run shows them all."""
    path = HERE / "settings.json"
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{path} cannot be read: {e}")
    bad = open_facts(s) + secret_values(s)

    def need(where: Any, keys: Dict[str, Any], label: str) -> None:
        for k, kind in keys.items():
            v = where.get(k) if isinstance(where, dict) else None
            if v is None or v == "":
                bad.append(f"{label}{k}: nobody has said it")
            elif not isinstance(v, kind):
                bad.append(f"{label}{k} is not {kind.__name__}")
    need(s, {"name": str, "region": str, "state_bucket": str, "web": dict, "stand_in": dict, "environments": dict}, "")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,28}[a-z0-9]", str(s.get("name"))):
        bad.append("name must be 2 to 30 small letters, digits or dashes, starting with a letter")
    w, envs = s.get("web") or {}, s.get("environments") or {}
    need(w, {"folder": str, "install": str, "tests": str, "build": str, "output": str}, "web.")
    for k in ("folder", "output"):
        if Path(str(w.get(k))).is_absolute() or ".." in Path(str(w.get(k))).parts:
            bad.append(f"web.{k} must be a folder inside the repository")
    st = s.get("stand_in") or {}
    if not st.get("none") and not (st.get("variable") and st.get("value")):
        bad.append('stand_in must name the variable and value that switch the stand-in login on, or say {"none": "why"}')
    for e in ENVIRONMENTS:
        env = envs.get(e)
        if not isinstance(env, dict):
            bad.append(f"environments.{e} is missing")
            continue
        need(env, {"environment": dict}, f"environments.{e}.")
        if env.get("domain"):
            need(env["domain"], {"name": str, "prefix": str}, f"environments.{e}.domain.")
        for k in {**(w.get("environment") or {}), **(env.get("environment") or {})}:
            if secret_name(k):
                bad.append(f"{k} looks like a secret. Everything a web app is built with can be read by everyone who opens it")
        ranges = env.get("allowed_cidrs")
        if ranges is not None and not (isinstance(ranges, list) and ranges):
            bad.append(f"environments.{e}.allowed_cidrs must be a list of address ranges; leave it out for a site everyone may open")
        for c in ranges if isinstance(ranges, list) else []:
            try:
                net = ipaddress.ip_network(c)
                if net.prefixlen < (16 if net.version == 4 else 32):
                    bad.append(f"environments.{e}.allowed_cidrs: {c} is too wide to close anything")
            except (TypeError, ValueError):
                bad.append(f"environments.{e}.allowed_cidrs: {c} is not an address range")
        value = {**(w.get("environment") or {}), **(env.get("environment") or {})}.get(st.get("variable"))
        if e == "test" and not st.get("none") and not ranges:
            bad.append("environments.test.allowed_cidrs: nobody has said it. Test has a stand-in login, so it can never be open to everyone")
        if e == "production" and st.get("variable") and value in (None, st.get("value")):
            bad.append(f"production must set {st['variable']} to its real sign-in, not to the stand-in login" + ("" if value else " (it is not set)"))
    if bad:
        raise Refused("settings.json has problems:\n  - " + "\n  - ".join(dict.fromkeys(bad)))
    return s


class Release(Run):
    """One command's run: its settings, its AWS access, and the result it writes."""

    def __init__(self, command: str, environment: Optional[str]):
        super().__init__(command, environment)
        self.part = "web"
        self.s = load_settings()
        self._clients: Dict[str, Any] = {}
        self._out: Optional[Dict[str, Any]] = None

    @property
    def e(self) -> Dict[str, Any]:
        return self.s["environments"][self.env]

    def aws(self, service: str) -> Any:
        if service not in self._clients:
            try:
                import boto3
                from botocore.config import Config
            except ImportError:
                raise Refused("boto3 is missing: pip install -r release/web/requirements.txt")
            self._clients[service] = boto3.client(service, region_name=self.s["region"], config=Config(retries={"mode": "standard", "max_attempts": 6}))
        return self._clients[service]

    # -- the records, in the customer's bucket
    def key(self, k: str) -> str:
        return f"{self.s['name']}/web/{k}"

    def read(self, k: str) -> Optional[bytes]:
        s3 = self.aws("s3")
        try:
            return s3.get_object(Bucket=self.s["state_bucket"], Key=self.key(k))["Body"].read()
        except s3.exceptions.NoSuchKey:
            return None

    def get(self, k: str) -> Dict[str, Any]:
        return json.loads(self.read(k) or b"{}")

    def put(self, k: str, v: Any) -> None:
        self.aws("s3").put_object(Bucket=self.s["state_bucket"], Key=self.key(k), Body=v if isinstance(v, bytes) else json.dumps(v, indent=2).encode(),
                                  ServerSideEncryption="AES256")

    # -- Terraform
    def terraform(self, *args: str, ok: tuple = (0,)) -> str:
        env = {"TF_IN_AUTOMATION": "1", "TF_VAR_environment": self.env or "test", "TF_DATA_DIR": str(INFRA / f".terraform-{self.env}")}
        try:
            return sh(["terraform", f"-chdir={INFRA}", *args], env=env, ok=ok)
        except Failed as e:
            if "Error acquiring the state lock" in str(e):
                raise Failed(f"another release of {self.env} is running, or one was stopped half-way. When you are sure none runs, a person deletes "
                             f"{self.key(f'state/{self.env}.tfstate.tflock')} in the bucket {self.s['state_bucket']}")
            raise

    def init(self) -> None:
        self.terraform("init", "-input=false", "-no-color", "-reconfigure", f"-backend-config=bucket={self.s['state_bucket']}",
                       f"-backend-config=key={self.key(f'state/{self.env}.tfstate')}", f"-backend-config=region={self.s['region']}",
                       "-backend-config=use_lockfile=true", "-backend-config=encrypt=true")

    def apply(self, *more: str) -> str:
        self.init()
        self._out = None
        said = self.terraform("apply", "-auto-approve", "-input=false", "-no-color", *more)
        return next((ln for ln in said.splitlines() if ln.startswith("Apply complete")), "done")

    def out(self, name: str) -> Any:
        if self._out is None:
            self.init()
            self._out = {k: v["value"] for k, v in json.loads(self.terraform("output", "-json")).items()}
        if name not in self._out:
            raise Refused(f"the web app has not been released to {self.env} yet")
        return self._out[name]


# ------------------------------------------------------------------------------------------------ building

def make(r: Release, envs: Tuple[str, ...], version: str, tests: bool = False) -> Dict[str, bytes]:
    """{environment: the zip of its files}, built from this commit in a folder of its own: nothing left over from earlier can get in."""
    w, out = r.s["web"], {}
    clean = {k: "" for k in os.environ if k.startswith("AWS_")}                  # the build gets no access to AWS
    with tempfile.TemporaryDirectory(dir=HERE) as t:                             # under the repository: Docker on a Mac shares it
        tar = subprocess.run(["git", "archive", "HEAD"], cwd=REPO, capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(tar)) as x:
            x.extractall(t, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        web, d = Path(t) / w["folder"], Path(t) / w["folder"] / w["output"]
        if not web.is_dir():
            raise Failed(f"{w['folder']} is not in this commit")
        r.step("install", lambda: sh(["sh", "-c", w["install"]], cwd=web, env=clean) and None)
        if tests:
            r.step("unit tests", lambda: sh(["sh", "-c", w["tests"]], cwd=web, env=clean) and None)
        for env in envs:
            def one(env: str = env) -> str:
                import shutil
                shutil.rmtree(d, ignore_errors=True)
                sh(["sh", "-c", w["build"]], cwd=web, env={**clean, "CI": "true", **values(r.s, env)})
                if not (d / "index.html").is_file():
                    raise Failed(f"the build made no {w['output']}/index.html. Web hosting serves finished files only: a web app that needs its own server "
                                 "runs with the backend (K19)")
                (d / VERSION_FILE).write_text(version + "\n", encoding="utf-8")
                found = scan_findings(trivy("fs", "--scanners", "secret", "--skip-check-update", "--format", "json", "/src", folder=d))
                if found:
                    raise Failed("\n  - ".join(["everyone who opens the site could read:", *found]))
                buf, files = io.BytesIO(), sorted(p for p in d.rglob("*") if p.is_file())
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for p in files:                                              # one fixed date: the same files make the same zip
                        z.writestr(zipfile.ZipInfo(p.relative_to(d).as_posix(), (2020, 1, 1, 0, 0, 0)), p.read_bytes(), zipfile.ZIP_DEFLATED)
                out[env] = buf.getvalue()
                return f"{len(files)} files"
            r.step(f"build for {env}", one)
        if tests:
            def scan() -> str:
                found = []
                for folder in (web, INFRA):
                    found += scan_findings(trivy("fs", "--scanners", "vuln,secret,misconfig", "--skip-check-update", "--format", "json",
                                                 "--skip-dirs", "**/node_modules", *(accepted(web) if folder == web else []), "/src", folder=folder))
                if found:
                    raise Failed("\n  - ".join(["the security scan found:", *found]))
                return "nothing to fix"
            r.step("security scan", scan)
    return out


def check(r: Release) -> str:
    def recipe() -> str:
        sh(["terraform", "fmt", "-check", str(INFRA)])
        with tempfile.TemporaryDirectory() as t:
            sh(["terraform", f"-chdir={INFRA}", "init", "-backend=false", "-input=false", "-no-color"], env={"TF_DATA_DIR": t})
            sh(["terraform", f"-chdir={INFRA}", "validate", "-no-color"], env={"TF_DATA_DIR": t})
        return "valid"
    r.step("Terraform files", recipe)
    make(r, ENVIRONMENTS, "check", tests=True)
    return "ready to release"


def build(r: Release) -> str:
    if r.get(f"builds/{r.version}.json"):
        return f"{r.version} was already built; the same files are used"
    made = make(r, ENVIRONMENTS, r.version or "")
    for env, z in made.items():
        r.put(f"builds/{r.version}-{env}.zip", z)
    r.put(f"builds/{r.version}.json", {"version": r.version, "commit": sh(["git", "rev-parse", "HEAD"]).strip(),
                                       "sha256": {e: hashlib.sha256(z).hexdigest() for e, z in made.items()}})
    return f"built {r.version} for {' and '.join(made)}"


# ------------------------------------------------------------------------------------------------ releasing

def fetch(url: str) -> Tuple[int, bytes, Dict[str, str]]:
    """(status, body, headers); 0 when nobody answers."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "release-check"}), timeout=15) as a:
            return a.status, a.read(), {k.lower(): v for k, v in a.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, b"", {}
    except OSError:
        return 0, b"", {}


def seen_closed(r: Release) -> str:
    """Attaching the list takes time, and until then everyone may come in. So look, from here, until nobody can."""
    url, end, t0, refused = r.out("address") + "/", time.time() + LIMIT, time.time(), 0
    while time.time() < end:
        refused = refused + 1 if fetch(url)[0] == 403 else 0
        if refused == 4:
            return f"refuses everyone, after {time.time() - t0:.0f} s"
        time.sleep(3)
    raise Failed(f"{url} is still not closed. Nothing was put on it")


def upload(r: Release, version: str) -> str:
    """Put a version's kept files on the site. Returns Amplify's number for it."""
    built = r.get(f"builds/{version}.json")
    z = r.read(f"builds/{version}-{r.env}.zip")
    if not built or z is None:
        raise Refused(f"version {version} was never built")
    if hashlib.sha256(z).hexdigest() != built["sha256"][r.env]:
        raise Failed(f"the kept files of {version} are not the ones that were built")
    a, at = r.aws("amplify"), {"appId": r.out("app"), "branchName": r.env}
    d = a.create_deployment(**at)
    with urllib.request.urlopen(urllib.request.Request(d["zipUploadUrl"], data=z, method="PUT", headers={"Content-Type": "application/zip"}), timeout=300):
        pass
    a.start_deployment(**at, jobId=d["jobId"])
    end = time.time() + LIMIT
    while time.time() < end:
        j = a.get_job(**at, jobId=d["jobId"])["job"]
        if j["summary"]["status"] == "SUCCEED":
            return str(int(d["jobId"])) if str(d["jobId"]).isdigit() else str(d["jobId"])
        if j["summary"]["status"] in ("FAILED", "CANCELLED"):
            raise Failed(f"Amplify could not take the files: {j['summary']['status']} {[x.get('statusReason') for x in j.get('steps') or []]}")
        time.sleep(2)
    raise Failed("Amplify did not finish in time")


def live_job(r: Release) -> str:
    """Amplify's number for the files that are live. It names one upload "1" when made and "0000000001" when live."""
    n = str(r.aws("amplify").get_branch(appId=r.out("app"), branchName=r.env)["branch"].get("activeJobId"))
    return str(int(n)) if n.isdigit() else n


def serving(r: Release, version: str, job: str) -> str:
    """Is this version what people get? Amplify's word for which files are live, and the site itself when this computer may open it."""
    z = zipfile.ZipFile(io.BytesIO(r.read(f"builds/{version}-{r.env}.zip") or b""))
    page, url, end, wrong = z.read("index.html"), r.out("address"), time.time() + LIMIT, ""
    good = 0                                                        # right three times in a row: a change reaches Amazon's edges one by one
    while True:
        live = live_job(r)
        code, body, heads = fetch(f"{url}/{VERSION_FILE}?{time.time_ns()}")
        first = fetch(f"{url}/")
        if live != job:
            good, wrong = 0, f"Amplify serves its number {live}, not {job}"
        elif r.e.get("allowed_cidrs") and code == 403 and first[0] == 403:
            said = "; the site refuses this computer, as it must, so its pages were not read"
            break
        elif code != 200 or body.decode(errors="replace").strip() != version or first[1] != page:
            good, wrong = 0, f"{url} answers {code} and is not this version"
        else:
            missing = [k for k, v in (r.s["web"].get("headers") or {}).items() if first[2].get(k.lower()) != v]
            deep = fetch(f"{url}/a-page/only-the-app-knows") if r.s["web"].get("fallback") else (200, page, {})
            wrong = f"these headers are missing: {', '.join(missing)}" if missing else "" if deep[0] == 200 and (deep[1] == page or r.s["web"]["fallback"] != "/index.html") \
                else f"a page address inside the app answers {deep[0]}"
            good = 0 if wrong else good + 1
            if good == 3:
                said = f"; {url} gives exactly its files"
                break
        if time.time() > end:
            raise Failed(f"{version} does not serve in {r.env}: {wrong}")
        time.sleep(3)
    own = r.e.get("domain")
    if own:
        mine = f"https://{own['prefix'] + '.' if own['prefix'] else ''}{own['name']}"
        if fetch(f"{mine}/{VERSION_FILE}")[1].decode(errors="replace").strip() != version:
            said += f". {mine} does not give it yet: the domain's owner adds these records: {'; '.join(x.strip() for x in r.out('records'))}"
    r.serving = version
    return f"{version} serves{said}"


def deploy(r: Release) -> str:
    """Release one version to one environment, or put the old one back."""
    built = r.get(f"builds/{r.version}.json")
    if not built:
        raise Refused(f"version {r.version} was never built")
    if r.env == "production":
        if not r.get(f"records/test/passed/{r.version}.json"):
            raise Refused(f"version {r.version} has not passed in test")
        try:
            sh(["git", "diff", "--quiet", built["commit"], "--", "release/web/settings.json", "release/web/infra"])
        except Failed:
            raise Refused(f"the settings here are not the ones version {r.version} was tested with. Check out {built['commit'][:12]} first")
        r.step("no stand-in for an outside service", lambda: stand_ins(values(r.s, "production")))
    now, close = r.get(f"records/{r.env}/current.json"), bool(r.e.get("allowed_cidrs"))
    if close and not now.get("closed"):                             # never seen closed yet: let nobody in, look, and only then put anything on it
        r.step("a site nobody may open", lambda: r.apply("-var=nobody=true"))
        r.step("it is closed", lambda: seen_closed(r))
        r.put(f"records/{r.env}/current.json", {**now, "closed": True})
        now = {**now, "closed": True}
    if not close:
        now.pop("closed", None)

    def bring(version: str) -> Dict[str, Any]:
        job = r.step("upload", lambda: upload(r, version)) or ""
        r.step("does it serve", lambda: serving(r, version, job))
        return {"version": version, "job": job, "closed": close}
    try:
        if close and not now.get("version"):                        # the files first, the people after
            job = r.step("upload", lambda: upload(r, r.version or "")) or ""
            r.step("let the listed addresses in", lambda: r.apply())
            r.step("does it serve", lambda: serving(r, r.version or "", job))
            new = {"version": r.version, "job": job, "closed": close}
        else:
            r.step("infrastructure", lambda: r.apply())
            new = bring(r.version or "")
    except Refused:
        raise
    except Exception as e:
        if not now.get("version") or now["version"] == r.version:
            raise
        try:
            back = bring(now["version"])
        except Exception as e2:
            raise Failed(f"{e}\n\nPUTTING THE PREVIOUS VERSION BACK ALSO FAILED. A person must look now: {e2}")
        r.put(f"records/{r.env}/current.json", {**now, **back})
        raise Failed(f"{e}\n\nThe previous version was put back and serves.")
    remember(r, now, new)
    return f"{r.version} serves in {r.env}: {r.out('address')}"


def remember(r: Release, now: Dict[str, Any], new: Dict[str, Any]) -> None:
    before = now.get("version") if now.get("version") != new["version"] else now.get("before")
    r.put(f"records/{r.env}/current.json", {**new, "before": before, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": os.environ.get("RELEASE_BY", "")})
    r.put(f"records/{r.env}/passed/{new['version']}.json", {"version": new["version"], "before": before})


def rollback(r: Release) -> str:
    """Go back to the version before, or the one named. The files are the kept ones; nothing is built."""
    now = r.get(f"records/{r.env}/current.json")
    if not now.get("version"):
        raise Refused(f"the web app has not been released to {r.env} yet")
    to = r.version or now.get("before")
    if not to or not r.get(f"records/{r.env}/passed/{to}.json"):
        raise Refused(f"{to or 'the version before'} never served in {r.env}")
    if to == now["version"]:
        raise Refused(f"{to} is what serves now")
    r.version = to
    job = r.step("upload", lambda: upload(r, to)) or ""
    r.step("does it serve", lambda: serving(r, to, job))
    earlier = r.get(f"records/{r.env}/passed/{to}.json").get("before")            # a second way back never offers the version just left
    r.put(f"records/{r.env}/current.json", {**now, "version": to, "job": job, "before": earlier, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                            "by": os.environ.get("RELEASE_BY", "")})
    return f"{to} serves in {r.env} again"


def recorded(r: Release) -> Dict[str, Any]:
    now = r.get(f"records/{r.env}/current.json")
    if not now.get("version"):
        raise Refused(f"the web app has not been released to {r.env} yet")
    r.version = now["version"]
    return now


def verify(r: Release) -> str:
    now = recorded(r)
    return r.step("verify", lambda: serving(r, now["version"], now["job"])) or ""


def status(r: Release) -> str:
    if not r.get(f"records/{r.env}/current.json").get("version"):
        return f"the web app is not released in {r.env}"
    now = recorded(r)
    live = live_job(r)
    r.serving = now["version"] if live == now["job"] else None
    return f"{now['version']} in {r.env}, since {now['at']}: {r.out('address')}" + ("" if r.serving else f"; BUT Amplify serves its number {live}, which no release made")


def preview(r: Release) -> str:
    r.init()
    with tempfile.TemporaryDirectory() as t:
        words = r.terraform("plan", "-input=false", "-no-color", "-lock=false", f"-out={t}/plan")
        (HERE / "results").mkdir(exist_ok=True)
        (HERE / "results/preview.txt").write_text(r.terraform("show", "-no-color", f"{t}/plan"), encoding="utf-8")
    return next((ln for ln in words.splitlines() if ln.startswith("Plan:")), "no change to the hosting")


def tear_down(r: Release) -> None:
    """Delete it all. Amplify limits how often a firewall is taken off an app and says "wait a few minutes"; so wait, up to 15."""
    end = time.time() + 15 * 60
    while True:
        try:
            r.terraform("destroy", "-auto-approve", "-input=false", "-no-color")
            return
        except Failed as e:
            busy = "Rate exceeded" in str(e) or "Association for this resource is in progress" in str(e)
            if not busy or time.time() > end:
                raise
            time.sleep(60)


def destroy(r: Release) -> str:
    if r.env != "test":
        raise Refused("only the test environment can be deleted here. A person deletes production by hand")
    r.init()
    r.step("delete everything", lambda: tear_down(r))
    left = r.terraform("state", "list").split()
    if left:
        raise Failed("still there: " + ", ".join(left))
    r.put("records/test/current.json", {})
    return "the web app is gone from test; the built files and the records stay"


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="release.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "build", "preview", "deploy", "verify", "rollback", "status", "destroy"])
    p.add_argument("environment", nargs="?", choices=ENVIRONMENTS)
    p.add_argument("--version")
    a = p.parse_args(argv)
    if (a.command in ("check", "build")) == bool(a.environment):
        p.error(f"{a.command} takes {'no' if a.environment else 'an'} environment: test or production")
    r = None

    def nothing() -> Run:                                           # refused before there was a release to speak of
        x = Run(a.command, a.environment)
        x.part = "web"
        return x
    try:
        r = Release(a.command, a.environment)
        if a.version and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", a.version):
            raise Refused("a version is letters, digits, dots and dashes")
        r.version = a.version or (commit() if a.command in ("build", "deploy") else None)
        summary = {"check": check, "build": build, "preview": preview, "deploy": deploy, "verify": verify, "rollback": rollback, "status": status,
                   "destroy": destroy}[a.command](r)
        res, code = r.result(True, summary), 0
    except Refused as e:
        res, code = (r or nothing()).result(False, f"Refused: {e}"), 2
    except Exception as e:                                          # AWS's own errors land here too
        text = str(e) if isinstance(e, (Failed, ValueError)) else f"{type(e).__name__}: {e}"
        res, code = (r or nothing()).result(False, f"Failed: {text}"), 1
    print(("DONE  " if code == 0 else "") + res["summary"])
    return code


if __name__ == "__main__":
    sys.exit(main())
