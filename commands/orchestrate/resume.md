# /orchestrate resume — Checkpoint Recovery + Phase Dispatch

Resume an interrupted orchestration from its checkpoint.

## Steps

1. `Glob: **/ORCHESTRATOR_CONTEXT.md` in working directory
2. If not found: "No active orchestration checkpoint in this directory."
3. If one found: Read → extract all fields (task, lane, phase, progress, tool stack)
4. If multiple found: `AskUserQuestion` — which task to resume?
5. Validate against disk:
   - Does the branch still exist? (`git branch --list <branch>`)
   - Do modified files still exist?
   - Are there uncommitted changes? (`git status --short`)
   - Is git status consistent with checkpoint?
6. Reload lane skill file and TASK_BRIEF.md if present
7. Follow `Resume Instruction` field — dispatch to correct phase:
   - `current_phase: 0-initialize` → Re-run Phase 0 (may have been interrupted)
   - `current_phase: 1-plan` → Run Phase 1 — Ultrathink & Plan
   - `current_phase: 2-craft` → Run Phase 2 — Craft
   - `current_phase: 3-prove` → Run Phase 3 — Prove It Works
   - `current_phase: 4-security` → Run Phase 4 — Security Scan
   - `current_phase: 5-review` → Run Phase 5 — Leave It Better
   - `current_phase: 6-ship` → Run Phase 6 — Ship
   - `current_phase: 7-learn` → Run Phase 7 — Learn

## Output

```
Resuming: <task>
Lane:     <lane>
Phase:    <current_phase>
Branch:   <branch>
Next:     <next_action from checkpoint>
```

Then dispatch to the correct phase of `/orchestrate`.
