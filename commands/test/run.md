# /test run — Execute the suite → traced results report with proof

Phase skill for `/test run [--api|--ui]`. Runs the generated suite (~zero tokens — it's just
Playwright), persists the results, and writes a traced report with proof. No approval gate.

## Step 1 — Load + preflight

Read `CHECKPOINT.md` → `test_plan_id`, `app_url`, `output_dir`.
Preflight: the app under test must be **running** at `app_url` and in its **seeded state** with a
known login (from `/test data`). If it's not reachable, STOP and tell the user to start + seed it.

## Step 2 — Run

`cd <output_dir>/suite`.
- `--api` → run only API specs first (deterministic; get a green fast): `npx playwright test api/ --reporter=json`.
- `--ui` → UI specs. Default (no flag): run all, but report the API subset separately so a UI
  flake doesn't mask API passes.
- Full: `npx playwright test --reporter=json` (writes `results.json` per the config).

Playwright captures screenshots + traces on failure automatically (proof).

## Step 3 — Persist

Read `results.json`. `codeloom_save_test_run(test_plan_id, playwright_json=<parsed results.json>,
target='target', suite_ref='<output_dir>/suite', report_md=<the report from Step 4>)`. Results map
to cases via the `[tc:<id>]` tag; the tool returns `{run_id, totals:{passed,failed,blocked,skipped,
unmatched}}`. If `unmatched > 0`, some tests lacked a `[tc:]` tag — fix the suite (a gen bug).

## Step 4 — Write TEST_RESULTS.md (accuracy-report style, traced)

`<output_dir>/TEST_RESULTS.md`:

```markdown
# Test Results — <app>
Run: <run_id> · target · <timestamp>
PASS <p> · FAIL <f> · BLOCKED <b> · SKIPPED <s>  (of <total>)

## <Capability>
| Test | Verdict | Traces to | Proof | Note |
|------|---------|-----------|-------|------|
| <title> | ✅ PASS | AC <ac> → story → rule <rid> | screenshot | |
| <title> | ❌ FAIL | ... | trace | <what differed vs expected> |
| <title> | 🚫 BLOCKED | ... | | destructive — needs confirmation |
```

Every row traces to its acceptance criterion / rule / unit (from the case). BLOCKED = couldn't run
(destructive-skip or preflight gap) — never omit a case silently.

## Step 5 — Summarize

Print: `→ Test run {run_id}: PASS {p} · FAIL {f} · BLOCKED {b} of {total}. Report: TEST_RESULTS.md`
Update CHECKPOINT.md `## Status` (run complete) + `## Next` (fix failures, or `/test compare` for parity).

## Notes

- The verdict oracle is the acceptance criterion (standalone) — for a migration, prefer `/test
  compare` (source app as oracle) to distinguish a real regression from a wrong oracle.
- Destructive cases stay BLOCKED unless the user explicitly authorizes running them.
