"""The web hosting writer on a real AWS account: AWS_PROFILE=<profile> python3 real_amplify.py <account number> <an empty folder to work in>.

By hand, never by pytest. It costs a few cents. It makes a bucket and one web app closed to everyone but this computer, releases good and broken
versions, goes back, deletes everything (also after a failure) and then asks AWS what is left. It refuses any other account than the one named.
"""
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3

REGION, T0 = os.environ.get("AWS_REGION", "ap-south-1"), time.time()


def say(*a):
    print(f"[{time.time() - T0:4.0f}s]", *a, flush=True)


def main(account: str, work: Path) -> None:
    import web
    assert boto3.client("sts").get_caller_identity()["Account"] == account, "another account is signed in"
    name = f"elixaweb{int(time.time()) % 1000000}"
    bucket, s3 = f"{name}-records-{account}", boto3.client("s3", region_name=REGION)
    me = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()
    w = web.Web(Path(tempfile.mkdtemp(dir=work)))
    w.s.update(name=name, region=REGION, state_bucket=bucket)
    w.s["environments"]["test"]["allowed_cidrs"] = [f"{me}/32"]
    w.save()
    v1 = w.commit()

    def rel(*a, want=0, **env):
        code, out = w.run(*a, **env)
        say(*a, "->", out.strip()[-700:] if code else out.strip().splitlines()[-1][:300])
        assert code == want, out
        return w.result("-".join(a[:2])) if len(a) > 1 else None

    def page(path=""):
        address = json.loads(s3.get_object(Bucket=bucket, Key=f"{name}/web/state/test.tfstate")["Body"].read())["outputs"]["address"]["value"]
        try:
            with urllib.request.urlopen(f"{address}/{path}?{time.time_ns()}", timeout=15) as a:
                return a.status, a.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, ""
    s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
    try:
        rel("build"), rel("preview", "test")
        r = rel("deploy", "test")
        assert r["serving"] == v1 and [x["name"] for x in r["steps"]][:3] == ["a site nobody may open", "it is closed", "upload"], r
        assert "hello" in page()[1] and "sample-test.example.com" in page("assets/app.js")[1]
        rel("preview", "test")
        assert "No changes" in (w.app / "release/web/results/preview.txt").read_text(), "the recipe wants to change what it just made"
        v2 = w.commit("second")
        rel("build"), rel("deploy", "test")
        assert "second" in page()[1]
        rel("rollback", "test")
        assert "hello" in page()[1] and rel("status", "test")["serving"] == v1
        # this computer leaves the list, as a pipeline's computer is never on it
        w.s["environments"]["test"]["allowed_cidrs"] = ["203.0.113.7/32"]
        w.save(), w.commit()
        rel("deploy", "test", "--version", v2)
        time.sleep(30)
        assert page()[0] == 403 and "as it must" in rel("verify", "test")["summary"]
        say("PASSED: closed before anything was on it, released, back, and closed to a computer that is not listed")
    finally:
        rel("destroy", "test")
        s3b = boto3.resource("s3", region_name=REGION).Bucket(bucket)
        s3b.objects.all().delete(), s3b.delete()
        waf = boto3.client("wafv2", region_name="us-east-1")
        left = [a["name"] for a in boto3.client("amplify", region_name=REGION).list_apps()["apps"] if a["name"].startswith(name)] \
            + [x["Name"] for x in waf.list_web_acls(Scope="CLOUDFRONT")["WebACLs"] + waf.list_ip_sets(Scope="CLOUDFRONT")["IPSets"] if x["Name"].startswith(name)] \
            + [b["Name"] for b in s3.list_buckets()["Buckets"] if b["Name"].startswith(name)]
        say("LEFT IN AWS:", left or "nothing")
        assert not left


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[1].isdigit():
        sys.exit(__doc__)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.makedirs(sys.argv[2], exist_ok=True)
    main(sys.argv[1], Path(sys.argv[2]).resolve())
