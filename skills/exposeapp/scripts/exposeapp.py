#!/usr/bin/env python3
"""exposeapp — give any local or reachable service a public HTTPS URL.

Wraps a Cloudflare Quick Tunnel (`cloudflared tunnel --url ...`), which needs no
Cloudflare account and no inbound firewall hole: cloudflared dials *out* to
Cloudflare's edge over QUIC, and Cloudflare reverse-proxies public traffic back
down that connection.

What this adds over running cloudflared by hand:

  * detaches the tunnel so it outlives the shell that started it
  * scrapes the public URL off cloudflared's stderr log (it never hits stdout)
  * waits for cloudflared's own /ready endpoint to report a live edge connection,
    so the URL works the first time it is clicked instead of 502-ing
  * checks something is actually listening on the origin first
  * refuses to publish ports that should never face the internet
  * keeps a registry, so stop/list/logs are real commands

Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse, urlunparse

STATE_DIR = Path(os.environ.get("EXPOSEAPP_HOME", Path.home() / ".quick-tunnels"))
REGISTRY = STATE_DIR / "registry.json"

URL_RE = re.compile(r"https://[a-z0-9][a-z0-9-]*\.trycloudflare\.com")
LOCATION_RE = re.compile(r"location=([a-z0-9]+)")

# Ports that are never a web app you meant to demo. Publishing one of these is
# almost always a mistake, so they are refused unless --i-know is passed.
DANGEROUS_PORTS: dict[int, str] = {
    22: "SSH",
    23: "Telnet",
    445: "SMB",
    1433: "Microsoft SQL Server",
    1521: "Oracle DB",
    2375: "Docker daemon (unauthenticated)",
    2376: "Docker daemon (TLS)",
    2379: "etcd",
    3306: "MySQL / MariaDB",
    3389: "RDP",
    5432: "PostgreSQL",
    5900: "VNC",
    5984: "CouchDB",
    6379: "Redis",
    9200: "Elasticsearch",
    11211: "Memcached",
    27017: "MongoDB",
}

DEFAULT_URL_TIMEOUT = 40.0
DEFAULT_READY_TIMEOUT = 45.0


class ExposeError(RuntimeError):
    """A problem worth showing the user as a clean message, not a traceback."""


# --------------------------------------------------------------------------
# target parsing
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    """Where the tunnel should send traffic."""

    url: str          # what cloudflared is given, e.g. http://localhost:3000
    host: str         # localhost
    port: int         # 3000
    scheme: str       # http | https

    @property
    def authority(self) -> str:
        return f"{self.host}:{self.port}"


def parse_target(raw: str) -> Target:
    """Normalise every sane spelling of 'where my app is' into a URL.

    3000 | :3000 | localhost:3000 | http://localhost:3000/app | https://10.0.0.5:8443
    """
    text = raw.strip()
    if not text:
        raise ExposeError("No target given. Try: exposeapp 3000")

    if text.isdigit():
        text = f"http://localhost:{text}"
    elif text.startswith(":") and text[1:].isdigit():
        text = f"http://localhost{text}"
    elif "://" not in text:
        text = f"http://{text}"

    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https"):
        raise ExposeError(
            f"Unsupported scheme {parsed.scheme!r}. A quick tunnel proxies http or https origins."
        )
    if not parsed.hostname:
        raise ExposeError(f"Could not read a host out of {raw!r}.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    # Rebuild so the stored URL is canonical, but keep any path the user gave.
    url = urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path, parsed.params, parsed.query, "")
    ).rstrip("/") or f"{parsed.scheme}://{parsed.netloc}"

    return Target(url=url, host=parsed.hostname, port=port, scheme=parsed.scheme)


def default_name(target: Target) -> str:
    """A short, predictable handle: port-3000, or lan-10-0-0-5-8443."""
    if target.host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return f"port-{target.port}"
    host_slug = re.sub(r"[^a-z0-9]+", "-", target.host.lower()).strip("-")
    return f"{host_slug}-{target.port}"


# --------------------------------------------------------------------------
# registry
# --------------------------------------------------------------------------


@dataclass
class Tunnel:
    name: str
    url: str
    target: str
    pid: int
    metrics_port: int
    log: str
    started_at: str
    edge_location: str = ""

    def uptime_seconds(self) -> float:
        try:
            started = datetime.fromisoformat(self.started_at)
        except ValueError:
            return 0.0
        return (datetime.now(timezone.utc) - started).total_seconds()


def _read_registry() -> dict[str, dict[str, Any]]:
    if not REGISTRY.exists():
        return {}
    try:
        data = json.loads(REGISTRY.read_text())
    except (json.JSONDecodeError, OSError):
        return {}
    return data.get("tunnels", {}) if isinstance(data, dict) else {}


def _write_registry(tunnels: dict[str, dict[str, Any]]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"tunnels": tunnels}, indent=2) + "\n")
    tmp.replace(REGISTRY)


def process_alive(pid: int) -> bool:
    """True if the pid exists and we are allowed to know about it."""
    try:
        os.kill(pid, 0)
    except OSError as exc:
        return exc.errno == errno.EPERM
    return True


def live_tunnels(prune: bool = True) -> list[Tunnel]:
    """Registry entries whose process is still running; dead ones are dropped."""
    stored = _read_registry()
    alive: dict[str, dict[str, Any]] = {}
    result: list[Tunnel] = []

    for name, raw in stored.items():
        try:
            tunnel = Tunnel(**raw)
        except TypeError:
            continue
        if process_alive(tunnel.pid):
            alive[name] = raw
            result.append(tunnel)

    if prune and len(alive) != len(stored):
        _write_registry(alive)
    return result


def register(tunnel: Tunnel) -> None:
    stored = _read_registry()
    stored[tunnel.name] = asdict(tunnel)
    _write_registry(stored)


def unregister(name: str) -> None:
    stored = _read_registry()
    stored.pop(name, None)
    _write_registry(stored)


def unique_name(preferred: str) -> str:
    taken = {t.name for t in live_tunnels()}
    if preferred not in taken:
        return preferred
    for n in range(2, 100):
        candidate = f"{preferred}-{n}"
        if candidate not in taken:
            return candidate
    raise ExposeError(f"Too many tunnels already named like {preferred!r}.")


# --------------------------------------------------------------------------
# origin inspection
# --------------------------------------------------------------------------


def origin_is_listening(target: Target, timeout: float = 2.5) -> bool:
    try:
        with socket.create_connection((target.host, target.port), timeout=timeout):
            return True
    except OSError:
        return False


def describe_listener(port: int) -> str:
    """Best-effort 'node, pid 4471, bound 127.0.0.1' using lsof. Never fatal."""
    lsof = shutil.which("lsof")
    if not lsof:
        return ""
    try:
        out = subprocess.run(
            [lsof, "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""

    for line in out.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 9:
            continue
        command, pid, name = fields[0], fields[1], fields[8]
        bind = name.rsplit(":", 1)[0] if ":" in name else name
        if bind in ("*", "0.0.0.0", "[::]"):
            bind = "all interfaces"
        return f"{command}, pid {pid}, bound {bind}"
    return ""


def guard_dangerous_port(target: Target, override: bool) -> None:
    service = DANGEROUS_PORTS.get(target.port)
    if not service or override:
        return
    raise ExposeError(
        f"Refusing to publish port {target.port} ({service}).\n"
        f"  A quick tunnel has no authentication, and the hostname appears in public\n"
        f"  Certificate Transparency logs within seconds of being created. Putting\n"
        f"  {service} behind one exposes it to the whole internet.\n"
        f"  If you are certain, re-run with --i-know."
    )


# --------------------------------------------------------------------------
# launching
# --------------------------------------------------------------------------


def free_local_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def require_cloudflared() -> str:
    path = shutil.which("cloudflared")
    if path:
        return path
    raise ExposeError(
        "cloudflared is not installed.\n"
        "  macOS:  brew install cloudflared\n"
        "  other:  https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
    )


def build_command(
    binary: str, target: Target, metrics_port: int,
    host_header: str | None, no_tls_verify: bool,
) -> list[str]:
    cmd = [
        binary, "tunnel",
        "--url", target.url,
        "--metrics", f"127.0.0.1:{metrics_port}",
        "--no-autoupdate",
    ]
    if host_header:
        cmd += ["--http-host-header", host_header]
    if no_tls_verify:
        cmd.append("--no-tls-verify")
    return cmd


def spawn(cmd: list[str], log_path: Path) -> subprocess.Popen[bytes]:
    """Start cloudflared detached, with stderr (where the URL appears) captured."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("wb")
    try:
        return subprocess.Popen(
            cmd,
            stdout=handle,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,   # survives the shell that launched us
            close_fds=True,
        )
    finally:
        handle.close()


