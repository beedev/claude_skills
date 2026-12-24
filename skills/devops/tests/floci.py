"""A local copy of AWS for the release tests: Floci, reachable from this computer only.

Floci needs Docker's socket, which is full control of this computer's Docker. Only the sample app runs in it. Every AWS
call made here goes to 127.0.0.1 with made-up keys, and saved AWS sign-ins are switched off.
"""
from __future__ import annotations

import http.client
import json
import os
import platform
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "kit" / "release"
IMAGE = "floci/floci:2.7.0@sha256:a1e100040c3930a17ac3cf475a26688bd9c11b87ddfed37a3064259312338687"
NAME, NET, ACCOUNT, REGION = "elixa-release-floci", "elixa-release-net", "000000000000", "ap-south-1"
API, HTTPS = 4566, 18443
DOMAIN = {"test": "sample-test.localhost.floci.io", "production": "sample.localhost.floci.io"}


def run(*args, check=True, **kw):
    r = subprocess.run(args, capture_output=True, text=True, **kw)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(map(str, args[:4]))}: {(r.stdout + r.stderr)[-3000:]}")
    return r


def aws_env(key=ACCOUNT, secret="local", token=None):
    """The environment for an AWS call that can only reach Floci. The default key is Floci's admin."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
    e.update(AWS_ENDPOINT_URL=f"http://127.0.0.1:{API}", AWS_REGION=REGION, AWS_DEFAULT_REGION=REGION, AWS_ACCESS_KEY_ID=key,
             AWS_SECRET_ACCESS_KEY=secret, AWS_EC2_METADATA_DISABLED="true", AWS_CONFIG_FILE="/dev/null",
             AWS_SHARED_CREDENTIALS_FILE="/dev/null", RELEASE_VERIFY_SECONDS="90", RELEASE_STEADY_SECONDS="8", RELEASE_BY="release tests")
    if token:
        e["AWS_SESSION_TOKEN"] = token
    return e


def client(service, key=ACCOUNT, secret="local", token=None):
    import boto3
    return boto3.client(service, region_name=REGION, endpoint_url=f"http://127.0.0.1:{API}", aws_access_key_id=key,
                        aws_secret_access_key=secret, aws_session_token=token)


def docker_state():
    """What Docker holds, to prove that the tests leave nothing and touch nothing else."""
    q = lambda *a: set(run("docker", *a).stdout.split("\n")) - {""}          # noqa: E731
    return {"containers": q("ps", "-a", "--format", "{{.ID}} {{.Names}}"), "volumes": q("volume", "ls", "-q"),
            "networks": q("network", "ls", "--format", "{{.Name}}")}


def stay_awake():
    """A Mac that falls asleep stops a release half-way, and on real AWS that goes on costing. Ends with this program."""
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-ims", "-w", str(os.getpid())])


def remove_images(name):
    """Remove the images `release.py build` made for these tests' own sample app, and no others."""
    for k in ("backend", "keyflow"):
        tags = run("docker", "images", f"elixa-release/{name}-{k}", "--format", "{{.Repository}}:{{.Tag}}").stdout.split()
        if tags:
            run("docker", "rmi", *tags, check=False)


class Floci:
    def __enter__(self):
        stay_awake()
        for port in (API, HTTPS):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    raise SystemExit(f"port {port} is in use: is another Floci running?")
        self.before = docker_state()
        run("docker", "network", "create", "--subnet", "10.78.0.0/24", NET)
        run("docker", "run", "-d", "--name", NAME, "--network", NET, "-p", f"127.0.0.1:{API}:4566", "-p", f"127.0.0.1:{HTTPS}:443",
            "-v", "/var/run/docker.sock:/var/run/docker.sock",
            *[x for k, v in {
                "FLOCI_SERVICES_DOCKER_NETWORK": NET, "FLOCI_HOSTNAME": NAME, "FLOCI_SERVICES_IAM_ENFORCEMENT_ENABLED": "true",
                "FLOCI_SERVICES_RDS_DEFAULT_POSTGRES_IMAGE": os.environ.get("RELEASE_TEST_POSTGRES", "postgres:16"),
                "FLOCI_SERVICES_UI_ENABLED": "false", "FLOCI_SERVICES_ECR_URI_STYLE": "path",
                "FLOCI_SERVICES_ECR_REGISTRY_CONTAINER_NAME": f"{NAME}-registry", "FLOCI_SERVICES_ECR_KEEP_RUNNING_ON_SHUTDOWN": "false",
            }.items() for x in ("-e", f"{k}={v}")], IMAGE)
        for _ in range(60):
            try:
                client("sts").get_caller_identity()
                return self
            except Exception:
                time.sleep(0.5)
        raise RuntimeError("Floci did not start")

    def __exit__(self, *exc):
        remove_images("sample")
        keep = os.environ.get("RELEASE_TEST_LOG")
        if keep:
            r = run("docker", "logs", NAME, check=False)
            Path(keep).write_text(r.stdout + r.stderr)
        run("docker", "stop", "-t", "20", NAME, check=False)
        run("docker", "rm", "-v", NAME, check=False)
        after = docker_state()
        # only what this run made: names Floci gives its own, that were not there before
        for line in after["containers"] - self.before["containers"]:
            if line.split(" ", 1)[1].startswith(("floci-aws-", NAME)):
                run("docker", "rm", "-f", "-v", line.split()[0], check=False)
        for v in docker_state()["volumes"] - self.before["volumes"]:
            if v.startswith("floci-aws-"):
                run("docker", "volume", "rm", v, check=False)
        for n in docker_state()["networks"] - self.before["networks"]:
            if n == NET or n.startswith("floci-"):
                run("docker", "network", "rm", n, check=False)


