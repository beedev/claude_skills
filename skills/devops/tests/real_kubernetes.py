"""The Kubernetes writer on a real cluster with a real Argo CD: python3 real_kubernetes.py up|run|clean <an empty folder to work in>.

By hand, never by pytest: `up` makes a throwaway cluster on this computer (kind, in Docker) and downloads about 600 MB when the images are not
there. `clean` deletes the cluster, the containers and the folder's settings; it says which images it leaves. Your own kubeconfig is not touched.
The database, the image store and the git server are reached by this test only.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

NODE = "kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5"
ARGO = "v3.6.7"
IMAGES = [f"quay.io/argoproj/argocd:{ARGO}", "public.ecr.aws/docker/library/redis:8.10.1-alpine"]
NAME, REGISTRY, DB, GIT_PORT = "elixa-proof", "elixa-proof-registry", "elixa-proof-db", "9419"
URL = f"git://host.docker.internal:{GIT_PORT}/platform.git"
DOCKERFILE = """FROM python:3.14-slim
RUN apt-get update -qq && apt-get upgrade -y -qq && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pip && useradd -r app
COPY . /app
USER app
HEALTHCHECK NONE
CMD ["python", "/app/app.py"]
"""
T0 = time.time()


def say(*a):
    print(f"[{time.time() - T0:4.0f}s]", *a, flush=True)


def sh(*a, inp=None, ok=True):
    r = subprocess.run([str(x) for x in a], input=inp, capture_output=True, text=not isinstance(inp, bytes))
    if ok and r.returncode:
        raise SystemExit(f"{' '.join(map(str, a))[:200]}\n{r.stderr}")
    return (r.stdout if not r.returncode else r.stdout + r.stderr).strip()


def kc(*a, inp=None, ok=True, context=f"kind-{NAME}"):
    return sh("kubectl", "--context", context, *a, inp=inp, ok=ok)


def up(d: Path):
    d.mkdir(parents=True, exist_ok=True)
    for i in [NODE, *IMAGES, "registry:2", "postgres:17"]:
        if subprocess.run(["docker", "image", "inspect", i], capture_output=True).returncode:
            say("downloading", i)
            sh("docker", "pull", "-q", i)
    (d / "cluster.yaml").write_text('kind: Cluster\napiVersion: kind.x-k8s.io/v1alpha4\ncontainerdConfigPatches:\n  - |-\n    [plugins."io.containerd.cri.v1.images".registry]\n'
                                    '      config_path = "/etc/containerd/certs.d"\n')
    sh("kind", "create", "cluster", "--name", NAME, "--config", d / "cluster.yaml", "--image", NODE, "--wait", "120s")
    node = f"{NAME}-control-plane"
    sh("docker", "run", "-d", "--name", REGISTRY, "--network", "kind", "-p", "127.0.0.1:5055:5000", "registry:2")
    sh("docker", "exec", node, "sh", "-c", f"mkdir -p /etc/containerd/certs.d/localhost:5055 && printf '[host.\"http://{REGISTRY}:5000\"]\\n' > /etc/containerd/certs.d/localhost:5055/hosts.toml")
    sh("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=db", "-keyout", d / "db.key", "-out", d / "db.crt")
    (d / "db.sh").write_text("cp /in/db.key /in/db.crt /tmp/ && chown postgres /tmp/db.* && chmod 600 /tmp/db.key\n"
                             "exec docker-entrypoint.sh postgres -c ssl=on -c ssl_cert_file=/tmp/db.crt -c ssl_key_file=/tmp/db.key\n")
    sh("docker", "run", "-d", "--name", DB, "--network", "kind", "-v", f"{d}:/in:ro", "-e", "POSTGRES_PASSWORD=throwaway", "-e", "POSTGRES_USER=sample",
       "-e", "POSTGRES_DB=sample", "--entrypoint", "sh", "postgres:17", "/in/db.sh")
    arch = "arm64" if os.uname().machine == "arm64" else "amd64"
    for i in IMAGES:
        subprocess.run(f"docker save --platform linux/{arch} {i} | docker exec -i {node} ctr -n k8s.io images import --platform linux/{arch} -", shell=True, check=True, capture_output=True)
    install = d / "core-install.yaml"
    if not install.exists():
        install.write_text(sh("gh", "api", f"repos/argoproj/argo-cd/contents/manifests/core-install.yaml?ref={ARGO}", "-H", "Accept: application/vnd.github.raw"))
    kc("create", "ns", "argocd")
    kc("apply", "-n", "argocd", "--server-side", "-f", "-", inp=install.read_text().replace("imagePullPolicy: Always", "imagePullPolicy: IfNotPresent"))
    kc("-n", "argocd", "patch", "cm", "argocd-cm", "--type", "merge", "-p", '{"data":{"timeout.reconciliation":"10s","timeout.reconciliation.jitter":"0s"}}')
    kc("wait", "--for=condition=Established", "crd/appprojects.argoproj.io", "crd/applications.argoproj.io", "--timeout=60s")
    # Argo CD's own web server makes this project; the small install has none
    kc("apply", "-f", "-", inp=json.dumps({"apiVersion": "argoproj.io/v1alpha1", "kind": "AppProject", "metadata": {"name": "default", "namespace": "argocd"}, "spec": {
        "sourceRepos": ["*"], "destinations": [{"namespace": "*", "server": "*"}], "clusterResourceWhitelist": [{"group": "*", "kind": "*"}]}}))
    kc("-n", "argocd", "rollout", "restart", "statefulset,deploy")
    for x in ("deploy/argocd-repo-server", "deploy/argocd-redis", "statefulset/argocd-application-controller"):
        kc("-n", "argocd", "rollout", "status", x, "--timeout=180s")
    say("the cluster and Argo CD are ready")


def run(d: Path):
    import tempfile

    import k8s
    w = k8s.World(Path(tempfile.mkdtemp(dir=d)), "localhost:5055/apps")
    os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.{w.platform}.insteadOf", GIT_CONFIG_VALUE_0=URL, RELEASE_STEADY_SECONDS="8")
    w.s["platform"]["repository"] = URL
    # what an earlier run left; without its git server Argo CD cannot tidy up itself, so the namespaces go directly
    for x in kc("-n", "argocd", "get", "applications", "-o", "name").split():
        kc("-n", "argocd", "patch", x, "--type", "merge", "-p", '{"metadata":{"finalizers":null},"operation":null}', ok=False)
        kc("-n", "argocd", "delete", x, "--ignore-not-found", "--timeout=30s")
    kc("delete", "ns", "sample", "sample-test", "--ignore-not-found")
    sh("docker", "exec", DB, "psql", "-qU", "sample", "-c", "drop schema public cascade; create schema public")
    for e, x in w.s["environments"].items():
        ns = x["namespace"]
        x.update(kube_context=f"{e}-readonly", address_check=False, secrets={"how": "existing", "name": "sample"})
        x["environment"]["DB_HOST"] = DB
        x["parts"]["api"].update(cpu="50m", memory="128Mi")
        kc("create", "ns", ns)
        kc("-n", ns, "create", "secret", "generic", "sample", "--from-literal=DB_PASSWORD=throwaway")
        kc("-n", ns, "create", "sa", "reader")                                   # what the pipeline gets: it may read, and nothing else
        kc("-n", ns, "create", "rolebinding", "reader", "--clusterrole=view", f"--serviceaccount={ns}:reader")
        kc("config", "set-credentials", f"{e}-r", f"--token={kc('-n', ns, 'create', 'token', 'reader', '--duration=4h')}")
        kc("config", "set-context", f"{e}-readonly", f"--cluster=kind-{NAME}", f"--user={e}-r")
    w.save()
    (w.app / "app/Dockerfile").write_text(DOCKERFILE)
    w.commit()

    def rel(*a, want=0, wait="75"):
        code, out = w.run(*a, RELEASE_VERIFY_SECONDS=wait)
        say("release", *a, "->", out.strip().splitlines()[-1][:230] if code == 0 else out.strip()[-400:])
        assert code == want, out
        return w.result("-".join(a[:2]))

    def approve(command):
        w.merge(w.result(command))

    def app(env="test", body=None):
        code = f"import urllib.request as u; print(u.urlopen('http://localhost:8080/', data={body!r}).read().decode())"
        return json.loads(kc("-n", w.s["environments"][env]["namespace"], "exec", "deploy/sample-api", "--", "python", "-c", code))

    def release(change=None, **k):
        if change:
            change()
        w.commit()
        rel("build"), rel("prepare", "test", "--push"), approve("prepare-test")
        return rel("verify", "test", **k)

    def broken(how):
        f = w.app / "app/app.py"
        f.write_text(re.sub(r'BREAK = "\w*"', f'BREAK = "{how}"', f.read_text()))

    daemon = subprocess.Popen(["git", "daemon", "--listen=127.0.0.1", f"--port={GIT_PORT}", "--export-all", f"--base-path={w.platform.parent}", str(w.platform)])
    try:
        kc("apply", "-f", "-", inp=json.dumps({"apiVersion": "argoproj.io/v1alpha1", "kind": "Application", "metadata": {"name": "all-apps", "namespace": "argocd"}, "spec": {
            "project": "default", "source": {"repoURL": URL, "targetRevision": "main", "path": "argocd"}, "destination": {"server": "https://kubernetes.default.svc", "namespace": "argocd"},
            "syncPolicy": {"automated": {"prune": True}, "retry": {"limit": 20, "backoff": {"duration": "5s", "factor": 1}}}}}))
        first = release()["serving"]
        app(body=b"kept")
        assert first and app()["notes"] == ["kept"]
        assert kc("-n", "sample-test", "auth", "can-i", "delete", "pods", context="test-readonly", ok=False) == "no"

        rel("prepare", "production", "--push"), approve("prepare-production")
        assert rel("verify", "production")["serving"] == first
        live = first
        ready = kc("-n", "sample", "get", "deploy", "sample-api", "-o", "jsonpath={.status.availableReplicas}")
        assert app("production")["profile"] == "production" and ready == "2", ready

        # the same version with other settings: more copies, then an autoscaler. The running copies never become fewer
        size = w.s["environments"]["test"]["parts"]["api"]
        copies = lambda: int(kc("-n", "sample-test", "get", "deploy", "sample-api", "-o", "jsonpath={.status.availableReplicas}") or 0)      # noqa: E731
        size.update(copies=3, memory="160Mi"), w.save()
        rel("prepare", "test", "--version", first, "--push"), approve("prepare-test")
        assert rel("verify", "test")["serving"] == first and copies() == 3
        size.update(max_copies=5), w.save()
        rel("prepare", "test", "--version", first, "--push"), approve("prepare-test")
        few, end = 3, time.time() + 40
        while time.time() < end:
            few = min(few, copies())
            time.sleep(0.5)
        assert few == 3 and kc("-n", "sample-test", "get", "hpa", "-o", "name"), few
        say("an autoscaler was switched on, and never fewer than", few, "copies served")
        size.pop("max_copies"), size.update(copies=1), w.save()

        # the database is away while a version comes in: Argo CD tries again by itself
        w.commit()
        rel("build"), rel("prepare", "test", "--push")
        sh("docker", "stop", "-t", "1", DB)
        approve("prepare-test")
        end = time.time() + 60
        while time.time() < end and '"Failed"' not in kc("-n", "sample-test", "get", "job", "sample-migrate", "-o", "json", ok=False):
            time.sleep(1)
        sh("docker", "start", DB)
        second = rel("verify", "test", wait="150")["serving"]
        assert second != first
        first = second

        release(lambda: broken("start"), want=1, wait="30")                      # it cannot start: the old one keeps serving
        assert app()["notes"] == ["kept"]
        rel("rollback", "test", "--push"), approve("rollback-test")
        since = time.time()
        assert rel("verify", "test")["serving"] == first
        say(f"the way back took {time.time() - since:.0f} s")

        bad = w.app / "app/migrations/V2__more.sql"
        broken("")
        release(lambda: bad.write_text("select nothing from nowhere;"), want=1, wait="40")
        assert app()["notes"] == ["kept"] and rel("status", "test")["serving"] == first      # the one that really runs, not the one asked for
        assert release(lambda: bad.write_text("alter table notes add column if not exists extra text;"))["serving"] != first

        rel("destroy", "test", "--push"), approve("destroy-test")
        end, left = time.time() + 75, "?"
        while time.time() < end and left:
            left = kc("-n", "sample-test", "get", "deploy,job,svc,ingress,pods", "-o", "name")
            time.sleep(2)
        assert not left, left
        assert rel("status", "test")["serving"] is None and rel("status", "production")["serving"] == live
        say("PASSED: released, broken, back, repaired and removed; production was never touched by any of it")
    finally:
        daemon.terminate()


def clean(d: Path):
    sh("kind", "delete", "cluster", "--name", NAME)
    sh("docker", "rm", "-f", "-v", REGISTRY, DB, ok=False)
    (d / "kubeconfig").unlink(missing_ok=True)
    say("the cluster and its containers are gone. Images still on this computer:", NODE.split("@")[0], *IMAGES)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("up", "run", "clean"):
        sys.exit(__doc__)
    work = Path(sys.argv[2]).resolve()
    os.environ["KUBECONFIG"] = str(work / "kubeconfig")                          # before anything can read the person's own
    {"up": up, "run": run, "clean": clean}[sys.argv[1]](work)
