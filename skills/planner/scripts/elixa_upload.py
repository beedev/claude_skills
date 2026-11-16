#!/usr/bin/env python3
"""Upload a run's files to Elixa EXACTLY: read from disk, send over MCP, verify each checksum.

Why a script (lesson L1, docs/planner/AUDIT-2026-11-14-3.md in the Elixa repo): when an agent read a
file and pasted it into the upload tool, everything above ~130 KB never arrived and smaller files
arrived shortened (START-HERE lost 51 lines, a JSON file arrived as `[]`). A copy that passes through a
model is not a copy. This script is an MCP client of the same Elixa server Claude Code is connected to,
using the same connection settings, so it works for a local Elixa (stdio) and a shared one (HTTP).

    elixa_upload.py outputs  --run <planner_run_id> [--deliverable <id>] <path> [<path> ...]
    elixa_upload.py outputs  --run <planner_run_id> --deliverable <id> --catalog --run-key <runKey>
    elixa_upload.py register --run <planner_run_id> [<register.json>]
    elixa_upload.py start-run --run-key <runKey> [--request <request.json>]   (registers the run; catalog read from disk)
    elixa_upload.py architecture   (writes .elixa/architecture.json, docs/deliverables/architecture-decisions.md,
                                    .elixa/decisions.json and docs/deliverables/decision-log.md
                                    from Elixa's Architecture page, exactly)

Paths are relative to the project folder (the current directory, or PLANNER_ROOT). A folder means
every text document inside it. With --catalog the paths are the deliverable's `outputs` in the skill's
catalog.json (<runId> filled with --run-key), so a promised output that is missing fails the upload. It prints one JSON line: what was sent, what Elixa refused (too large;
kept in the folder) and any checksum mismatch, and exits 1 if anything did not arrive exactly.

Which server: ELIXA_MCP_CONFIG (a file with {"mcpServers": {...}}, set by Elixa's launcher), else the
project's .mcp.json, else Claude Code's ~/.claude.json for this folder, else its user-level servers.
The server name comes from --server, else `mcpServer` in .elixa/planner.json, else "codeloom".
Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

TEXT_TYPES = {".md", ".markdown", ".csv", ".json", ".yaml", ".yml", ".txt", ".html", ".htm", ".xml", ".puml", ".mmd", ".sql"}
MAX_BYTES = 1_000_000          # Elixa keeps larger documents in the project folder only
MAX_FILES_PER_CALL = 50
MAX_CALL_BYTES = 4_000_000
PROTOCOL = "2025-03-26"


# ── finding the server ───────────────────────────────────────────────────────
def server_config(root: Path, name: str) -> Dict[str, Any]:
    candidates: List[Dict[str, Any]] = []
    if os.environ.get("ELIXA_MCP_CONFIG"):
        candidates.append(json.loads(Path(os.environ["ELIXA_MCP_CONFIG"]).read_text()).get("mcpServers", {}))
    if (root / ".mcp.json").is_file():
        candidates.append(json.loads((root / ".mcp.json").read_text()).get("mcpServers", {}))
    cc = Path.home() / ".claude.json"
    if cc.is_file():
        data = json.loads(cc.read_text())
        candidates.append(((data.get("projects") or {}).get(str(root)) or {}).get("mcpServers", {}))
        candidates.append(data.get("mcpServers", {}))
    for servers in candidates:
        if name in (servers or {}):
            return servers[name]
    raise SystemExit(json.dumps({"ok": False, "error": f"no MCP server named '{name}' is configured for {root}"}))


class Client:
    """The smallest MCP client that can call a tool: stdio (JSON lines) or streamable HTTP."""

    def __init__(self, cfg: Dict[str, Any], root: Path):
        self.cfg, self.n, self.session = cfg, 0, None
        self.http = cfg.get("type") in ("http", "streamable-http", "sse") or "url" in cfg
        if not self.http:
            env = {**os.environ, **(cfg.get("env") or {})}
            self.proc = subprocess.Popen([cfg["command"], *(cfg.get("args") or [])], cwd=cfg.get("cwd") or str(root),
                                         env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                    "clientInfo": {"name": "planner-upload", "version": "1"}})
        self.notify("notifications/initialized")

    def _send_http(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   **(self.cfg.get("headers") or {})}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.cfg["url"], data=json.dumps(msg).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=300) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            body = r.read().decode("utf-8", "replace")
        if not body.strip():
            return None
        if body.lstrip().startswith("{"):
            return json.loads(body)
        for line in body.splitlines():               # an event stream: the answer is a `data:` line
            if line.startswith("data:"):
                ev = json.loads(line[5:].strip())
                if ev.get("id") == msg.get("id"):
                    return ev
        return None

    def notify(self, method: str) -> None:
        msg = {"jsonrpc": "2.0", "method": method}
        if self.http:
            self._send_http(msg)
        else:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()

    def request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}
        if self.http:
            ans = self._send_http(msg)
        else:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
            ans = None
            while ans is None:
                line = self.proc.stdout.readline()
                if not line:
                    raise RuntimeError("the MCP server closed the connection")
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue                          # a log line on stdout: not ours
                if ev.get("id") == self.n:
                    ans = ev
        if ans is None or "error" in ans:
            raise RuntimeError(f"{method} failed: {(ans or {}).get('error')}")
        return ans["result"]

    def call(self, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        res = self.request("tools/call", {"name": tool, "arguments": arguments})
        text = "".join(p.get("text", "") for p in res.get("content") or [] if p.get("type") == "text")
        try:
            out = json.loads(text) if text else {}
        except ValueError:
            out = {"error": "bad_answer", "detail": text[:300]}
        if res.get("isError") and "error" not in out:
            out = {"error": "tool_error", "detail": text[:300]}
        return out

    def close(self) -> None:
        if not self.http:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=10)
            except Exception:  # noqa: BLE001
                self.proc.kill()


# ── what to send ─────────────────────────────────────────────────────────────
def expand(root: Path, paths: List[str]) -> List[Path]:
    out: List[Path] = []
    for p in paths:
        full = (root / p).resolve()
        if root.resolve() not in full.parents and full != root.resolve():
            raise SystemExit(json.dumps({"ok": False, "error": f"{p} is outside the project folder"}))
        if full.is_dir():
            out += sorted(f for f in full.rglob("*") if f.is_file() and f.suffix.lower() in TEXT_TYPES)
        elif full.is_file():
            out.append(full)
        else:
            out.append(full)                         # reported as missing below
    return out


def upload_outputs(client: Client, root: Path, run_id: str, deliverable: Optional[str], paths: List[str]) -> Dict[str, Any]:
    report: Dict[str, Any] = {"sent": [], "kept_in_folder": [], "missing": [], "mismatch": [], "refused": []}
    batch: List[Dict[str, str]] = []
    expected: Dict[str, str] = {}
    size = 0

    def flush() -> None:
        nonlocal batch, size
        if not batch:
            return
        ans = client.call("codeloom_planner_save_outputs",
                          {"planner_run_id": run_id, "files": batch, **({"deliverable_id": deliverable} if deliverable else {})})
        if "error" in ans:
            report["refused"] += [{"path": f["path"], "reason": ans.get("detail")} for f in batch]
        else:
            stored = ans.get("sha256") or {}
            for path in ans.get("saved") or []:
                (report["sent"] if stored.get(path) == expected[path] else report["mismatch"]).append(path)
            report["refused"] += ans.get("refused") or []
        batch, size = [], 0

    for f in expand(root, paths):
        rel = str(f.relative_to(root.resolve())) if f.is_relative_to(root.resolve()) else str(f)
        if not f.is_file():
            report["missing"].append(rel)
            continue
        data = f.read_bytes()
        if len(data) > MAX_BYTES:
            report["kept_in_folder"].append({"path": rel, "bytes": len(data)})
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            report["kept_in_folder"].append({"path": rel, "reason": "not text"})
            continue
        if len(batch) >= MAX_FILES_PER_CALL or size + len(data) > MAX_CALL_BYTES:
            flush()
        expected[rel] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        batch.append({"path": rel, "content": text})
        size += len(data)
    flush()
    report["ok"] = not (report["missing"] or report["mismatch"] or report["refused"])
    return report


def upload_register(client: Client, root: Path, run_id: str, path: str) -> Dict[str, Any]:
    reg = json.loads((root / path).read_text())
    rows = reg.get("items") if isinstance(reg, dict) else reg
    columns: List[str] = []
    for r in rows:
        for k in r:
            if k not in columns:
                columns.append(k)
    ans = client.call("codeloom_planner_save_register", {"planner_run_id": run_id, "columns": columns, "rows": rows})
    ok = "error" not in ans and ans.get("rows") == len(rows)
    return {"ok": ok, "rows_sent": len(rows), "rows_stored": ans.get("rows"), "error": ans.get("detail")}


def _built_in(root: Path, deliverable: str) -> Optional[str]:
    """The run that last built this deliverable, from the project's state.json build record."""
    prof = root / ".elixa" / "planner.json"
    paths = json.loads(prof.read_text()).get("paths", {}) if prof.is_file() else {}
    state = root / (paths.get("state") or ".elixa/planner/state.json")
    if not state.is_file():
        return None
    return ((json.loads(state.read_text()).get("deliverables") or {}).get(deliverable) or {}).get("run")


