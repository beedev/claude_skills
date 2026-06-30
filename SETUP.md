# Setup — Replicate the Bharath Harness

A step-by-step guide to standing up the full setup on a new machine: persona, skills, hooks, settings, MCP, project memory. End state matches the working environment this repo was built in.

For the quick install path (persona only), see the [Install section in README.md](README.md#install). This document is the **detailed** path that mirrors the full working setup.

---

## What you're setting up

Four layers stack to produce the working environment. They are independent — install bottom-up, verify after each.

```
┌─────────────────────────────────────────────────────────────────┐
│  Layer 4: Project memory (per repo)                             │
│  .claude/project/{manifest.json, bootstrap.sh, progress.log}    │
│  Created by: /orchestrate init                                  │
├─────────────────────────────────────────────────────────────────┤
│  Layer 3: Harness (hooks + settings + MCP)                      │
│  ~/.claude/hooks/orchestrator/*.sh                              │
│  ~/.claude/settings.json (hook wiring, plugins, statusLine)     │
│  ~/.claude.json (MCP server registrations — managed by         │
│   `claude mcp add` / `claude mcp list`)                         │
├─────────────────────────────────────────────────────────────────┤
│  Layer 2: Skills + persona (this repo)                          │
│  ~/.claude/CLAUDE.md  (persona)                                 │
│  ~/.claude/commands/  (skills — symlinks into this repo)        │
├─────────────────────────────────────────────────────────────────┤
│  Layer 1: Foundation                                            │
│  Claude Code CLI + SuperClaude framework (optional)             │
└─────────────────────────────────────────────────────────────────┘
```

You can stop at any layer. Layer 2 alone gives you ~80% of the value. Add layers as you trust them.

---

## Prerequisites

| Tool | Why | Install |
|---|---|---|
| Claude Code CLI | The host | https://docs.anthropic.com/claude/docs/claude-code |
| Git ≥ 2.30 | Skills + repo cloning | usually preinstalled |
| `jq` | Hooks parse stdin JSON; orchestrate manifest ops | `brew install jq` / `apt install jq` |
| Bash 4+ | All hooks are bash | macOS default 3.2 works for these scripts; bash 4 not required |
| Node 18+ | Optional — for `chub` CLI and some MCP servers | `brew install node` |

Verify before continuing:

```bash
claude --version
git --version
jq --version
```

---

## Step 1 — Install SuperClaude framework (optional but recommended)

The global `~/.claude/CLAUDE.md` references seven framework files (`COMMANDS.md`, `FLAGS.md`, `PRINCIPLES.md`, `RULES.md`, `MCP.md`, `PERSONAS.md`, `MODES.md`). These come from [SuperClaude](https://github.com/SuperClaude-Org/SuperClaude_Framework).

Skipping this step: the persona still works, but the `@COMMANDS.md` style references at the bottom of your global `CLAUDE.md` won't resolve. The Bharath core layer is self-contained.

```bash
# Follow SuperClaude install instructions; the framework writes to ~/.claude/
# After install, you should see:
ls ~/.claude/COMMANDS.md ~/.claude/FLAGS.md ~/.claude/PERSONAS.md
```

---

## Step 2 — Clone claude_skills

```bash
git clone https://github.com/beedev/claude_skills ~/claude_skills
cd ~/claude_skills
```

Everything below assumes this path. Adjust if you cloned elsewhere.

---

## Step 3 — Install the persona

Two persona files exist:

| File | Scope | Purpose |
|---|---|---|
| `CLAUDE.md` (this repo) | Per-project | Tight Bharath persona — drop into any repo root |
| `~/.claude/CLAUDE.md` | Global | Applies to every project. Contains persona + framework `@`-references |

### Per-project (recommended first)

```bash
# In any project you want the persona active:
cp ~/claude_skills/CLAUDE.md /path/to/your/project/CLAUDE.md
```

### Global

```bash
# Symlink the same file globally — same persona everywhere
ln -sf ~/claude_skills/CLAUDE.md ~/.claude/CLAUDE.md
```

If you also installed SuperClaude in Step 1, you'll want to merge — the SuperClaude install writes its own global `CLAUDE.md`. Either:
- Keep SuperClaude's CLAUDE.md and append the Bharath section from this repo's CLAUDE.md, or
- Use this repo's CLAUDE.md and add `@COMMANDS.md`, `@FLAGS.md`, etc. references at the bottom.

---

## Step 4 — Install the skills

Skills live at `~/.claude/commands/`. Symlink from this repo so `git pull` updates them automatically.

```bash
mkdir -p ~/.claude/commands

# Generic skills — work standalone, no extra dependencies
ln -sf ~/claude_skills/commands/orchestrate.md       ~/.claude/commands/
ln -sf ~/claude_skills/commands/orchestrate          ~/.claude/commands/orchestrate
ln -sf ~/claude_skills/commands/chub.md              ~/.claude/commands/
ln -sf ~/claude_skills/commands/codex-review.md      ~/.claude/commands/
ln -sf ~/claude_skills/commands/mcp                  ~/.claude/commands/mcp
ln -sf ~/claude_skills/commands/telegram-dispatch.md ~/.claude/commands/

# CodeLoom-dependent skills — only useful if you have the CodeLoom MCP server
ln -sf ~/claude_skills/commands/migrate.md           ~/.claude/commands/
ln -sf ~/claude_skills/commands/migrate              ~/.claude/commands/migrate
ln -sf ~/claude_skills/commands/reverse-engineer.md  ~/.claude/commands/
```

Verify:

```bash
ls -la ~/.claude/commands/
# Should show symlinks. Open Claude Code; type / — orchestrate, chub, etc. should appear.
```

---

## Step 5 — Install the harness hooks

The orchestrator hooks turn the persona's *rules* into the harness's *enforcement*. Without them, the persona is suggestion; with them, the lane gets detected automatically, tests are tracked, and the stop-guard nudges you to verify before finishing.

### Symlink the hooks directory

```bash
mkdir -p ~/.claude/hooks
ln -sf ~/claude_skills/hooks/orchestrator ~/.claude/hooks/orchestrator

# Make sure the scripts are executable
chmod +x ~/.claude/hooks/orchestrator/*.sh
```

### What each hook does

See [`hooks/orchestrator/README.md`](hooks/orchestrator/README.md) for the full table. Summary:

- `session-start.sh` — detects mid-task checkpoints and offers resume context
- `lane-detect.sh` — classifies your prompt and injects the active gate reminder
- `track-test-run.sh` — silently notes when tests run
- `pre-commit.sh` — warns if you're about to commit without running tests
- `stop-guard.sh` — blocks Claude from stopping if code changed but tests weren't run (max 2 blocks per session)

### Kill switch

If a hook misbehaves, disable everything instantly:

```bash
touch ~/.claude/hooks/.disabled
# fix the hook, then:
rm ~/.claude/hooks/.disabled
```

---

## Step 6 — Wire settings.json

The hooks need to be **registered** in `~/.claude/settings.json` for Claude Code to invoke them. The wiring below is the minimum needed for the harness to work. Add it to (or merge with) your existing `~/.claude/settings.json`.

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/hooks/orchestrator/session-start.sh",
            "timeout": 5
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/hooks/orchestrator/lane-detect.sh",
            "timeout": 3,
            "statusMessage": "Detecting lane..."
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/hooks/orchestrator/pre-commit.sh",
            "timeout": 10
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/hooks/orchestrator/track-test-run.sh",
            "timeout": 3
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/hooks/orchestrator/stop-guard.sh",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

Restart Claude Code after editing settings.json — hooks are loaded at session start.

---

## Step 7 — MCP servers

MCP servers extend Claude with external tools. The harness itself doesn't require any, but several skills depend on them — `/migrate` and `/reverse-engineer` are the most important (they need CodeLoom).

**Important**: register MCP servers via the `claude mcp add` CLI, which writes to `~/.claude.json` (the actual config file). **Editing `~/.claude/mcp.json` by hand has no effect** — that path is read by older Claude Code versions and the proprietary CodeLoom `dev.sh setup-mcp` script, but it is **not** read by current Claude Code. If a tutorial or script tells you to edit `~/.claude/mcp.json`, treat it as outdated.

### CodeLoom (required for `/migrate` and `/reverse-engineer`)

If your team runs a hosted CodeLoom instance with the MCP HTTP transport exposed (FastAPI mounts it at `/mcp` — see `codeloom/api/app.py`), register it at user scope so it works everywhere on this machine:

```bash
claude mcp add --transport http -s user codeloom https://your-codeloom-host.example.com/codeloom/mcp
```

Replace the URL with your team's endpoint. Verify:

```bash
claude mcp list
# Expect:
#   codeloom: https://... (HTTP) - ✓ Connected
```

The MCP becomes available without restarting the daemon for new sessions; existing Claude Code sessions started before the `add` need to be relaunched.

**Multiple-scope warning**: if `claude mcp list` complains that `codeloom` is defined in multiple scopes with different endpoints, you have both a user-scope registration and a project-scope `.mcp.json` somewhere (the CodeLoom repo historically ships one with hard-coded local paths). Either align the endpoints in both, or remove one with `claude mcp remove codeloom -s project` (or `-s user`).

### Other useful servers

```bash
# Context7 — referenced by /orchestrate when external libs are involved
claude mcp add -s user context7 -- npx -y @upstash/context7-mcp

# Atlassian — only if you use Jira/Confluence
claude mcp add -s user atlassian -- npx -y mcp-remote https://mcp.atlassian.com/v1/sse
```

### `/migrate` namespace collision

If your Claude Code install includes the Playwright migration skill (`~/.claude/skills/migrate/SKILL.md` — common, often comes from a plugin or marketplace), `/migrate` will resolve to that skill instead of this repo's CodeLoom command. Symptom: typing `/migrate status` loads the Cypress/Selenium-to-Playwright skill, not CodeLoom.

Free the namespace by renaming the Playwright skill:

```bash
mv ~/.claude/skills/migrate ~/.claude/skills/migrate-to-playwright
# Then edit ~/.claude/skills/migrate-to-playwright/SKILL.md, change:
#   name: "migrate"   →   name: "migrate-to-playwright"
```

After the rename, `/migrate` resolves to the CodeLoom command, and the Playwright skill is still callable via the `Skill` tool with `skill="migrate-to-playwright"`.

### Not redistributable here

- **simple-ai-provenance** — captures session prompts into git commits via `sap-pr`. Set up separately if desired.

---

## Step 8 — Permission allowlist (machine-specific)

`~/.claude/settings.json` and `<repo>/.claude/settings.local.json` hold permission allowlists — which Bash commands and tools auto-approve without prompting. These are **per-machine** and **per-project**; don't copy mine verbatim.

Start with permissive defaults and tighten as you go:

```json
{
  "permissions": {
    "allow": [
      "Bash(git status:*)",
      "Bash(git diff:*)",
      "Bash(git log:*)",
      "Bash(jq:*)",
      "Bash(ls:*)",
      "Bash(grep:*)",
      "Bash(find:*)"
    ],
    "deny": [],
    "defaultMode": "auto"
  }
}
```

For specific tools or scripts, Claude Code will prompt the first time and offer to remember the choice — answer "always" to persist.

---

## Step 9 — Verify

Open Claude Code in any git repo and run this smoke test:

```bash
# 1. Session-start hook fires (you'll see the BHARATH PERSONA banner)
# 2. Type a task prompt:
add a logging utility to this project

# Expected:
# - lane-detect.sh fires → injects "Lane: feature. Module design gate..."
# - Claude reads @orchestrate:lanes:feature
# - You get a module design proposal BEFORE any edits
```

If you don't see the lane banner: hooks aren't wired. Check `~/.claude/settings.json` and `chmod +x` on the hook scripts.

If you see the banner but Claude proceeds without a design gate: persona isn't loaded. Check `~/.claude/CLAUDE.md` exists and contains the Bharath persona content.

---

## Step 10 — Per-project bootstrap (Two-Agent Initializer Pattern)

The new pattern: every project gets a `.claude/project/manifest.json` that survives across sessions. Run once per repo:

```bash
cd /path/to/your/project
# In Claude Code:
/orchestrate init
```

- **Greenfield repo (no code yet)**: you'll be asked 5 questions about the project; the initializer scaffolds the manifest from your answers.
- **Brownfield repo (existing code)**: the scanner extracts features from README, routes, and UI screens. Marks features `passes: true` only where tests already cover them — everything else starts `passes: false`. **Review the manifest before treating it as ground truth.**

After init, every subsequent task you start (`/orchestrate ...` or just natural-language imperative like *"add password reset"*) resolves against the manifest, runs through the lane gates, and flips the bit on completion.

See [`commands/orchestrate/manifest.md`](commands/orchestrate/manifest.md) for the full schema and [`commands/orchestrate.md`](commands/orchestrate.md) Phase -1 for how the manifest is read at session start.

---

## What's deliberately not included

Things in the working setup that you'll need to configure yourself — they aren't portable as-is:

| Item | Why not portable | What to do |
|---|---|---|
| CodeLoom MCP server | Proprietary | Skip — `/migrate` and `/reverse-engineer` won't work without it; everything else does |
| simple-ai-provenance MCP | Separate tool | Install separately if you want `sap-pr` for PR generation with provenance |
| Plugin enable list (`~/.claude/settings.json` `enabledPlugins`) | Machine-specific preferences (~13 plugins) | Enable plugins you want via Claude Code's plugin UI |
| Specific permission allowlist | Project-specific (paths to your scripts) | Build up organically as you work |
| Status line config | Cosmetic | Configure with `/statusline` skill if desired |
| Telegram bot config | Personal Telegram account | Run `/telegram:configure` if you want remote dispatch |
| SuperClaude framework files | Belongs to SuperClaude, not redistributable | Install SuperClaude separately (Step 1) |

---

## Updating

```bash
cd ~/claude_skills
git pull
# All symlinked skills + hooks pick up the change automatically.
# Restart Claude Code to reload hooks if hook scripts changed.
```

---

## Troubleshooting

### Lane detection isn't firing

```bash
# Test the hook manually with sample input
echo '{"prompt":"fix the login bug"}' | ~/.claude/hooks/orchestrator/lane-detect.sh
# Expected: "Lane: bugfix. RCA gate MANDATORY..."
```

If the hook produces output but Claude doesn't act on it: check `~/.claude/settings.json` has the hook registered under `UserPromptSubmit`.

### `stop-guard.sh` is trapping me in a loop

Already capped at 2 blocks per session — should never loop. If it does, kill switch:

```bash
touch ~/.claude/hooks/.disabled
```

Then file an issue describing what triggered the loop.

### Manifest validation fails on Phase -1

```bash
# Check the manifest is valid JSON and matches schema v1:
jq -e '.schema_version == 1 and (.features | type == "array")' .claude/project/manifest.json
```

If invalid: fix manually, or run `/orchestrate init --force` to regenerate (loses `passes` history).

### Symlinks aren't being followed

```bash
# Verify they resolve:
ls -la ~/.claude/commands/orchestrate.md
# Should show: orchestrate.md -> /Users/<you>/claude_skills/commands/orchestrate.md
```

On Windows / WSL, prefer `cp -r` over `ln -sf` — symlinks are flaky across the WSL boundary.

### "I don't want all the gates"

Add to your global `CLAUDE.md`: *"Skip approval gates for tasks I describe with the phrase 'just do it' or 'quick fix'."* Or use the per-skill `--skip-intake` / `--no-manifest` flags.

---

## Optional add-ons

### `chub` — external API reference fetcher

Used by `/orchestrate` and `/migrate` before any external API integration. Pulls authoritative docs (auth headers, request shapes, error codes) so generated code doesn't hallucinate.

```bash
npm install -g @aisuite/chub
chub --version
```

### `codex-review` — second-opinion code review

```bash
# Install Codex CLI from OpenAI's docs, then:
codex --version
# /codex-review will pick it up automatically
```

### `/telegram-dispatch` — remote project dispatch

Configure with `/telegram:configure` after creating a Telegram bot. Useful for kicking off `/orchestrate` runs from your phone.

---

## Mental model recap

If something breaks, work bottom-up:

1. Does Claude Code work? (Layer 1)
2. Does the persona apply? (`cat ~/.claude/CLAUDE.md` — should show Bharath content; Layer 2)
3. Are skills available? (`ls ~/.claude/commands/`; Layer 2)
4. Do hooks fire? (test `lane-detect.sh` manually; Layer 3)
5. Does the project manifest exist? (`ls .claude/project/manifest.json`; Layer 4)

Each layer is independently testable. The whole thing works when every layer answers "yes."
