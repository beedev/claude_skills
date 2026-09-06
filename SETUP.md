# Setup — carry this Claude environment to another machine

Clone this repo, run one script, restart Claude Code. That's the whole install.

```bash
git clone <this repo> ~/claude_skills
~/claude_skills/bin/claude-env-import.sh
```

Add `--dry-run` first if you want to see what it would touch. Existing files are
backed up to `~/.claude/<name>.bak-<date>` before anything is replaced; nothing
is ever deleted.

---

## What an environment is actually made of

Four kinds of thing live under `~/.claude`, and they have opposite portability
rules. Knowing which is which is the whole design.

| Kind | Examples | Travels? | Why |
|---|---|---|---|
| **Identity** | `CLAUDE.md`, `PORTRAIT.md`, `PRINCIPLES.md`, `RULES.md` | **Yes, verbatim** | Plain text read at session start. No dependencies, no OS assumptions. |
| **Capability** | `commands/`, `skills/`, `agents/` | **Yes** | Also text. Some skills need a tool present (`jq`, `node`). |
| **Wiring** | `settings.json`, `statusline.js` | **As a template** | Full of absolute paths that are true on exactly one machine. |
| **Data** | transcripts, `history.jsonl`, `provenance.db` | **No** | History, not environment. 600 MB+ and meaningless elsewhere. |

The identity layer is the one that matters most and it is the easiest to move.
If you do nothing else, copy the four markdown files.

## Why `settings.json` is a template and not a copy

The live file on any machine contains values that are true only there:

- the statusline command pins an exact Homebrew node build
  (`/opt/homebrew/Cellar/node/24.8.0/bin/node`) — that breaks on another
  machine *and* on the same machine after `brew upgrade node`;
- the provenance hooks name an absolute CPython
  (`/Library/Frameworks/.../3.11/bin/python3`) — wrong on Linux, wrong on Windows;
- `statusline.js` is referenced under a hard-coded home directory.

So `harness/settings.template.json` holds `{{PYTHON}}`, `{{NODE}}` and `{{HOME}}`
instead, and the import script asks the machine it is running on — `sys.executable`
for python, `command -v node` for node. If node is missing it drops the
`statusLine` block entirely rather than leaving a broken command behind.

Two keys are stripped from the template on purpose:

- **`autoMode`** — describes one machine's trusted repo and its paths.
- **`mcpServers`** — per machine, and can carry credentials (one entry here has
  a database URL with a password in it).

## Skills: symlink on macOS and Linux, copy on Windows

`~/.claude/commands` points at `commands/` in this repo.

- **macOS / Linux** — a symlink, so editing a skill in the repo takes effect
  immediately and `git pull` updates your skills with no reinstall.
- **Windows** — a copy, because symlinks there need Developer Mode or an
  elevated shell. The trade-off is that after `git pull` you must re-run
  `bin/claude-env-import.sh` to refresh the copy.

The script decides from `uname -s`; you don't pass a flag.

> The Windows branch is written but **has not been run on a real Windows
> machine**. Expect to debug it the first time.

## Keeping the repo honest

An environment repo rots the moment you change something live and forget to
capture it. Before this script existed, `PORTRAIT.md` — the file loaded in
every session of every project — existed on exactly one machine, with no
backup, and the repo's `CLAUDE.md` was 3.4 KB behind the real one.

So after any change to your persona, skills, or agents:

```bash
~/claude_skills/bin/claude-env-export.sh          # or --dry-run to preview
git -C ~/claude_skills status --short
```

Export copies the live pieces back in and rebuilds the settings template with
the machine-specific values re-templated. It never commits — you read the diff
and decide.

## What the script will not do for you

Printed at the end of every run, and deliberately not automated:

1. **MCP servers** — per machine, and they can carry credentials:
   `claude mcp add <name> -- <command>`, then `claude mcp list` to check.
2. **Prompt/commit provenance** (optional):
   `pip install -U simple-ai-provenance && provenance-setup`
   (`py -m pip install …` and `py -m simple_provenance_tracker.install` on
   Windows). Close Claude Code first — the installer writes `settings.json`.
3. **Restart Claude Code.** Hook wiring and `CLAUDE.md` are read at session start,
   so nothing you just installed applies to an already-open session.

## Prerequisites

| Tool | Why | Notes |
|---|---|---|
| Claude Code CLI | the host | |
| git ≥ 2.30 | this repo | |
| python3 | import script, provenance hooks | **required** — the script exits without it |
| node 18+ | statusline, some MCP servers | optional; statusline is dropped if absent |
| jq | a few skills parse JSON in bash | optional |

## Verify

```bash
claude --version
ls ~/.claude/commands/ | head          # skills present
head -3 ~/.claude/PORTRAIT.md          # persona present
python3 -c "import json;json.load(open('$HOME/.claude/settings.json'))" && echo "settings.json valid"
```

Then open Claude Code. The `⛔ BHARATH PERSONA` banner on the first line means
the `SessionStart` hook is wired and the environment is live.

## A note on the hooks that used to be here

Earlier versions of this repo shipped five shell hooks under `hooks/orchestrator/`
— lane detection, a pre-commit test warning, and a `Stop` guard that could refuse
to let a turn finish. They were removed on 2026-09-06. The `Stop` guard's
"maximum 2 blocks per session" cap deleted its own counter file when it tripped,
so it blocked two turns in every three, indefinitely; it was disabled with a
global kill switch in March and never repaired. The lane detector could only
inject a sentence naming a lane — it could not invoke a skill — and it
misclassified questions as bug reports. Their intent now lives where it always
worked: as text in `RULES.md` and `PORTRAIT.md`.

The practical consequence for portability is a good one — this environment is
now almost entirely text. There are no shell hooks to install or debug on a new
machine.