def catalog_outputs(deliverable: Optional[str], run_key: Optional[str], root: Optional[Path] = None) -> List[str]:
    if not deliverable:
        raise SystemExit(json.dumps({"ok": False, "error": "--catalog needs --deliverable"}))
    catalog = json.loads((Path(__file__).resolve().parent.parent / "catalog.json").read_text())
    entry = next((d for d in catalog["deliverables"] if d["id"] == deliverable), None)
    if entry is None:
        raise SystemExit(json.dumps({"ok": False, "error": f"{deliverable} is not in the catalog"}))
    outs = []
    for o in entry.get("outputs") or []:
        path = o.replace("<runId>", run_key or "")
        if "<runId>" in o and root is not None and not (root / path).exists():
            built = _built_in(root, deliverable)          # reused: its files are under the run that made it
            if built:
                path = o.replace("<runId>", built)
        outs.append(path)
    if deliverable.startswith("prototype-"):
        outs = [o for o in outs if not o.endswith("/")]   # prototype code stays in the folder; its notes go up
    if any("<runId>" in o for o in entry.get("outputs") or []) and not run_key:
        raise SystemExit(json.dumps({"ok": False, "error": f"{deliverable}'s outputs need --run-key"}))
    return outs


def start_run(client: Client, root: Path, run_key: str, request_file: Optional[str]) -> Dict[str, Any]:
    """Register a planner run with the catalog read from disk (an agent once pasted a shortened copy)."""
    import socket
    prof = json.loads((root / ".elixa" / "planner.json").read_text())
    catalog = json.loads((Path(__file__).resolve().parent.parent / "catalog.json").read_text())
    request = json.loads((root / request_file).read_text()) if request_file else {}
    ans = client.call("codeloom_planner_start_run", {
        "project_id": prof["elixaProjectId"], "run_key": run_key, "request": request, "catalog": catalog,
        "client": {"cli": "claude-code", "machine": socket.gethostname()}})
    if "error" in ans:
        return {"ok": False, "error": ans.get("error"), "detail": ans.get("detail")}
    return {"ok": True, **ans, "deliverables_in_catalog": len(catalog.get("deliverables") or [])}


