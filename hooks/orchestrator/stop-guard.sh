#!/bin/bash
# Stop guard — fires when Claude finishes responding
# Blocks stop if files were modified but tests not run
# HIGH RISK: can trap Claude in loop. Safety: max 2 blocks, kill switch, default allow.
set -o pipefail
trap 'exit 0' ERR TERM

# Kill switch — instant disable
[ -f "$HOME/.claude/hooks/.disabled" ] && exit 0

INPUT=$(cat)
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
CWD=$(echo "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)

[ -z "$SESSION_ID" ] && exit 0
[ -z "$CWD" ] && exit 0

# --- ESCAPE HATCH: Max 2 blocks per session ---
BLOCK_FILE="/tmp/claude-stop-blocks-${SESSION_ID}"
BLOCK_COUNT=$(cat "$BLOCK_FILE" 2>/dev/null || echo 0)

if [ "$BLOCK_COUNT" -ge 2 ]; then
  # Already blocked twice — ALWAYS allow from here on
  rm -f "$BLOCK_FILE"
  exit 0
fi

# --- Check if there's actual work to verify ---

# Are we in a git repo?
cd "$CWD" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree > /dev/null 2>&1 || exit 0

# Were files modified? (unstaged + staged changes)
MODIFIED=$(git diff --name-only 2>/dev/null; git diff --cached --name-only 2>/dev/null)
[ -z "$MODIFIED" ] && exit 0

# Filter: only care about code files, not docs/config
CODE_CHANGES=$(echo "$MODIFIED" | grep -vE '\.(md|txt|json|yaml|yml|toml|cfg|ini|env|lock)$' | grep -vE '(README|LICENSE|CHANGELOG|\.claude/|context/)' | head -1)
[ -z "$CODE_CHANGES" ] && exit 0

# --- Were tests run this session? ---
MARKER="/tmp/claude-tests-verified-${SESSION_ID}"

if [ -f "$MARKER" ]; then
  # Tests were run — allow stop
  exit 0
fi

# --- Block: code modified, tests not run ---
echo $((BLOCK_COUNT + 1)) > "$BLOCK_FILE"

echo "Code files were modified but tests haven't been run this session. Run the project's test suite to verify no regressions before completing. Modified: $(echo "$CODE_CHANGES" | head -3 | tr '\n' ', ')" >&2
exit 2
