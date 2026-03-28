# Orchestrate: Report Generation

Structured completion summary. Produced after validation passes.
Lane-aware format — different task types need different report shapes.

---

## Step 1 — Gather Report Data

Read from ORCHESTRATOR_CONTEXT.md:
- Task description and lane(s)
- Baseline metrics (from foundation)
- Validation results (from validate)
- Files modified
- Fixes applied (if any)

## Step 2 — Generate Summary

### Standard Report Format

Print to console (not a file for simple/moderate tasks):

```
Task: <description>
Lane: <primary lane>
Status: <pass | partial (N issues remaining)>

## Changes
| File | Action | Summary |
|------|--------|---------|
| src/auth.ts | Modified | Added token refresh logic |
| src/auth.test.ts | Created | 3 test cases for refresh flow |

## Verification
- Compile: pass
- Lint: pass (0 errors, baseline: 0)
- Tests: 12 passed, 0 failed (baseline: 10 passed, 0 failed)
- Lane checks: <lane-specific results>

## Fixes Applied (if any)
| # | File | Issue | Fix |
|---|------|-------|-----|
| 1 | src/auth.ts | Missing null check | Added guard clause |

## Remaining Items (if any)
| # | File | Issue | Priority |
|---|------|-------|----------|
| 1 | src/auth.ts | Rate limiting not implemented | Low |
```

### Lane-Specific Report Additions

**Feature lane**: Include acceptance criteria checklist
```
## Acceptance Criteria
- [x] Token refresh works when expired
- [x] Refresh token rotation implemented
- [ ] Rate limiting on refresh endpoint (deferred)
```

**Bugfix lane**: Include RCA summary
```
## Root Cause Analysis
- Problem: Token expiry caused silent auth failure
- Root cause: Missing refresh logic in auth middleware
- Fix: Added automatic token refresh on 401 response
- Regression risk: Low — isolated to auth middleware
```

**Performance lane**: Include before/after metrics
```
## Performance Results
| Metric | Before | After | Change |
|--------|--------|-------|--------|
| API response (p95) | 850ms | 120ms | -86% |
| Memory usage | 512MB | 380MB | -26% |
```

**Security lane**: Include vulnerability status
```
## Security Status
| Finding | Severity | Status |
|---------|----------|--------|
| SQL injection in /search | High | Fixed |
| Missing CSRF token | Medium | Fixed |
| Outdated dependency X | Low | Flagged for update |
```

**Refactor lane**: Include behavior preservation proof
```
## Behavior Preservation
- All 47 existing tests pass (unchanged)
- No new lint warnings
- Type check clean
- Manual verification: <what was checked>
```

## Step 3 — Write Report File (complex tasks only)

For complex tasks (complexity > 0.7), also write `COMPLETION_REPORT.md`:

```markdown
# Completion Report
Generated: <timestamp>

## Task
<description>

## Approach
<brief summary of approach taken>

## Changes
<file table>

## Verification
<full validation results>

## Learnings
<systemic patterns captured — references to rules added>
```

## Step 4 — Handoff

Pass to deploy.md for commit/PR preparation.
