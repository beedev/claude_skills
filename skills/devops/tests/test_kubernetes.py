"""The Kubernetes writer (Elixa docs/elixa/KUBERNETES-WRITER-DESIGN-2026-12-25.md) from the app's repository to the pull request: a real git
repository as the platform's, and a real image registry in Docker. No cluster: tests/test_on_kind.py has one."""
import copy
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
import yaml

import k8s

sys.path.insert(0, str(k8s.HERE.parent / "kit/kubernetes"))
import templating  # noqa: E402

needs_docker = pytest.mark.skipif(not shutil.which("docker"), reason="needs Docker")


@pytest.fixture(scope="module")
def registry():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    c = subprocess.run(["docker", "run", "-d", "--rm", "-p", f"127.0.0.1:{port}:5000", "registry:2"], capture_output=True, text=True, check=True).stdout.strip()
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/v2/", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield f"localhost:{port}"
    subprocess.run(["docker", "rm", "-f", c], capture_output=True)


@pytest.fixture
def w(tmp_path):
    return k8s.World(tmp_path, "registry.example.com/apps")


def docs(text):
    return {d["kind"]: d for d in yaml.safe_load_all(text) if d}


@needs_docker
def test_from_a_build_to_the_pull_request_and_back(tmp_path, registry):
    w = k8s.World(tmp_path, registry)
    v1 = w.commit()
    code, out = w.run("prepare", "test")
    assert code == 2 and "is not built" in out
    # what `build` publishes, without its scan (test_check covers that): a small image, so this test takes seconds
    def publish(v, text):
        (tmp_path / "img").mkdir(exist_ok=True)
        (tmp_path / "img/Dockerfile").write_text("FROM scratch\nCOPY f /f\n")
        (tmp_path / "img/f").write_text(text)
        name = f"{registry}/sample-api:{v}"
        subprocess.run(["docker", "build", "-q", "--provenance=false", "--sbom=false", "-t", name, str(tmp_path / "img")], check=True, capture_output=True)
        subprocess.run(["docker", "push", "-q", name], check=True, capture_output=True)
        subprocess.run(["docker", "rmi", name], check=True, capture_output=True)
    publish(v1, "one")
    code, out = w.run("preview", "test")
    assert code == 0 and "the first release" in out and "+kind: Deployment" in (w.app / "release/results/preview.txt").read_text()
    code, out = w.run("prepare", "test")
    assert code == 0, out
    assert "Not sent" in out and k8s.git(w.platform, "branch", "--list").split() == ["*", "main"]
    code, out = w.run("prepare", "test", "--push")
    assert code == 0, out
    w.merge(w.result("prepare-test"))
    d = docs(w.asked("apps/sample/test/api.yaml"))
    image = d["Deployment"]["spec"]["template"]["spec"]["containers"][0]["image"]
    assert image.startswith(f"{registry}/sample-api@sha256:") and "PodDisruptionBudget" not in d
    job = docs(w.asked("apps/sample/test/migrate.yaml"))["Job"]
    assert job["metadata"]["name"] == "sample-migrate" and job["metadata"]["labels"]["app.kubernetes.io/version"] == v1 and job["spec"]["template"]["spec"]["containers"][0]["image"] == image
    secret = docs(w.asked("apps/sample/test/secrets.yaml"))["ExternalSecret"]
    waves = [int(x["metadata"]["annotations"]["argocd.argoproj.io/sync-wave"]) for x in (secret, job)]
    assert waves == [-2, -1]                                            # the secret, the database change, then everything else
    app = docs(w.asked("argocd/sample-test.yaml"))["Application"]
    assert app["spec"]["source"]["path"] == "apps/sample/test" and app["metadata"]["finalizers"]
    assert w.run("prepare", "test")[1].count("nothing to change") == 1

    # production: only what is in test, and only when test is seen to run it
    code, out = w.run("prepare", "production", "--version", "0000000000aa")
    assert code == 2 and f"that is {v1}" in out
    code, out = w.run("prepare", "production")
    assert code == 1 and "does not answer" in out

    # a second version whose database change cannot be undone, then back
    (w.app / "app/migrations/V2__drop.sql").write_text("-- release-allow: nobody reads it\nALTER TABLE notes DROP COLUMN body;")
    v2 = w.commit()
    publish(v2, "two")
    code, out = w.run("prepare", "test", "--push")
    assert code == 0 and "cannot live with: V2__drop.sql" in (w.app / "release/results/prepare-test.md").read_text(), out
    w.merge(w.result("prepare-test"))
    code, out = w.run("rollback", "test")
    assert code == 2 and "cannot read the database any more: V2__drop.sql" in out
    code, out = w.run("rollback", "test", "--anyway", "--push")
    assert code == 0 and w.result("rollback-test")["proposed"] and not w.result("rollback-test")["serving"], out
    c = w.merge(w.result("rollback-test"))
    assert image in w.asked("apps/sample/test/api.yaml") and not (c / "apps/sample/test/migrate.yaml").exists()
    rec = json.loads(w.asked("apps/sample/test/release.json"))
    assert rec["version"] == v1 and rec["one_way"] == [] and rec["database"] == ["V2__drop.sql"] and rec["left"] == [v2]
    assert "not known: no access to read the cluster" in w.run("status", "test")[1]

    # somebody's own file is never written over; removing takes away exactly ours
    code, out = w.run("destroy", "test", "--push")
    c = w.merge(w.result("destroy-test"))
    assert code == 0 and not (c / "apps/sample/test").exists() and not (c / "argocd/sample-test.yaml").exists() and (c / "README.md").exists()
    (c / "argocd").mkdir(exist_ok=True)
    (c / "argocd/sample-test.yaml").write_text("made by hand")
    k8s.git(c, "add", "-A"), k8s.git(c, "commit", "-qm", "by hand"), k8s.git(c, "push", "-q", "origin", "HEAD:main")
    code, out = w.run("prepare", "test")
    assert code == 2 and "Someone made it by hand" in out


