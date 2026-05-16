# Orchestrator Hooks

Bash hooks that wire the Bharath / `/orchestrate` discipline into Claude Code itself. Each hook is **defensive** — exits 0 on error, has a kill switch, and prefers warning over blocking.

## What's here

| Hook | Claude event | What it does | Risk |
|---|---|---|---|
| `session-start.sh` | `SessionStart` | Detects `ORCHESTRATOR_CONTEXT.md` / migration checkpoints / `TASK_BRIEF.md` in cwd. Injects a one-line resume hint. | Zero — context injection only. |
| `lane-detect.sh` | `UserPromptSubmit` | Classifies the prompt against lane keywords. Injects the active lane + gate reminder (RCA / module design / etc.). Skips read-only verbs and slash commands. | Zero — context injection only. |
| `track-test-run.sh` | `PostToolUse` (Bash) | Watches for `npm test`, `pytest`, `cargo test`, `mvn test`, etc. Writes a per-session marker when tests run. | Zero — async fire-and-forget. |
| `pre-commit.sh` | `PreToolUse` (Bash) | If the user is about to `git commit` and `track-test-run.sh` hasn't seen a test run this session, injects a warning. Does **not** block — Claude can still proceed. | Low — warning only. |
| `stop-guard.sh` | `Stop` | If code files were modified but no tests ran this session, blocks Claude from stopping (forces test run). Max 2 blocks per session, then permanently allows. | Medium — can extend response. Has hard escape hatch. |

## Kill switch

Disable all hooks instantly:

```bash
touch ~/.claude/hooks/.disabled
```

Every hook checks this file first and exits if present. Useful when a hook misbehaves and you need to keep working.

Re-enable:

```bash
rm ~/.claude/hooks/.disabled
```

## Wiring

The hooks are referenced from `~/.claude/settings.json` under the `"hooks"` key. See `SETUP.md` in the repo root for the exact template.

## Design principles

- **Default allow** — every hook can fail silently. None block on error.
- **Bounded effect** — `stop-guard.sh` caps itself at 2 blocks per session.
- **Per-session state** — marker files are namespaced by `session_id` and live in `/tmp` (auto-cleaned).
- **Read-only on the codebase** — hooks never write to source files. They only inject context or warnings.

## Modifying hooks

If you change a hook, restart Claude Code (or open a new session) — the wiring is loaded at session start. Test with the kill switch first to verify the old behavior was hook-driven.