class Project:
    """A customer's repository: the sample app with the release kit in it, set up once by an admin."""

    def __init__(self, folder: Path):
        self.dir = folder
        shutil.copytree(HERE / "sample", folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(KIT, folder / "release", ignore=shutil.ignore_patterns(".terraform", ".terraform-*", "results", "__pycache__"))
        shutil.move(folder / "settings.json", folder / "release" / "settings.json")
        self.git("init", "-q")
        self.roles = {}

    def git(self, *a):
        return run("git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *a, cwd=self.dir).stdout.strip()

    def commit(self, words="change"):
        self.git("add", "-A")
        self.git("commit", "-qm", words, "--allow-empty")
        return self.git("rev-parse", "--short=12", "HEAD")

    def settings(self, change):
        p = self.dir / "release" / "settings.json"
        s = json.loads(p.read_text())
        change(s)
        p.write_text(json.dumps(s, indent=2) + "\n")

    def edit(self, file, old, new):
        p = self.dir / file
        text = p.read_text()
        assert old in text, (file, old)
        p.write_text(text.replace(old, new))

    def set_up(self):
        """The admin's part: a certificate, the bootstrap folder, and values for the app's secrets come later."""
        crt, key = self.dir.parent / "crt.pem", self.dir.parent / "key.pem"
        run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", str(key), "-out", str(crt),
            "-subj", "/CN=release tests", "-addext", "subjectAltName=" + ",".join(f"DNS:{d}" for d in DOMAIN.values()))
        arn = client("acm").import_certificate(Certificate=crt.read_bytes(), PrivateKey=key.read_bytes())["CertificateArn"]

        def change(s):
            s["backend"]["architecture"] = "ARM64" if platform.machine() in ("arm64", "aarch64") else "X86_64"
            s["backend"]["key_flow"]["environment"]["CA_PEM"] = crt.read_text()
            for e, d in DOMAIN.items():
                s["environments"][e].update(domain=d, certificate_arn=arn)
        self.settings(change)
        for f in ("infra", "bootstrap"):                 # Floci has no <bucket>.address or <account>.address names
            (self.dir / "release" / f / "floci_override.tf").write_text('provider "aws" {\n  s3_use_path_style          = true\n  skip_requesting_account_id = true\n  endpoints {\n    s3control = "http://localhost:4566"\n  }\n}\n')
        # The kit refuses unencrypted connections to the files bucket. Floci honours that, and these tests reach it over
        # plain HTTP, so here the rule names another bucket's owner instead. That one line is not tested on Floci.
        with (self.dir / "release" / "infra" / "floci_override.tf").open("a") as o:
            o.write('''
resource "aws_s3_bucket_policy" "files" {
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Sid = "FlociOnly", Effect = "Deny", Principal = "*", Action = "s3:*", Resource = "${aws_s3_bucket.files.arn}/*", Condition = { StringEquals = { "aws:PrincipalAccount" = "999999999999" } } }] })
}
''')
        b = f"-chdir={self.dir / 'release' / 'bootstrap'}"
        run("terraform", b, "init", "-input=false", env=aws_env())
        run("terraform", b, "apply", "-auto-approve", "-input=false", env=aws_env())
        self.bootstrap_again = run("terraform", b, "plan", "-input=false", "-detailed-exitcode", env=aws_env(), check=False).returncode
        for e in ("test", "production"):
            client("iam").create_user(UserName=f"github-{e}")
            client("iam").put_user_policy(UserName=f"github-{e}", PolicyName="p", PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
                {"Effect": "Allow", "Action": "sts:AssumeRole", "Resource": "*"}]}))
            k = client("iam").create_access_key(UserName=f"github-{e}")["AccessKey"]
            self.roles[e] = (k["AccessKeyId"], k["SecretAccessKey"])
        self.play_github()
        self.commit("set up")

    @staticmethod
    def play_github():
        """GitHub's sign-in cannot be played here. One user per GitHub environment stands in for it, added to the role's
        trust on Floci only: what each role may then do is the kit's own policy, unchanged."""
        for e in ("test", "production"):
            trust = client("iam").get_role(RoleName=f"sample-release-{e}")["Role"]["AssumeRolePolicyDocument"]
            trust["Statement"].append({"Effect": "Allow", "Principal": {"AWS": f"arn:aws:iam::{ACCOUNT}:user/github-{e}"}, "Action": "sts:AssumeRole"})
            client("iam").update_assume_role_policy(RoleName=f"sample-release-{e}", PolicyDocument=json.dumps(trust))
            # AWS checks these calls against the part's own tag, which the kit allows; Floci against "any resource"
            client("iam").put_role_policy(RoleName=f"sample-release-{e}", PolicyName="floci-only", PolicyDocument=json.dumps(
                {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["ec2:DisassociateRouteTable", "ec2:DisassociateAddress"], "Resource": "*"}]}))

    def accept_todays_weaknesses(self, build_output):
        """What a person may do about weaknesses that must wait. The sample's base image ages; these tests must not."""
        ids = sorted(set(re.findall(r"\(((?:CVE|GHSA)-[\w-]+)\)", build_output)))
        until = time.strftime("%Y-%m-%d", time.localtime(time.time() + 2 * 86400))
        (self.dir / "release" / "accepted-risks.yaml").write_text("vulnerabilities:\n" + "".join(
            f"  - id: {i}\n    expired_at: {until}\n    statement: the sample app, for these tests only, never open to the internet\n" for i in ids))
        return self.commit("accept today's weaknesses until " + until)

    def sign_in(self, who, role=None):
        """Return the environment of a pipeline job that runs in GitHub environment `who` and takes a role."""
        c = client("sts", *self.roles[who]).assume_role(RoleArn=f"arn:aws:iam::{ACCOUNT}:role/sample-release-{role or who}", RoleSessionName="job")["Credentials"]
        return aws_env(c["AccessKeyId"], c["SecretAccessKey"], c["SessionToken"])

    def release(self, who, *args):
        """Run one release command as that pipeline job. Returns (exit code, output)."""
        r = run(sys.executable, "release/release.py", *args, cwd=self.dir, env=self.sign_in(who), check=False)
        return r.returncode, r.stdout + r.stderr


