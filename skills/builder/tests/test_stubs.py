"""Scenario tests of the stand-ins (Elixa docs/elixa/CONNECTORS-AND-STUBS-DESIGN-2026-12-25.md): a small real app with a payments
connector, the real stand-in program, the real scripts. Only the model is stood in for (a `claude` on PATH that writes the
description, as the stub-writer session would). Run: python3 -m pytest tests/test_stubs.py"""
import http.client
import json
import os
import socket
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

PAY = {"service": "payments", "name": "Payments", "auth": {"header": "Authorization", "pattern": "^Bearer .+"},
       "routes": [{"method": "POST", "path": "/v1/charges", "requires": {"json": {"amount": "number", "order.no": "string"}}, "remember": "charges",
                   "answers": [{"when": {"json.amount": 13}, "status": 402, "json": {"error": "declined"}, "basis": "sample: declined.json"},
                               {"status": 201, "json": {"id": "{{uuid}}", "amount": "{{json.amount}}", "text": "order {{json.order.no}}"}, "basis": "description"}]},
                  {"method": "GET", "path": "/v1/charges/{id}", "recall": "charges"},
                  {"method": "POST", "path": "/v1/messages", "inbox": True, "answers": [{"status": 202, "basis": "guess"}]}],
       "calls_us": [{"after": "POST /v1/charges", "to": "PAY_CALLBACK_URL", "delay": 0, "json": {"paid": "{{answer.id}}"}, "basis": "guess",
                     "sign": {"header": "X-Signature", "secret": "PAY_CALLBACK_SECRET"}}],
       "modes": {"slow": {"seconds": 3}}}

# the app: one connector, a page that uses it, and a production start that refuses a stand-in
APP = textwrap.dedent('''
    import json, os, sys, urllib.request
    URL, FIELD = os.environ["PAY_URL"], os.environ.get("AMOUNT_FIELD", "amount")
    def charge(amount):
        if os.environ.get("PAY_KEY") == "":
            raise ValueError("no key: the feature is off")
        req = urllib.request.Request(URL + "/v1/charges", json.dumps({FIELD: amount, "order": {"no": "A1"}}).encode(),
                                     {"Authorization": "Bearer standin-key", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1) as a:
            return json.loads(a.read())["id"]
    what = sys.argv[1]
    if what == "connector":
        assert charge(5)
    elif what == "feature-is-off":              # the page: a plain answer when the service cannot be used
        try:
            page = "paid " + charge(5)
        except Exception:
            page = "500 error" if os.environ.get("CARELESS") else "payments are not available now"
        sys.exit(0 if page == "payments are not available now" else page)
    elif what == "production":                  # exits 0 when the app refuses to start on a stand-in
        with urllib.request.urlopen(URL + "/_stub/health", timeout=1) as a:
            sys.exit(0 if "stub" in json.loads(a.read()) and not os.environ.get("CARELESS_PROD") else "started on a stand-in")
''')

WRITER = '''#!{py}
import json, os, subprocess, sys
from pathlib import Path
args = sys.argv
Path(os.environ["SEEN"]).write_text(json.dumps({{"prompt": args[2], "settings": json.loads(Path(args[args.index("--settings") + 1]).read_text())}}))
d = json.loads(os.environ["PAY"])
Path("stubs/payments.json").write_text(json.dumps(d))
Path("stubs/server.py").write_text("# changed by the session")
subprocess.run("git add stubs && git commit -qm stand-ins", shell=True)
if os.environ.get("DIES"):
    sys.exit(1)
print(json.dumps({{"type": "result", "result": "payments: 4 answers"}}))
'''


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ask(url, body=None, **headers):
    req = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=5) as a:
            raw = a.read()
            return a.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def running(tmp_path):
    up = []

    def start(description: Path, **env):
        port = free_port()
        p = subprocess.Popen([sys.executable, str(SKILL / "kit/stubs/server.py"), str(description), "--port", str(port)], env={**os.environ, **env})
        up.append(p)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.1).close()
                return f"http://127.0.0.1:{port}"
            except OSError:
                time.sleep(0.05)
        raise AssertionError("the stand-in did not start")
    yield start
    for p in up:
        p.terminate()
        p.wait()


