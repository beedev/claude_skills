---
name: exposeapp
description: Give a local or LAN-reachable service a public HTTPS URL through a Cloudflare Quick Tunnel (trycloudflare.com) — no Cloudflare account, no port forwarding, no firewall change. Use when someone needs to see your dev server from outside your machine: sharing work-in-progress with a client or teammate, receiving a webhook from Stripe/Twilio/GitHub/Boomi on localhost, testing on a real phone, or demoing from a laptop behind NAT or corporate wifi. Also handles stopping, listing and debugging those tunnels.
---

# exposeapp — a public URL for something only your machine can reach

## What this actually is

`cloudflared tunnel --url http://localhost:3000` opens an **outbound** QUIC connection
from your machine to Cloudflare's edge and asks for a throwaway hostname on
`trycloudflare.com`. Cloudflare then reverse-proxies public HTTPS traffic back down
that connection to your service.

The direction is the whole trick. Nothing needs to route *to* you, so it works behind
NAT, corporate wifi, hotel wifi and CGNAT, with no port forwarding, no inbound firewall
rule and no Cloudflare account. TLS is terminated at Cloudflare's edge, so the public
URL is HTTPS even though your origin is plain HTTP.

The hostname is random, ephemeral, and dies with the process.

## Use it

```bash
python3 <skill-path>/scripts/exposeapp.py 3000
```

`3000` is the common case, but the target is any origin your machine can reach:

| You give | It tunnels to |
|---|---|
| `3000` / `:3000` / `localhost:3000` | `http://localhost:3000` |
| `http://localhost:3000/app` | that URL, path preserved |
| `https://10.0.0.5:8443` | a box on your LAN (add `--no-tls-verify` if self-signed) |
| `http://host.docker.internal:8000` | something in a container |

Output:

```
  target    http://localhost:3000        (node, pid 4471, bound 127.0.0.1)
  public    https://described-hypothesis-tires-stores.trycloudflare.com
  ready     yes  (1 edge connection, hyd06)   6.9s
  name      port-3000
  log       ~/.quick-tunnels/port-3000.log
```

The other verbs:

```bash
exposeapp.py list                 # what's running, with URLs and uptime
exposeapp.py stop port-3000       # or: stop all
exposeapp.py logs port-3000 -n 40 # cloudflared's own log
exposeapp.py url port-3000        # just the URL, for piping
```

Add `--json` to `start` or `list` when another tool needs to read the result.

The tunnel is **detached** — it survives the shell, the tool call, and the Claude
session that started it. That is deliberate, and it is why `stop` exists. A forgotten
tunnel is a forgotten open door; see the security section.

## The three things this gets right that a hand-rolled command does not

**1. It waits for *reachable*, not for *printed*.** cloudflared prints the URL about
six seconds in, and its own banner admits "it may take some time to be reachable".
Anyone who prints that URL and exits hands you a link that 502s. This polls
cloudflared's metrics endpoint at `127.0.0.1:<port>/ready` until it reports
`{"readyConnections": 1, ...}` — a real edge connection, confirmed, before the URL is
shown. Measured cost: about 7 seconds from launch to confirmed-live.

**2. It checks the origin first.** Tunnelling to a dead port succeeds. You get a
perfectly working public URL that returns 502 to everything, and you lose twenty
minutes debugging Cloudflare instead of noticing your dev server crashed. This
refuses to start unless something is listening (override with `--skip-origin-check`
if you genuinely want the tunnel up before the app).

**3. It knows the URL is on stderr.** The hostname never appears on stdout — it is
logged, inside a box-drawing banner. `URL=$(cloudflared tunnel --url ...)` captures
nothing. This scrapes the log with a timeout.

## The trap that costs everyone an hour: the Host header

Your dev server receives a request whose `Host` header is
`described-hypothesis-tires-stores.trycloudflare.com`, not `localhost:3000`. Several
popular dev servers reject that outright, as a DNS-rebinding defence:

| Stack | What you see |
|---|---|
| Vite | `Blocked request. This host is not allowed.` |
| webpack-dev-server | `Invalid Host header` |
| Next.js dev | cross-origin / blocked-host warnings |
| Django | `DisallowedHost` (`ALLOWED_HOSTS`) |
| Rails | `Blocked hosts` from host authorization |

