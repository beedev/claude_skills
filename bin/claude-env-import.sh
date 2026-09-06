#!/usr/bin/env bash
# Stand this environment up on a new machine.
#
#   git clone <this repo> ~/claude_skills
#   ~/claude_skills/bin/claude-env-import.sh
#
# It installs the persona, links or copies the skills, and writes settings.json
# with this machine's own node and python paths filled in. Anything it cannot
# do safely, it prints at the end instead of guessing.
#
# Existing files are backed up to ~/.claude/<name>.bak-<date> before being
# replaced. Nothing is deleted.
#
# Usage:  bin/claude-env-import.sh [--dry-run]

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE="$HOME/.claude"
STAMP="$(date +%Y%m%d)"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

say()  { printf '  %s\n' "$*"; }
step() { printf '\n%s\n' "$*"; }
run()  { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

# ── Which machine is this? ────────────────────────────────────────────────────
case "$(uname -s)" in
  Darwin)                    OS=macos   ;;
  Linux)                     OS=linux   ;;
  MINGW*|MSYS*|CYGWIN*)      OS=windows ;;
  *)                         OS=unknown ;;
esac

step "Machine"
say "os: $OS   home: $HOME"

# ── Resolve the two paths that differ per machine ─────────────────────────────
PYTHON="$(command -v python3 || command -v python || true)"
NODE="$(command -v node || true)"
[ -n "$PYTHON" ] && PYTHON="$($PYTHON -c 'import sys; print(sys.executable)')"
say "python: ${PYTHON:-NOT FOUND}"
say "node:   ${NODE:-NOT FOUND (statusline will be skipped)}"
[ -n "$PYTHON" ] || { echo "python3 is required — install it and re-run."; exit 1; }

backup() {
  local p="$1"
  [ -e "$p" ] || return 0
  [ -L "$p" ] && { run rm "$p"; return 0; }
  run cp -R "$p" "$p.bak-$STAMP"
  say "backed up $(basename "$p") -> $(basename "$p").bak-$STAMP"
}

run mkdir -p "$LIVE"

# ── Persona ───────────────────────────────────────────────────────────────────
step "Persona"
for f in CLAUDE.md PORTRAIT.md PRINCIPLES.md RULES.md; do
  [ -f "$REPO/$f" ] || { say "skip $f (not in repo)"; continue; }
  backup "$LIVE/$f"
  run cp "$REPO/$f" "$LIVE/$f"
  say "ok   $f"
done

# ── Skills and agents ─────────────────────────────────────────────────────────
# Symlink on macOS and Linux so edits in the repo are live. Copy on Windows,
# where symlinks need Developer Mode or an elevated shell.
step "Skills and agents"
backup "$LIVE/commands"
if [ "$OS" = "windows" ]; then
  run rm -rf "$LIVE/commands"
  run cp -R "$REPO/commands" "$LIVE/commands"
  say "ok   commands/ COPIED (windows — re-run this script after pulling repo changes)"
else
  run ln -sfn "$REPO/commands" "$LIVE/commands"
  say "ok   commands/ symlinked -> $REPO/commands"
fi

for d in agents skills; do
  [ -d "$REPO/$d" ] || continue
  run mkdir -p "$LIVE/$d"
  for item in "$REPO/$d"/*; do
    [ -e "$item" ] || continue
    run cp -R "$item" "$LIVE/$d/"
  done
  say "ok   $d/"
done

# ── settings.json ─────────────────────────────────────────────────────────────
step "settings.json"
TEMPLATE="$REPO/harness/settings.template.json"
if [ ! -f "$TEMPLATE" ]; then
  say "skip — no harness/settings.template.json in repo"
elif [ "$DRY" = 1 ]; then
  say "would write $LIVE/settings.json from the template"
else
  backup "$LIVE/settings.json"
  [ -f "$REPO/harness/statusline.js" ] && cp "$REPO/harness/statusline.js" "$LIVE/statusline.js"
  PYTHON="$PYTHON" NODE="$NODE" HOME_DIR="$HOME" python3 - "$TEMPLATE" "$LIVE/settings.json" <<'PY'
import json, os, sys
text = open(sys.argv[1]).read()
text = (text.replace("{{PYTHON}}", os.environ["PYTHON"])
            .replace("{{NODE}}",   os.environ.get("NODE", ""))
            .replace("{{HOME}}",   os.environ["HOME_DIR"]))
cfg = json.loads(text)                      # fails loudly on a bad template
if not os.environ.get("NODE"):
    cfg.pop("statusLine", None)             # no node -> no statusline
json.dump(cfg, open(sys.argv[2], "w"), indent=2, ensure_ascii=False)
open(sys.argv[2], "a").write("\n")
left = [p for p in ("{{PYTHON}}", "{{NODE}}", "{{HOME}}") if p in open(sys.argv[2]).read()]
print("  ok   settings.json written" + (f"  (UNRESOLVED: {left})" if left else ""))
PY
fi

# ── What this script will not do for you ──────────────────────────────────────
step "Finish by hand"
say "1. MCP servers are per machine and can carry credentials:"
say "     claude mcp add <name> -- <command>          # claude mcp list to check"
say "2. Prompt/commit provenance (optional):"
if [ "$OS" = "windows" ]; then
  say "     py -m pip install -U simple-ai-provenance && py -m simple_provenance_tracker.install"
else
  say "     pip install -U simple-ai-provenance && provenance-setup"
fi
say "     Close Claude Code first — the installer writes ~/.claude/settings.json."
say "3. Restart Claude Code. Hook wiring and CLAUDE.md are read at session start."
say "4. Verify:  claude --version && ls ~/.claude/commands/ | head"

[ "$DRY" = 1 ] && step "dry run — nothing was written"
exit 0