@pytest.fixture
def project(tmp_path, running, monkeypatch):
    """A project after its foundation: the connector is written, the stand-in is not yet."""
    code, plan = tmp_path / "code", tmp_path / "plan"
    (plan / ".elixa").mkdir(parents=True)
    page = {"id": "payments", "name": "Payments", "exchange": {"value": "the amount"}, "sign_in": {"value": "a key"}, "when_down": {"value": "say so"}}
    (plan / ".elixa/architecture.json").write_text(json.dumps({"deployment": {"services": [page]}}))
    (code / ".elixa/sprints/BUILD").mkdir(parents=True)
    (code / "src").mkdir()
    (code / "src/app.py").write_text(APP)
    me = sys.executable
    prof = {"elixaProjectId": "p", "planningRoot": str(plan), "sourceDirs": ["src"], "serviceRule": 1, "mcp": {"codeloom": {"command": "true"}},
            "productionCheck": f"{me} src/app.py production",
            "services": [{"id": "payments", "name": "Payments", "kind": "enabler", "status": "wired", "keyEnv": ["PAY_KEY"], "stub": {"url": ""},
                          "stubCheck": f"{me} src/app.py connector", "degradedCheck": f"{me} src/app.py feature-is-off"},
                         {"name": "Sign-in", "kind": "gate"}]}
    (code / ".elixa/builder.json").write_text(json.dumps(prof))
    (code / ".gitignore").write_text(".elixa/build/\n")
    for c in ("init -qb main", "config user.email t@t", "config user.name t", "add -A", "commit -qm foundation"):
        subprocess.run(["git", *c.split(" ")], cwd=code, check=True)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "claude").write_text(WRITER.format(py=sys.executable))
    (bin_ / "claude").chmod(0o755)
    for k, v in {"PATH": f"{bin_}:{os.environ['PATH']}", "SEEN": str(tmp_path / "seen.json"), "PAY": json.dumps(PAY), "ELIXA_SEND": "off", "ELIXA_RUN": "off"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PAY_KEY", raising=False)

    class P:
        pass
    w = P()
    w.code, w.plan, w.page, w.seen = code, plan, page, tmp_path / "seen.json"

    def run(script, *args, **env):
        return subprocess.run([sys.executable, str(SKILL / "scripts" / script), *args], cwd=code, capture_output=True, text=True, env={**os.environ, **env})

    def up():
        url = running(code / "stubs/payments.json")
        monkeypatch.setenv("PAY_URL", url)
        p = json.loads((code / ".elixa/builder.json").read_text())
        p["services"][0]["stub"]["url"] = url
        (code / ".elixa/builder.json").write_text(json.dumps(p))
        return url

    def problems():
        import stubs
        return stubs.problems(code, json.loads((code / ".elixa/builder.json").read_text()))
    w.run, w.up, w.problems = run, up, problems
    return w


def test_the_stand_in_answers_refuses_remembers_calls_back_and_keeps_messages(tmp_path, running):
    d = tmp_path / "payments.json"
    d.write_text(json.dumps(PAY))
    # it calls us: our side is another stand-in with one address
    ours = tmp_path / "ours.json"
    ours.write_text(json.dumps({"service": "ours", "name": "Our app", "routes": [{"method": "POST", "path": "/paid", "inbox": True, "requires":
        {"headers": {"X-Signature": "^[0-9a-f]{64}$"}}, "answers": [{"status": 200, "basis": "guess"}]}]}))
    us = running(ours)
    url = running(d, PAY_CALLBACK_URL=us + "/paid", PAY_CALLBACK_SECRET="s")
    key = {"Authorization": "Bearer x"}
    assert ask(url + "/v1/charges", {"amount": 5, "order": {"no": "A1"}})[0] == 401
    code, said = ask(url + "/v1/charges", {"amount": "5", "order": {"no": "A1"}}, **key)
    assert code == 400 and said["error"] == "amount must be number, it is str"
    assert ask(url + "/v1/charges", {"amount": 13, "order": {"no": "A1"}}, **key) == (402, {"error": "declined"})
    code, paid = ask(url + "/v1/charges", {"amount": 5, "order": {"no": "A1"}}, **key)
    assert code == 201 and paid["amount"] == 5 and paid["text"] == "order A1"
    assert ask(url + f"/v1/charges/{paid['id']}", **key) == (200, paid) and ask(url + "/v1/charges/none", **key)[0] == 404
    for _ in range(50):
        got = ask(us + "/_stub/inbox")[1]["inbox"]
        if got:
            break
        time.sleep(0.05)
    assert [x["message"] for x in got] == [{"paid": paid["id"]}]            # only the accepted charge called us, signed
    assert ask(url + "/v1/messages", {"to": "a person"}, **key)[0] == 202
    assert ask(url + "/_stub/inbox")[1]["inbox"][0]["message"] == {"to": "a person"}
    assert "Bearer" not in json.dumps(ask(url + "/_stub/calls")[1])
    assert ask(url + "/_stub/mode", {"mode": "down"})[0] == 200
    with pytest.raises(OSError):
        ask(url + "/v1/messages", {"to": "x"}, **key)
    ask(url + "/_stub/reset", {})
    assert ask(url + "/_stub/inbox")[1]["inbox"] == [] and ask(url + "/v1/messages", {"to": "x"}, **key)[0] == 202


def test_a_body_sent_in_pieces_is_read_and_an_answer_keeps_its_own_type(tmp_path, running):
    d = tmp_path / "x.json"
    d.write_text(json.dumps({"service": "x", "name": "X", "routes": [{"method": "POST", "path": "/a", "requires": {"json": {"n": "number"}},
                                                                      "answers": [{"status": 200, "body": "<ok/>", "headers": {"Content-Type": "text/xml"}, "basis": "guess"}]}]}))
    port = int(running(d).rsplit(":", 1)[1])
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    for _ in range(2):                                                  # the same connection: nothing of the first is left on it
        c.request("POST", "/a", iter([b'{"n"', b": 5}"]), {"Content-Type": "application/json"}, encode_chunked=True)
        a = c.getresponse()
        assert a.status == 200 and a.headers.get_all("Content-Type") == ["text/xml"] and a.read() == b"<ok/>"


def test_a_real_call_that_reached_the_stand_in_proves_nothing(project):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    p = json.loads((w.code / ".elixa/builder.json").read_text())
    p["services"][0].update(realCheck=p["services"][0]["stubCheck"])
    (w.code / ".elixa/builder.json").write_text(json.dumps(p))
    r = w.run("service_check.py", "stubs", "real", PAY_KEY="a-real-key")
    assert "wired-not-proven-stand-in" in r.stdout
    assert json.loads((w.code / ".elixa/sprints/BUILD/services-1.json").read_text())["states"][0]["state"] == "tested-with-stub"
    # the real service answers elsewhere; then a later story breaks the connector: failed, whatever was proven before
    p["services"][0].update(realCheck="true")
    (w.code / ".elixa/builder.json").write_text(json.dumps(p))
    w.run("service_check.py", "stubs", "real", PAY_KEY="a-real-key")
    assert json.loads((w.code / ".elixa/sprints/BUILD/services-2.json").read_text())["states"][0]["state"] == "tested-with-real"
    w.run("service_check.py", "stubs", AMOUNT_FIELD="sum")
    assert json.loads((w.code / ".elixa/sprints/BUILD/services-3.json").read_text())["states"][0]["state"] == "failed"


def test_a_session_that_dies_makes_nothing_good(project):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    w.run("service_check.py", "stubs")
    f = w.code / "stubs/payments.json"
    f.write_text(f.read_text().replace('"number"', '"any"'))
    (w.code / ".elixa/stub-questions.md").write_text("the page says a number")
    r = w.run("run_session.py", "stubs", "BUILD", DIES="1")
    assert r.returncode == 1 and "was moved to" in r.stdout and "nothing it wrote counts" in r.stdout, r.stdout
    assert list((w.code / ".elixa/build/stubs-set-aside").iterdir()) and (w.code / ".elixa/stub-questions.md").is_file()
    # written again, well: the pass of the one before does not count for it
    assert w.run("run_session.py", "stubs", "BUILD", PAY=json.dumps({**PAY, "name": "Payments 2"})).returncode == 0
    assert any("written again after the last test" in p for p in w.problems())
    w.run("service_check.py", "stubs")
    assert w.problems() == []


def test_the_stack_is_started_again_before_the_stand_ins_are_asked(project):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    p = json.loads((w.code / ".elixa/builder.json").read_text())
    p["sprintTest"] = {"start": "cp src/app.py running.py"}                     # what runs is what was started last
    for k in ("stubCheck", "degradedCheck"):
        p["services"][0][k] = p["services"][0][k].replace("src/app.py", "running.py")
    (w.code / ".elixa/builder.json").write_text(json.dumps(p))
    (w.code / "running.py").write_text("raise SystemExit('404: the page is not in the running app')")
    r = w.run("service_check.py", "degraded", "stubs")
    assert r.returncode == 0, r.stdout


def test_a_description_that_is_wrong_is_said_in_words(tmp_path):
    f = tmp_path / "x.json"
    bad = {**PAY, "routes": [{"method": "POST", "path": "/a", "answers": [{"status": 200}]}, {"method": "GET", "path": "/_stub/x", "answers": []}],
           "calls_us": [{"after": "POST /b", "to": "https://pay.example", "basis": "guess"}]}
    f.write_text(json.dumps(bad))
    r = subprocess.run([sys.executable, str(SKILL / "kit/stubs/server.py"), "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 1
    for words in ("without its basis", "the stand-in's own", "never an address", "POST /b is not one of the routes"):
        assert words in r.stdout, r.stdout


def test_from_the_connector_to_a_service_tested_with_its_stand_in(project):
    w = project
    assert any("no stand-in" in p for p in w.problems())
    r = w.run("run_session.py", "stubs", "BUILD")
    assert r.returncode == 0 and "payments: 4 answers, 2 guessed" in r.stdout, r.stdout + r.stderr
    seen = json.loads(w.seen.read_text())
    deny = seen["settings"]["permissions"]["deny"]
    assert "Read(./src/**)" in deny and any(d.endswith("/stubs/server.py)") for d in deny) and not any(d.endswith("/stubs/**)") for d in deny)
    assert "each of: payments." in seen["prompt"] and "{" not in seen["prompt"].split("Commit inside")[1].split("Do not")[0]
    # the session changed the program; the builder's own is back, committed
    assert (w.code / "stubs/server.py").read_text() == (SKILL / "kit/stubs/server.py").read_text()
    assert not subprocess.run(["git", "status", "--porcelain", "stubs", ".elixa/stubs.json"], cwd=w.code, capture_output=True, text=True).stdout
    w.up()
    r = w.run("service_check.py", "stubs", "real")
    assert r.returncode == 0 and "production refuses a stand-in: ok" in r.stdout, r.stdout + r.stderr
    sent = json.loads((w.code / ".elixa/sprints/BUILD/services-1.json").read_text())
    assert [(x["id"], x["state"]) for x in sent["states"]] == [("payments", "tested-with-stub")] and w.problems() == []
    w.run("service_check.py", "stubs", "real")
    assert not (w.code / ".elixa/sprints/BUILD/services-2.json").exists()                       # nothing new to tell
    # nothing to write again, until the service's page changes; an address does not make the stand-in wrong
    assert "every service has its stand-in" in w.run("run_session.py", "stubs", "BUILD").stdout
    w.page["address"] = [{"value": "https://pay.example"}]
    (w.plan / ".elixa/architecture.json").write_text(json.dumps({"deployment": {"services": [w.page]}}))
    assert "every service has its stand-in" in w.run("run_session.py", "stubs", "BUILD").stdout
    w.page["calls"] = {"value": None}                                       # the question nobody answered yet
    (w.plan / ".elixa/architecture.json").write_text(json.dumps({"deployment": {"services": [w.page]}}))
    assert "every service has its stand-in" in w.run("run_session.py", "stubs", "BUILD").stdout
    w.page["calls"] = {"value": "POST /v1/charges\nRequest: amount: number, currency: text"}
    (w.plan / ".elixa/architecture.json").write_text(json.dumps({"deployment": {"services": [w.page]}}))
    w.run("service_check.py", "stubs", "real")
    assert json.loads((w.code / ".elixa/sprints/BUILD/services-2.json").read_text())["states"][0]["state"] == "assumed"
    assert "payments: 4 answers" in w.run("run_session.py", "stubs", "BUILD").stdout


@pytest.mark.parametrize("env,words", [
    ({"AMOUNT_FIELD": "sum"}, "The stand-in refused: POST /v1/charges: amount must be number, it is missing"),
    ({"CARELESS": "1"}, "when the service is down, the feature does not give its plain unavailable answer: 500 error"),
    ({"CARELESS_PROD": "1"}, "  - production starts on a stand-in:"),
])
def test_a_wrong_connector_a_careless_page_and_a_careless_start_all_fail(project, env, words):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    r = w.run("service_check.py", "stubs", **env)
    assert r.returncode == 1 and words in r.stdout, r.stdout
    assert w.problems()


def test_a_connector_that_goes_elsewhere_does_not_pass(project, running):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    other = running(w.code / "stubs/payments.json")
    r = w.run("service_check.py", "stubs", PAY_URL=other)
    assert r.returncode == 1 and "the stand-in was never asked" in r.stdout, r.stdout


def test_a_description_changed_by_another_session_fails_the_end_check(project):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    assert w.run("service_check.py", "stubs").returncode == 0 and w.problems() == []
    f = w.code / "stubs/payments.json"
    f.write_text(f.read_text().replace('"number"', '"any"'))
    assert any("changed outside" in p for p in w.problems())
    p = json.loads((w.code / ".elixa/builder.json").read_text())
    del p["serviceRule"]                                                    # an older project goes on as it was
    (w.code / ".elixa/builder.json").write_text(json.dumps(p))
    assert w.problems() == []


def test_before_its_first_story_only_the_connector_is_tested_and_a_missing_service_is_named(project):
    w = project
    w.run("run_session.py", "stubs", "BUILD")
    w.up()
    p = json.loads((w.code / ".elixa/builder.json").read_text())
    p["services"][0].update(status="seam")
    del p["services"][0]["degradedCheck"]
    (w.code / ".elixa/builder.json").write_text(json.dumps(p))
    assert w.run("service_check.py", "stubs", CARELESS="1").returncode == 0
    arch = {"deployment": {"services": [w.page, {"id": "maps", "name": "Maps"}]}}
    (w.plan / ".elixa/architecture.json").write_text(json.dumps(arch))
    assert any(x.startswith("Maps: Elixa names this service") for x in w.problems())
