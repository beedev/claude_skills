# Orchestrate Lane: Bug Fix

Bug investigation, root cause analysis, and fix.
**Bharath base layer active**: RCA approval gate is MANDATORY. No symptom-chasing.

---

## Detection

```yaml
triggers: ["fix", "bug", "broken", "error", "failing", "regression", "crash", "wrong", "doesn't work"]
context_signals: ["stack trace", "error log", "used to work", "issue #", "since yesterday"]
confidence_boost: +0.3 if error message present, +0.2 if stack trace provided
```

## CLI Intake (AskUserQuestion)

**Skip if**: Error message and context are already clear from user request.

```
Q1: What's the expected behavior vs actual behavior?
Q2: Can you reproduce it? (always / sometimes / not sure)
Q3: When did it start? (recent change, deploy, always been there)
Q4: Any error messages or logs? (paste or point to file)
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: Moderate — capture current test state, check git log for recent changes
- **Key context**: Read error logs, recent commits, the failing code path
- **Pattern detection**: Check git blame — who changed this last and why?

## Persona + MCP Preferences

- **Primary persona**: Analyzer (root cause investigation)
- **Secondary**: Domain-specific (frontend/backend depending on bug location)
- **Bharath layer**: RCA approval gate before ANY edits
- **MCP**: Sequential (systematic debugging), Playwright (if browser repro needed)

## Bharath Approval Gate: RCA (MANDATORY)

**STOP before editing ANY file.** Present Root Cause Analysis:

```
## Root Cause Analysis

**Problem**: [What is the actual issue — be specific]
**Symptoms**: [What the user reported/observed]
**Root Cause**: [WHY this is happening — dig deep, don't fix symptoms]
**Evidence**: [Code snippets, logs, traces that prove this]

## Proposed Fix

**Files to Change**:
- [file:line] — [what change]

**Why This Fixes It**: [How this addresses ROOT cause, not symptoms]

**Risk Assessment**:
- Could break: [what might fail]
- Side effects: [ripple effects]
- Test coverage: [is this tested?]

**Alternative Approaches**:
- [Option B] — [why not chosen]

## Approval

Proceed with fix? (yes/no/discuss more)
```

**Wait for explicit "yes"** before making any edits.

**SKIP RCA only when**: User explicitly says "just do it" or "skip RCA", OR it's a typo/trivial fix.

## Phase-Specific Guidance

### Investigation Protocol

1. **Reproduce**: Confirm the bug exists. If can't reproduce, gather more context.
2. **Isolate**: Narrow down to the specific code path. Use grep, read, git blame.
3. **Trace**: Follow the data flow. Where does the wrong value come from?
4. **Root Cause**: Why does this happen? Not "what" — "why."
5. **Blast Radius**: What else could be affected by this code path?

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- Fix the ROOT CAUSE, not the symptom
- Minimal change — touch only what's necessary
- Add a test that would have caught this bug
- Check for similar patterns elsewhere (same bug in other places?)

### Validation Criteria
- Bug no longer reproduces under original conditions
- Root cause addressed (not masked)
- No regressions — all baseline tests still pass
- New test added that catches this specific bug
- Related code paths checked for same pattern

### Deploy Expectations
- Commit format: `fix(<scope>): <description>`
- Commit body includes: root cause, what was fixed, how verified
- Reference issue number if available

## Quality Standards (Bharath Non-Negotiables)

- [ ] Root cause identified and proven with evidence — no guessing
- [ ] Fix addresses root cause, not symptoms
- [ ] Regression test added
- [ ] Similar patterns checked elsewhere in codebase
- [ ] No collateral damage — only touched what's necessary
