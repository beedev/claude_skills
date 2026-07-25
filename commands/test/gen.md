# /test gen — Generate the durable Playwright + API suite

Phase skill for `/test gen`. Generates real, re-runnable spec files to disk from the traced test
cases. This is the ONLY token-costly phase; `/test run` afterwards costs ~zero. The suite is a
lasting asset (CI-able), never a throwaway live run.

## Step 1 — Load plan + cases

Read `CHECKPOINT.md` → `test_plan_id`, `app_url`, `output_dir`.
`codeloom_get_test_plan(test_plan_id)` → the cases (title, kind, safety, counts).
`codeloom_get_test_context(project_id)` → the stories + acceptance criteria + rules (the oracle
text + invariants). Read `<output_dir>/fixtures.json` for data values.

## Step 2 — chub / Context7 GATE (current standards, not model recall)

Before writing ANY spec, fetch current standards:
- Context7: `Playwright test` (`@playwright/test`, `test`, `expect`, `page`, fixtures, config).
- Context7: API testing with Playwright (`request` fixture) OR the app's API test idiom.
Derive project layout + idioms from these, not from memory.

## Step 3 — Scaffold the suite (once)

In `<output_dir>/suite/`:
- `package.json` (+ `@playwright/test`), `playwright.config.ts` (baseURL = app_url, `reporter:
  [['json', {outputFile: 'results.json'}], ['html']]`, screenshots/trace on failure).
- `fixtures.ts` — load `fixtures.json` (login, values, seeded ids).

## Step 4 — One spec per test case (TRACEABILITY IS MANDATORY)

For each case, generate a test. **Embed the case id in the test title as `[tc:<test_case_id>]`** —
this is how run results map back to the traced cases. Do NOT omit it.

- **api** cases → use Playwright's `request` fixture (or the app's API idiom): call the endpoint
  from the case `steps`, assert the `expected` (the oracle). Preserve invariants EXACTLY.
- **ui** cases → a browser test: drive the `steps` (navigate, fill, click) against real selectors,
  assert the on-screen `expected`.
- **mixed** → both, in one test or a UI test that also checks the API.
- **safety == needs_confirmation** (destructive/irreversible): generate the test but mark it
  `test.skip` / `test.fixme` with a comment "needs human confirmation — destructive"; NEVER let it
  auto-run. List these in the summary.

Use fixtures for data; use the case `expected` as the assertion oracle; keep selectors real (from
the app, not guessed). One capability → one spec file (`<capability>.spec.ts`) grouping its cases.

## Step 5 — Compile gate (hard)

`cd <output_dir>/suite && npm install && npx playwright test --list`.
- Exit 0 + the expected test count listed → pass.
- Errors → fix (missing import, bad selector syntax, config) up to 3 rounds. If still failing,
  STOP, record blockers in CHECKPOINT.md, do not proceed.

## Step 6 — Checkpoint

CHECKPOINT.md `## Status`: gen complete (N specs, M tests, K skipped-destructive).
`## Next`: `/test run`.
Print: `✅ Suite generated: {tests} tests across {specs} specs ({skipped} destructive skipped). Next: /test run.`

## Notes

- The suite is durable and re-runnable — regenerate only when the app or BRD changes.
- Every test carries `[tc:<id>]`; without it, results can't be traced back and the run is wasted.
