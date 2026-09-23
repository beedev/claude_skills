# Bharath's working environment in Codex

This ports the personal instructions, command workflows, roles, and lifecycle hooks from this
repository to Codex. The original Claude environment remains usable. Requires Python 3.11+,
Codex, and Git. The installer was verified on macOS with Codex CLI 0.153.2; native Windows
installation has not been validated. Bash launchers work on macOS/Linux; use Python directly
where Bash is unavailable, but review hook command quoting for that host.

## Install on another machine

Clone this repository, sign into Codex, then run from the clone:

```bash
bash bin/codex-env-import.sh --dry-run
bash bin/codex-env-import.sh
python3 codex/port.py doctor
```

Restart Codex. Open `/hooks` in Codex CLI to review and trust the four installed definitions.
Codex stores trust for the exact definition, so changing its command requires another review.
This installer never writes hook trust or bypasses it. A current session does not automatically
reload global AGENTS.md or acquire newly configured MCP servers.

For an existing incomplete skill installation, the dry run names conflicts. Once reviewed,
`--replace-skill migrate` explicitly authorizes replacement of that skill's conflicting files.
The installer backs up overwritten files and preserves unrelated files and settings. It does
not delete obsolete skill files automatically. It does not commit or push.

## What gets installed

| Source | Codex destination |
|---|---|
| Adapted personal working agreements | `~/.codex/AGENTS.md`, inside a marked block |
| Adapted portrait and host conventions | `~/.codex/bharath/` |
| 14 command workflows with phase/lane references | `~/.agents/skills/<name>/` |
| OfficeCLI and Boomi standards check | Their matching personal skill folders |
| Boomi Companion dependency snapshot | `~/.agents/skills/boomi-integration/` |
| Three custom reviewer/engineering role documents | `~/.codex/bharath/agents/` |
| Four adapted lifecycle hooks | `~/.codex/hooks.json` + `~/.codex/bharath/hooks.py` |

The roles are instructions supplied to available Codex subagents, not fictitious Claude agent
types registered in Codex. Project instructions still named CLAUDE.md are supported using a
fallback filename when no prior fallback policy exists, plus explicit guidance in AGENTS.md.
Existing AGENTS.md overrides continue to take precedence. Existing `.claude/project/` manifests
stay in place as shared workflow data.

