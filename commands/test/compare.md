# /test compare — Parity: source app as oracle (migration testing)

Phase skill for `/test compare`. Runs the SAME generated suite against both the **source** app and
the **target** app and diffs the verdicts. This is the strongest oracle for a migration: the source
app is the ground truth, so the BRD only has to *enumerate* behaviors, not be right about results.

## Prerequisite

The test plan has a `source_url` (set in `/test init`). BOTH apps must be running + seeded with an
equivalent data state. If there's no `source_url`, this is a standalone app — use `/test run` instead.

## Step 1 — Load

Read `CHECKPOINT.md` → `test_plan_id`, `app_url` (target), `source_url`, `output_dir`.

## Step 2 — Run against SOURCE (the oracle)

Point the suite at `source_url` (env `BASE_URL=source_url`, or a `--project` config). Run:
`npx playwright test --reporter=json` → `results.source.json`.
`codeloom_save_test_run(test_plan_id, playwright_json=<results.source.json>, target='source', parity_mode=true)`.

## Step 3 — Run against TARGET

Point the suite at `app_url`. Run → `results.target.json`.
`codeloom_save_test_run(test_plan_id, playwright_json=<results.target.json>, target='target', parity_mode=true)`.

## Step 4 — Differential

For each test case, compare source verdict vs target verdict:
- **source PASS · target FAIL → REGRESSION** (real defect — the migration broke this).
- **source FAIL · target FAIL → oracle/spec issue** (the BRD may have mis-enumerated; not a target defect).
- **source PASS · target PASS → parity** ✅.
- **source FAIL · target PASS → target improved** (or source was already broken).

## Step 5 — Write PARITY_RESULTS.md

```markdown
# Migration Parity — <target> vs <source>
REGRESSIONS <n> · PARITY <p> · ORACLE-ISSUES <o> · IMPROVED <i>

## Regressions (source PASS → target FAIL) — the real defects
| Test | Traces to | Source | Target | What differs |
|------|-----------|--------|--------|--------------|
```

Lead with REGRESSIONS. Cross-reference each to its acceptance criterion / rule / unit.

Print: `→ Parity: {regressions} regressions, {parity} at parity, {oracle} oracle-issues. Report: PARITY_RESULTS.md`

## Notes

- A regression is trustworthy because the source (not the BRD) decided the expected result.
- source-FAIL cases are flagged separately — they indicate a wrong/incomplete BRD criterion, NOT a
  target regression. Fix the criterion (or accept it) rather than "fixing" the target.
