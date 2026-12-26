"""The same release on real AWS, once, with the sample app, then everything deleted.

    python real_aws.py run   --account <id> --profile <aws profile> --folder <a folder that stays until clean has passed>
    python real_aws.py clean --account <id> --profile <aws profile> --folder <the same folder>

About 50 minutes. It costs money while it runs (by our estimate 0.15 USD an hour), so it always deletes what it made, also after a failure, and then
asks AWS itself what is left. It refuses any account but the one named. Production is not made: only what a test
environment needs. What it proves and Floci cannot: the address list, AWS's own permissions, network, timings and
load balancer. GitHub's sign-in is still played: the person's own sign-in stands in for it in the roles' trust.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import boto3

from floci import HERE, KIT, Project, remove_images, run, stay_awake

REGION, NAME = "ap-south-1", "elixakit"
ID = f"{NAME}-test"


class Aws:
    """The person's own sign-in, read fresh for each use and never printed or written down."""

    def __init__(self, account, profile):
        self.account, self.profile = account, profile
        got = self.client("sts").get_caller_identity()["Account"]
        if got != account:
            sys.exit(f"refused: this profile reaches account {got}, not {account}")

    def keys(self):
        k = json.loads(run("aws", "configure", "export-credentials", "--profile", self.profile, "--format", "process").stdout)
        return k["AccessKeyId"], k["SecretAccessKey"], k["SessionToken"]

    def client(self, service, keys=None, region=REGION):
        a, s, t = keys or self.keys()
        return boto3.client(service, region_name=region, aws_access_key_id=a, aws_secret_access_key=s, aws_session_token=t)

    def env(self, keys=None):
        a, s, t = keys or self.keys()
        e = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
        e.update(AWS_REGION=REGION, AWS_DEFAULT_REGION=REGION, AWS_ACCESS_KEY_ID=a, AWS_SECRET_ACCESS_KEY=s, AWS_SESSION_TOKEN=t,
                 AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE="/dev/null", RELEASE_BY="release tests", RELEASE_VERIFY_SECONDS="300")
        return e


class RealProject(Project):
    def __init__(self, folder, aws):
        self.aws, self.dir = aws, folder
        if not folder.exists():
            shutil.copytree(HERE / "sample", folder, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(KIT, folder / "release", ignore=shutil.ignore_patterns(".terraform", ".terraform-*", "results", "__pycache__"))
            shutil.move(folder / "settings.json", folder / "release" / "settings.json")
            self.git("init", "-q")

    def bootstrap(self, *args, check=True):
        return run("terraform", f"-chdir={self.dir / 'release' / 'bootstrap'}", *args, env=self.aws.env(), check=check)

    def set_up(self):
        crt, key = self.dir.parent / "crt.pem", self.dir.parent / "key.pem"
        host = f"*.{REGION}.elb.amazonaws.com"                 # our own test certificate, trusted by our own test only
        run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", str(key), "-out", str(crt),
            "-subj", "/CN=release tests", "-addext", f"subjectAltName=DNS:{host}")
        arn = self.aws.client("acm").import_certificate(Certificate=crt.read_bytes(), PrivateKey=key.read_bytes(),
                                                        Tags=[{"Key": "Project", "Value": NAME}])["CertificateArn"]
        me = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=20).read().decode().strip()

        def change(s):
            s.update(name=NAME)
            s["backend"]["architecture"] = "ARM64"
            s["backend"]["key_flow"]["environment"]["CA_PEM"] = crt.read_text()
            s["environments"]["production"]["certificate_arn"] = arn
            s["environments"]["test"].update(certificate_arn=arn, allowed_cidrs=[f"{me}/32"])
            s["environments"]["test"]["database"]["backup_days"] = 1                     # the free plan's limit
        self.settings(change)
        self.bootstrap("init", "-input=false")
        self.bootstrap("apply", "-auto-approve", "-input=false")
        assert self.bootstrap("plan", "-input=false", "-detailed-exitcode", check=False).returncode == 0, "the setup is not stable"
        iam = self.aws.client("iam")
        for e in ("test", "production"):                       # only test's role may be taken by the stand-in for GitHub's test job
            if e == "test":
                trust = iam.get_role(RoleName=f"{NAME}-release-{e}")["Role"]["AssumeRolePolicyDocument"]
                trust["Statement"].append({"Effect": "Allow", "Principal": {"AWS": f"arn:aws:iam::{self.aws.account}:root"}, "Action": "sts:AssumeRole"})
                iam.update_assume_role_policy(RoleName=f"{NAME}-release-{e}", PolicyDocument=json.dumps(trust))
        self.commit("set up")
        time.sleep(15)                                         # AWS needs a moment to know new roles everywhere

    def job(self, role="test"):
        c = self.aws.client("sts").assume_role(RoleArn=f"arn:aws:iam::{self.aws.account}:role/{NAME}-release-{role}", RoleSessionName="job")["Credentials"]
        return c["AccessKeyId"], c["SecretAccessKey"], c["SessionToken"]

    def release(self, *args):
        t0 = time.time()
        r = run(sys.executable, "release/release.py", *args, cwd=self.dir, env=self.aws.env(self.job()), check=False)
        out = r.stdout + r.stderr
        print(f"\n--- release.py {' '.join(args)}   exit {r.returncode}, {time.time() - t0:.0f}s\n{out[-3500:]}", flush=True)
        return r.returncode, out


