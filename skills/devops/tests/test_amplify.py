"""The web hosting writer from the app's repository to a page in a browser. AWS is played here: a store, and a site that serves the zip it was
sent, open or closed. real_amplify.py does the same on a real account."""
import io
import json
import shutil
import sys
import threading
import types
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import web as W


class Aws:
    """Amplify, its address list and the store, as far as the kit uses them. `log`: what happened to the site, in order."""

    def __init__(self):
        self.store, self.jobs, self.live, self.state, self.log, self.break_next = {}, {}, None, None, [], False
        me = self

        class H(BaseHTTPRequestHandler):
            def do_PUT(self):
                me.jobs[self.path.split("/")[-1]] = self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200), self.end_headers()

            def do_GET(self):
                p = self.path.split("?")[0].lstrip("/") or "index.html"
                if me.state == "closed":
                    self.send_response(403), self.end_headers()
                    return
                files = zipfile.ZipFile(io.BytesIO(me.jobs[me.live])) if me.live else None
                body = files.read(p if p in files.namelist() else "index.html") if files else b""
                self.send_response(200 if files else 404)
                for k, v in W.EXAMPLE["web"]["headers"].items():
                    self.send_header(k, v)
                self.end_headers(), self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.http = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    # -- S3
    class exceptions:
        NoSuchKey = KeyError

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.store[Key])}

    def put_object(self, Bucket, Key, Body, **_):
        self.store[Key] = Body

    # -- Amplify
    def create_deployment(self, appId, branchName):
        n = str(len(self.jobs) + 1)
        return {"jobId": n, "zipUploadUrl": f"{self.url}/{n}"}

    def start_deployment(self, jobId, **_):
        self.log.append(f"files while {self.state}")
        if self.break_next:
            self.break_next, self.jobs[jobId] = False, next(iter(self.jobs.values()))      # it says "done" and serves something else
        self.live = jobId

    def get_job(self, **_):
        return {"job": {"summary": {"status": "SUCCEED"}}}

    def get_branch(self, **_):
        return {"branch": {"activeJobId": str(self.live).zfill(10) if self.live else self.live}}    # as the real one says it (26 Dec 2026)


@pytest.fixture
def w(tmp_path, monkeypatch):
    x = W.Web(tmp_path)
    monkeypatch.syspath_prepend(str(x.app / "release/web"))
    for m in ("release", "common"):
        sys.modules.pop(m, None)
    import release
    x.aws, x.r = Aws(), release

    def apply(self, *more):
        x.aws.state = "closed" if "-var=nobody=true" in more else "open"
        x.aws.log.append(x.aws.state)
        return "done"
    for k, v in {"aws": lambda self, s: x.aws, "apply": apply, "init": lambda self: None, "terraform": lambda self, *a, ok=(0,): "",
                 "out": lambda self, n: {"app": "a", "address": x.aws.url, "records": ["x CNAME y"]}[n]}.items():
        monkeypatch.setattr(release.Release, k, v)
    monkeypatch.setattr(release, "LIMIT", 1)
    monkeypatch.setattr(release, "trivy", lambda *a, **k: "{}")
    monkeypatch.setattr(release, "stand_ins", lambda v: "")
    monkeypatch.setattr(release, "time", types.SimpleNamespace(time=release.time.time, time_ns=release.time.time_ns, sleep=lambda s: None))
    yield x
    x.aws.http.shutdown()


def go(w, capsys, *a, want=0):
    code = w.r.main(list(a))
    out = capsys.readouterr().out
    assert code == want, out
    return out


def test_released_broken_and_back(w, capsys):
    v1 = w.commit()
    go(w, capsys, "deploy", "test", want=2)                                    # never built
    go(w, capsys, "build")
    out = go(w, capsys, "deploy", "test")
    assert w.aws.log == ["closed", "files while closed", "open"]               # nobody in, then the files, then the listed people
    assert "gives exactly its files" in out and w.result("deploy-test")["serving"] == v1 and w.result("deploy-test")["part"] == "web"
    test, prod = [zipfile.ZipFile(io.BytesIO(w.aws.store[f"sample/web/builds/{v1}-{e}.zip"])).read("assets/app.js") for e in ("test", "production")]
    assert b"sample-test.example.com/api" in test and b"standin" in test and b"//sample.example.com/api" in prod and b"standin" not in prod

    v2 = w.commit("two")
    go(w, capsys, "build"), go(w, capsys, "deploy", "test")
    v3 = w.commit("three")
    go(w, capsys, "build")
    w.aws.break_next = True
    assert "The previous version was put back and serves" in go(w, capsys, "deploy", "test", want=1)
    assert v2 in go(w, capsys, "verify", "test")
    assert f"{v1} serves" in go(w, capsys, "rollback", "test")
    assert "never served" in go(w, capsys, "rollback", "test", want=2)          # nothing older, and not the one just left
    assert "has not passed in test" in go(w, capsys, "deploy", "production", "--version", v3, want=2)
    go(w, capsys, "deploy", "production", "--version", v2)
    assert "the domain's owner adds these records" in w.result("deploy-production")["steps"][-1]["detail"]
    w.aws.live = "1"                                                           # somebody changes it by hand
    assert "no release made" in go(w, capsys, "status", "production") and w.result("status-production")["serving"] is None
    assert go(w, capsys, "destroy", "production", want=2)


def test_a_closed_site_is_not_called_unreachable(w, capsys):
    v = w.commit()
    go(w, capsys, "build"), go(w, capsys, "deploy", "test")
    w.aws.state = "closed"                                                     # this computer is not on the list, as in a pipeline
    out = go(w, capsys, "verify", "test")
    assert "refuses this computer, as it must" in out and w.result("verify-test")["serving"] == v


def test_a_site_that_does_not_close_gets_no_files(w, capsys, monkeypatch):
    w.commit()
    go(w, capsys, "build")
    monkeypatch.setattr(w.r.Release, "apply", lambda self, *m: "done")
    assert "still not closed. Nothing was put on it" in go(w, capsys, "deploy", "test", want=1) and not w.aws.jobs


def test_what_it_refuses(w, capsys):
    t = w.s["environments"]["test"]
    del t["allowed_cidrs"]
    t["environment"]["VITE_API_KEY"] = "x"
    w.s["environments"]["production"]["environment"].pop("VITE_AUTH_MODE")
    w.s["state_bucket"] = "OPEN"
    w.save()
    out = go(w, capsys, "check", want=2)
    for words in ("can never be open to everyone", "can be read by everyone", "to its real sign-in", "state_bucket: nobody has said it"):
        assert words in out, out
    w.s = json.loads(json.dumps(W.EXAMPLE))
    w.s["web"].update(install="true", tests="true", build="mkdir -p dist && echo x > dist/server.js")
    w.save(), w.commit()
    assert "runs with the backend (K19)" in go(w, capsys, "build", want=1)


@pytest.mark.skipif(not shutil.which("terraform"), reason="needs Terraform")
def test_check_as_a_pull_request_runs_it(tmp_path):
    x = W.Web(tmp_path)
    code, out = x.run("check")
    assert code == 0 and "ready to release" in out, out
