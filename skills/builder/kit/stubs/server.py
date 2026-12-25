#!/usr/bin/env python3
"""A stand-in (stub) for one outside service: a separate small program that answers as the service's description file says.
For building and testing only. It never goes into the app's image. Copied here by the builder; change the description, not this file.

    python3 server.py payments.json [--port 8080] [--host 127.0.0.1]     PORT and HOST in the environment work too
    python3 server.py --check payments.json                              is the description well formed?

The app reaches it by its address only. What a test or a person may ask it, beside the service's own addresses:
    GET  /_stub/health     {"stub": "<service>"}: also how a release check sees that an address is not the real service
    POST /_stub/mode       {"mode": "ok" | "slow" | "down" | "refuse" | "bad"}
    GET  /_stub/calls      what it was asked, and why it refused. The Authorization header is never kept
    GET  /_stub/inbox      the messages to people it was given (routes with "inbox": true); nothing is ever sent
    POST /_stub/call       {"n": 0, "json": {..}}: make it call us now
    POST /_stub/reset      working again, everything forgotten

The description:
  {"service": "payments", "name": "Payments",
   "auth": {"header": "Authorization", "pattern": "^Bearer .+"},
   "routes": [{"method": "POST", "path": "/v1/charges/{id}", "inbox": false,
               "requires": {"headers": {"Idempotency-Key": ".+"}, "json": {"amount": "number", "order.no": "string"}},
               "answers": [{"when": {"json.amount": 0}, "status": 400, "json": {"error": "amount"}, "basis": "sample: declined.json"},
                           {"status": 201, "json": {"id": "{{uuid}}", "amount": "{{json.amount}}"}, "basis": "description"}],
               "remember": "charges"  |  "recall": "charges"}],
   "calls_us": [{"after": "POST /v1/charges", "to": "PAYMENTS_CALLBACK_URL", "delay": 0.2, "json": {"id": "{{answer.id}}"}, "basis": "guess",
                 "sign": {"header": "X-Signature", "secret": "PAYMENTS_CALLBACK_SECRET"}}],
   "modes": {"slow": {"seconds": 40}, "refuse": {"status": 403, "json": {}}, "bad": {"body": "<html>"}}}
The first answer whose "when" fits is given; the last one has no "when". "basis" says where an answer comes from: "sample: <file>",
"description" or "guess". "to" names the environment variable that holds our address. "sign": HMAC-SHA256 of the body, in hex.
Python's own library only.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

MODES = ("ok", "slow", "down", "refuse", "bad")
TYPES = {"string": str, "number": (int, float), "boolean": bool, "list": list, "object": dict, "any": object}
BASIS = re.compile(r"^(sample: .+|description|guess)$")
KEEP = 500


def problems(d) -> list:
    """What is wrong with a description, in words a person can act on; [] when it is right."""
    if not isinstance(d, dict):
        return ["the description is not a JSON object"]
    out = [f'"{k}" is missing' for k in ("service", "name") if not d.get(k)]
    routes = d.get("routes")
    if not isinstance(routes, list) or not routes:
        return out + ['"routes" is missing or empty']
    for i, r in enumerate(routes):
        at = f"route {i + 1} ({r.get('method')} {r.get('path')})" if isinstance(r, dict) else f"route {i + 1}"
        if not isinstance(r, dict) or not re.match(r"^[A-Z]+$", str(r.get("method"))) or not str(r.get("path")).startswith("/"):
            out.append(f"{at}: method in capitals and a path from / are needed")
            continue
        if str(r["path"]).startswith("/_stub"):
            out.append(f"{at}: /_stub is the stand-in's own")
        for k, t in ((r.get("requires") or {}).get("json") or {}).items():
            if t not in TYPES:
                out.append(f"{at}: {k}: {t!r} is not one of {', '.join(TYPES)}")
        for k, p in ((r.get("requires") or {}).get("headers") or {}).items():
            try:
                re.compile(p)
            except (re.error, TypeError):
                out.append(f"{at}: header {k}: {p!r} is not a pattern")
        answers = r.get("answers") or []
        if r.get("recall") and not answers:
            continue
        if not answers or answers[-1].get("when"):
            out.append(f'{at}: the last answer must have no "when"')
        for a in answers:
            if not isinstance(a.get("status"), int) or not 100 <= a["status"] <= 599:
                out.append(f"{at}: an answer without a status")
            if not BASIS.match(str(a.get("basis"))):
                out.append(f'{at}: an answer without its basis ("sample: <file>", "description" or "guess")')
    known = {f"{r.get('method')} {r.get('path')}" for r in routes if isinstance(r, dict)}
    for c in d.get("calls_us") or []:
        if not c.get("to") or not re.match(r"^[A-Z][A-Z0-9_]*$", c["to"]):
            out.append('calls_us: "to" is the name of an environment variable, never an address')
        if c.get("after") and c["after"] not in known:
            out.append(f"calls_us: {c['after']} is not one of the routes")
        if not BASIS.match(str(c.get("basis"))):
            out.append("calls_us: a call without its basis")
    out += [f"modes: {m} is not one of slow, refuse, bad" for m in d.get("modes") or {} if m not in ("slow", "refuse", "bad")]
    if d.get("auth") and not (d["auth"].get("header") and d["auth"].get("pattern")):
        out.append('auth: "header" and "pattern" are needed')
    return out


def _at(value, path: str):
    for k in path.split("."):
        value = value.get(k) if isinstance(value, dict) else None
    return value


def _fill(v, seen: dict):
    """The answer with its {{...}} filled in; a value alone keeps its type."""
    def one(name: str):
        name = name.strip()
        if name == "uuid":
            return str(uuid.uuid4())
        if name == "now":
            return datetime.now(timezone.utc).isoformat(timespec="seconds")
        return _at(seen, name)
    if isinstance(v, dict):
        return {k: _fill(x, seen) for k, x in v.items()}
    if isinstance(v, list):
        return [_fill(x, seen) for x in v]
    if isinstance(v, str):
        alone = re.fullmatch(r"\{\{([^{}]+)\}\}", v)
        if alone:
            return one(alone.group(1))
        return re.sub(r"\{\{([^{}]+)\}\}", lambda m: str(one(m.group(1)) if one(m.group(1)) is not None else ""), v)
    return v


class Stub:
    def __init__(self, d: dict):
        self.d, self.lock = d, threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.mode, self.calls, self.inbox, self.kept = "ok", [], [], {}

    def note(self, what: dict) -> None:
        with self.lock:
            self.calls = (self.calls + [what])[-KEEP:]

    def route(self, method: str, path: str):
        for r in self.d["routes"]:
            pattern = "/".join(f"(?P<{p[1:-1]}>[^/]+)" if re.fullmatch(r"\{\w+\}", p) else re.escape(p) for p in r["path"].split("/"))
            m = re.fullmatch(pattern, path)
            if m and r["method"] == method:
                return r, {k: unquote(v) for k, v in m.groupdict().items()}
        return None, {}

    def refusal(self, r: dict, headers: dict, body) -> tuple:
        """Why the real service would not take this request: (status, reason), or (0, "")."""
        a = self.d.get("auth")
        if a and not re.search(a["pattern"], headers.get(a["header"].lower(), "")):
            return 401, f"{a['header']} is missing or not as described"
        need = r.get("requires") or {}
        for k, p in (need.get("headers") or {}).items():
            if not re.search(p, headers.get(k.lower(), "")):
                return 400, f"header {k} is missing or not as described"
        for k, t in (need.get("json") or {}).items():
            v = _at(body, k)
            if v is None or not isinstance(v, TYPES[t]) or (t == "number" and isinstance(v, bool)):
                return 400, f"{k} must be {t}, it is " + ("missing" if v is None else type(v).__name__)
        return 0, ""

    def call_us(self, c: dict, seen: dict, wait: float) -> None:
        def go():
            time.sleep(wait)
            url = os.environ.get(c["to"], "")
            if not url:
                return self.note({"called_us": None, "problem": f"{c['to']} is not set"})
            body = json.dumps(_fill(c.get("json") or {}, seen)).encode()
            heads = {"Content-Type": "application/json", **_fill(c.get("headers") or {}, seen)}
            if c.get("sign"):
                key = os.environ.get(c["sign"]["secret"], "").encode()
                heads[c["sign"]["header"]] = hmac.new(key, body, hashlib.sha256).hexdigest()
            try:
                # our own address on this computer or its Docker network: never through a proxy
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(urllib.request.Request(url, body, heads, method=c.get("method", "POST")), timeout=10) as a:
                    self.note({"called_us": url, "status": a.status})
            except Exception as e:  # noqa: BLE001 - whatever our app did with the call is what the check wants to see
                self.note({"called_us": url, "status": getattr(e, "code", None), "problem": str(e)[:200]})
        threading.Thread(target=go, daemon=True).start()


def handler(stub: Stub):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # quiet: what matters is in /_stub/calls
            pass

        def give(self, status: int, body=None, raw: str = None, headers: dict = None) -> None:
            data = raw.encode() if raw is not None else b"" if body is None else json.dumps(body).encode()
            self.send_response(status)
            if "content-type" not in {k.lower() for k in headers or {}}:
                self.send_header("Content-Type", "application/json" if raw is None else "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Elixa-Stub", stub.d["service"])
            for k, v in (headers or {}).items():
                self.send_header(k, str(v))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def body(self):
            data = b""
            if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():      # many clients send JSON without its length
                while size := int(self.rfile.readline().split(b";")[0] or b"0", 16):
                    data += self.rfile.read(size)
                    self.rfile.readline()
                while self.rfile.readline().strip():
                    pass
            else:
                data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            raw = data.decode("utf-8", "replace")
            if "form-urlencoded" in (self.headers.get("Content-Type") or ""):
                return dict(parse_qsl(raw))
            try:
                return json.loads(raw) if raw else {}
            except ValueError:
                return {"_text": raw}

        def control(self, path: str, body) -> None:
            body = body if isinstance(body, dict) else {}
            if path == "/_stub/health":
                return self.give(200, {"stub": stub.d["service"], "mode": stub.mode})
            if path == "/_stub/calls":
                return self.give(200, {"calls": stub.calls})
            if path == "/_stub/inbox":
                return self.give(200, {"inbox": stub.inbox})
            if self.command == "POST" and path == "/_stub/mode" and body.get("mode") in MODES:
                stub.mode = body["mode"]
                return self.give(200, {"mode": stub.mode})
            if self.command == "POST" and path == "/_stub/reset":
                stub.reset()
                return self.give(200, {"mode": "ok"})
            if self.command == "POST" and path == "/_stub/call":
                calls = stub.d.get("calls_us") or []
                n = body.get("n", 0)
                if isinstance(n, int) and 0 <= n < len(calls):
                    c = {**calls[n], **({"json": body["json"]} if "json" in body else {})}
                    stub.call_us(c, {}, 0)
                    return self.give(202, {"calling": c["to"]})
            return self.give(404, {"error": "not one of the stand-in's own addresses, or not a value it knows"})

        def do(self) -> None:
            url, body = urlsplit(self.path), self.body()
            if url.path.startswith("/_stub"):
                return self.control(url.path, body)
            modes, mode = stub.d.get("modes") or {}, stub.mode
            seen = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "method": self.command, "path": url.path, "mode": mode}
            if mode == "down":
                stub.note({**seen, "answer": "none: down"})
                self.close_connection = True
                return None                        # the line closes without an answer
            if mode == "slow":
                time.sleep(float((modes.get("slow") or {}).get("seconds", 40)))
            if mode == "refuse":
                m = modes.get("refuse") or {}
                stub.note({**seen, "status": m.get("status", 403), "why": "told to refuse"})
                return self.give(m.get("status", 403), m.get("json", {"error": "access refused"}))
            if mode == "bad":
                stub.note({**seen, "status": 200, "why": "told to answer badly"})
                return self.give(200, raw=(modes.get("bad") or {}).get("body", "<html><body>not what you expect</body></html>"))
            r, params = stub.route(self.command, url.path)
            if r is None:
                stub.note({**seen, "status": 404, "why": "the description has no such address"})
                return self.give(404, {"error": f"the description has no {self.command} {url.path}"})
            heads = {k.lower(): v for k, v in self.headers.items()}
            status, why = stub.refusal(r, heads, body)
            if status:
                stub.note({**seen, "status": status, "why": why})
                return self.give(status, {"error": why})
            req = {"json": body, "path": params, "query": dict(parse_qsl(url.query)),
                   "header": {k: v for k, v in heads.items() if k != "authorization"}}
            if r.get("recall"):
                kept = (stub.kept.get(r["recall"]) or {}).get(next(iter(params.values()), ""))
                if kept is None:
                    stub.note({**seen, "status": 404, "why": "not something it was given"})
                    return self.give(404, {"error": "not found"})
                stub.note({**seen, "status": 200})
                return self.give(200, kept)
            a = next(a for a in r["answers"] if all(str(_at(req, k)) == str(v) for k, v in (a.get("when") or {}).items()))
            out = _fill(a.get("json"), req)
            if r.get("remember") and isinstance(out, dict) and out.get("id") is not None:
                stub.kept.setdefault(r["remember"], {})[str(out["id"])] = out
            if r.get("inbox") and a["status"] < 400:
                with stub.lock:
                    stub.inbox = (stub.inbox + [{"at": seen["at"], "message": body}])[-KEEP:]
            stub.note({**seen, "status": a["status"]})
            self.give(a["status"], out, raw=a.get("body"), headers=_fill(a.get("headers") or {}, req))
            for c in stub.d.get("calls_us") or []:
                if c.get("after") == f"{r['method']} {r['path']}" and a["status"] < 400:
                    stub.call_us(c, {**req, "answer": out}, float(c.get("delay", 0.2)))

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do
    return H


def serve(d: dict, host: str, port: int) -> ThreadingHTTPServer:
    s = ThreadingHTTPServer((host, port), handler(Stub(d)))
    s.daemon_threads = True
    return s


def main(argv: list) -> int:
    p = argparse.ArgumentParser(description="A stand-in for one outside service")
    p.add_argument("description")
    p.add_argument("--check", action="store_true")
    p.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8080))
    a = p.parse_args(argv)
    try:
        d = json.loads(Path(a.description).read_text())
    except (OSError, ValueError) as e:
        print(f"{a.description} cannot be read: {e}")
        return 1
    bad = problems(d)
    for b in bad:
        print(f"{a.description}: {b}")
    if bad or a.check:
        return 1 if bad else 0
    s = serve(d, a.host, a.port)
    print(f"stand-in for {d['name']} on {a.host}:{s.server_port}", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