def visit(host, path="/"):
    try:
        with urllib.request.urlopen(f"https://{host}{path}", timeout=8, context=ssl._create_unverified_context()) as a:
            return a.status, json.loads(a.read())
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return 0, type(e).__name__


class People:
    """Someone opens the app twice a second. What did they get?"""

    def __init__(self, host):
        self.host, self.got, self.on = host, Counter(), True

    def __enter__(self):
        self.t = threading.Thread(target=self.use)
        self.t.start()
        return self.got

    def use(self):
        while self.on:
            status, body = visit(self.host)
            self.got[str(status if status else body)] += 1
            time.sleep(0.5)

    def __exit__(self, *a):
        self.on = False
        self.t.join()


RESULTS = []


def expect(line, words, ok, detail=""):
    RESULTS.append((line, bool(ok), words))
    print(f"\n{'PASS' if ok else 'FAIL'}  line {line}: {words} {detail}", flush=True)


def refused(words, fn):
    try:
        fn()
        expect(5, f"the test role may not {words}", False, "IT COULD")
    except Exception as e:
        text = str(e)
        expect(5, f"the test role may not {words}", "AccessDenied" in text or "not authorized" in text or "Unauthorized" in text, "" if "not authorized" in text else text[:200])


def broken(p, mode, words, line, host, v1):
    p.edit("app/app.py", 'BREAK = ""', f'BREAK = "{mode}"')
    p.commit(mode)
    p.release("build")
    with People(host) as got:
        code, out = p.release("deploy", "test")
    if mode != "flow":                                         # a key flow can only fail once the version serves
        expect(line, f"people never met the version whose {mode} is broken", set(got) == {"200"}, str(dict(got)))
    expect(line, f"a version whose {mode} is broken is reported, and the old one is put back", code == 1 and words in out and "was put back and serves" in out)
    expect(line, "the app works for people afterwards", visit(host)[0] == 200)
    p.edit("app/app.py", f'BREAK = "{mode}"', 'BREAK = ""')
    p.commit("mended")


