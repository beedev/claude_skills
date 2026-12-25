"""What a fresh reviewer broke in the Kubernetes writer on 25 Dec 2026, each as a person would meet it. A real git repository is the platform's;
the image store's answer and the cluster's are given. What needs a cluster is in real_kubernetes.py."""
import copy
import json
import sys

import pytest
import yaml

import k8s


@pytest.fixture
def w(tmp_path, monkeypatch):
    x = k8s.World(tmp_path, "registry.example.com/apps")
    monkeypatch.syspath_prepend(str(x.app / "release"))
    for m in ("release", "common", "migrations", "templating"):
        sys.modules.pop(m, None)
    import release
    monkeypatch.setattr(release, "published", lambda name, v: "sha256:" + (v * 8)[:64])
    monkeypatch.setattr(release, "stand_ins", lambda v: "")
    real = release.serving
    monkeypatch.setattr(release, "serving", lambda r, env, rec: "" if r.command == "prepare" else real(r, env, rec))
    x.r = release
    return x


def go(w, capsys, *a, want=0, merge=True):
    code = w.r.main([*a, *(["--push"] if a[0] in ("prepare", "rollback", "destroy") else [])])
    out = capsys.readouterr().out
    assert code == want, out
    if code == 0 and merge and a[0] in ("prepare", "rollback", "destroy") and "nothing to change" not in out:
        w.merge(w.result("-".join(a[:2])))
    return out


def new(w, capsys, env="test", **files):
    for f, text in files.items():
        p = w.app / "app/migrations" / f.replace("__sql", ".sql").replace("__in__", "/")
        p.parent.mkdir(exist_ok=True)
        p.write_text(text)
    w.save()
    v = w.commit()
    go(w, capsys, "prepare", env)
    return v


def rec(w, env="test"):
    return json.loads(w.asked(f"apps/sample/{env}/release.json"))


DROP = "-- release-allow: nobody reads it\nALTER TABLE notes DROP COLUMN %s;"


def test_two_environments_never_share_a_place(w, capsys):
    s = copy.deepcopy(w.s)
    w.s["environments"]["test"].update(namespace="sample", host="sample.example.com")
    w.save()
    out = go(w, capsys, "check", want=2)
    assert "a test release would replace production" in out and "the same host" in out
    w.s = s                                                              # the same name on a cluster of its own is no clash
    s["environments"]["test"]["namespace"] = "sample"
    s["environments"]["production"]["argo"] = {"server": "https://prod.example.com", "project": "live"}
    v = new(w, capsys)
    go(w, capsys, "prepare", "production", "--version", v)
    app = {e: yaml.safe_load(w.asked(f"argocd/sample-{e}.yaml"))["spec"] for e in ("test", "production")}
    assert app["production"]["destination"]["server"] == "https://prod.example.com" and app["production"]["project"] == "live"
    assert app["test"]["destination"]["server"] == "https://kubernetes.default.svc"


def test_a_test_release_never_touches_a_file_of_production(w, capsys):
    d = w.app / "release/theirs"
    d.mkdir()
    (d / "templates.json").write_text(json.dumps({"files": [{"template": "a.yaml", "to": "services/{name}/common.yaml"}]}))
    (d / "a.yaml").write_text("image: [[ version ]]\n")
    w.s["platform"]["templates"] = "release/theirs"
    v = new(w, capsys)
    assert "test has the same files: services/sample/common.yaml" in go(w, capsys, "prepare", "production", "--version", v, want=2)


def test_a_dropped_column_is_noticed_whatever_its_file_is_called(w, capsys):
    new(w, capsys, **{"20260101_a__in__migration__sql": DROP % "a"})       # Prisma: every file has the same name
    new(w, capsys, **{"20260102_b__in__migration__sql": DROP % "b"})
    assert "20260102_b/migration.sql" in go(w, capsys, "rollback", "test", want=2)


def test_production_still_knows_what_a_forced_way_back_in_test_left_behind(w, capsys):
    v1 = new(w, capsys)
    v2 = new(w, capsys, V2__drop__sql=DROP % "body")
    go(w, capsys, "rollback", "test", "--anyway")
    assert rec(w)["database"] == ["V2__drop.sql"] and rec(w)["one_way"] == []
    go(w, capsys, "prepare", "production", "--version", v1)
    go(w, capsys, "prepare", "test", "--version", v2)
    go(w, capsys, "prepare", "production", "--version", v2)
    assert "cannot read the database any more" in go(w, capsys, "rollback", "production", want=2)


def test_going_back_brings_the_old_files_not_todays_settings(w, capsys):
    v1 = new(w, capsys)
    before = w.asked("apps/sample/test/api.yaml")
    w.s["parts"][0]["port"] = 9999
    w.s["parts"].append({**copy.deepcopy(w.s["parts"][0]), "id": "worker", "paths": ["/w"], "migrate": None})
    for e in w.s["environments"].values():
        e["parts"]["worker"] = {"copies": 2, "cpu": "1", "memory": "1Gi"}
    new(w, capsys)
    assert "9999" in w.asked("apps/sample/test/worker.yaml")
    go(w, capsys, "rollback", "test")
    there = k8s.git(w.platform, "ls-tree", "-r", "--name-only", "main").split()
    assert w.asked("apps/sample/test/api.yaml") == before and rec(w)["version"] == v1
    assert "apps/sample/test/worker.yaml" not in there and "apps/sample/test/migrate.yaml" not in there      # the old change must not run again
    assert "apps/sample/test/migrate.yaml" not in rec(w)["files"]


