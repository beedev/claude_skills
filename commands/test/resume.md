# /test resume — Checkpoint recovery

Phase skill for `/test resume`. Restores context after a `/clear` and dispatches to the right phase.

## Steps

1. `Glob: test-output/*/CHECKPOINT.md` → read the most recent.
2. Extract `## Identity` (project_id, test_plan_id, app_url, source_url, output_dir) and
   `## Status` / `## Next`.
3. Cross-check against the DB (source of truth): `codeloom_get_test_plan(test_plan_id)` for the
   plan status + case counts.
4. Dispatch to the phase named in `## Next`:
   - `init` not done → `/test init`
   - data pending → `/test data`
   - gen pending → `/test gen`
   - run pending → `/test run` (or `/test compare` if a `source_url` is set)
5. Print: `→ Resuming <plan name> at <next phase> (<case_count> cases).`

If no CHECKPOINT.md exists, tell the user to run `/test init` first.