One flag fixes it — rewrite the Host header so the origin sees its own name:

```bash
exposeapp.py 3000 --host-header          # sends Host: localhost:3000
exposeapp.py 3000 --host-header myapp.local
```

**It is off by default on purpose.** Anything that generates absolute URLs, sets
cookies by domain, runs OAuth redirects, or routes by hostname needs the *real*
Host header to behave correctly. Turning it on globally would silently break those.
Reach for it when you see one of the errors above, not before.

The alternative is to fix it in the app, which is better for a project you will tunnel
often: Vite `server.allowedHosts: ['.trycloudflare.com']`, Django
`ALLOWED_HOSTS += ['.trycloudflare.com']`.

## Security: the URL is not a secret

A quick tunnel has **no authentication of any kind**. Whoever has the hostname
reaches your machine, from anywhere.

The instinct is "it's four random words, nobody will guess it." That is false, and it
is the most important thing on this page. Cloudflare issues a TLS certificate for that
hostname, and **every certificate is published to public Certificate Transparency
logs within seconds**. Those logs are a firehose that anyone can subscribe to, and
people run scrapers on them specifically to harvest fresh `trycloudflare.com`
hostnames. Treat the URL as public knowledge roughly a minute after it exists.

What follows from that:

- **Stop tunnels when you are done.** `exposeapp.py stop all`. Not "later".
- **Assume it will be probed.** Hostile scans arrive within minutes. If the thing
  behind the tunnel has an admin route, a debug console, a `/.env`, or write
  endpoints without auth, it is reachable.
- **Never tunnel real customer data**, even briefly.
- **Cloudflare sees your plaintext.** TLS terminates at their edge. That is fine for
  a dev demo; it is not fine for anything confidential.

The script therefore **refuses** these ports outright — SSH, Telnet, SMB, RDP, VNC,
Docker daemon, etcd, and the databases (PostgreSQL, MySQL, SQL Server, Oracle, Redis,
MongoDB, Elasticsearch, CouchDB, Memcached). Publishing any of them is a mistake,
not a workflow. `--i-know` overrides it if you are certain and you understand the
paragraph above.

If you need a URL that is genuinely private, a quick tunnel is the wrong tool — see
the next section.

## When to use something else

| You need | Use |
|---|---|
| A stable URL that survives restarts | A **named tunnel** on your own domain |
| Real access control in front of it | **Cloudflare Access** (SSO / one-time PIN) |
| Production traffic | Neither — quick tunnels are explicitly test-only and rate-limited |

Both need a free Cloudflare account, `cloudflared login`, and a zone you control.
That is the graduation path and it is deliberately **not** in this skill: it means
credential files, DNS records and cleanup, which is a different tool with a different
blast radius. When a project starts needing a tunnel every day, set up a named one.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Blocked request` / `Invalid Host header` | Dev server rejects the tunnel hostname | `--host-header` |
| 502 on every request | Origin died after the tunnel started | Check the app; `logs <name>` |
| `error: Nothing is listening on ...` | App not started yet | Start it, or `--skip-origin-check` |
| `ready NOT CONFIRMED` | Edge connection never established | `logs <name>`; usually egress UDP/7844 blocked — cloudflared falls back to HTTP/2 on its own, give it longer with `--timeout` |
| `cloudflared is not installed` | — | `brew install cloudflared` |
| Tunnel vanished after a reboot | Quick tunnels are ephemeral by design | Start a new one; the URL will differ |
| WebSockets fail | Usually the origin, not the tunnel | Quick tunnels proxy WS natively; check the app |

State lives in `~/.quick-tunnels/` (`registry.json` plus one log per tunnel), or
wherever `EXPOSEAPP_HOME` points. Deleting that directory is safe once everything is
stopped.

## Checking on a tunnel someone forgot

```bash
exposeapp.py list          # prunes dead entries, shows what is genuinely live
pgrep -fl cloudflared      # the ground truth, including tunnels this skill did not start
```
