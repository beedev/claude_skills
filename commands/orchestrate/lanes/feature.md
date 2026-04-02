# Orchestrate Lane: Feature Development

New feature implementation. From understanding requirements to shipping working code.
**Bharath base layer active**: Design approval before coding. Elegance over expedience.

---

## Detection

```yaml
triggers: ["add", "implement", "build", "create", "new endpoint", "integrate", "support"]
context_signals: ["feature branch", "spec/PRD reference", "should do X", "needs to Y"]
confidence_boost: +0.2 if on feature branch, +0.1 if spec document referenced
```

## CLI Intake (AskUserQuestion)

**Skip if**: User request already contains sufficient detail, or complexity < 0.3.

```
Q1: What should this feature do? (acceptance criteria — what does "done" look like?)
Q2: Any design constraints? (existing patterns to follow, APIs to match, UI conventions)
Q3: Scope — minimal MVP or full implementation?
Q4: Are there tests for the area you're touching? Should we add new ones?
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: Moderate — scan module being extended, read existing patterns
- **Key context**: Read related files, understand the interface contracts
- **Pattern detection**: How does existing code handle similar features? Match that style.

## Persona + MCP Preferences

- **Primary persona**: Domain-specific (frontend if UI, backend if API/service)
- **Secondary**: Architect (if complexity > 0.7 — structural decisions needed)
- **Bharath layer**: Module design approval gate for new modules
- **MCP**: Context7 (framework patterns), Magic (if UI components)

## Bharath Approval Gates

### Gate 1: Design Phase (before writing code)

For any new module, class, or significant function — present design:

```
## Module Design: [name]

**Purpose**: [single sentence]
**Inputs**: [what it receives]
**Outputs**: [what it produces]
**Dependencies**: [what it needs]
**Used By**: [who calls it]

Approve this design? (yes/no)
```

**Skip for**: Small additions to existing modules (< 30 lines, follows existing pattern).

### Gate 2: Implementation Review (before commit)

Show working feature. Demonstrate it meets acceptance criteria from intake Q1.
Ask: "Does this look right? Approve for commit?"

## Phase-Specific Guidance

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- Follow existing code patterns — new code should look like it belongs
- Single Responsibility: each new function does ONE thing
- Clear naming: code reads like prose
- Type safety: full typing, no `any` unless justified
- Error handling: graceful failures, meaningful messages
- Ask: "Is there a more elegant way?" for non-trivial implementations

### Validation Criteria
- Feature works as specified (acceptance criteria from Q1)
- Tests pass — including new tests for the feature
- No regressions vs baseline
- Lint and typecheck clean
- Code follows existing project patterns

### Deploy Expectations
- Commit format: `feat(<scope>): <description>`
- If on feature branch: generate PR description
- If acceptance criteria partially met: note what's deferred

## Quality Standards (Bharath Non-Negotiables)

- [ ] Every new function has clear purpose — no "utility dumps"
- [ ] Naming is so clear the code is self-documenting
- [ ] Edge cases handled gracefully
- [ ] No TODO/FIXME left without a plan
- [ ] The codebase is better than you found it
