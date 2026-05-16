#!/bin/bash
# Track test executions — fires on PostToolUse for Bash
# Writes a marker file when tests are detected in Bash commands
# ZERO RISK: exit 0 always, async fire-and-forget
set -o pipefail
trap 'exit 0' ERR TERM

# Kill switch
[ -f "$HOME/.claude/hooks/.disabled" ] && exit 0

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)

[ "$TOOL_NAME" != "Bash" ] && exit 0

COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)

[ -z "$COMMAND" ] && exit 0
[ -z "$SESSION_ID" ] && exit 0

# Detect test commands across stacks
if echo "$COMMAND" | grep -qiE '(npm test|npx jest|npx vitest|pytest|python.*-m.*test|go test|gradle.*test|mvn.*test|dotnet test|cargo test|rspec|bundle exec.*test|npx tsc --noEmit|npm run lint|npx eslint|ruff check|flake8|pylint)'; then
  # Write marker with timestamp
  echo "$(date '+%Y-%m-%d %H:%M:%S') | $COMMAND" > "/tmp/claude-tests-verified-${SESSION_ID}"
fi

exit 0