@needs_docker
def test_check_as_a_pull_request_runs_it(w):
    code, out = w.run("check")
    assert code == 0 and "ready to release" in out, out


def paths_of(v, at=()):
    if isinstance(v, dict):
        for k, x in v.items():
            yield from paths_of(x, at + (k,))
    elif isinstance(v, list) and v and isinstance(v[0], dict):
        for i, x in enumerate(v):
            yield from paths_of(x, at + (i,))
    else:
        yield at


# a fact that may be left out: the kit has a safe meaning for it, or does without
OPTIONAL = {("architecture",), ("migrations",), ("parts", 0, "start_seconds"), ("parts", 0, "migrate"), ("parts", 0, "secrets"),
            ("platform", "argo", "create_namespace"), ("environments", "test", "ingress", "tls_secret"), ("environments", "production", "ingress", "tls_secret"),
            ("environments", "production", "parts", "api", "max_copies")}


def test_every_fact_taken_away_is_asked_for_by_name(w, monkeypatch):
    """The design's most important proof: no fact is ever made up."""
    sys.path.insert(0, str(w.app / "release"))
    for m in ("release", "common", "migrations", "templating"):
        sys.modules.pop(m, None)
    import release
    images = {"api": "r/x@sha256:" + "0" * 64}
    path = w.app / "release/settings.json"
    all_ = [p for p in paths_of(k8s.EXAMPLE) if p[-1] != "kube_context" and p[:1] != ("stand_in",)]
    asked = 0
    for p in all_:
        for gone in ("OPEN", None):
            s = copy.deepcopy(k8s.EXAMPLE)
            at = s
            for k in p[:-1]:
                at = at[k]
            if gone is None:
                del at[p[-1]]
            else:
                at[p[-1]] = gone
            path.write_text(json.dumps(s))
            if "environment" in p and gone is None or (p in OPTIONAL and gone is None):
                continue                                            # the app's own setting, or one that may be left out
            try:
                got = release.load_settings()
                for env in release.ENVIRONMENTS:
                    release.files(got, env, "v1", images)
            except release.Refused as e:
                assert str(p[-1]).replace("tls_secret", "tls") in str(e) or str(p[-1]) in str(e), (p, gone, str(e))
                asked += 1
            else:
                raise AssertionError((p, gone, "was written without anyone saying it"))
    assert asked > 60
    path.write_text(json.dumps(k8s.EXAMPLE))
    text = "\n".join(release.files(release.load_settings(), "production", "v1", images).values())
    assert "OPEN" not in text and "sample.example.com" in text and "HorizontalPodAutoscaler" in text and "RespectIgnoreDifferences=true" in text


