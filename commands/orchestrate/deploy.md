# Orchestrate: Deploy Phase

Commit, PR, and delivery orchestration. "Ship the work."
Depth scales with task complexity. Respects approval gates.

---

## Step 1 — Pre-Flight Checks

Before any git operations:

```yaml
preflight:
  always:
    - compile_clean: "No compilation errors"
    - no_regressions: "Test results >= baseline"
    - lint_clean: "No new lint errors vs baseline"

  complex_tasks:
    - security_scan: "No new vulnerabilities introduced"
    - coverage_check: "Coverage not decreased"

  lane_specific:
    bugfix: "Bug reproduction test passes"
    performance: "Metrics improved vs baseline"
    security: "Vulnerability scan clean"
```

**Any pre-flight failure → STOP. Do not commit.** Report failure, return to validate.md.

## Step 2 — Changeset Summary

Generate structured diff summary:

```
## Changeset
- Files modified: N
- Files created: M
- Files deleted: K
- Lines added: +X
- Lines removed: -Y

### Risk Areas
- <file>: <why this change has higher risk>
```

## Step 3 — Commit Preparation

**APPROVAL GATE**: Present changeset summary. Wait for explicit approval before committing.

### Commit Message Generation

Lane-aware commit message format:

```yaml
feature:
  format: "feat(<scope>): <description>"
  body: "- What was added\n- Key design decisions"

bugfix:
  format: "fix(<scope>): <description>"
  body: "- Root cause\n- What was fixed\n- How verified"

greenfield:
  format: "feat(<scope>): scaffold <project/module>"
  body: "- Stack choices\n- Module structure\n- Initial capabilities"

refactor:
  format: "refactor(<scope>): <description>"
  body: "- What changed structurally\n- Behavior preserved (how verified)"

performance:
  format: "perf(<scope>): <description>"
  body: "- Before/after metrics\n- Optimization approach"

security:
  format: "fix(security): <description>"
  body: "- Vulnerability addressed\n- Remediation approach\n- Verification method"
```

### Staging Strategy

- **Single logical change**: Stage all, single commit
- **Multiple concerns**: Suggest splitting into separate commits
- **Mixed cleanup + feature**: Separate cleanup commit first

## Step 4 — PR Preparation (if on feature branch)

For complex tasks or when on a non-main branch:

```markdown
## PR Description Template

### What
<one-line summary>

### Why
<motivation — from TASK_BRIEF.md or user request>

### How
<approach taken — key design decisions>

### Testing
<what was verified — from validation results>

### Checklist
- [ ] Tests pass
- [ ] No regressions
- [ ] Lint clean
- [ ] <lane-specific items>
```

## Step 5 — Post-Commit Verification

After commit (if CI available):
1. Check if CI pipeline triggered
2. Monitor for initial pass/fail (if quick)
3. Report: "Committed on <branch>. CI status: <running|pass|fail>"

## Step 6 — Cleanup

1. Delete `ORCHESTRATOR_CONTEXT.md` (task complete)
2. Delete `TASK_BRIEF.md` (consumed)
3. Trigger learning capture: learn.md
4. Print final status:

```
Task complete: <description>
Branch: <branch>
Commit: <hash> <message>
Status: All checks passed
```

---

## Deploy Depth by Complexity

| Complexity | Deploy Actions |
|------------|---------------|
| Simple | Stage + commit (with approval) |
| Moderate | Stage + commit + suggest PR if on branch |
| Complex | Full changeset review + commit + PR description + CI check |