def write_architecture(client: Client, root: Path) -> Dict[str, Any]:
    """The architecture questionnaire as the planner reads it (.elixa/architecture.json) and as people read it
    (docs/deliverables/architecture-decisions.md), both written exactly as Elixa sends them: an agent that wrote the
    JSON by hand was another copy through a model."""
    prof = json.loads((root / ".elixa" / "planner.json").read_text())
    pid = prof["elixaProjectId"]
    data = client.call("codeloom_planner_get_architecture", {"project_id": pid})
    doc = client.call("codeloom_planner_get_architecture", {"project_id": pid, "format": "markdown"})
    for ans in (data, doc):
        if "error" in ans:
            return {"ok": False, "error": ans.get("error"), "detail": ans.get("detail")}
    if not isinstance(doc.get("markdown"), str):
        return {"ok": False, "error": "old_server", "detail": "Elixa did not return the decisions document; restart it"}
    j, m = root / ".elixa" / "architecture.json", root / "docs" / "deliverables" / "architecture-decisions.md"
    m.parent.mkdir(parents=True, exist_ok=True)
    j.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    m.write_text(doc["markdown"])
    out = {"ok": True, "written": [str(j.relative_to(root)), str(m.relative_to(root))],
           "foundation_locked": data.get("foundation_locked"), "undecided_proposals": data.get("undecided_proposals"),
           "answers": len(data.get("answers") or [])}
    # the decision log (Elixa holds it; docs/planner/DECISION-LOG-DESIGN.md): the stages and the builder read
    # .elixa/decisions.json, people read docs/deliverables/decision-log.md; both exactly as Elixa sends them
    log = client.call("codeloom_get_decision_log", {"project_id": pid})
    logmd = client.call("codeloom_get_decision_log", {"project_id": pid, "format": "markdown"})
    if "error" in log or not isinstance(logmd.get("markdown"), str):
        out["decision_log"] = {"error": log.get("error") or "old_server",
                               "detail": log.get("detail") or "Elixa did not return the decision log; restart it"}
        return out
    dj, dm = root / ".elixa" / "decisions.json", root / "docs" / "deliverables" / "decision-log.md"
    dj.write_text(json.dumps(log, indent=2, ensure_ascii=False) + "\n")
    dm.write_text(logmd["markdown"])
    out["written"] += [str(dj.relative_to(root)), str(dm.relative_to(root))]
    out["decision_log"] = {**(log.get("counts") or {}), "baseline": bool(log.get("baseline"))}
    return out


