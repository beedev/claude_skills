#!/bin/bash
# Lane detection hook — fires on every UserPromptSubmit
# Injects lane-specific Bharath gates into Claude's context
# ZERO RISK: exit 0 always, never blocks
set -o pipefail
trap 'exit 0' ERR TERM

# Read JSON from stdin
INPUT=$(cat)
PROMPT=$(echo "$INPUT" | jq -r '.prompt // empty' 2>/dev/null)

# Skip empty or short prompts (greetings, acknowledgments)
[ -z "$PROMPT" ] && exit 0
[ ${#PROMPT} -lt 12 ] && exit 0

# Skip obvious questions/explanations (not tasks)
if echo "$PROMPT" | grep -qiE '^(what |how |why |explain |show |list |where |can you |tell me|describe )'; then
  exit 0
fi

# Skip if this is a skill invocation (skills handle their own lanes)
if echo "$PROMPT" | grep -qiE '^/'; then
  exit 0
fi

# --- Lane Detection ---
LANES=""
PRIMARY=""
CONFIDENCE=""

# Bugfix lane
if echo "$PROMPT" | grep -qiE '\b(fix|bug|broken|error|failing|regression|crash|wrong|doesn.t work)\b'; then
  LANES="bugfix"
  PRIMARY="bugfix"
  CONFIDENCE="high"
fi

# Feature lane
if echo "$PROMPT" | grep -qiE '\b(add|implement|build|create|new endpoint|integrate|support)\b'; then
  if [ -z "$PRIMARY" ]; then
    PRIMARY="feature"
    CONFIDENCE="high"
  fi
  LANES="${LANES:+$LANES+}feature"
fi

# Refactor lane
if echo "$PROMPT" | grep -qiE '\b(refactor|restructure|clean.?up|extract|consolidate|simplify|rename)\b'; then
  if [ -z "$PRIMARY" ]; then
    PRIMARY="refactor"
    CONFIDENCE="high"
  fi
  LANES="${LANES:+$LANES+}refactor"
fi

# Performance lane
if echo "$PROMPT" | grep -qiE '\b(slow|optimize|bottleneck|latency|memory|profile|speed.?up|perf)\b'; then
  if [ -z "$PRIMARY" ]; then
    PRIMARY="performance"
    CONFIDENCE="high"
  fi
  LANES="${LANES:+$LANES+}performance"
fi

# Security lane
if echo "$PROMPT" | grep -qiE '\b(vulnerab|CVE|audit|harden|OWASP|security|XSS|injection|CSRF|encrypt)\b'; then
  if [ -z "$PRIMARY" ]; then
    PRIMARY="security"
    CONFIDENCE="high"
  fi
  LANES="${LANES:+$LANES+}security"
fi

# Greenfield lane
if echo "$PROMPT" | grep -qiE '\b(new project|scaffold|bootstrap|from scratch|init|start fresh)\b'; then
  if [ -z "$PRIMARY" ]; then
    PRIMARY="greenfield"
    CONFIDENCE="high"
  fi
  LANES="${LANES:+$LANES+}greenfield"
fi

# No lane detected — no injection
[ -z "$PRIMARY" ] && exit 0

# --- Build context injection ---
GATE=""
case "$PRIMARY" in
  bugfix)
    GATE="RCA gate MANDATORY — present Root Cause Analysis before editing. Read @orchestrate:lanes:bugfix."
    ;;
  feature)
    GATE="Module design gate for new modules. Read @orchestrate:lanes:feature."
    ;;
  greenfield)
    GATE="Architecture gate — design approval before writing ANY code. Read @orchestrate:lanes:greenfield."
    ;;
  refactor)
    GATE="Behavior preservation required — prove tests still pass. Read @orchestrate:lanes:refactor."
    ;;
  performance)
    GATE="Profile-first gate — measure before optimizing. Read @orchestrate:lanes:performance."
    ;;
  security)
    GATE="Threat assessment gate — analyze before remediating. Read @orchestrate:lanes:security."
    ;;
esac

# Inject context (stdout is added to Claude's context)
echo "Lane: ${PRIMARY}${LANES:+ (all: $LANES)}. $GATE Check @orchestrate:rules for learned rules."
exit 0