def test(p):
    aws = p.aws
    code, out = p.release("build")
    if "accepted-risks" in out:                                # open to one address, for an hour
        p.accept_todays_weaknesses(out)
        code, out = p.release("build")
    v1 = p.git("rev-parse", "--short=12", "HEAD")
    code, out = p.release("deploy", "test", "--version", v1)
    if code != 2 or "MAIL_KEY" not in out:
        return expect(1, "the environment is made", False)
    host = re.search(r"must point at (\S+)", out)[1]
    aws.client("secretsmanager").put_secret_value(SecretId=f"{ID}/MAIL_KEY", SecretString="made up")
    p.settings(lambda s: s["environments"]["test"].update(domain=host))        # the sample has no domain of its own
    p.commit("domain")
    code, out = p.release("deploy", "test", "--version", v1)
    expect(1, "released from nothing, and the key flow passes through the load balancer", code == 0 and "1 key flow passed" in out)
    if code:
        return None
    expect(1, "this computer, on the list, can open it", visit(host)[0] == 200, str(visit(host)))
    code, out = p.release("deploy", "test", "--version", v1)
    code, out = p.release("deploy", "test", "--version", v1)      # once more: the domain above was a change of its own
    expect(2, "released again: Terraform has nothing to change", code == 0 and "s: nothing to change" in out)

    mine = json.loads((p.dir / "release" / "settings.json").read_text())["environments"]["test"]["allowed_cidrs"]
    p.settings(lambda s: s["environments"]["test"].update(allowed_cidrs=["203.0.113.0/24"]))
    code, out = p.release("deploy", "test", "--version", v1)
    got = visit(host)
    expect(6, "an address not on the list is refused", got[0] == 0, str(got))
    expect(6, "and the key flow, from inside, still passes", code == 0 and "1 key flow passed" in out)
    p.settings(lambda s: s["environments"]["test"].update(allowed_cidrs=mine))
    p.commit("list restored")
    p.release("deploy", "test", "--version", v1)

    c = lambda s: aws.client(s, p.job())                                                                # noqa: E731
    refused("take the production role", lambda: aws.client("sts", p.job()).assume_role(RoleArn=f"arn:aws:iam::{aws.account}:role/{NAME}-release-production", RoleSessionName="job"))
    refused("read the database password", lambda: c("secretsmanager").get_secret_value(SecretId=f"{ID}/database-password"))
    refused("make a role", lambda: c("iam").create_role(RoleName=f"{NAME}-x", AssumeRolePolicyDocument="{}"))
    refused("change its own rights", lambda: c("iam").put_role_policy(RoleName=f"{NAME}-release-test", PolicyName="x", PolicyDocument="{}"))
    refused("make an untagged network", lambda: c("ec2").create_vpc(CidrBlock="10.99.0.0/16"))
    refused("make production's network", lambda: c("ec2").create_vpc(CidrBlock="10.99.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": [{"Key": "Project", "Value": NAME}, {"Key": "Environment", "Value": "production"}]}]))
    default = aws.client("ec2").describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"]
    if default:
        refused("tag another network as its own", lambda: c("ec2").create_tags(Resources=[default[0]["VpcId"]], Tags=[{"Key": "Environment", "Value": "test"}]))
    aws.client("s3").put_object(Bucket=f"{NAME}-release-{aws.account}", Key="state/production.tfstate", Body=b"{}")   # else: "no such file"
    refused("read production's state", lambda: c("s3").get_object(Bucket=f"{NAME}-release-{aws.account}", Key="state/production.tfstate"))
    refused("delete the store", lambda: c("s3").delete_bucket(Bucket=f"{NAME}-release-{aws.account}"))

    for mode, words, line in (("start", "stops by itself", 3), ("health", "did not serve within", 3), ("flow", "KEY FLOW FAILED", 4)):
        broken(p, mode, words, line, host, v1)

    (p.dir / "app/migrations/V2__more.sql").write_text("ALTER TABLE notes ADD COLUMN extra text;")
    p.commit("v2")
    p.release("build")
    with People(host) as got:
        code, out = p.release("deploy", "test")
    expect(1, "people noticed nothing while the second version came", set(got) == {"200"}, str(dict(got)))
    expect(1, "a good second version, with a database change", code == 0 and "1 database change(s) made" in out)
    code, out = p.release("rollback", "test")
    expect(4, "a person goes back to the first version", code == 0 and f"{v1} serves in test again" in out)
    p.release("status", "test")
    return None


