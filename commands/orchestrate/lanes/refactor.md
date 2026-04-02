# Orchestrate Lane: Refactor

Restructure code without changing behavior. Simplicity over cleverness.
**Bharath base layer active**: Behavior preservation is non-negotiable. Prove it.

---

## Detection

```yaml
triggers: ["refactor", "restructure", "clean up", "extract", "consolidate", "rename", "simplify", "reduce complexity"]
context_signals: ["existing code", "no behavior change", "tech debt", "hard to maintain", "too complex"]
confidence_boost: +0.2 if "don't change behavior" stated, +0.1 if "tech debt" mentioned
```

## CLI Intake (AskUserQuestion)

**Skip if**: Refactor target and goal are clear from user request.

```
Q1: What specifically should be refactored? (file, module, pattern)
Q2: What's the goal? (simpler / more testable / extract shared logic / rename for clarity)
Q3: Any behavior that MUST NOT change? (critical paths, public APIs)
Q4: Is there test coverage for this area? (yes / partial / no)
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: High — MUST capture test state before any changes
- **Key context**: Read all code being refactored, understand callers and dependencies
- **Pattern detection**: What patterns exist? What should the target pattern be?
- **Critical**: If Q4 = "no", suggest adding tests BEFORE refactoring

## Persona + MCP Preferences

- **Primary persona**: Refactorer (code quality, simplification)
- **Secondary**: Architect (if structural changes cross module boundaries)
- **Bharath layer**: Elegance-driven. "Is there a more elegant way?"
- **MCP**: Sequential (systematic analysis of what to change and what to preserve)
- **Flags**: `--validate` always active (behavior preservation must be verified)

## Bharath Approval Gates

### Gate 1: Refactor Plan (before editing)

For non-trivial refactors (> 1 file or structural changes), present plan:

```
## Refactor Plan: [target]

**Goal**: [from Q2 — what improves]
**Scope**: [files/modules affected]

**Changes**:
1. [change]: [why this simplifies/improves]
2. [change]: [why]

**Preserved**:
- [public API X] — unchanged
- [behavior Y] — unchanged

**Risk**: [what could break]
**Verification**: [how we'll prove behavior is unchanged]

Approve this plan? (yes/adjust/discuss)
```

**Skip for**: Simple renames, single-function extractions (< 20 lines moved).

### Gate 2: Behavior Proof (before commit)

Show that behavior is preserved:
- All baseline tests still pass
- No new warnings or errors
- If no tests: manual verification described

## Phase-Specific Guidance

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- **CRITICAL**: Do NOT change functional behavior. Only change HOW logic is expressed.
- Small, incremental changes — each individually verifiable
- Compile/test after EACH change, not in batch
- If a change breaks tests → revert immediately, try smaller step
- Extract before consolidate: pull things apart first, then recombine

### Refactor Patterns
- Extract function: Pull repeated logic into named function
- Extract module: Move related functions to their own file
- Rename: Make names match what things actually do
- Simplify conditionals: Reduce nesting, use early returns
- Remove dead code: Delete unused functions/variables (verify with grep first)
- Consolidate duplicates: DRY — but only when the abstraction is natural

### Validation Criteria (Behavior Preservation)
- **All baseline tests pass** — zero new failures
- **No new lint warnings** — refactor should improve, not degrade
- **Type check clean** — no new type errors
- **Public API unchanged** — callers don't need to change (unless that's the goal)
- **If tests are sparse**: manual verification of key paths, documented

### Regression Guard
- If ANY test that passed before now fails → STOP, revert last change
- If lint errors increased → fix before proceeding
- If test count decreased (tests deleted) → justify why

### Deploy Expectations
- Commit format: `refactor(<scope>): <description>`
- Commit body: what changed structurally, behavior preserved (how verified)
- Prefer atomic commits: one refactor concern per commit

## Quality Standards (Bharath Non-Negotiables)

- [ ] Behavior unchanged — proven, not assumed
- [ ] Code is simpler after refactor — measurably (fewer lines, lower complexity, clearer names)
- [ ] No premature abstractions — three instances before abstracting
- [ ] Dead code fully removed — not commented out
- [ ] The refactored code should feel inevitable
