"""The release, from the outside, on a local copy of AWS: an admin sets up once, then pipeline jobs that hold only their
own role release good and bad versions while people use the app. Numbers are the lines of the design's section 7.

    RELEASE_ON_FLOCI=1 pytest test_on_floci.py -v        about 10 minutes

Floci gets control of this computer's Docker, so it never starts by itself: the variable above is the person's yes.
Not tested here, because Floci cannot: Amplify, the load balancer's address list (line 6), ECS's own roll-back, GitHub's
sign-in, and the "encrypted connections only" rule of the files bucket.
"""
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest

import floci as f

pytestmark = pytest.mark.skipif(os.environ.get("RELEASE_ON_FLOCI") != "1", reason="set RELEASE_ON_FLOCI=1: it gives Floci control of Docker")


class People:
    """Someone opens the app four times a second. What did they get?"""

    def __init__(self, env):
        self.env, self.got, self.on = env, Counter(), True

    def __enter__(self):
        self.t = threading.Thread(target=self.use)
        self.t.start()
        return self.got

    def use(self):
        while self.on:
            try:
                status, body = f.visit(self.env)
                self.got["the note is there" if status == 200 and "keep me" in body["notes"] else f"{status} {str(body)[:80]}"] += 1
            except Exception as e:
                self.got[type(e).__name__] += 1
            time.sleep(0.25)

    def __exit__(self, *a):
        self.on = False
        self.t.join()


def say(p, words):
    print(f"\n--- {words}\n{p[1][-2500:]}", flush=True)
    return p


