#!/usr/bin/env python3
"""Release this app: the same commands on a laptop, on a local copy of AWS, and in any CI tool.

    python3 release/release.py check [--base <commit>|released]   settings, tests, Terraform, database changes, scan
    python3 release/release.py build [--version <v>]          build the images once, scan them, publish them
    python3 release/release.py preview <environment>          what a release would change in AWS; changes nothing
    python3 release/release.py deploy <environment> [--version <v>]
    python3 release/release.py verify <environment>           does the released version really serve?
    python3 release/release.py rollback <environment> [--version <v>] [--anyway]
    python3 release/release.py status <environment>
    python3 release/release.py destroy test

<environment> is test or production; <v> is the commit by default. Production takes only a version that passed in test,
with exactly the same images. Nothing here holds an AWS key: the CI tool signs in and passes short-lived access.

deploy: Terraform, the database password, the database changes, the new version, verify, then (in test) the key flows
from inside the network. If verify or a key flow fails, the version that served before is put back and the release is
reported as failed. verify never trusts ECS's own "successful": it compares the new version's running copies with the
ones the load balancer finds healthy.

Every command writes one result, release/results/<command>-<environment>.json. Exit 0 done, 1 failed, 2 refused or a
usage error. Needs Python 3.9+, boto3, Docker, git and Terraform.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INFRA = HERE / "infra"
sys.path.insert(0, str(HERE))
import migrations  # noqa: E402

TRIVY = "aquasec/trivy:0.76.2"
ENVIRONMENTS = ("test", "production")
KEEP = ("aws_db_instance", "aws_s3_bucket", "aws_secretsmanager_secret", "aws_vpc")     # production never loses these
LIMIT = int(os.environ.get("RELEASE_VERIFY_SECONDS", "600"))        # how long a new version may take to serve
STEADY = int(os.environ.get("RELEASE_STEADY_SECONDS", "20"))        # and how long it must then keep serving
POLL = 3
# A local copy of AWS (Floci) on this computer. It differs in one thing that matters here: the load balancer knows a copy
# by its Docker address, which ECS does not report, and keeps the address of a copy that crashed. So there, the healthy
# addresses are counted. On AWS every address must be one of ours, and healthy.
LOCAL = os.environ.get("AWS_ENDPOINT_URL", "").startswith("http://127.0.0.1:")


class Refused(Exception):
    """The release must not start. Nothing was changed."""


class Failed(Exception):
    """A step did not work."""


# ------------------------------------------------------------------------------------------------ settings

def load_settings() -> Dict[str, Any]:
    """Return settings.json, or refuse with every problem in it, so one run shows them all."""
    path = HERE / "settings.json"
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{path} cannot be read: {e}")
    bad: List[str] = []

    def need(where: Dict[str, Any], keys: Dict[str, type], label: str) -> None:
        for k, kind in keys.items():
            if not isinstance(where.get(k), kind) or where.get(k) in ("", []):
                bad.append(f"{label}{k} is missing or not {kind.__name__}")

    need(s, {"name": str, "region": str, "repository_subject": str, "backend": dict, "migrations": str,
             "stand_in": dict, "environments": dict}, "")
    b, envs = s.get("backend") or {}, s.get("environments") or {}
    need(b, {"dockerfile": str, "context": str, "port": int, "health": str, "architecture": str, "migrate": list,
             "environment": dict, "database_password_variable": str, "key_flow": dict, "tests": str}, "backend.")
    need(b.get("key_flow") or {}, {"dockerfile": str, "context": str}, "backend.key_flow.")
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,15}", str(s.get("name"))) or str(s.get("name")).endswith("-"):
        bad.append("name must be 2 to 16 small letters, digits or dashes, starting with a letter (AWS names are short)")
    if b.get("architecture") not in ("X86_64", "ARM64"):
        bad.append("backend.architecture is X86_64 or ARM64")
    for e in ENVIRONMENTS:
        env = envs.get(e)
        if not isinstance(env, dict):
            bad.append(f"environments.{e} is missing")
            continue
        need(env, {"domain": str, "certificate_arn": str, "allowed_cidrs": list, "cpu": int, "memory": int, "copies": int,
                   "monthly_limit_usd": int, "alert_emails": list, "database": dict}, f"environments.{e}.")
        need(env.get("database") or {}, {"version": str, "size": str, "storage_gb": int, "backup_days": int}, f"environments.{e}.database.")
        if e == "test":
            for c in env.get("allowed_cidrs") or []:
                if not re.fullmatch(r"\d+(\.\d+){3}/(1[6-9]|2\d|3[0-2])", str(c)):
                    bad.append(f"environments.test.allowed_cidrs: {c} is not an address range of /16 or narrower. The test "
                               "environment has a stand-in login, so it can never be open to everyone")
    if isinstance((envs.get("production") or {}).get("database", {}).get("backup_days"), int) and envs["production"]["database"]["backup_days"] < 7:
        bad.append("environments.production.database.backup_days must be 7 or more: fewer days deletes the older backups at once")
    # the stand-in login must never reach production: neither set there, nor simply not mentioned
    st = s.get("stand_in") or {}
    if st.get("variable"):
        value = {**(b.get("environment") or {}), **((envs.get("production") or {}).get("environment") or {})}.get(st["variable"])
        if value is None or value == st.get("value"):
            bad.append(f"production must set {st['variable']} to its real sign-in, not to the stand-in login"
                       + ("" if value else " (it is not set)"))
    elif not st.get("none"):
        bad.append('stand_in must name the variable and value that switch the stand-in login on, or say {"none": "why"}')
    if bad:
        raise Refused("settings.json has problems:\n  - " + "\n  - ".join(bad))
    return s


# ------------------------------------------------------------------------------------------------ running things

def sh(args: List[str], cwd: Path = REPO, env: Optional[Dict[str, str]] = None, stdin: Optional[str] = None,
       ok: tuple = (0,)) -> str:
    """Return a command's output; raise Failed with its last lines when it does not end well."""
    r = subprocess.run(args, cwd=cwd, env={**os.environ, **(env or {})}, input=stdin, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode not in ok:
        raise Failed(f"{' '.join(args[:3])} ended with {r.returncode}:\n" + "\n".join(out.splitlines()[-40:]))
    return r.stdout or ""


class Release:
    """One command's run: its settings, its AWS access, and the result it writes."""

    def __init__(self, command: str, environment: Optional[str]):
        self.command, self.env = command, environment
        self.s = load_settings()
        self.steps: List[Dict[str, Any]] = []
        self.version: Optional[str] = None
        self._clients: Dict[str, Any] = {}
        self._out: Optional[Dict[str, Any]] = None

    # -- names
    @property
    def id(self) -> str:
        return f"{self.s['name']}-{self.env}"

    @property
    def e(self) -> Dict[str, Any]:
        return self.s["environments"][self.env]

    @property
    def store(self) -> str:
        return f"{self.s['name']}-release-{self.account}"

    @property
    def account(self) -> str:
        if not hasattr(self, "_account"):
            self._account = self.aws("sts").get_caller_identity()["Account"]
        return self._account

    def aws(self, service: str) -> Any:
        if service not in self._clients:
            try:
                import boto3
                from botocore.config import Config
            except ImportError:
                raise Refused("boto3 is missing: pip install -r release/requirements.txt")
            cfg = {"retries": {"mode": "standard", "max_attempts": 6}}
            if service == "s3" and LOCAL:
                cfg["s3"] = {"addressing_style": "path"}
            self._clients[service] = boto3.client(service, region_name=self.s["region"], config=Config(**cfg))
        return self._clients[service]

    # -- steps and the result
    def step(self, name: str, fn: Callable[[], Optional[str]]) -> Optional[str]:
        t0 = time.time()
        print(f"> {name}", flush=True)
        try:
            detail = fn()
        except Exception as e:
            self.steps.append({"name": name, "ok": False, "seconds": round(time.time() - t0, 1), "detail": str(e)[-4000:]})
            raise
        self.steps.append({"name": name, "ok": True, "seconds": round(time.time() - t0, 1), "detail": detail or ""})
        print(f"  ok, {time.time() - t0:.0f}s{': ' + detail if detail else ''}", flush=True)
        return detail

    def result(self, ok: bool, summary: str) -> Dict[str, Any]:
        r = {"command": self.command, "environment": self.env, "version": self.version, "ok": ok, "summary": summary,
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "steps": self.steps,
             "by": os.environ.get("RELEASE_BY", ""), "run": os.environ.get("RELEASE_RUN_URL", "")}
        d = HERE / "results"
        d.mkdir(exist_ok=True)
        (d / f"{self.command}{'-' + self.env if self.env else ''}.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
        return r

    # -- the store
    def get(self, key: str) -> Optional[Dict[str, Any]]:
        s3 = self.aws("s3")
        try:
            return json.loads(s3.get_object(Bucket=self.store, Key=key)["Body"].read())
        except s3.exceptions.NoSuchKey:
            return None

    def put(self, key: str, value: Dict[str, Any]) -> None:
        self.aws("s3").put_object(Bucket=self.store, Key=key, Body=json.dumps(value, indent=2).encode(), ContentType="application/json")

    # -- Terraform
    def terraform(self, *args: str, ok: tuple = (0,)) -> str:
        env = {"TF_IN_AUTOMATION": "1", "TF_VAR_environment": self.env or "test", "TF_DATA_DIR": str(INFRA / f".terraform-{self.env}")}
        try:
            return sh(["terraform", f"-chdir={INFRA}", *args], env=env, ok=ok)
        except Failed as e:
            lock = re.search(r"Error acquiring the state lock.*?ID:\s+([\w-]+)", str(e), re.S)
            if lock:
                raise Failed(f"another release of {self.env} is running, or one was stopped half-way. When you are sure none runs, a person "
                             f"with admin rights deletes the file state/{self.env}.tfstate.tflock in the bucket {self.store}. Then release again")
            raise

    def terraform_init(self) -> None:
        self.terraform("init", "-input=false", "-no-color", "-reconfigure", f"-backend-config=bucket={self.store}",
                       f"-backend-config=key=state/{self.env}.tfstate", f"-backend-config=region={self.s['region']}",
                       "-backend-config=use_lockfile=true", "-backend-config=encrypt=true")

    def out(self, name: str) -> Any:
        if self._out is None:
            self.terraform_init()
            self._out = {k: v["value"] for k, v in json.loads(self.terraform("output", "-json")).items()}
        if name not in self._out:
            raise Refused(f"{self.env} has not been released yet")
        return self._out[name]


# ------------------------------------------------------------------------------------------------ check

def trivy(*args: str, folder: Optional[Path] = None) -> str:
    """Return Trivy's answer. It runs in Docker, reads the folder and can change nothing in it."""
    vol = ["-v", f"{folder}:/src:ro"] if folder else []
    return sh(["docker", "run", "--rm", "-v", "elixa-trivy-cache:/root/.cache/", *vol, TRIVY, *args, "--quiet"], ok=(0, 1))


def accepted(folder: Path) -> List[str]:
    """Put the risks a person accepted beside what is scanned; return Trivy's arguments for them. Each needs an end date."""
    src = HERE / "accepted-risks.yaml"
    if not src.exists():
        return []
    text = "\n".join(ln.split("#")[0] for ln in src.read_text(encoding="utf-8").splitlines())
    n = [len(re.findall(p, text, re.M)) for p in (r"\bid:\s*\S", r"\bexpired_at:\s*\d{4}-\d\d-\d\d\b", r"\bstatement:\s*\S")]
    if len(set(n)) != 1:
        raise Refused("every risk in release/accepted-risks.yaml needs an id, an expired_at date and a statement that says why")
    if folder != REPO:
        (folder / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return ["--ignorefile", f"/src/{src.name if folder != REPO else src.relative_to(REPO).as_posix()}"] if n[0] else []


def scan_findings(text: str) -> List[str]:
    """Return what must be fixed: any secret, a serious unsafe setting, a serious weakness that has a fixed version."""
    found = []
    for res in json.loads(text).get("Results") or []:
        where = res.get("Target")
        for x in res.get("Secrets") or []:                                      # the value itself is never printed
            found.append(f"secret in {where} line {x.get('StartLine')}: {x.get('Title')}")
        for x in res.get("Misconfigurations") or []:
            if x.get("Severity") in ("HIGH", "CRITICAL") and x.get("Status") == "FAIL":
                line = (x.get("CauseMetadata") or {}).get("StartLine", "")
                found.append(f"unsafe setting in {where} line {line}: {x.get('ID')} {x.get('Title')}")
        for x in res.get("Vulnerabilities") or []:
            if x.get("Severity") in ("HIGH", "CRITICAL") and x.get("FixedVersion"):
                found.append(f"known weakness in {where}: {x.get('PkgName')} {x.get('InstalledVersion')}, fixed in {x.get('FixedVersion')} ({x.get('VulnerabilityID')})")
    return sorted(set(found))


def check(r: Release, base: Optional[str]) -> str:
    """Everything that can be known before anything is built. Runs every check, then reports them together."""
    def tests() -> str:
        sh(["sh", "-c", r.s["backend"]["tests"]], env={k: "" for k in os.environ if k.startswith("AWS_")})      # no access for them
        return "passed"

    def files() -> str:
        sh(["terraform", "fmt", "-check", "-recursive", str(HERE)])
        with tempfile.TemporaryDirectory() as t:                 # its own work folder: a release here keeps its own
            for f in (INFRA, HERE / "bootstrap"):
                env = {"TF_DATA_DIR": f"{t}/{f.name}"}
                sh(["terraform", f"-chdir={f}", "init", "-backend=false", "-input=false", "-no-color"], env=env)
                sh(["terraform", f"-chdir={f}", "validate", "-no-color"], env=env)
        return "valid"

    def database() -> str:
        since = base
        if base == "released":                       # not the push before: a change refused there would slip through here
            cur = r.get("records/test/current.json") or {}
            if not cur.get("version"):
                return "nothing is released in test, so no running version can break"
            since = r.get(f"builds/{cur['version']}.json")["commit"]
        found = migrations.check(REPO / r.s["migrations"], since)
        bad = [f"{x['file']}: {f}" for x in found if not x["allowed"] for f in x["findings"]]
        if bad:
            raise Failed("the version running now could not live with these database changes:\n  - " + "\n  - ".join(bad)
                         + "\nAdd now, remove in a later release; or a person writes 'release-allow: <reason>' in the file")
        return "; ".join(f"{x['file']} ALLOWED: {x['allowed']}" for x in found) or "safe to go back"

    def scan() -> str:
        found = scan_findings(trivy("fs", "--scanners", "vuln,secret,misconfig", "--skip-check-update", "--format", "json",
                                    "--skip-dirs", "**/.terraform*", "--skip-dirs", "**/node_modules", *accepted(REPO), "/src", folder=REPO))
        if found:
            raise Failed("\n  - ".join(["the security scan found:", *found]))
        return "nothing to fix"

    failed = []
    for name, fn in (("unit tests", tests), ("Terraform files", files), ("database changes", database), ("security scan", scan)):
        try:
            r.step(name, fn)
        except (Failed, ValueError) as e:
            failed.append(name)
            print(f"  NOT OK: {e}", flush=True)
    if failed:
        raise Failed(f"not ready: {', '.join(failed)}")
    return "ready to release"


# ------------------------------------------------------------------------------------------------ build

def build(r: Release) -> str:
    """Build each image once, scan it, publish it, and record exactly what was published."""
    key = f"builds/{r.version}.json"
    if r.get(key):
        return f"{r.version} was already built; the same images are used"
    b, ecr = r.s["backend"], r.aws("ecr")
    platform = {"X86_64": "linux/amd64", "ARM64": "linux/arm64"}[b["architecture"]]
    record: Dict[str, Any] = {"version": r.version, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "images": {}}
    local = {k: f"elixa-release/{r.s['name']}-{k}:{r.version}" for k in ("backend", "keyflow")}

    def make() -> str:
        for k, what in (("backend", b), ("keyflow", b["key_flow"])):
            # one plain image: with build details attached, Docker uploads several under one tag, and a store that never
            # lets a tag change refuses the second
            sh(["docker", "build", "--platform", platform, "--provenance=false", "--sbom=false", "-t", local[k], "-f", str(REPO / what["dockerfile"]), str(REPO / what["context"])])
        return platform

    def scan() -> str:
        with tempfile.TemporaryDirectory(dir=HERE) as t:         # under the repository: Docker on a Mac shares it
            sh(["docker", "save", "-o", f"{t}/image.tar", local["backend"]])
            found = scan_findings(trivy("image", "--input", "/src/image.tar", "--scanners", "vuln,secret", "--format", "json", *accepted(Path(t)), folder=Path(t)))
        if found:
            raise Failed("\n  - ".join(["the image has:", *found]) + "\nUpdate the base image or the package. If that must wait, a person "
                         "accepts it in release/accepted-risks.yaml, with a reason and an end date")
        return "nothing to fix"

    def published(k: str) -> Optional[str]:
        try:
            return ecr.describe_images(repositoryName=f"{r.s['name']}/{k}", imageIds=[{"imageTag": r.version}])["imageDetails"][0]["imageDigest"]
        except ecr.exceptions.ImageNotFoundException:
            return None

    def publish() -> str:
        auth = ecr.get_authorization_token()["authorizationData"][0]
        user, password = base64.b64decode(auth["authorizationToken"]).decode().split(":", 1)
        # a Docker sign-in of its own, thrown away afterwards: the person's own is not touched
        host = os.environ.get("DOCKER_HOST") or sh(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]).strip()
        with tempfile.TemporaryDirectory() as conf:
            env = {"DOCKER_CONFIG": conf, "DOCKER_HOST": host}
            for k in local:
                repo = ecr.describe_repositories(repositoryNames=[f"{r.s['name']}/{k}"])["repositories"][0]["repositoryUri"]
                there = published(k)
                if there:                                          # a build that stopped before its record was written
                    record["images"][k] = f"{repo}@{there}"
                    continue
                sh(["docker", "login", "-u", user, "--password-stdin", repo.split("/", 1)[0]], env=env, stdin=password)
                sh(["docker", "tag", local[k], f"{repo}:{r.version}"])
                try:
                    sh(["docker", "push", "-q", f"{repo}:{r.version}"], env=env)
                finally:
                    sh(["docker", "rmi", f"{repo}:{r.version}"])
                record["images"][k] = f"{repo}@{published(k)}"
        return record["images"]["backend"]

    r.step("build the images", make)
    r.step("scan the image", scan)
    r.step("publish the images", publish)
    record["commit"] = sh(["git", "rev-parse", "HEAD"]).strip()
    record["one_way"] = [x["file"] for x in migrations.check(REPO / r.s["migrations"])]       # allowed by a person or not
    r.put(key, record)
    return f"built {r.version}"


# ------------------------------------------------------------------------------------------------ deploy

def plan(r: Release, file: str) -> str:
    """Make Terraform's plan and return what it would do in one line. Refuse when production would lose data."""
    r.terraform_init()
    r.terraform("plan", "-input=false", "-no-color", f"-out={file}", *(["-lock=false"] if r.command == "preview" else []))
    changes = [c for c in json.loads(r.terraform("show", "-json", file)).get("resource_changes", []) if c["change"]["actions"] not in (["no-op"], ["read"])]
    lost = [c["address"] for c in changes if "delete" in c["change"]["actions"] and c["type"] in KEEP]
    if lost and r.env == "production":
        raise Refused("this would delete from production: " + ", ".join(lost) + ". A person does that by hand, or not at all")
    n = lambda a: sum(a in c["change"]["actions"] for c in changes)                                     # noqa: E731
    words = f"{n('create')} to make, {n('update')} to change, {n('delete')} to delete" if changes else "nothing to change"
    return words + (f"; DELETES DATA: {', '.join(lost)}" if lost else "")


def infrastructure(r: Release) -> str:
    with tempfile.TemporaryDirectory() as t:
        words = plan(r, f"{t}/plan")
        if words != "nothing to change":
            r.terraform("apply", "-input=false", "-no-color", f"{t}/plan")
    r._out = None
    return words


def database_password(r: Release) -> str:
    """Give the database its real password, once. The secret is written last, so a stopped run simply starts over."""
    sm, rds = r.aws("secretsmanager"), r.aws("rds")
    if sm.describe_secret(SecretId=f"{r.id}/database-password").get("VersionIdsToStages"):
        return "already set"
    pw = secrets.token_urlsafe(32)
    rds.modify_db_instance(DBInstanceIdentifier=r.id, MasterUserPassword=pw, ApplyImmediately=True)
    t0, moved = time.time(), False
    while True:                                         # AWS shows the change only some seconds after it was asked for
        d = rds.describe_db_instances(DBInstanceIdentifier=r.id)["DBInstances"][0]
        busy = d["DBInstanceStatus"] != "available" or "MasterUserPassword" in (d.get("PendingModifiedValues") or {})
        moved = moved or busy
        if not busy and (moved or time.time() - t0 > (3 if LOCAL else 30)):
            break
        if time.time() - t0 > 900:
            raise Failed(f"the database did not become ready: {d['DBInstanceStatus']}")
        time.sleep(POLL)
    sm.put_secret_value(SecretId=f"{r.id}/database-password", SecretString=pw)
    return "set"


def empty_secrets(r: Release) -> None:
    """Refuse while a secret the app needs has no value: the app would fail to start, with a message nobody understands."""
    sm = r.aws("secretsmanager")
    empty = [n for n in r.s["backend"].get("secrets", [])
             if not sm.describe_secret(SecretId=f"{r.id}/{n}").get("VersionIdsToStages")]
    if empty:
        raise Refused(f"these secrets have no value yet: {', '.join(empty)}. A person puts them in, in the AWS console "
                      f"under Secrets Manager, {r.id}/<name>. Then release again")


def container_settings(r: Release, image: str, family: str, change: Callable[[Dict[str, Any]], None] = lambda c: None) -> Dict[str, Any]:
    """Return the settings for one version's container: Terraform's template with this version's image in it."""
    t = r.aws("ecs").describe_task_definition(taskDefinition=f"{r.id}-template")["taskDefinition"]
    c = json.loads(json.dumps(t["containerDefinitions"][0]))
    c["image"] = image
    c["dockerLabels"] = {"elixa.version": str(r.version), "elixa.template": str(t["revision"])}
    change(c)
    return {"family": family, "containerDefinitions": [c],
            **{k: t[k] for k in ("executionRoleArn", "taskRoleArn", "networkMode", "requiresCompatibilities", "cpu", "memory", "runtimePlatform") if k in t}}


def run_once(r: Release, definition: str, what: str, command: Optional[List[str]] = None, limit: int = 1800) -> str:
    """Run a container once inside the private network and wait for it. Its exit code is the answer."""
    ecs = r.aws("ecs")
    got = ecs.run_task(cluster=r.id, taskDefinition=definition, launchType="FARGATE", count=1, networkConfiguration=network(r),
                       **({"overrides": {"containerOverrides": [{"name": "app", "command": command}]}} if command else {}))
    if not got.get("tasks"):
        raise Failed(f"{what} could not start: {got.get('failures')}")
    arn, t0 = got["tasks"][0]["taskArn"], time.time()
    while True:
        seen = ecs.describe_tasks(cluster=r.id, tasks=[arn])["tasks"]                # AWS may need some seconds to show it
        t = seen[0] if seen else {}
        if t.get("lastStatus") == "STOPPED":
            break
        if not seen and time.time() - t0 > 60:
            raise Failed(f"{what} was started, but AWS does not show it ({arn}). It may still be running: a person must look")
        if time.time() - t0 > limit:
            ecs.stop_task(cluster=r.id, task=arn, reason="took too long")
            raise Failed(f"{what} did not finish in {limit // 60} minutes")
        time.sleep(POLL)
    code, log = t["containers"][0].get("exitCode"), last_words(r, arn)
    if code != 0:
        raise Failed(f"{what} ended with {code if code is not None else t.get('stoppedReason')}:\n{log}")
    return log.splitlines()[-1] if log else "done"


def last_words(r: Release, task: str, n: int = 30) -> str:
    """Return the last lines a container wrote, or a note that they cannot be read."""
    try:
        ev = r.aws("logs").get_log_events(logGroupName=f"/{r.id}/app", logStreamName=f"app/app/{task.rsplit('/', 1)[-1]}", limit=n, startFromHead=False)
        return "\n".join(x["message"] for x in ev["events"])
    except Exception as e:                                                     # the log is a help, never the verdict
        return f"(its log cannot be read: {type(e).__name__})"


def network(r: Release) -> Dict[str, Any]:
    return {"awsvpcConfiguration": {"subnets": r.out("private_subnets"), "securityGroups": [r.out("app_security_group")], "assignPublicIp": "DISABLED"}}


def service(r: Release) -> Dict[str, Any]:
    got = r.aws("ecs").describe_services(cluster=r.id, services=["app"])["services"]
    if not got or got[0]["status"] != "ACTIVE":
        raise Refused(f"{r.env} has not been released yet")
    return got[0]


def switch(r: Release, definition: Optional[str], copies: int) -> None:
    """Let this version serve. With no copies the version does not matter, and naming a retired one would be refused."""
    r.aws("ecs").update_service(cluster=r.id, service="app", desiredCount=copies, **({"taskDefinition": definition} if copies else {}))


def tasks(r: Release, status: str) -> List[Dict[str, Any]]:
    """Return the service's copies, of every version. status: RUNNING (wanted) or STOPPED."""
    ecs, arns = r.aws("ecs"), []
    for page in ecs.get_paginator("list_tasks").paginate(cluster=r.id, serviceName="app", desiredStatus=status):
        arns += page["taskArns"]
    return [t for i in range(0, len(arns), 100) for t in ecs.describe_tasks(cluster=r.id, tasks=arns[i:i + 100])["tasks"]]


def address(task: Dict[str, Any]) -> Optional[str]:
    """Return a copy's address in the private network, which is how the load balancer knows it."""
    return next((d["value"] for a in task.get("attachments", []) for d in a.get("details", []) if d["name"] == "privateIPv4Address"), None)


def serving(r: Release, definition: str) -> str:
    """Wait until this version, and only this version, really serves, and keeps serving. Raise Failed when it does not.

    Every wanted copy runs, the load balancer finds each healthy, and it sends traffic to nothing else.
    """
    elb, t0, since, why = r.aws("elbv2"), time.time(), None, ""
    already = {t["taskArn"] for t in tasks(r, "STOPPED")}                      # stopped before this release
    copies: List[Dict[str, Any]] = []
    while time.time() - t0 < LIMIT:
        svc = service(r)
        if svc["taskDefinition"] != definition:
            raise Failed("ECS itself went back to another version")
        running = [t for t in tasks(r, "RUNNING") if t["lastStatus"] == "RUNNING"]
        copies = [t for t in running if t["taskDefinitionArn"] == definition]
        crashed = [t for t in tasks(r, "STOPPED") if t["taskDefinitionArn"] == definition and t["taskArn"] not in already]
        if len(crashed) >= 3:
            t = crashed[-1]
            raise Failed(f"the new version stops by itself: {t.get('stoppedReason')}\n{last_words(r, t['taskArn'])}")
        health = {h["Target"]["Id"]: h["TargetHealth"]["State"] for h in elb.describe_target_health(TargetGroupArn=r.out("target_group"))["TargetHealthDescriptions"]}
        mine = {address(t) for t in copies}
        live, healthy = {ip for ip, x in health.items() if x != "draining"}, {ip for ip, x in health.items() if x == "healthy"}
        ours = len(healthy) == len(copies) if LOCAL else mine == live == healthy
        if svc["desiredCount"] > 0 and len(copies) == len(running) == svc["desiredCount"] and ours:
            since = since or time.time()
            if time.time() - since >= STEADY:
                return f"{len(copies)} of {svc['desiredCount']} copies healthy, for {STEADY}s, and nothing else serves"
        else:
            since = None
            why = f"{len(copies)} of {svc['desiredCount']} copies run, {len(running) - len(copies)} of another version; the load balancer sees {health or 'none'}"
        time.sleep(POLL)
    words = last_words(r, copies[0]["taskArn"]) if copies else ""
    raise Failed(f"the new version did not serve within {LIMIT}s: {why}\n{words}")


def key_flows(r: Release, image: str) -> str:
    """Run the key-flow tests as a container inside the network: the CI tool's own address is not on the list."""
    flow = r.s["backend"]["key_flow"]

    def change(c: Dict[str, Any]) -> None:
        c["environment"] = [{"name": k, "value": v} for k, v in {**flow.get("environment", {}), "BASE_URL": f"https://{r.e['domain']}"}.items()]
        c["secrets"], c["portMappings"] = [], []                              # tests get no password and no role
        if flow.get("command"):
            c["command"] = flow["command"]
    d = container_settings(r, image, f"{r.id}-keyflow", change)
    d.pop("taskRoleArn", None)
    td = r.aws("ecs").register_task_definition(**d)["taskDefinition"]["taskDefinitionArn"]
    return run_once(r, td, "the key-flow test")


def deploy(r: Release) -> str:
    """Release one version to one environment, or put the old one back."""
    built = r.get(f"builds/{r.version}.json")
    if not built:
        raise Refused(f"version {r.version} was never built")
    if r.env == "production":
        passed = r.get(f"records/test/passed/{r.version}.json")
        if not passed or passed["images"] != built["images"]:
            raise Refused(f"version {r.version} has not passed in test")
        try:
            sh(["git", "diff", "--quiet", built["commit"], "--", "release/settings.json", "release/infra"])
        except Failed:
            raise Refused(f"the settings here are not the ones version {r.version} was tested with. Check out {built['commit'][:12]} first")
    r.step("infrastructure", lambda: infrastructure(r))
    print(f"  {r.e['domain']} must point at {r.out('load_balancer')}", flush=True)
    empty_secrets(r)
    r.step("database password", lambda: database_password(r))

    ecs, copies = r.aws("ecs"), r.e["copies"]
    live = service(r)
    # Go back to the version that is recorded as good, not to whatever runs: a stopped run may have left a bad one there.
    good = r.get(f"records/{r.env}/current.json") or {}
    old, old_copies = (good["definition"], live["desiredCount"] or copies) if good.get("definition") else (None, 0)
    now = ecs.describe_task_definition(taskDefinition=live["taskDefinition"])["taskDefinition"]
    want = container_settings(r, built["images"]["backend"], f"{r.id}-backend")
    c_now, c_want = now["containerDefinitions"][0], want["containerDefinitions"][0]
    same = live["desiredCount"] == copies and c_now["image"] == c_want["image"] and c_now.get("dockerLabels") == c_want["dockerLabels"]
    if same:
        new = live["taskDefinition"]
    else:
        new = ecs.register_task_definition(**want)["taskDefinition"]["taskDefinitionArn"]
        r.step("database changes", lambda: run_once(r, new, "the database change", r.s["backend"]["migrate"]))
        r.put(f"records/{r.env}/database.json", {"one_way": sorted({*one_way(r), *built["one_way"]})})

    def start() -> str:
        switch(r, new, copies)
        return serving(r, new)

    try:
        r.step("the version already serves" if same else "start the new version", start)
        if r.env == "test":
            r.step("key flows", lambda: key_flows(r, built["images"]["keyflow"]))
    except Exception as e:                                        # whatever went wrong, people must get a working version
        if new == old:                                            # the good version itself: there is nothing better
            raise
        raise Failed(f"{e}\n\n{go_back(r, old, old_copies, good.get('one_way', []))}")
    prev = good if good.get("definition") else None
    if (prev or {}).get("definition") != new:                         # also when it serves but its record was lost
        r.put(f"records/{r.env}/current.json", {"version": r.version, "definition": new, "images": built["images"], "one_way": built["one_way"],
              "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": os.environ.get("RELEASE_BY", ""),
              "before": {k: v for k, v in prev.items() if k != "before"} if prev else None})
    r.put(f"records/{r.env}/passed/{r.version}.json", {"version": r.version, "definition": new, "images": built["images"], "one_way": built["one_way"]})
    return f"{r.version} serves in {r.env}" + (" already; nothing to change" if same else "")


def one_way(r: Release) -> List[str]:
    """Return the database changes made in this environment that an older version may not live with."""
    return (r.get(f"records/{r.env}/database.json") or {}).get("one_way", [])


def go_back(r: Release, old: Optional[str], copies: int, knows: List[str]) -> str:
    """Put the version back that served before, prove that it serves, and say how it went. knows: one-way changes it has."""
    if not old:
        r.step("stop the failed version", lambda: switch(r, None, 0))
        return "No version served before this one, so nothing serves now."
    new = sorted(set(one_way(r)) - set(knows))
    note = f"\nBUT the database was changed in a way it may not live with ({', '.join(new)}). A person must check the app now." if new else ""
    try:
        r.step("put the previous version back", lambda: (switch(r, old, copies), serving(r, old))[1])
        return "The previous version was put back and serves." + note
    except Exception as e:
        return f"PUTTING THE PREVIOUS VERSION BACK ALSO FAILED. A person must look now: {e}"


def rollback(r: Release, anyway: bool) -> str:
    """Go back to an earlier version: the one before, or the one named."""
    cur = r.get(f"records/{r.env}/current.json")
    if not cur:
        raise Refused(f"{r.env} has not been released yet")
    svc = service(r)
    live = svc["taskDefinition"]
    # when a stopped run left another version serving, "the one before" is the one recorded as good
    to = r.get(f"records/{r.env}/passed/{r.version}.json") if r.version else cur.get("before") if live == cur.get("definition") else cur
    if not to:
        raise Refused(f"{r.version or 'the version before'} never served in {r.env}")
    if to["definition"] == live and svc["desiredCount"]:
        raise Refused(f"{to['version']} is what serves now")
    r.version = to["version"]
    changed = sorted(set(one_way(r)) - set(to.get("one_way", [])))
    if changed and not anyway:
        raise Refused(f"the database has since been changed in a way version {r.version} may not live with ({', '.join(changed)}). "
                      "If a person has checked that it does, use --anyway")
    r.step("put the earlier version back", lambda: (switch(r, to["definition"], r.e["copies"]), serving(r, to["definition"]))[1])
    r.put(f"records/{r.env}/current.json", {**to, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
          "by": os.environ.get("RELEASE_BY", ""), "before": to.get("before")})
    return f"{r.version} serves in {r.env} again"


def status(r: Release) -> str:
    cur = r.get(f"records/{r.env}/current.json")
    if not cur or not cur.get("version"):
        return f"nothing is released in {r.env}"
    svc = service(r)
    real = r.aws("ecs").describe_task_definition(taskDefinition=svc["taskDefinition"])["taskDefinition"]["containerDefinitions"][0]
    r.version = (real.get("dockerLabels") or {}).get("elixa.version", "unknown")
    note = "" if r.version == cur["version"] else f"; BUT the record says {cur['version']}, so someone changed it outside a release"
    return f"{r.version} in {r.env}, {svc['runningCount']} of {svc['desiredCount']} copies, since {cur['at']}{note}"


def destroy(r: Release) -> str:
    if r.env != "test":
        raise Refused("only the test environment can be deleted here. A person deletes production by hand")
    r.terraform_init()

    def delete() -> str:
        try:
            r.terraform("destroy", "-auto-approve", "-input=false", "-no-color")
            return "at once"
        except Failed:
            # AWS refuses to release the network's public address while Terraform still believes in its link to the gateway
            # just deleted: nobody can tell any more whose it is. The second time Terraform looks first, and the link is gone.
            time.sleep(1 if LOCAL else 15)
            r.terraform("destroy", "-auto-approve", "-input=false", "-no-color")
            return "at the second try"
    r.step("delete everything", delete)
    left = r.terraform("state", "list").split()
    if left:
        raise Failed("still there: " + ", ".join(left))
    r.put("records/test/current.json", {})
    r.put("records/test/database.json", {})
    return "the test environment is gone; the images and the records stay"


# ------------------------------------------------------------------------------------------------ main

def commit() -> str:
    """Return this commit's short name; refuse when files changed since, because the name would then be a lie."""
    if sh(["git", "status", "--porcelain", "--untracked-files=no"]).strip():
        raise Refused("there are uncommitted changes, so this version has no name. Commit them, or give --version")
    return sh(["git", "rev-parse", "--short=12", "HEAD"]).strip()


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="release.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "build", "preview", "deploy", "verify", "rollback", "status", "destroy"])
    p.add_argument("environment", nargs="?", choices=ENVIRONMENTS)
    p.add_argument("--version")
    p.add_argument("--base", help="check: read only the database changes added since this commit; 'released': since the version now in test")
    p.add_argument("--anyway", action="store_true", help="rollback: a person has checked that the old version can read the database")
    a = p.parse_args(argv)
    if (a.command in ("check", "build")) == bool(a.environment):
        p.error(f"{a.command} takes {'no' if a.environment else 'an'} environment: test or production")
    r = None
    try:
        r = Release(a.command, a.environment)
        if a.version and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", a.version):
            raise Refused("a version is letters, digits, dots and dashes")
        r.version = a.version or (commit() if a.command in ("build", "deploy") else None)

        def look() -> str:
            with tempfile.TemporaryDirectory() as t:
                words = plan(r, f"{t}/plan")
                (HERE / "results").mkdir(exist_ok=True)
                (HERE / "results" / "preview.txt").write_text(r.terraform("show", "-no-color", f"{t}/plan"), encoding="utf-8")
            return words

        def verify() -> str:
            return r.step("verify", lambda: serving(r, service(r)["taskDefinition"])) or ""

        summary = {"check": lambda: check(r, a.base), "build": lambda: build(r), "preview": look, "deploy": lambda: deploy(r),
                   "verify": verify, "rollback": lambda: rollback(r, a.anyway), "status": lambda: status(r), "destroy": lambda: destroy(r)}[a.command]()
        res, code = r.result(True, summary), 0
    except Refused as e:
        res, code = r.result(False, f"Refused: {e}") if r else {"summary": f"Refused: {e}"}, 2
    except Exception as e:                                                     # AWS's own errors land here too
        text = str(e) if isinstance(e, (Failed, ValueError)) else f"{type(e).__name__}: {e}"
        res, code = r.result(False, f"Failed: {text}") if r else {"summary": f"Failed: {text}"}, 1
    if r and r.env and a.command in ("deploy", "rollback", "destroy"):
        try:                                                                   # the history of the environment
            r.put(f"records/{r.env}/log/{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{a.command}.json", res)
        except Exception as e:
            print(f"(the record could not be stored: {type(e).__name__}: {e})")
    print(("DONE  " if code == 0 else "") + res["summary"])
    return code


if __name__ == "__main__":
    sys.exit(main())