def upload_all(client: Client, root: Path, run_id: str, run_key: Optional[str]) -> Dict[str, Any]:
    """Every made or reused deliverable's catalog outputs, each under its own id. Run at the end of a run: a fix made
    while reviewing one deliverable may change another's files after that one was uploaded (run 2026-11-14-6)."""
    if not run_key:
        raise SystemExit(json.dumps({"ok": False, "error": "--all needs --run-key"}))
    prof = root / ".elixa" / "planner.json"
    runs = (json.loads(prof.read_text()).get("paths", {}).get("runs") if prof.is_file() else None) or ".elixa/planner/runs"
    plan = json.loads((root / runs / run_key / "plan.json").read_text())
    total: Dict[str, Any] = {"deliverables": 0, "sent": 0, "missing": [], "mismatch": [], "refused": [],
                             "never_made": []}
    for d in plan.get("deliverables") or []:
        if d.get("decision") not in ("produce", "reuse"):
            continue
        rep = upload_outputs(client, root, run_id, d["id"], catalog_outputs(d["id"], run_key, root))
        total["deliverables"] += 1
        total["sent"] += len(rep["sent"])
        for k in ("missing", "mismatch", "refused"):
            # a reused deliverable's missing file was never made by the run that made it: say so, it is not a failure
            key = "never_made" if (k == "missing" and d.get("decision") == "reuse") else k
            total[key] += [f"{d['id']}: {x if isinstance(x, str) else x.get('path')}" for x in rep[k]]
    # the decision log is Elixa's, written by step 0; it is uploaded with the run so Documents and chat read it
    if (root / "docs" / "deliverables" / "decision-log.md").is_file():
        rep = upload_outputs(client, root, run_id, "decision-log", ["docs/deliverables/decision-log.md"])
        total["sent"] += len(rep["sent"])
    # the data model is an input, not a deliverable, yet chat must read it (Elixa's chat set, Tier A): send it too
    paths = json.loads(prof.read_text()).get("paths", {}) if prof.is_file() else {}
    model = paths.get("dataModel")
    if model and (root / model).is_file():
        rep = upload_outputs(client, root, run_id, "input-data-model", [model])
        total["sent"] += len(rep["sent"])
        total["refused"] += [f"input-data-model: {x if isinstance(x, str) else x.get('path')}" for x in rep["refused"]]
    total["ok"] = not (total["missing"] or total["mismatch"] or total["refused"])
    return total


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=["outputs", "register", "start-run", "architecture"])
    ap.add_argument("--run", help="the Elixa planner_run_id (outputs, register)")
    ap.add_argument("--request", help="start-run: a JSON file holding the run's request")
    ap.add_argument("--deliverable")
    ap.add_argument("--server")
    ap.add_argument("--catalog", action="store_true", help="upload the deliverable's catalog outputs")
    ap.add_argument("--all", action="store_true",
                    help="with --run-key: every deliverable the run's plan.json made or reused (end of a run)")
    ap.add_argument("--run-key", help="the run key, for <runId> in catalog paths")
    ap.add_argument("paths", nargs="*")
    a = ap.parse_intermixed_args()
    root = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()
    name = a.server
    if not name:
        prof = root / ".elixa" / "planner.json"
        name = (json.loads(prof.read_text()).get("mcpServer") if prof.is_file() else None) or "codeloom"
    client = Client(server_config(root, name), root)
    try:
        if a.what == "architecture":
            out = write_architecture(client, root)
            print(json.dumps(out))
            sys.exit(0 if out.get("ok") else 1)
        if a.what == "start-run":
            if not a.run_key:
                raise SystemExit(json.dumps({"ok": False, "error": "start-run needs --run-key"}))
            out = start_run(client, root, a.run_key, a.request)
            print(json.dumps(out))
            sys.exit(0 if out.get("ok") else 1)
        if not a.run:
            raise SystemExit(json.dumps({"ok": False, "error": "--run is required"}))
        if a.what == "outputs" and a.all:
            out = upload_all(client, root, a.run, a.run_key)
            print(json.dumps(out))
            sys.exit(0 if out.get("ok") else 1)
        if a.what == "outputs" and a.catalog:
            a.paths = catalog_outputs(a.deliverable, a.run_key, root)
        if a.what == "outputs":
            if not a.paths:
                raise SystemExit(json.dumps({"ok": False, "error": "give at least one path"}))
            out = upload_outputs(client, root, a.run, a.deliverable, a.paths)
        else:
            out = upload_register(client, root, a.run, (a.paths or ["docs/requirements/register.json"])[0])
    finally:
        client.close()
    print(json.dumps(out))
    sys.exit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
