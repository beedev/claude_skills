# Orchestrate: Validate Phase

Verify-fix-recheck loop. Never marks work complete without proving it works.
Lane-aware — what "done" means depends on the task type.

---

## NON-NEGOTIABLE: Verify Before Done

Like migrate's source-first accuracy comparison: NEVER claim work is complete
without running verification against the actual acceptance criteria.

---

## Step 1 — Determine Validation Criteria

Load from active lane(s). Each lane defines what "done" means:

| Lane | Primary Validation | Secondary Checks |
|------|-------------------|-----------------|
| `feature` | Feature works as specified | Tests pass, no regressions, lint clean |
| `bugfix` | Bug no longer reproduces | Root cause addressed (not symptoms), no regressions |
| `greenfield` | Compiles, core flow works | Module design matches spec, tests exist |
| `refactor` | Behavior unchanged | Tests still pass, lint clean, no new warnings |
| `performance` | Metrics improved vs baseline | No functional regressions, tests pass |
| `security` | Vulnerability resolved/hardened | No new attack surfaces, compliance maintained |

**Always check against baseline** from foundation.md Step 3.

## Step 2 — Run Verification

### Automated Checks (always run)

```yaml
compile_check:
  typescript: "npx tsc --noEmit"
  python: "python -m py_compile <files>"
  java_gradle: "./gradlew compileJava"
  java_maven: "mvn compile -q"
  dotnet: "dotnet build -q"

lint_check:
  detect: "use project's configured linter"
  compare: "error count <= baseline error count"

test_check:
  run: "project test command"
  compare: "pass count >= baseline, fail count <= baseline"
  new_tests: "if feature/bugfix lane, verify new tests added"
```

### Lane-Specific Checks

**GATE CHECK**: Read `@orchestrate:rules` for lane-specific learned rules before proceeding.

- **Feature lane**: Manually verify the feature works (describe what was tested)
- **Bugfix lane**: Reproduce original bug conditions — confirm it no longer occurs
- **Performance lane**: Re-run profiling — compare metrics to baseline
- **Security lane**: Re-run security scan — confirm vulnerability resolved

## Step 3 — Score Results

```yaml
scoring:
  pass: "All criteria met, no regressions"
  partial: "Primary criteria met, secondary issues found"
  fail: "Primary criteria not met"

regression_check:
  lint_regression: "new errors > baseline errors"
  test_regression: "newly failing tests"
  type_regression: "new type errors"
```

## Step 4 — Auto-Fix Loop (if partial or fail)

Like migrate's surgical auto-fix:

```
Round 1: Identify issues from Step 2
  → Classify: surgical (< 3 lines, deterministic) vs structural (needs design)
  → Auto-apply surgical fixes
  → Re-run verification (Step 2)

Round 2: If still failing
  → Attempt remaining surgical fixes
  → Re-run verification

Round 3: If still failing
  → STOP. Report structural issues that need user input.
  → Update ORCHESTRATOR_CONTEXT.md with blockers.
  → Do NOT mark as complete.
```

**Max 3 fix rounds** — prevents infinite loops. After 3 rounds, escalate to user.

## Step 5 — Regression Guard

Like migrate's "if post-refactor < pre-refactor by > 5 points, revert":

- If auto-fix introduced NEW failures not in baseline → revert the fix
- If test count dropped → investigate before proceeding
- If lint errors increased → fix before marking complete

## Step 6 — Validation Report

Write results to ORCHESTRATOR_CONTEXT.md:

```markdown
## Validation
- status: pass | partial | fail
- compile: pass/fail
- lint: N errors (baseline: M)
- tests: N passed, M failed (baseline: X passed, Y failed)
- lane_checks: [list of lane-specific results]
- fix_rounds: N
- fixes_applied: [list]
- remaining_issues: [list or "none"]
```

## Step 7 — Handoff

- **Pass**: Proceed to report.md
- **Partial** (surgical issues fixed): Proceed to report.md with notes
- **Fail** (structural issues): Stop, report to user, update checkpoint
