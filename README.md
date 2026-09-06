# claude_skills

Quality-driven development for Claude Code, built around lane-based routing.

Anchored by the **Bharath persona** — craftsman-engineer standards, approval gates, RCA before fix, plain language over flowering. Read [`CLAUDE.md`](CLAUDE.md) to feel the shape.

## What this is

| Skill | What it does |
|---|---|
| [`/orchestrate`](commands/orchestrate.md) | Full lifecycle with lane routing. Each lane has its own gate and playbook. |
| [`/migrate`](commands/migrate.md) † | Opinionated playbook for enterprise migrations — mainframe, .NET upgrade, stored proc → ORM, SQL Server → Postgres, VB.NET → C#, Struts → Spring. |
| [`/chub`](commands/chub.md) | Fetch up-to-date API reference for external libraries before integrating. |
| [`/codex-review`](commands/codex-review.md) | Second-opinion code review via Codex CLI. |
| [`/mcp:build`](commands/mcp/build.md) · [`/mcp:setup`](commands/mcp/setup.md) | Scaffold custom MCP servers and wire well-known ones. |
| [`/reverse-engineer`](commands/reverse-engineer.md) † | Generate documentation from existing code. |
| [`/telegram-dispatch`](commands/telegram-dispatch.md) | Remote project dispatch via Telegram. |

## The differentiator: lanes

Most Claude workflows dump every prompt into the same pipeline. `/orchestrate` classifies the task first — different problem types get different gates and playbooks:

| Lane | Triggers | Gate before any edit |
|---|---|---|
| `bugfix` | fix, broken, error, regression | Root Cause Analysis |
| `feature` | add, implement, build, new endpoint | Module design + approval |
| `refactor` | restructure, clean up, extract | Behavior preservation plan |
| `performance` | slow, optimize, bottleneck, latency | Profile first, measure before changing |
| `security` | vulnerability, audit, harden, OWASP | Threat model |
| `greenfield` | new project, scaffold, bootstrap | Architecture design |

Lane files at [`commands/orchestrate/lanes/`](commands/orchestrate/lanes/) — one page each, opinionated, with explicit anti-patterns. Routing is what gstack-style command bundles don't have.

## What this isn't

Not a replacement for [SuperClaude](https://github.com/SuperClaude-Org/SuperClaude_Framework). The `/sc:*` commands aren't bundled here — install SuperClaude separately if you want them. The two compose cleanly.

Not a speed multiplier. This is calibrated for getting things right the second time, not the first. If you want speed without gates, use something else.

### † A note on CodeLoom-backed skills

`/migrate` and `/reverse-engineer` are clients of a separate MCP server (CodeLoom) that provides AST, ASG, code units, and RAG over a target codebase. That server isn't included here and may not be publicly available — these two skills won't work standalone. Everything else (`/orchestrate`, `/chub`, `/codex-review`, `/mcp:build`, `/mcp:setup`, `/telegram-dispatch`) is generic and works on its own.

## Install

Three tiers, low to high commitment. For the full setup that mirrors the working environment (persona + skills + hooks + per-project manifest), see **[SETUP.md](SETUP.md)**.

### Tier 1 — persona only (no install risk, 80% of the value)

```bash
curl -o ~/.claude/CLAUDE.md \
  https://raw.githubusercontent.com/beedev/claude_skills/main/CLAUDE.md
```

Work like that for a week. If it sticks, add tier 2.

### Tier 2 — clone + symlink skills

```bash
git clone https://github.com/beedev/claude_skills ~/claude_skills

# Link the skills you want
ln -sf ~/claude_skills/commands/orchestrate.md       ~/.claude/commands/
ln -sf ~/claude_skills/commands/orchestrate          ~/.claude/commands/orchestrate
ln -sf ~/claude_skills/commands/migrate.md           ~/.claude/commands/
ln -sf ~/claude_skills/commands/migrate              ~/.claude/commands/migrate
ln -sf ~/claude_skills/commands/chub.md              ~/.claude/commands/
ln -sf ~/claude_skills/commands/codex-review.md      ~/.claude/commands/
ln -sf ~/claude_skills/commands/mcp                  ~/.claude/commands/mcp
ln -sf ~/claude_skills/commands/reverse-engineer.md  ~/.claude/commands/
ln -sf ~/claude_skills/commands/telegram-dispatch.md ~/.claude/commands/

# Update later:
cd ~/claude_skills && git pull
```

### Tier 3 — the whole environment, one command

Persona, skills, agents, and a `settings.json` written for *this* machine.
Full explanation: **[SETUP.md](SETUP.md)**.

```bash
~/claude_skills/bin/claude-env-import.sh --dry-run   # preview
~/claude_skills/bin/claude-env-import.sh             # do it
```

It backs up anything it replaces, symlinks skills on macOS/Linux (copies on
Windows), resolves the node and python paths from the machine it runs on, and
prints the few steps it deliberately leaves to you — MCP servers, provenance,
and restarting Claude Code.

Going the other way, after you change something live:

```bash
~/claude_skills/bin/claude-env-export.sh             # refresh this repo
```

The five shell hooks this tier used to install were removed on 2026-09-06 —
see the closing section of SETUP.md for why. Their intent lives in `RULES.md`
and `PORTRAIT.md`, which need no installation.

## Dependencies

Some skills use external CLI tools:

```bash
# chub — fetches live API docs (used by /orchestrate and /migrate before any external API integration)
npm install -g @aisuite/chub
```

For the full dependency matrix (jq, node, MCP servers, optional CodeLoom), see [SETUP.md Prerequisites](SETUP.md#prerequisites).

## Usage

```bash
/orchestrate add OAuth2 login to the API --pr
/orchestrate fix the memory leak in the retriever --dev alice
/orchestrate list
/orchestrate status

/migrate init        # start a migration plan
/migrate run         # execute it
/migrate compare     # accuracy check against source

/chub search openai
/chub get openai/chat --lang js

/codex-review
```

## `/orchestrate` workflow

```
Phase -1 — Project Memory Check → Read .claude/project/manifest.json → resolve task to feature
Phase  0 — Foundation           → Lane detect + intake + baseline capture
Phase  1 — Ultrathink & Plan    → Explore agent + SRC gap validation (≥95%) + approval gate
Phase  2 — Craft                → Implementation agent in isolated worktree
Phase  3 — Prove It Works       → Test engineer agent + RCA fix cycles (max 3)
Phase  4 — Security Scan        → OWASP + secrets scan on the diff
Phase  5 — Leave It Better      → Code reviewer agent + tool docs
Phase  6 — Ship                 → Flip manifest `passes` → final approval → push / PR
Phase  7 — Learn                → Capture rules from corrections; demote stale ones
```

Phase -1 implements the [Two-Agent Initializer Pattern](https://anthropic.com): project memory lives on disk, agents flip booleans only after Phase 3 + Phase 5 both green. See [`commands/orchestrate/manifest.md`](commands/orchestrate/manifest.md).

Non-negotiables: project memory on disk not context, plan approved before code, tests pass before ship, root cause not symptoms, codebase better than you found it.

## License

MIT. Fork it. Improve it. Make it yours.