def _poll(timeout: float, interval: float = 0.4) -> Iterator[None]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        yield
        time.sleep(interval)


def wait_for_url(log_path: Path, process: subprocess.Popen[bytes], timeout: float) -> str:
    """cloudflared prints the hostname to stderr inside a banner, ~6s in."""
    for _ in _poll(timeout):
        if log_path.exists():
            match = URL_RE.search(log_path.read_text(errors="replace"))
            if match:
                return match.group(0)
        if process.poll() is not None:
            raise ExposeError(
                f"cloudflared exited before publishing a URL (code {process.returncode}).\n"
                f"  Log: {log_path}"
            )
    raise ExposeError(
        f"No trycloudflare.com URL appeared within {timeout:.0f}s.\n  Log: {log_path}"
    )


def wait_for_ready(metrics_port: int, timeout: float) -> int:
    """Poll cloudflared's own /ready until an edge connection is live.

    Shape confirmed against cloudflared 2026.3.0:
        {"status":200,"readyConnections":1,"connectorId":"..."}
    Early on, the metrics server is not listening yet — that is a plain
    connection refusal, not a failure.
    """
    url = f"http://127.0.0.1:{metrics_port}/ready"
    for _ in _poll(timeout):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                payload = json.loads(response.read().decode())
        except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
            continue
        connections = int(payload.get("readyConnections", 0))
        if connections > 0:
            return connections
    return 0


