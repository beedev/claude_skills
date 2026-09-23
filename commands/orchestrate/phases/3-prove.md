# Orchestrate — Phase 3: Prove It Works

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 3 in_progress.** Update ORCHESTRATOR_CONTEXT.md.

**GATE CHECK**: Read `@orchestrate:rules § Gate: validate/checks` — apply any learned rules.

Read active lane's "Validation Criteria" section — this defines what "done" means for this task type.

Spawn a Test agent — subagent_type: `testing-suite:test-engineer`:

```
Run the full test suite. Task just implemented: <task>
Lane: <lane> — validation criteria from @orchestrate:lanes:<name>

Active tool stack: <TOOL_STACK>
- If playwright in stack: run E2E tests and capture screenshots
- If seq in stack: use Sequential for systematic failure analysis

Lane-specific checks:
- bugfix: Does the original bug still reproduce? (it should NOT)
- feature: Do the acceptance criteria from TASK_BRIEF.md pass?
- refactor: Are ALL baseline tests still passing? (behavior preserved)
- performance: Have metrics improved vs baseline?
- security: Is the vulnerability resolved?
- greenfield: Does the core MVP flow work end-to-end?

Report: PASSED or FAILED with exact failures and root cause per failure.
Do NOT fix anything — diagnose only.
```

**If FAILED — verify-fix-recheck loop** (per @orchestrate:validate):

**GATE CHECK**: Read `@orchestrate:rules § Gate: validate/fix` — apply any learned rules.

Present failure summary. Spawn a Fix agent — subagent_type: `general-purpose`:

```
Root cause analysis and fix for these failures:

<test output>

Active tool stack: <TOOL_STACK>
- Use c7 if the failure relates to library API usage
- Use chub if the failure relates to an external API call (wrong endpoint, wrong request shape, wrong auth header)
- Use seq for systematic root cause tracing

Rules:
- Identify the underlying cause, not the symptom
- Minimal, targeted change — do not refactor unrelated code
- Explain why this fixes the root cause
```

Commit fix:
```bash
git add -A && git commit -m "orchestrator(fix): <root-cause-summary>"
```

Re-run tests. **Maximum 3 fix cycles.** If still failing: stop, surface the failures clearly, update ORCHESTRATOR_CONTEXT.md with blockers, and ask the user how to proceed. Never ship broken code.

**Regression guard** (from @orchestrate:validate):
- If fix introduced NEW failures not in baseline -> revert the fix
- If test count dropped -> investigate
- If lint errors increased -> fix before proceeding

**Mark Phase 3 complete.** Update ORCHESTRATOR_CONTEXT.md.

---

