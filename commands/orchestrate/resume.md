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
   - `current_phase: foundation` → Re-run foundation (may have been interrupted)
   - `current_phase: execute` → Continue from `last_completed` step
   - `current_phase: validate` → Run validation
   - `current_phase: report` → Generate report
   - `current_phase: deploy` → Run deploy phase

## Output

```
Resuming: <task>
Lane:     <lane>
Phase:    <current_phase>
Branch:   <branch>
Next:     <next_action from checkpoint>
```

Then dispatch to the correct phase of `/orchestrate`.
