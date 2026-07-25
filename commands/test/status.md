# /test status — Plan / case / run status

Phase skill for `/test status`. Read-only snapshot.

## Steps

1. Find the plan: read `CHECKPOINT.md` → `test_plan_id`; else `codeloom_list_projects` → pick →
   the project's latest test plan.
2. `codeloom_get_test_plan(test_plan_id)` → status, case_count, by_kind, needs_confirmation, cases.
3. Runs: report the latest run(s) and totals (from CHECKPOINT or the last `/test run` summary).
4. Print a compact status:

```
→ Test plan <name> (<status>)
  Cases: <case_count>  (<by_kind>)  · needs-confirmation: <n>
  App: <app_url>   Source: <source_url or —>
  Last run: PASS <p> · FAIL <f> · BLOCKED <b>  (<run_id>)
  Next: <phase from CHECKPOINT>
```

Never mutates anything.
