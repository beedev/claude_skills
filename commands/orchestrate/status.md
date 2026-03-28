# /orchestrate status — Orchestration Status Display

Show current orchestration state: active phase, lane, tool stack, and checkpoint.

## Steps

1. `TodoRead` — show current phase progress
2. Check for `ORCHESTRATOR_CONTEXT.md` in working directory:
   - If found: Read and display checkpoint status
   - If not found: "No active orchestration in this directory"
3. Show git branch info:
   ```bash
   git branch --show-current
   git branch -a --list '*/orchestrator/*' --format='%(refname:short)  %(committerdate:relative)' 2>/dev/null
   ```

## Display Format

```
Orchestration Status
====================

Active Task:  <description or "none">
Lane:         <lane (confidence)>
Phase:        <current_phase> / 7
Tool Stack:   <TOOL_STACK>
Branch:       <branch>
Base:         <base>

Baseline:
  Lint:       <pass/fail (N errors)>
  Typecheck:  <pass/fail>
  Tests:      <N passed, M failed>

Progress:
  [x] Phase 0 — Foundation
  [x] Phase 1 — Plan
  [ ] Phase 2 — Craft        <-- current
  [ ] Phase 3 — Test
  [ ] Phase 4 — Security
  [ ] Phase 5 — Review
  [ ] Phase 6 — Ship
  [ ] Phase 7 — Learn

Next Action:  <from ORCHESTRATOR_CONTEXT.md>
Blockers:     <from ORCHESTRATOR_CONTEXT.md or "none">
```

If no active orchestration but orchestrator branches exist remotely, list them with:
```
Recent orchestration branches:
  origin/orchestrator/bharath/fix-auth-20260327  3 hours ago
  origin/orchestrator/bharath/add-search-20260325  2 days ago
```
