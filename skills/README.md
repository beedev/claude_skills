# skills/

Claude skills, loaded from `~/.claude/skills/` by symlink into this repo — the same
arrangement `commands/` already uses. One file, one history, no copies to keep in step.

```bash
ln -s ~/claude_skills/skills/<name> ~/.claude/skills/<name>
```

| Skill | What it does |
|---|---|
| [`claude-md-audit`](claude-md-audit/) | Audits and fixes a project's `CLAUDE.md`. Hunts what is actively **wrong** first — stale deploy procedures that bypass a guarded script, false "no test suite" claims, dead ports/paths, superseded pointers, reversed decisions — then checks coverage of the ten things a cold session needs, then compresses archival history out of a file that loads into every context window. Ships a stdlib-only script that measures composition, flags suspicious claims, and verifies every referenced path and npm script. |
| [`boomi-standards-check`](boomi-standards-check/) | Checks Boomi component XML three ways: against a customer's written standards, against what the platform will actually run, and against the source system it was migrated from. Standalone — stdlib and PyYAML only, no CodeLoom import — so it runs wherever Boomi components are built. |
| [`exposeapp`](exposeapp/) | Gives any local or LAN-reachable service a public HTTPS URL through a Cloudflare Quick Tunnel — no account, no port forwarding, no firewall change. Waits on cloudflared's own `/ready` endpoint so the URL works the first time it is clicked instead of 502-ing, checks the origin is actually listening first, and refuses to publish ports that should never face the internet (databases, SSH, Docker daemon). Carries the two things that cost people an hour: the `Host` header rejection from Vite/Django/Rails, and the fact that the hostname is in public Certificate Transparency logs seconds after creation. Stdlib only. |
