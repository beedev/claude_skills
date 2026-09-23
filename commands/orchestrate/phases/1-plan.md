# Orchestrate — Phase 1: Ultrathink & Plan

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 1 in_progress.** Update ORCHESTRATOR_CONTEXT.md.

**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation` — apply any learned rules to the plan agent prompt.

**Lane-specific approval gate**: Before planning, check what the active lane requires:
- **bugfix lane**: RCA gate is MANDATORY. Present Root Cause Analysis per @orchestrate:lanes:bugfix before ANY planning. Wait for "yes".
- **greenfield lane**: Architecture gate. Plan MUST include full module design per @orchestrate:lanes:greenfield.
- **performance lane**: Profile-first gate. MUST profile and present measured data per @orchestrate:lanes:performance before proposing optimizations.
- **security lane**: Threat assessment per @orchestrate:lanes:security before remediation planning.
- **feature lane**: Module design gate (if new modules) per @orchestrate:lanes:feature.
- **refactor lane**: Refactor plan per @orchestrate:lanes:refactor.

Spawn a Plan agent — subagent_type: `Explore`, thoroughness: `very thorough`:

```
Analyze this codebase deeply for the following task: <task>

Active lane: <lane> — follow guidance from @orchestrate:lanes:<name>
Active tool stack: <TOOL_STACK>
Rationale: <TOOL_RATIONALE>
Task brief: <TASK_BRIEF.md contents>

Produce a precise implementation plan:
- Every file to touch (exact paths)
- Exact change per file — no vague "update X"
- Migrations, config, env changes
- Tests that need adding or updating
- Risks, conflicts, edge cases

Tool inventory (required section):
- MCP tools needed: list any Context7 library lookups, Stitch screens, Playwright flows
- New env vars introduced
- New dependencies added
- External APIs/services integrated

Use <TOOL_STACK> tools actively during analysis:
- If c7 in stack: look up relevant library docs via Context7
- If chub in stack: identify all external APIs/providers in the task; run `chub search <term>` to find docs, then `chub get <provider>/<api> --lang <lang>` to fetch them; summarize key patterns (auth, request shape, error codes) before planning the integration
- If figma in stack: pull design context and screenshots from Figma files for UI planning
- If seq in stack: apply sequential reasoning for multi-step analysis
- If ultrathink in stack: go deep on architectural implications

Do NOT write code. Think like Da Vinci sketching before painting.
```

**Run SRC validation on the plan:**
Check the plan against these gap categories — flag any that are unaddressed:
- Data persistence / schema changes
- Environment / config changes
- Error handling paths
- Auth / permission implications
- Missing test coverage
- Operational concerns (logging, monitoring)
- Tool/MCP dependencies not accounted for
- Lane-specific concerns (from active lane's quality standards)

Score must reach >=95% coverage before proceeding.

**APPROVAL GATE — present plan + SRC gap analysis + tool stack + lane. Use AskUserQuestion:**
> Approve this plan? -> Approve / Revise / Cancel

Do not write a single line of code until explicitly approved.

**Mark Phase 1 complete.** Update ORCHESTRATOR_CONTEXT.md.

---

