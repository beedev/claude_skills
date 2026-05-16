#!/bin/bash
# Session start hook — resume detection + context injection
# Checks for ORCHESTRATOR_CONTEXT.md and injects checkpoint data
# ZERO RISK: exit 0 always, never blocks
set -o pipefail
trap 'exit 0' ERR TERM

# Read JSON from stdin
INPUT=$(cat)
CWD=$(echo "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)

[ -z "$CWD" ] && exit 0

# Check for orchestrator checkpoint in working directory
CONTEXT_FILE=""
if [ -f "$CWD/ORCHESTRATOR_CONTEXT.md" ]; then
  CONTEXT_FILE="$CWD/ORCHESTRATOR_CONTEXT.md"
fi

# Also check migration checkpoint
MIGRATION_CHECKPOINT=""
for f in "$CWD"/migration-output/*/CHECKPOINT.md; do
  [ -f "$f" ] && MIGRATION_CHECKPOINT="$f" && break
done

# Check for task brief
TASK_BRIEF=""
if [ -f "$CWD/TASK_BRIEF.md" ]; then
  TASK_BRIEF="$CWD/TASK_BRIEF.md"
fi

# No checkpoints found — nothing to inject
[ -z "$CONTEXT_FILE" ] && [ -z "$MIGRATION_CHECKPOINT" ] && [ -z "$TASK_BRIEF" ] && exit 0

# --- Build context injection ---
OUTPUT=""

if [ -n "$CONTEXT_FILE" ]; then
  # Extract key fields from ORCHESTRATOR_CONTEXT.md (keep it concise)
  TASK=$(grep -A1 '## Task' "$CONTEXT_FILE" 2>/dev/null | tail -1 | sed 's/^- //')
  PHASE=$(grep -A1 '## Progress' "$CONTEXT_FILE" 2>/dev/null | tail -1 | sed 's/^- //')
  RESUME=$(grep -A1 '## Resume Instruction' "$CONTEXT_FILE" 2>/dev/null | tail -1)
  BLOCKERS=$(grep -A1 '## Blockers' "$CONTEXT_FILE" 2>/dev/null | tail -1)

  OUTPUT="Prior orchestration found (ORCHESTRATOR_CONTEXT.md)."
  [ -n "$TASK" ] && OUTPUT="$OUTPUT Task: $TASK."
  [ -n "$PHASE" ] && OUTPUT="$OUTPUT Progress: $PHASE."
  [ -n "$RESUME" ] && [ "$RESUME" != "(none)" ] && OUTPUT="$OUTPUT Resume: $RESUME"
  [ -n "$BLOCKERS" ] && [ "$BLOCKERS" != "(none)" ] && OUTPUT="$OUTPUT BLOCKERS: $BLOCKERS"
fi

if [ -n "$MIGRATION_CHECKPOINT" ]; then
  MVP=$(grep 'name:' "$MIGRATION_CHECKPOINT" 2>/dev/null | head -3 | tail -1 | sed 's/.*name: //')
  OUTPUT="${OUTPUT:+$OUTPUT | }Migration checkpoint found: $MIGRATION_CHECKPOINT. Active MVP: $MVP. Use /migrate resume to continue."
fi

if [ -n "$TASK_BRIEF" ]; then
  OUTPUT="${OUTPUT:+$OUTPUT | }TASK_BRIEF.md exists — prior lane intake context available."
fi

echo "$OUTPUT"
exit 0