def test_a_second_way_back_does_not_offer_the_broken_version(w, capsys):
    v1, v2, v3 = new(w, capsys), new(w, capsys), new(w, capsys)
    go(w, capsys, "rollback", "test")
    assert rec(w)["version"] == v2
    go(w, capsys, "rollback", "test")
    assert rec(w)["version"] == v1 and rec(w)["left"] == [v3, v2]
    assert f"already went back from {v3}, {v2}" in go(w, capsys, "rollback", "test", want=2)
    go(w, capsys, "rollback", "test", "--version", v3)                    # asked for by name, it is given; the branches never clash
    assert rec(w)["version"] == v3


def test_one_more_try_is_a_change_that_can_be_approved(w, capsys):
    v = new(w, capsys)
    assert "nothing to change" in go(w, capsys, "prepare", "test")
    go(w, capsys, "prepare", "test", "--again")
    assert rec(w)["version"] == v and rec(w)["tries"] == 2
    assert "nothing to change" in go(w, capsys, "prepare", "test")


def test_verify_sees_other_settings_behind_the_same_image(w, capsys, monkeypatch):
    for e in w.s["environments"].values():
        e.update(kube_context="x", address_check=False)
    v = new(w, capsys)
    old = yaml.safe_load(w.asked("apps/sample/test/api.yaml").split("\n---\n")[0])
    w.s["environments"]["test"]["parts"]["api"]["memory"] = "1Gi"
    new_ = lambda: yaml.safe_load(w.asked("apps/sample/test/api.yaml").split("\n---\n")[0])               # noqa: E731
    w.save()
    go(w, capsys, "prepare", "test", "--version", v)
    live = {}

    def cluster(r, env, *a):
        if a[1] == "deployment" and a[2] != "--field-selector":
            return {**live["d"], "metadata": {**live["d"]["metadata"], "generation": 1},
                    "status": {"observedGeneration": 1, "replicas": 1, "updatedReplicas": 1, "availableReplicas": 1}}
        return {"items": []}
    for k, x in {"cluster": cluster, "LIMIT": 0, "STEADY": 0, "POLL": 0}.items():
        monkeypatch.setattr(w.r, k, x)
    live["d"] = old
    assert old["spec"]["template"]["spec"]["containers"][0]["image"] == new_()["spec"]["template"]["spec"]["containers"][0]["image"]
    assert "the image is right, but" in go(w, capsys, "verify", "test", want=1) and w.result("verify-test")["serving"] is None
    live["d"] = new_()
    assert "the released image and settings" in go(w, capsys, "verify", "test")


def test_no_password_is_ever_written_to_the_platform(w, capsys):
    e = w.s["environments"]["test"]["environment"]
    e.update(DATABASE_URL="postgresql://sample:S3cretPw@db/x", SMTP_PASS="x", JWT_SIGNING_KEY="x")
    w.s["environments"]["test"]["ingress"]["annotations"] = {"a/b": "https://u:p4ss@x"}
    w.save()
    out = go(w, capsys, "check", want=2)
    for words in ("DATABASE_URL holds a password", "SMTP_PASS looks like", "JWT_SIGNING_KEY looks like", "annotations.a/b holds a password"):
        assert words in out, out
    assert "S3cretPw" not in out and "p4ss" not in out
    w.s = copy.deepcopy(k8s.EXAMPLE)
    w.s["environments"]["test"]["environment"].update(DATABASE_URL="postgresql://$(DB_USER):$(DB_PASSWORD)@db:5432/x", TOKEN_URL="https://id.example.com:8443/t", COMPASS="n")
    w.save()
    w.r.load_settings()


def test_copies_and_yaml_values(w, capsys):
    w.s["environments"]["production"]["parts"]["api"].update(copies=0)
    w.s["environments"]["test"]["parts"]["api"].update(copies=5, max_copies=2)
    w.save()
    out = go(w, capsys, "check", want=2)
    assert "copies is less than 1" in out and "max_copies is less than copies" in out
    w.s = copy.deepcopy(k8s.EXAMPLE)
    t = w.s["environments"]["test"]
    t["ingress"]["annotations"] = {"a/redirect": True, "a/timeout": 300}
    t["environment"]["FEATURE"] = True
    t["parts"]["api"].update(copies=5, max_copies=8)
    w.save()
    out = w.r.files(w.r.load_settings(), "test", "v" * 32, {"api": "r/x@sha256:" + "0" * 64})
    api = list(yaml.safe_load_all(out["apps/sample/test/api.yaml"]))
    assert yaml.safe_load(out["apps/sample/test/ingress.yaml"])["metadata"]["annotations"] == {"a/redirect": "true", "a/timeout": "300"}
    assert {"name": "FEATURE", "value": "true"} in api[0]["spec"]["template"]["spec"]["containers"][0]["env"]
    assert api[0]["spec"]["replicas"] == 5                                 # switching the autoscaler on never drops the running copies
    app = yaml.safe_load(out["argocd/sample-test.yaml"])["spec"]
    assert app["ignoreDifferences"][0]["name"] == "sample-api" and app["syncPolicy"]["syncOptions"] == ["CreateNamespace=true", "RespectIgnoreDifferences=true"]
    assert w.r.templating.fill("image: r/app:[[ v ]]\nx: [[ v ]]", {"v": "1a"}) == 'image: r/app:1a\nx: "1a"'