def test_what_it_refuses(w):
    e = w.s["environments"]["production"]
    e["environment"]["AUTH_MODE"] = "standin"
    e["environment"]["PAY_API_KEY"] = "x"
    e["parts"]["api"] = {"copies": 1, "cpu": "1", "memory": "1Gi"}
    w.s["parts"][0]["run_as"] = 0
    w.s["platform"]["folder"] = "apps/sample"
    w.save()
    code, out = w.run("check")
    assert code == 2
    for words in ("not to the stand-in login", "PAY_API_KEY looks like a secret", "one copy means it is away", "as an administrator", "must hold {environment}"):
        assert words in out, out
    w.s = copy.deepcopy(k8s.EXAMPLE)
    w.save()
    assert w.run("deploy", "test")[0] == 2


def test_a_customers_own_shape_needs_no_change_to_the_kit(w):
    """One values file per app for a chart of theirs, in one folder: another layout, the same facts."""
    d = w.app / "release/theirs"
    d.mkdir()
    (d / "templates.json").write_text(json.dumps({"files": [{"template": "values.yaml", "to": "services/{name}/values-{environment}.yaml"}]}))
    (d / "values.yaml").write_text("team: [[ customer.team ]]\nservice:\n  host: [[ host ]]\n  [[ each p in parts ]]\n  - image: [[ p.image ]]\n"
                                   "    size: [[ p.memory ]]\n    [[ each e in p.environment ]]\n    [[ e.name ]]: [[ e.value ]]\n    [[ end ]]\n  [[ end ]]\n".replace("  host", "  # one\n  host").replace("service:\n", "").replace("  # one\n  host", "host").replace("  [[ each p", "parts:\n  [[ each p"))
    w.s["platform"]["templates"] = "release/theirs"
    w.save()
    sys.path.insert(0, str(w.app / "release"))
    for m in ("release", "common", "migrations", "templating"):
        sys.modules.pop(m, None)
    import release
    images = {"api": "r/x@sha256:" + "0" * 64}
    with pytest.raises(release.Refused, match="customer.team"):
        release.files(release.load_settings(), "test", "v1", images)
    w.s["customer"] = {"team": 'orders: "a"\nb: c'}                 # a value cannot break out of its place
    w.save()
    s = release.load_settings()
    out = release.files(s, "test", "v1", images)
    v = yaml.safe_load(out["services/sample/values-test.yaml"])
    assert list(out) == ["services/sample/values-test.yaml"] and v["team"] == 'orders: "a"\nb: c' and v["parts"][0]["DB_HOST"] == "db.test.example.com"
    assert any("never used" in x for x in release.body(s, "test", {"version": "v1", "images": images, "one_way": []}, None))


@pytest.mark.parametrize("text", ["[[ end ]]", "[[ if a ]]", "[[ a + b ]]"])
def test_a_shape_with_a_mistake_is_said(text):
    with pytest.raises(ValueError):
        templating.fill(text, {"a": 1})
    with pytest.raises(ValueError):
        templating.fill("name: x-[[ a ]]", {"a": "y\nz: 1"})
