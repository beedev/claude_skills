"""scripts/devops.py as the /devops session runs it: from Elixa's answers to checked release files. No model, no cluster, no cloud."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import k8s

SCRIPT = k8s.HERE.parent / "scripts/devops.py"
ARGO = "a pull request in the platform repository; Argo CD brings it in"


def line(i, value=None, status=None):
    return {"id": i, "question": i, "value": value, "status": status or ("answered" if value else "open")}


@pytest.fixture
def w(tmp_path):
    w = k8s.World(tmp_path, "registry.example.com/apps")
    (w.app / "release/settings.json").unlink()
    (tmp_path / "planning/.elixa").mkdir(parents=True)
    (w.app / ".elixa").mkdir()
    (w.app / ".elixa/builder.json").write_text(json.dumps({"planningRoot": str(tmp_path / "planning"), "elixaProjectId": "x"}))
    env = lambda i, host: {"id": i, "name": i, "production": i == "production", "answers": [  # noqa: E731
        line("K1", "Kubernetes (any)"), line("K5", "managed Kubernetes"), line("K9", "2 copies"), line("K17", host)]}
    w.d = {"services": [], "environments": [env("test", "https://shop-test.example.com, certificate by the platform team"), env("production", "https://shop.example.com")],
           "release": [line("K3", ARGO), line("K16", "the owner"), line("K18", "registry.example.com/apps"), line("K4", "logs")]}

    def answers():
        (tmp_path / "planning/.elixa/architecture.json").write_text(json.dumps({"deployment": w.d}))

    def go(cmd, **more):
        answers()
        r = subprocess.run([sys.executable, str(SCRIPT), cmd], cwd=w.app, env={**os.environ, "ELIXA_SEND": "off", **more}, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    w.go = go
    return w


def put(w, at, value, origin=None, quote=None):
    f, g = w.app / "release/settings.json", w.app / "release/sources.json"
    s, src = json.loads(f.read_text()), json.loads(g.read_text())
    keys, x = at.replace("parts[api]", "parts.0").split("."), s
    for k in keys[:-1]:
        x = x[int(k)] if k.isdigit() else x[k]
    x[keys[-1]] = value
    if origin:
        src["values"][at] = {"from": origin, "quote": quote}
    f.write_text(json.dumps(s)), g.write_text(json.dumps(src))


def test_no_value_without_a_true_source(w):
    code, out = w.go("facts")
    assert code == 0 and "writer: kubernetes" in out and "K17@test" in out, out
    text = (w.app / "release/settings.json").read_text()
    assert "example.com" not in text and "sample" not in text                   # nothing of the example can stay by mistake
    code, out = w.go("settings")
    assert code == 0 and "environments.test.host" in out
    put(w, "environments.test.host", "shop-test.example.com")
    assert "environments.test.host: no source" in w.go("settings")[1]
    put(w, "environments.test.host", "shop-test.example.com", "K17@production", "https://shop.example.com")
    assert "is not in the words" in w.go("settings")[1]
    put(w, "environments.test.host", "shop-test.example.com", "K17@test", "shop-test.example.com")
    put(w, "parts[api].id", "api")
    put(w, "parts[api].port", 8080, "app/Dockerfile", "EXPOSE 9999")
    assert "does not say 'EXPOSE 9999'" in w.go("settings")[1]
    (w.app / "app/notes.txt").write_text("port 8080")
    put(w, "parts[api].port", 8080, "app/notes.txt", "port 8080")
    code, out = w.go("settings")
    assert code == 0, out
    (w.app / ".env").write_text("SECRET=8080")
    put(w, "parts[api].port", 8080, ".env", "SECRET=8080")
    assert w.go("settings")[0] == 2                                              # a file of secrets is no source
    # the answer is taken back: the value that rested on it is no longer good
    put(w, "parts[api].port", 8080, "app/notes.txt", "port 8080")
    w.d["environments"][0]["answers"][-1] = line("K17", "https://shop-test.example.com", "default")
    assert w.go("settings")[0] == 2


def test_the_files_come_and_check_refuses_by_name_what_is_open(w):
    assert w.go("check")[0] == 2
    w.go("facts")
    code, out = w.go("build")
    assert code == 0 and (w.app / "release/release.py").is_file() and "facts are still open" in out and "No pipeline file" in out
    assert not (w.app / "release/settings.example.json").exists()
    code, out = w.go("check")
    assert code == 2 and "environments.test.host: nobody has said it" in out


@pytest.mark.parametrize("change,words", [
    (lambda d: d["environments"][1]["answers"].__setitem__(0, line("K1", "cloud: Azure")) or d["environments"][1]["answers"].__setitem__(1, line("K5", "app service (PaaS)")), "No writer fits"),
    (lambda d: d["release"].__setitem__(0, line("K3", "scripts, by hand")), "Argo CD"),
    (lambda d: d["environments"][0]["answers"].__setitem__(1, line("K5", "managed Kubernetes", "default")), "nobody has said the runtime platform"),
    (lambda d: d.__setitem__("environments", d["environments"][1:]), "no test"),
])
def test_a_place_no_writer_covers_gets_one_sentence_and_no_file(w, change, words):
    import shutil
    shutil.rmtree(w.app / "release")
    change(w.d)
    code, out = w.go("facts")
    assert code == 2 and words in out and not (w.app / "release").exists(), out


def test_production_with_a_stand_ins_address_is_refused():
    sys.path.insert(0, str(k8s.HERE.parent / "kit/release"))
    from common import Refused, stand_ins

    class H(BaseHTTPRequestHandler):
        stub = True

        def do_GET(self):
            self.send_response(200 if self.stub else 404)
            if self.stub:
                self.send_header("X-Elixa-Stub", "payments")
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    with pytest.raises(Refused, match="PAY_URL is the address of a stand-in"):
        stand_ins({"PAY_URL": url, "NAME": "shop"})
    H.stub = False
    assert "1 addresses asked" in stand_ins({"PAY_URL": url})
    srv.shutdown()
    assert "not known" in stand_ins({"PAY_URL": "http://127.0.0.1:9/"})


def test_each_result_is_sent_once_and_in_order(w, monkeypatch):
    w.go("facts"), w.go("build")
    w.go("check")
    code, out = w.go("send")
    assert "0 new results" in out and "1 not sent" in out                    # Elixa does not answer: nothing counts as sent
    assert not list((w.app / ".elixa/release").iterdir())
    # Elixa answers again (its sender stood in for, over the same call): the refusal goes, once
    sys.path.insert(0, str(SCRIPT.parent))
    monkeypatch.chdir(w.app)
    for m in ("devops",):
        sys.modules.pop(m, None)
    import devops
    import elixa_send
    got = []
    store = {}

    def send(code, key, name, data):                                             # as Elixa keeps a record: never rewritten
        if store.get(name, data) != data:
            return False
        store[name] = data
        return True
    monkeypatch.setattr(elixa_send, "send_check", send)
    assert "1 new" in devops.send() and "0 new" in devops.send()
    name = next(iter(store))
    assert name.startswith("release-20") and name.endswith("-check") and store[name]["ok"] is False
    # a second computer, or a fresh clone, knows nothing of the first: its results go too
    import shutil
    shutil.rmtree(w.app / ".elixa/release")
    (w.app / "release/results/status-test.json").write_text(json.dumps({"command": "status", "environment": "test", "ok": True, "at": "2030-01-01T10:00:00+00:00"}))
    assert "not sent" not in devops.send() and "release-20300101100000-status-test" in store and len(store) == 2


def test_the_words_must_say_the_value_itself(w):
    w.d["release"][2] = line("K18", 'registry.example.com/apps; branch "main"\nfolder apps/shop/test and apps/shop/production, folder apps/pay')
    w.go("facts")
    put(w, "parts[api].id", "api"), put(w, "name", "shop", "K18", "apps/shop/test")
    (w.app / "app/notes.txt").write_text("EXPOSE 8080\nresources 250m\ncreate_namespace: false\n")
    f = w.app / "release/settings.json"
    good, src = f.read_text(), (w.app / "release/sources.json").read_text()

    def ok(at, v, origin=None, quote=None):
        f.write_text(good), (w.app / "release/sources.json").write_text(src)
        put(w, at, v, origin, quote)
        code, out = w.go("settings")
        return code == 0
    note = "app/notes.txt"
    assert not ok("parts[api].port", 80, note, "EXPOSE 8080") and ok("parts[api].port", 8080, note, "EXPOSE 8080")
    assert not ok("environments.production.parts.api.copies", 2, note, "resources 250m")
    assert not ok("platform.argo.create_namespace", True, note, "create_namespace: false") and ok("platform.argo.create_namespace", False, note, "create_namespace: false")
    assert not ok("registry", "example.com/apps", "K18", "registry.example.com/apps")
    # what an honest file holds
    w.d["environments"][0]["answers"][2] = line("K9", "one copy")
    assert ok("environments.test.parts.api.copies", 1, "K9@test", "one copy") and not ok("environments.test.parts.api.copies", 2, "K9@test", "one copy")
    assert ok("platform.branch", "main", "K18", 'branch "main"')
    assert ok("platform.folder", "apps/{name}/{environment}", "K18", 'branch "main"\nfolder apps/shop/test and apps/shop/production')
    assert not ok("platform.folder", "apps/pay/{environment}", "K18", "folder apps/pay")
    assert ok("parts[api].dockerfile", "app/Dockerfile") and not ok("parts[api].dockerfile", "app/Nofile") and not ok("migrations", "../..")
    assert ok("stand_in", {"none": "the app has only the real sign-in"}) and "the app has only the real sign-in" in w.go("settings")[1]
    assert ok("parts[api].tests", "python -m pytest", note, "resources 250m") and "python -m pytest" in w.go("settings")[1]


def test_the_amazon_writer_from_the_answers_to_a_refusal_by_name(w):
    import shutil
    shutil.rmtree(w.app / "release")
    for e in w.d["environments"]:
        e["answers"][0], e["answers"][1] = line("K1", "cloud: AWS"), line("K5", "the cloud's container service")
    w.d["release"][0] = line("K3", "GitHub Actions; rolling")
    assert "writer: aws" in w.go("facts")[1]
    f = w.app / "release/settings.json"
    s = json.loads(f.read_text())
    s["backend"]["environment"] = {"DB_HOST": "{db_host}"}
    f.write_text(json.dumps(s))
    code, out = w.go("build")
    assert code == 0 and (w.app / ".github/workflows/release.yml").is_file(), out
    code, out = w.go("check")
    assert code == 2 and "region: nobody has said it" in out and "environments.production.domain: nobody has said it" in out, out


def _aws(tmp_path, monkeypatch, service):
    """The Amazon kit with Amazon's answers played."""
    import importlib.util
    import shutil
    d = tmp_path / "aws/release"
    shutil.copytree(k8s.HERE.parent / "kit/release", d, ignore=shutil.ignore_patterns(".terraform*"))
    shutil.copy(d / "settings.example.json", d / "settings.json")
    monkeypatch.syspath_prepend(str(d))
    sys.modules.pop("common", None), sys.modules.pop("migrations", None)
    spec = importlib.util.spec_from_file_location("aws_release", d / "release.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    class Ecs:
        def describe_task_definition(self, **k):
            return {"taskDefinition": {"containerDefinitions": [{"dockerLabels": {"elixa.version": "new"}}]}}
    monkeypatch.setattr(m.Release, "aws", lambda self, name: Ecs())
    monkeypatch.setattr(m.Release, "get", lambda self, key: {"version": "old", "at": "x"})
    monkeypatch.setattr(m, "service", lambda r: service)
    monkeypatch.setattr(m, "serving", lambda r, x: "2 of 2 copies healthy")
    return m, lambda name: json.loads((d / f"results/{name}.json").read_text())


def test_amazon_says_which_version_serves_only_when_it_alone_runs(tmp_path, monkeypatch):
    new = {"taskDefinition": "new", "runningCount": 0}
    svc = {"taskDefinition": "new", "desiredCount": 2, "runningCount": 2, "deployments": [new, {"taskDefinition": "old", "runningCount": 2}]}
    m, result = _aws(tmp_path, monkeypatch, svc)
    assert m.main(["status", "production"]) == 0 and result("status-production")["serving"] is None
    svc["deployments"] = [{**new, "runningCount": 2}]
    m.main(["status", "production"])
    assert result("status-production")["serving"] == "new"
    m.main(["verify", "production"])
    assert (result("verify-production")["serving"], result("verify-production")["version"]) == ("new", "new")


def test_each_part_gets_its_own_writer(w):
    """The backend on Kubernetes and the web app on the cloud's web hosting: two writers, two folders, one command."""
    for e in w.d["environments"]:
        e["answers"][0] = line("K1", "cloud: AWS")
        e["answers"].append(line("K19", "the cloud's web hosting"))
    code, out = w.go("facts")
    assert code == 0 and "writer: kubernetes, settings in release/" in out and "writer: amplify, settings in release/web/" in out, out
    s = json.loads((w.app / "release/web/settings.json").read_text())
    assert s["environments"]["test"]["allowed_cidrs"] == "OPEN" and s["web"]["headers"]["X-Frame-Options"] == "DENY"
    s["state_bucket"] = "made-up"
    (w.app / "release/web/settings.json").write_text(json.dumps(s))
    assert "web app: state_bucket: no source" in w.go("settings")[1]
    s["state_bucket"] = "OPEN"
    (w.app / "release/web/settings.json").write_text(json.dumps(s))
    code, out = w.go("build")
    assert code == 0 and (w.app / "release/web/infra/main.tf").is_file() and (w.app / "release/release.py").is_file(), out
    assert "release/web/results/" in (w.app / ".gitignore").read_text()
    # the pipeline of each part, for the customer's own tool; a file of theirs is not touched
    w.d["release"][0] = line("K3", "GitLab CI; Argo CD brings it in")
    main = w.app / ".gitlab-ci.yml"
    assert w.go("build")[0] == 0 and main.read_text() == "include:\n  - local: .gitlab/release.yml\n  - local: .gitlab/release-web.yml\n"
    main.write_text("build:\n  script: make\n")
    assert 'under include: "- local: .gitlab/release-web.yml"' in w.go("build")[1] and "include" not in main.read_text()
    # another cloud: no writer yet, and that is said before anything is written; and one environment that differs
    for e in w.d["environments"]:
        e["answers"][0] = line("K1", "cloud: Azure")
    assert "web hosting of cloud: Azure" in w.go("facts")[1]
    w.d["environments"][0]["answers"][-1] = line("K19", "with the backend")
    for e in w.d["environments"]:
        e["answers"][0] = line("K1", "cloud: AWS")
    assert "another way in test than in production" in w.go("facts")[1]
