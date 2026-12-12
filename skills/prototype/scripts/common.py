"""Shared by the prototype scripts: serving a prototype folder on a local address, and a browser page."""
import functools
import hashlib
import http.server
import json
import socket
import threading
from pathlib import Path


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(folder: Path):
    """Serve the folder on a free local address (some screens draw nothing from file://). Returns (base url, server)."""
    port = free_port()
    handler = functools.partial(_Quiet, directory=str(folder))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}/index.html", srv


def folder_sha(folder: Path) -> str:
    """One sha over every file the prototype is made of, so a result names the exact version it ran against."""
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file() and "results" not in p.parts and p.suffix in {".html", ".js", ".css"}:
            h.update(str(p.relative_to(folder)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def registry(page) -> list:
    """The screens as the prototype itself registered them (route, roles, requirement ids, decisions)."""
    return page.evaluate("""() => (window.P && P.screens || []).map(s => ({id: s.id, title: s.title, route: s.route,
        roles: s.roles, reqs: s.reqs, decisions: s.decisions, nav: !!s.nav, home: !!s.home,
        actions: Object.keys(s.actions || {}), states: Object.keys(s.states || {})}))""")


def roles(page) -> list:
    return page.evaluate("() => (window.ROLES || []).map(r => r.id)")


def set_role(page, base: str, role: str) -> None:
    page.goto(base)
    page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=10000)
    page.evaluate("(r) => { localStorage.clear(); sessionStorage.clear(); P.store.reset(); P.setRole(r); }", role)
    page.wait_for_timeout(150)