def clean(p):
    """Delete everything, and ask AWS what is left. Nothing here relies on the test having gone well."""
    aws = p.aws
    print("\n=== deleting everything", flush=True)
    remove_images(NAME)
    if (p.dir / "release" / "bootstrap" / "terraform.tfstate").exists():
        s3, store = aws.client("s3"), f"{NAME}-release-{aws.account}"
        try:
            s3.head_object(Bucket=store, Key="state/test.tfstate")
            code, out = p.release("destroy", "test")
            expect(7, "release.py deletes the test environment, with the test role only", code == 0)
            if code:                                            # it must not stay and cost money: the person's own rights then
                r = run(sys.executable, "release/release.py", "destroy", "test", cwd=p.dir, env=aws.env(), check=False)
                print("deleting with full rights:\n" + (r.stdout + r.stderr)[-3000:], flush=True)
        except s3.exceptions.ClientError:
            pass
        if code_left(aws):
            print("the environment is not gone; the setup stays, so that `clean` can be run again", flush=True)
            return left(aws)
        try:
            for page in s3.get_paginator("list_object_versions").paginate(Bucket=store):
                for v in page.get("Versions", []) + page.get("DeleteMarkers", []):
                    s3.delete_object(Bucket=store, Key=v["Key"], VersionId=v["VersionId"])
        except s3.exceptions.ClientError as e:
            print(e)
        ecr = aws.client("ecr")
        for k in ("backend", "keyflow"):
            try:
                ids = [{"imageDigest": i["imageDigest"]} for i in ecr.describe_images(repositoryName=f"{NAME}/{k}")["imageDetails"]]
                if ids:
                    ecr.batch_delete_image(repositoryName=f"{NAME}/{k}", imageIds=ids)
            except ecr.exceptions.RepositoryNotFoundException:
                pass
        r = p.bootstrap("destroy", "-auto-approve", "-input=false", check=False)
        print((r.stdout + r.stderr)[-600:], flush=True)
    acm = aws.client("acm")
    for c in acm.list_certificates()["CertificateSummaryList"]:
        if {"Key": "Project", "Value": NAME} in acm.list_tags_for_certificate(CertificateArn=c["CertificateArn"])["Tags"]:
            acm.delete_certificate(CertificateArn=c["CertificateArn"])
    logs = aws.client("logs")                                   # ECS makes this one itself
    for g in logs.describe_log_groups(logGroupNamePrefix=f"/aws/ecs/containerinsights/{ID}")["logGroups"]:
        logs.delete_log_group(logGroupName=g["logGroupName"])
    ecs = aws.client("ecs")
    for family in ("template", "backend", "keyflow"):
        for t in ecs.list_task_definitions(familyPrefix=f"{ID}-{family}")["taskDefinitionArns"]:
            ecs.deregister_task_definition(taskDefinition=t)
    # access is asked for at every look: a sign-in's keys may live 15 minutes only. Nobody may delete an automatic backup: AWS does, a while after its database
    for _ in range(30):
        mine = [x for x in aws.client("rds").describe_db_snapshots()["DBSnapshots"] if x["DBInstanceIdentifier"] == ID]
        if not mine:
            break
        time.sleep(20)
    return left(aws)


