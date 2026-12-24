"""The sample app of the release tests: one page, one table. Not customer code."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from db import connect

BREAK = ""      # the tests change this line: "start", "health" or "flow"

if BREAK == "start":
    sys.exit("this version is broken on purpose")
if os.environ["PROFILE"] == "production" and os.environ.get("AUTH_MODE", "standin") == "standin":
    sys.exit("refusing to start: the stand-in login is never allowed in production")


class Handler(BaseHTTPRequestHandler):
    def out(self, code, body):
        b = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self.out(500 if BREAK == "health" else 200, {"ok": BREAK != "health"})
        c = connect()
        rows = c.run("select body from notes order by id")
        c.close()
        self.out(200, {"notes": [] if BREAK == "flow" else [r[0] for r in rows], "profile": os.environ["PROFILE"]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        c = connect()
        c.run("insert into notes(body) values(:b)", b=body)
        c.close()
        self.out(201, {"saved": body})

    def log_message(self, *a):
        pass


print("serving", flush=True)
ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