def name_listener(env):
    """Floci serves every load balancer from one socket, and tells two apart only by a rule that names the domain. On AWS
    each has its own addresses, so the kit makes no such rule; the tests add it, as Floci's documentation says."""
    elb = client("elbv2")
    lb = elb.describe_load_balancers(Names=[f"sample-{env}"])["LoadBalancers"][0]["LoadBalancerArn"]
    listener = elb.describe_listeners(LoadBalancerArn=lb)["Listeners"][0]
    elb.create_rule(ListenerArn=listener["ListenerArn"], Priority=1, Conditions=[{"Field": "host-header", "HostHeaderConfig": {"Values": [DOMAIN[env]]}}],
                    Actions=[{"Type": "forward", "TargetGroupArn": listener["DefaultActions"][0]["TargetGroupArn"]}])


def visit(env, path="/", timeout=5):
    """Open the app as a person does, over HTTPS through the load balancer. Returns (status, answer)."""
    tls = ssl._create_unverified_context()
    raw = socket.create_connection(("127.0.0.1", HTTPS), timeout=timeout)
    c = http.client.HTTPSConnection(DOMAIN[env], timeout=timeout)
    c.sock = tls.wrap_socket(raw, server_hostname=DOMAIN[env])
    c.request("GET", path)
    a = c.getresponse()
    body = a.read()
    c.close()
    return a.status, json.loads(body) if a.status == 200 else body.decode(errors="replace")