def code_left(aws):
    """The parts of the environment that cost money and still exist."""
    tag = [{"Name": "tag:Project", "Values": [NAME]}]
    ec2 = aws.client("ec2")
    return {k: v for k, v in {
        "databases": [d["DBInstanceIdentifier"] for d in aws.client("rds").describe_db_instances()["DBInstances"] if d["DBInstanceIdentifier"].startswith(NAME)],
        "load balancers": [x["LoadBalancerName"] for x in aws.client("elbv2").describe_load_balancers()["LoadBalancers"] if x["LoadBalancerName"].startswith(NAME)],
        "NAT gateways": [n["NatGatewayId"] for n in ec2.describe_nat_gateways(Filters=tag)["NatGateways"] if n["State"] != "deleted"],
        "addresses": [a["AllocationId"] for a in ec2.describe_addresses(Filters=tag)["Addresses"]],
        "networks": [v["VpcId"] for v in ec2.describe_vpcs(Filters=tag)["Vpcs"]],
        "clusters": [c for c in aws.client("ecs").list_clusters()["clusterArns"] if NAME in c],
    }.items() if v}


def left(aws):
    """Everything of the test that AWS still knows, whether it costs money or not."""
    iam = aws.client("iam")
    found = code_left(aws)
    rds = aws.client("rds")
    more = {
        "database backups": [b["DBInstanceIdentifier"] for b in rds.describe_db_instance_automated_backups()["DBInstanceAutomatedBackups"] if b["DBInstanceIdentifier"].startswith(NAME)]
        + [s["DBSnapshotIdentifier"] for s in rds.describe_db_snapshots()["DBSnapshots"] if NAME in s["DBSnapshotIdentifier"]],
        "buckets": [b["Name"] for b in aws.client("s3").list_buckets()["Buckets"] if b["Name"].startswith(NAME)],
        "image stores": [r["repositoryName"] for r in aws.client("ecr").describe_repositories()["repositories"] if r["repositoryName"].startswith(NAME)],
        "secrets": [s["Name"] for s in aws.client("secretsmanager").list_secrets(IncludePlannedDeletion=True)["SecretList"] if s["Name"].startswith(NAME)],
        "logs": [g["logGroupName"] for g in aws.client("logs").describe_log_groups()["logGroups"] if NAME in g["logGroupName"]],
        "budgets": [b["BudgetName"] for b in aws.client("budgets", region="us-east-1").describe_budgets(AccountId=aws.account).get("Budgets", []) if b["BudgetName"].startswith(NAME)],
        "roles": [r["RoleName"] for page in iam.get_paginator("list_roles").paginate() for r in page["Roles"] if r["RoleName"].startswith(NAME)],
        "sign-in providers": [x["Arn"] for x in iam.list_open_id_connect_providers()["OpenIDConnectProviderList"] if "githubusercontent" in x["Arn"]],
        "certificates": [c["DomainName"] for c in aws.client("acm").list_certificates()["CertificateSummaryList"] if "elb.amazonaws.com" in str(c)],
    }
    found.update({k: v for k, v in more.items() if v})
    print("\n=== left in the account:", json.dumps(found) if found else "nothing", flush=True)
    return found


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("what", choices=["run", "clean"])
    for x in ("account", "profile", "folder"):
        a.add_argument(f"--{x}", required=True)
    a = a.parse_args()
    stay_awake()
    aws = Aws(a.account, a.profile)
    p = RealProject(Path(a.folder).resolve() / "repo", aws)
    t0 = time.time()
    try:
        if a.what == "run":
            p.set_up()
            print(f"set up in {time.time() - t0:.0f}s", flush=True)
            test(p)
    except Exception as e:
        expect(0, f"the test itself stopped: {type(e).__name__}: {str(e)[-3000:]}", False)
    finally:
        try:
            rest = clean(p)
        except Exception as e:
            print(f"\n!!! the clean-up stopped: {type(e).__name__}: {str(e)[-2000:]}\n!!! run `clean` again: things may still cost money", flush=True)
            rest = left(aws) or {"the clean-up": "stopped before its end"}
    expect(7, "nothing is left in the account", not rest, json.dumps(rest) if rest else "")
    print(f"\n=== {time.time() - t0:.0f}s")
    for line, ok, words in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {line}  {words}")
    return 0 if all(ok for _, ok, _ in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
