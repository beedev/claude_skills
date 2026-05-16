#!/bin/bash
# Pre-commit validation hook — fires on PreToolUse for Bash
# Blocks git commit if lint/tests haven't been verified
# MEDIUM RISK: can block commits. Safety: timeout 10s, default allow on any error.
set -o pipefail
trap 'exit 0' ERR TERM

# Kill switch — instant disable
[ -f "$HOME/.claude/hooks/.disabled" ] && exit 0

# Read JSON from stdin
INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)
COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)

# Only care about Bash tool
[ "$TOOL_NAME" != "Bash" ] && exit 0

# Only care about git commit commands (not git add, git status, etc.)
echo "$COMMAND" | grep -qE '\bgit\s+commit\b' || exit 0

# Don't block amend or merge commits
echo "$COMMAND" | grep -qE '\-\-amend|\-\-no-edit|merge' && exit 0

CWD=$(echo "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)
[ -z "$CWD" ] && exit 0

# Check if tests were run this session (marker file from track-test-run.sh)
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
MARKER="/tmp/claude-tests-verified-${SESSION_ID}"

if [ -f "$MARKER" ]; then
  # Tests were run this session — allow commit
  exit 0
fi

# Check if there are actually changes to worry about
cd "$CWD" 2>/dev/null || exit 0
STAGED=$(git diff --cached --name-only 2>/dev/null | wc -l | tr -d ' ')
[ "$STAGED" -eq 0 ] && exit 0

# Tests NOT verified — inject warning (context, not block)
# Using additionalContext so Claude sees it but can still commit if appropriate
cat << 'WARN'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"WARNING: Committing without running tests this session. Consider running the project test suite first to verify no regressions. If this is a documentation-only or config-only change, you may proceed."}}
WARN
exit 0
