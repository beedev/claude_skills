#!/usr/bin/env bash
# Refresh this repo from the live ~/.claude on this machine.
#
# Run it whenever you change your persona, add a skill, or edit an agent. It
# copies the portable pieces in and rebuilds the settings template, stripping
# the values that belong to one machine. It never commits — you review the
# diff and decide.
#
# Usage:  bin/claude-env-export.sh [--dry-run]

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE="$HOME/.claude"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

say()  { printf '  %s\n' "$*"; }
step() { printf '\n%s\n' "$*"; }

[ -d "$LIVE" ] || { echo "No $LIVE on this machine — nothing to export."; exit 1; }

copy() {   # copy <source> <dest-relative-to-repo>
  local src="$1" dst="$REPO/$2"
  [ -e "$src" ] || { say "skip   $2  (not present on this machine)"; return 0; }
  if [ "$DRY" = 1 ]; then
    if diff -rq -x .DS_Store "$src" "$dst" >/dev/null 2>&1; then say "same   $2"; else say "WOULD UPDATE  $2"; fi
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  if [ -d "$src" ]; then rm -rf "$dst"; cp -R "$src" "$dst"; find "$dst" -name .DS_Store -delete
  else cp "$src" "$dst"; fi
  say "ok     $2"
}

step "Persona (loaded every session, every project)"
copy "$LIVE/CLAUDE.md"     "CLAUDE.md"
copy "$LIVE/PORTRAIT.md"   "PORTRAIT.md"
copy "$LIVE/PRINCIPLES.md" "PRINCIPLES.md"
copy "$LIVE/RULES.md"      "RULES.md"

step "Capability"
copy "$LIVE/agents" "agents"
for s in "$LIVE"/skills/*/; do
  [ -d "$s" ] || continue
  copy "$s" "skills/$(basename "$s")"
done
say "note   commands/ is the source of truth and lives here already — not copied back"

step "Harness"
copy "$LIVE/statusline.js" "harness/statusline.js"

TEMPLATE_OUT="$REPO/harness/settings.template.json"
if [ "$DRY" = 1 ]; then
  TEMPLATE_OUT="$(mktemp)"
fi
if false; then :
else
  python3 - "$LIVE/settings.json" "$TEMPLATE_OUT" <<'PY'
import json, sys
live = json.load(open(sys.argv[1]))
for ev in live.get("hooks", {}):
    for block in live["hooks"][ev]:
        for hook in block.get("hooks", []):
            if hook.get("command"):
                hook["command"] = hook["command"].replace(sys.executable, "{{PYTHON}}")
                # any absolute CPython path, not just this interpreter
                import re
                hook["command"] = re.sub(
                    r"(/[^\s\"]*/bin/python3(?:\.\d+)?|/Library/Frameworks/Python\.framework/Versions/[^/]+/bin/python3)",
                    "{{PYTHON}}", hook["command"])
if "command" in live.get("statusLine", {}):
    live["statusLine"]["command"] = '"{{NODE}}" "{{HOME}}/.claude/statusline.js"'
live.pop("autoMode", None)     # describes one machine's trusted repo
live.pop("mcpServers", None)   # per machine; can carry credentials
open(sys.argv[2], "w").write(json.dumps(live, indent=2, ensure_ascii=False) + "\n")
PY
  if [ "$DRY" = 1 ]; then
    if diff -q "$TEMPLATE_OUT" "$REPO/harness/settings.template.json" >/dev/null 2>&1; then
      say "same   harness/settings.template.json"
    else
      say "WOULD UPDATE  harness/settings.template.json"
      diff -u "$REPO/harness/settings.template.json" "$TEMPLATE_OUT" | sed -n '4,14p' | sed 's/^/         /'
    fi
    rm -f "$TEMPLATE_OUT"
  else
    say "ok     harness/settings.template.json"
  fi
fi

step "Deliberately not exported"
say "~/.claude.json         — holds oauthAccount and push keys"
say "projects/, history.jsonl, provenance/  — history, not environment"
say "session-env/, shell-snapshots/, caches  — machine state"

step "Next"
if [ "$DRY" = 1 ]; then
  say "dry run — nothing written"
else
  say "git -C $REPO status --short     # review"
  say "git -C $REPO add -A && git -C $REPO commit"
fi