Use these in Codex CLI/IDE prompts (select skills through the app's skill picker where needed):

```text
$migrate status
$migrate resume
$migrate run --mvp "Foundation"
$orchestrate add a customer lookup endpoint
$brd
$spec
$build
$enhance
$test status
$wm2b-convert analyse
$reverse-engineer status
$chub search spring
$codex-review --base main
$mcp-build
$mcp-setup my-server --path ./mcp-servers/my-server
```

These are skill mentions, not shell commands. Native Claude slash commands aren't registered
in Codex. The instructions recognize old slash-command intent when it arrives as prompt text.

## Hooks and dependencies

| Event | Adaptation |
|---|---|
| SessionStart | Remind Codex to load working agreements, portrait, lessons, and checkpoints |
| UserPromptSubmit | Forward the direct prompt field to the installed provenance tracker |
| PostToolUse | Extract every file path from Codex patches, including moves, and record cross-repo attribution |
| PreCompact | Update a session-specific counter and Git snapshot in one sequential handler |

Compaction snapshots live under `~/.codex/bharath/state/`, separated by project and session.
They include Git status, not a generated summary of task decisions. The workflow still maintains
CHECKPOINT.md, SYMBOLS.md, and SPEC.md. The old “fifth compaction” label had no implemented
analysis trigger; this port does not claim to implement one.

Provenance requires the existing `simple-ai-provenance` Python package in the interpreter used
for installation. The adapter intentionally reuses its database at
`~/.claude/provenance/provenance.db`, so the existing provenance MCP sees both hosts' records.
Claude itself is not required to use that data directory. The adapter does not interpret Codex
transcripts as Claude transcripts. Tracking covers direct prompts and patch/file-edit events;
it does not claim complete attribution for arbitrary shell or hosted-tool mutations. The upstream
tracker may silently ignore some database failures; direct fixture tests verify the normal path.

On a clean machine, install the package with that Python if provenance is wanted. Do not run its
Claude settings installer to configure Codex; this port already supplies the Codex hook wiring.
`doctor` reports missing tools without installing or executing them.

### MCP connections

MCP servers and secrets are machine configuration, not portable repository content. To reuse
existing global Claude MCP definitions on the same machine, explicitly request the local import:

```bash
bash bin/codex-env-import.sh --import-mcp-from-claude "$HOME/.claude.json" --dry-run
bash bin/codex-env-import.sh --import-mcp-from-claude "$HOME/.claude.json"
```

Only top-level `mcpServers` are imported, preserving existing conflicting Codex definitions by
stopping rather than overwriting. Nested project servers and plugin-managed servers aren't
globalized. STDIO command/args/env and HTTP URL/headers are converted to TOML. OAuth sessions
aren't copied: authenticate through Codex if a server requires it. Credentials remain local in
the user configuration and its private backups; they are never exported into this repository.

On a new machine without Claude configuration, use `$mcp-setup` to connect CodeLoom, provenance,
and any other required servers. Boomi credentials still come from the target project's `.env`.
The bundled Boomi dependency is a local snapshot of Boomi Companion bc-integration 1.0.0,
including the user's installed modifications; scripts and references are preserved. It is not
the complete Claude plugin or its plugin-management features. Additional Claude marketplace
plugins (LSP, frontend design, Telegram channels, etc.) are not automatically converted.

`$telegram-dispatch` ports the Codex worker procedure, but requires a separately connected,
authenticated Telegram receive/reply transport. Installing this skill does not start a bot or
send messages. Workers retain the configured Codex sandbox and permission controls.

## Keeping both hosts up to date

Claude commands remain the shared source. Edit those for shared domain changes. Rebuild a
reviewable Codex snapshot and reinstall:

```bash
bash bin/codex-env-build.sh
bash bin/codex-env-import.sh --dry-run
bash bin/codex-env-import.sh
```

Codex-specific adaptations live in `codex/AGENTS.md`, `codex/COMPATIBILITY.md`, and
`codex/overrides/`. If a live skill learned new rules or you changed your personal agreements,
export them before reinstalling:

```bash
bash bin/codex-env-export.sh --dry-run
bash bin/codex-env-export.sh
```

Export saves changed portable files into `codex/local-overrides/`, which the builder applies
after conversion. Review these changes: an override replaces that entire generated file, so
future changes to the matching Claude source require reconciliation. Export never copies
MCP wiring, secrets, hook trust, transcripts, provenance databases, or unrelated AGENTS.md text.

The installer detects edits to owned skill files and the managed AGENTS.md block and refuses
to overwrite them silently. Text outside the block is preserved. Backups and a rollback receipt
are written to `~/.codex/bharath/backups/<timestamp>/` only when content changes.

```bash
python3 codex/port.py rollback --receipt /path/to/receipt.json --dry-run
python3 codex/port.py rollback --receipt /path/to/receipt.json
```

Rollback refuses to overwrite files changed after installation. It restores originals and removes
newly installed files recorded by that receipt. Empty directories and backup receipts remain.

## Verification and known limits

Run `python3 -m unittest discover -s codex -p test_port.py -v`. Tests use temporary homes, Git
repositories, and a temporary provenance database; they don't alter live history or credentials.
Skill frontmatter and references were checked with Codex's skill validator. Tests cover repeat
installation, preservation of existing configuration/hooks, conflict detection, export, rollback,
prompt recording, patch attribution across repositories, and compaction session separation.

On 2026-09-07, the configured CodeLoom endpoint returned HTTP 502. Connection wiring can be
installed, but end-to-end migration execution is unverified until that service becomes available.
No source code migration, Boomi deployment, Telegram message, commit, or push was performed
as part of port validation.

Official references: [Skills](https://learn.chatgpt.com/docs/build-skills),
[AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
[Hooks](https://learn.chatgpt.com/docs/hooks), and
[MCP](https://learn.chatgpt.com/docs/extend/mcp).