def test_a_release_from_nothing_to_nothing(tmp_path):
    with f.Floci() as floci:
        before = floci.before
        p = f.Project(tmp_path / "repo")
        p.set_up()
        assert p.bootstrap_again == 0, "the once-only setup is not stable"

        code, out = say(p.release("test", "build"), "build")
        if "accepted-risks" in out:                                     # today's weaknesses in the sample's base image
            p.accept_todays_weaknesses(out)
            code, out = say(p.release("test", "build"), "build, with the risks a person accepted")
        assert code == 0, out
        v1 = p.git("rev-parse", "--short=12", "HEAD")

        # 5. production: not before it passed in test, not with the test job's role, and the test job cannot take the other
        code, out = say(p.release("production", "deploy", "production"), "production, before test")
        assert code == 2 and "has not passed in test" in out
        with pytest.raises(Exception, match="not authorized to perform: sts:AssumeRole"):
            p.sign_in("test", role="production")

        # 1. from nothing. The app's own secret is still empty: a clear word, and no half-started app
        code, out = say(p.release("test", "deploy", "test"), "first release, a secret has no value")
        assert code == 2 and "MAIL_KEY" in out and "start the new version" not in out
        f.client("secretsmanager").put_secret_value(SecretId="sample-test/MAIL_KEY", SecretString="made up")
        f.name_listener("test")
        code, out = say(p.release("test", "deploy", "test"), "1. first release")
        assert code == 0 and "1 key flow passed" in out, out
        assert f.visit("test")[1]["profile"] == "test"
        db = f.run("docker", "ps", "--filter", "name=floci-aws-rds", "--format", "{{.Names}}").stdout.split()[0]
        f.run("docker", "exec", db, "psql", "-U", "app_owner", "-d", "sample", "-c", "insert into notes(body) values('keep me')")

        # 2. again
        code, out = say(p.release("test", "deploy", "test"), "2. again, unchanged")
        assert code == 0 and "s: nothing to change" in out and "database changes" not in out
        code, out = p.release("test", "deploy", "production")
        assert code != 0 and "AccessDenied" in out.replace(" ", ""), out                       # 5, by the cloud itself

        def production():
            """Runs while the broken versions are only being built, so nothing but this can disturb test."""
            first = say(p.release("production", "deploy", "production", "--version", v1), "production, its secret is empty")
            f.client("secretsmanager").put_secret_value(SecretId="sample-production/MAIL_KEY", SecretString="made up")
            f.name_listener("production")
            return first, say(p.release("production", "deploy", "production", "--version", v1), "production")

        def build(mode):
            p.edit("app/app.py", 'BREAK = ""', f'BREAK = "{mode}"')
            version = p.commit(mode)
            assert p.release("test", "build")[0] == 0
            p.edit("app/app.py", f'BREAK = "{mode}"', 'BREAK = ""')
            return version

        with ThreadPoolExecutor() as pool, People("test") as got:
            prod = pool.submit(production)
            broken = {mode: build(mode) for mode in ("start", "health", "flow")}
            (empty, _), (code, out) = prod.result()
        assert empty == 2 and code == 0, out
        assert "key flows" not in out and f.visit("production")[1] == {"notes": [], "profile": "production"}, "production got test's data"
        assert set(got) == {"the note is there"}, got                    # making production disturbs nobody in test

        # 3 and 4. versions that crash, that are sick, and that serve but do not work
        for line, mode, words in (("3", "start", "the new version stops by itself"), ("3", "health", "did not serve within"), ("4", "flow", "KEY FLOW FAILED")):
            with People("test") as got:
                code, out = say(p.release("test", "deploy", "test", "--version", broken[mode]), f"{line}. a version whose {mode} is broken")
                time.sleep(2)
            print("people got:", dict(got))
            assert code == 1 and words in out and "was put back and serves" in out, out
            assert v1 in p.release("test", "status", "test")[1]
            if mode != "flow":                                           # a key flow can only fail once the version serves
                assert set(got) == {"the note is there"}, got
            assert f.visit("test")[0] == 200 and "keep me" in f.visit("test")[1]["notes"]

        # A release that was killed just after it switched to a broken version: the next run must bring the good one back
        ecs = f.client("ecs")
        bad = next(d for d in ecs.list_task_definitions(familyPrefix="sample-test-backend", sort="DESC")["taskDefinitionArns"]
                   if ecs.describe_task_definition(taskDefinition=d)["taskDefinition"]["containerDefinitions"][0]["dockerLabels"]["elixa.version"] == broken["start"])
        ecs.update_service(cluster="sample-test", service="app", taskDefinition=bad, desiredCount=1)
        code, out = say(p.release("test", "deploy", "test", "--version", broken["start"]), "the run after a killed one")
        assert code == 1 and "was put back and serves" in out and v1 in p.release("test", "status", "test")[1], out

        # a good second version with a new column, then a person goes back
        (p.dir / "app/migrations/V2__more.sql").write_text("ALTER TABLE notes ADD COLUMN extra text;")
        v2 = p.commit("v2")
        assert p.release("test", "build")[0] == 0
        with People("test") as got:
            code, out = say(p.release("test", "deploy", "test"), "a good second version")
            assert code == 0 and "1 database change(s) made" in out, out
            code, out = say(p.release("test", "rollback", "test"), "a person goes back")
        assert code == 0 and f"{v1} serves in test again" in out, out
        assert set(got) == {"the note is there"}, got

        # a third drops a column, allowed by a person: going back past it is refused
        (p.dir / "app/migrations/V3__drop.sql").write_text("-- release-allow: nobody reads it\nALTER TABLE notes DROP COLUMN old_column;")
        p.commit("v3")
        assert p.release("test", "build")[0] == 0 and p.release("test", "deploy", "test")[0] == 0
        code, out = say(p.release("test", "rollback", "test", "--version", v2), "going back past a dropped column")
        assert code == 2 and "V3__drop.sql" in out

        # production's data: neither a release nor its role can delete it
        assert p.release("production", "destroy", "production")[0] == 2
        e = p.sign_in("production")
        rds = f.client("rds", e["AWS_ACCESS_KEY_ID"], e["AWS_SECRET_ACCESS_KEY"], e["AWS_SESSION_TOKEN"])
        with pytest.raises(Exception, match="explicit deny"):
            rds.delete_db_instance(DBInstanceIdentifier="sample-production", SkipFinalSnapshot=True)
        p.settings(lambda s: s["environments"]["production"]["database"].update(size="db.t4g.medium"))
        code, out = say(p.release("production", "preview", "production"), "a preview")
        assert code == 0 and "1 to change" in out

        # 10. the stand-in login in production
        image = json.loads(f.client("s3").get_object(Bucket="sample-release-000000000000", Key=f"builds/{v1}.json")["Body"].read())["images"]["backend"]
        r = f.run("docker", "run", "--rm", "--network", "none", "-e", "PROFILE=production", "-e", "AUTH_MODE=standin", image, check=False)
        assert r.returncode and "stand-in login is never allowed" in r.stdout + r.stderr

        # 7. nothing left that costs money
        code, out = say(p.release("test", "destroy", "test"), "7. delete test")
        assert code == 0, out
        rds = f.client("rds")
        assert [d["DBInstanceIdentifier"] for d in rds.describe_db_instances()["DBInstances"]] == ["sample-production"]
        assert [b["LoadBalancerName"] for b in f.client("elbv2").describe_load_balancers()["LoadBalancers"]] == ["sample-production"]
        nat = f.client("ec2").describe_nat_gateways()["NatGateways"]
        assert len([n for n in nat if n["State"] not in ("deleted", "deleting")]) == 1
        assert "sample-test-files-000000000000" not in [b["Name"] for b in f.client("s3").list_buckets()["Buckets"]]
        assert f.visit("production")[0] == 200                                                   # untouched
    assert f.docker_state() == before, "the tests left something in Docker"
