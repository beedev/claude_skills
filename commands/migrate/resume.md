# /migrate resume — Checkpoint Recovery + Phase Dispatch

## Checkpoint Resume (preferred — zero questions)

1. `Glob: migration-output/*/CHECKPOINT.md`
2. If one found: Read → extract plan_id, project_id, active MVP, Resume Instruction
3. If multiple: `AskUserQuestion` — pick which migration
4. Validate against DB: `codeloom_list_mvps(plan_id)` → cross-check statuses
5. Read SYMBOLS.md + active MVP's SPEC.md
6. Follow Resume Instruction — dispatch to correct phase:
   - `current_phase: transform` → invoke `/migrate run`
   - `current_phase: compare` → invoke `/migrate compare`
   - `current_phase: complete` → show status, suggest next action

## Fallback (no checkpoint)

1. `codeloom_list_projects` → display, ask to select
2. `codeloom_get_project_intel` → show plans with status
3. If >1 plan: `AskUserQuestion` — pick by number
4. `codeloom_list_mvps(plan_id)` → show MVP table
5. Dispatch to `/migrate run` for all pending MVPs