def read_edge_location(log_path: Path) -> str:
    try:
        match = LOCATION_RE.search(log_path.read_text(errors="replace"))
    except OSError:
        return ""
    return match.group(1) if match else ""


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

WARNING = (
    "No authentication. This hostname lands in public Certificate Transparency\n"
    "     logs within seconds — assume strangers can find it. Stop it when done:"
)


def cmd_start(args: argparse.Namespace) -> int:
    binary = require_cloudflared()
    target = parse_target(args.target)
    guard_dangerous_port(target, args.i_know)

    listener = describe_listener(target.port) if target.host in ("localhost", "127.0.0.1", "::1") else ""

    if not args.skip_origin_check and not origin_is_listening(target):
        raise ExposeError(
            f"Nothing is listening on {target.authority}.\n"
            f"  The tunnel would come up and every request would return 502.\n"
            f"  Start the service first, or pass --skip-origin-check to tunnel anyway."
        )

    host_header = args.host_header
    if host_header == "":            # bare --host-header, no value
        host_header = target.authority

    name = unique_name(args.name or default_name(target))
    log_path = STATE_DIR / f"{name}.log"
    metrics_port = free_local_port()

    cmd = build_command(binary, target, metrics_port, host_header, args.no_tls_verify)
    started = time.monotonic()
    process = spawn(cmd, log_path)

    try:
        url = wait_for_url(log_path, process, args.timeout)
        connections = wait_for_ready(metrics_port, DEFAULT_READY_TIMEOUT)
    except ExposeError:
        _terminate(process.pid)
        raise

    elapsed = time.monotonic() - started
    tunnel = Tunnel(
        name=name,
        url=url,
        target=target.url,
        pid=process.pid,
        metrics_port=metrics_port,
        log=str(log_path),
        started_at=datetime.now(timezone.utc).isoformat(),
        edge_location=read_edge_location(log_path),
    )
    register(tunnel)

    if args.json:
        print(json.dumps({**asdict(tunnel), "ready_connections": connections}, indent=2))
        return 0

    origin_note = f"        ({listener})" if listener else ""
    if connections:
        edge = f", {tunnel.edge_location}" if tunnel.edge_location else ""
        ready = f"yes  ({connections} edge connection{'s' if connections != 1 else ''}{edge})   {elapsed:.1f}s"
    else:
        ready = f"NOT CONFIRMED after {DEFAULT_READY_TIMEOUT:.0f}s — the URL may 502 for a moment"

    print()
    print(f"  target    {target.url}{origin_note}")
    print(f"  public    {url}")
    print(f"  ready     {ready}")
    print(f"  name      {name}")
    print(f"  log       {log_path}")
    if host_header:
        print(f"  host hdr  {host_header}  (origin sees this instead of the tunnel hostname)")
    print()
    print(f"  !  {WARNING}")
    print(f"     exposeapp stop {name}")
    print()
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    tunnels = live_tunnels()
    if args.json:
        print(json.dumps([asdict(t) for t in tunnels], indent=2))
        return 0
    if not tunnels:
        print("No tunnels running.")
        return 0

    width = max(len(t.name) for t in tunnels)
    print()
    for tunnel in tunnels:
        minutes = tunnel.uptime_seconds() / 60
        print(f"  {tunnel.name:<{width}}  {tunnel.url}")
        print(f"  {'':<{width}}  -> {tunnel.target}   pid {tunnel.pid}   up {minutes:.0f}m")
    print()
    return 0


def cmd_url(args: argparse.Namespace) -> int:
    for tunnel in live_tunnels():
        if tunnel.name == args.name:
            print(tunnel.url)
            return 0
    raise ExposeError(f"No running tunnel named {args.name!r}. Try: exposeapp list")


def _terminate(pid: int, grace: float = 5.0) -> bool:
    """SIGTERM the whole process group, escalate to SIGKILL if it clings on."""
    if not process_alive(pid):
        return False
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(os.getpgid(pid), sig)
        except OSError:
            try:
                os.kill(pid, sig)
            except OSError:
                return True
        deadline = time.monotonic() + (grace if sig == signal.SIGTERM else 2.0)
        while time.monotonic() < deadline:
            if not process_alive(pid):
                return True
            time.sleep(0.2)
    return not process_alive(pid)


def cmd_stop(args: argparse.Namespace) -> int:
    tunnels = live_tunnels()
    if args.name == "all":
        chosen = tunnels
    else:
        chosen = [t for t in tunnels if t.name == args.name or t.url == args.name]
        if not chosen:
            raise ExposeError(f"No running tunnel named {args.name!r}. Try: exposeapp list")

    if not chosen:
        print("No tunnels running.")
        return 0

    for tunnel in chosen:
        stopped = _terminate(tunnel.pid)
        unregister(tunnel.name)
        state = "stopped" if stopped else "was already gone"
        print(f"  {tunnel.name}  {state}  ({tunnel.url})")
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    matches = [t for t in live_tunnels(prune=False) if t.name == args.name]
    log_path = Path(matches[0].log) if matches else STATE_DIR / f"{args.name}.log"
    if not log_path.exists():
        raise ExposeError(f"No log at {log_path}.")
    lines = log_path.read_text(errors="replace").splitlines()
    print("\n".join(lines[-args.lines:]))
    return 0


# --------------------------------------------------------------------------
# cli
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exposeapp",
        description="Give a local or reachable service a public HTTPS URL via a Cloudflare Quick Tunnel.",
    )
    sub = parser.add_subparsers(dest="command")

    start = sub.add_parser("start", help="start a tunnel (default command)")
    _add_start_arguments(start)
    start.set_defaults(func=cmd_start)

    listing = sub.add_parser("list", help="show running tunnels")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_list)

    stop = sub.add_parser("stop", help="stop a tunnel by name, or 'all'")
    stop.add_argument("name")
    stop.set_defaults(func=cmd_stop)

    logs = sub.add_parser("logs", help="tail cloudflared's log for a tunnel")
    logs.add_argument("name")
    logs.add_argument("-n", "--lines", type=int, default=40)
    logs.set_defaults(func=cmd_logs)

    url = sub.add_parser("url", help="print just the public URL")
    url.add_argument("name")
    url.set_defaults(func=cmd_url)

    return parser


def _add_start_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "target",
        help="3000 | :3000 | localhost:3000 | http://localhost:3000/app | https://10.0.0.5:8443",
    )
    parser.add_argument("--name", help="handle for this tunnel (default: port-3000)")
    parser.add_argument(
        "--host-header", nargs="?", const="", default=None, metavar="HOST",
        help="rewrite the Host header the origin sees. Bare flag uses the target's own "
             "host:port. Fixes 'Blocked request / Invalid Host header' from Vite, Next.js, "
             "webpack-dev-server, Django ALLOWED_HOSTS and Rails host authorization.",
    )
    parser.add_argument("--no-tls-verify", action="store_true",
                        help="accept a self-signed certificate on an https origin")
    parser.add_argument("--i-know", action="store_true",
                        help="publish a port from the refused list anyway")
    parser.add_argument("--skip-origin-check", action="store_true",
                        help="tunnel even though nothing is listening yet")
    parser.add_argument("--timeout", type=float, default=DEFAULT_URL_TIMEOUT,
                        help=f"seconds to wait for the URL (default {DEFAULT_URL_TIMEOUT:.0f})")
    parser.add_argument("--json", action="store_true")


KNOWN_COMMANDS = {"start", "list", "stop", "logs", "url"}


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)

    # `exposeapp 3000` means `exposeapp start 3000`.
    if raw and raw[0] not in KNOWN_COMMANDS and not raw[0].startswith("-"):
        raw.insert(0, "start")

    parser = build_parser()
    args = parser.parse_args(raw)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2

    try:
        return args.func(args)
    except ExposeError as exc:
        print(f"\n  error: {exc}\n", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
