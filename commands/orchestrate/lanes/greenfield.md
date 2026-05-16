# Orchestrate Lane: Greenfield Development

New project or module from scratch. Architecture-first, then build.
**Bharath base layer active**: Module design approval for EVERY new module. Think Different.

---

## Manifest Integration (Two-Agent Initializer Pattern)

**For greenfield, the first run must be `/orchestrate init` — not `/orchestrate <task>`.**

Phase -1 of the orchestrate skill will detect a missing `.claude/project/manifest.json` and prompt to run init. Confirm.

The initializer (`@orchestrate:init`) gathers the architecture via intake questions, writes `.claude/project/manifest.json` with the MVP feature list, and creates `bootstrap.sh`. The architecture approval gate below (Gate 1) becomes the manifest's `features[]` array — module designs become manifest entries.

After init: subsequent `/orchestrate <task>` runs pick the next `passes: false` feature from the manifest, one at a time. No greenfield work proceeds without the manifest in place.

---

## Detection

```yaml
triggers: ["new project", "scaffold", "bootstrap", "from scratch", "init", "create new", "start fresh"]
context_signals: ["empty directory", "no existing code", "new repo", "blank slate"]
confidence_boost: +0.4 if no source files in target directory
```

## CLI Intake (AskUserQuestion)

**Always run intake for greenfield** — too many decisions to guess.

```
Q1: What is this project/module? (one-sentence purpose)
Q2: Target stack? (language, framework, key libraries)
Q3: Scale expectations? (personal tool / team service / production system)
Q4: Any reference projects or patterns to follow?
Q5: Deployment target? (local only / Docker / cloud / not decided)
Q6: What's the first thing it needs to do? (MVP scope)
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: Minimal (nothing exists yet) — focus on understanding requirements
- **Key context**: Read reference projects if Q4 provided. Check Context7 for stack best practices.
- **Pattern detection**: N/A — establishing patterns, not following them

## Persona + MCP Preferences

- **Primary persona**: Architect (system design, structure decisions)
- **Secondary**: Domain-specific (frontend/backend), Scribe (documentation)
- **Bharath layer**: Module design approval for every module. SRC validation for architecture.
- **MCP**: Context7 (stack documentation, framework patterns), Sequential (architecture reasoning)
- **Thinking depth**: `--ultrathink` (architectural decisions demand deep reasoning)

## Bharath Approval Gates

### Gate 1: Architecture Design (before writing ANY code)

Present full architecture for approval:

```
## Architecture: [project name]

**Purpose**: [from Q1]
**Stack**: [from Q2]

## Module Design

### Module: [name]
**Purpose**: [single sentence]
**Inputs**: [what it receives]
**Outputs**: [what it produces]
**Dependencies**: [what it needs]
**Used By**: [who calls it]

(repeat for each module)

## Project Structure
<directory tree>

## Key Design Decisions
- [decision]: [rationale]

## MVP Scope
[from Q6 — what ships first]

Approve this architecture? (yes/adjust/discuss)
```

**Do NOT write any code until architecture is approved.**

### Gate 2: Implementation Review (before commit)

Show working MVP. Demonstrate core flow works.
Ask: "Does this structure feel right? Approve for commit?"

## Phase-Specific Guidance

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- **Structure first**: Create directory layout and empty files before writing implementation
- **Foundation layer**: Shared utilities, config, types — before domain code
- **One module at a time**: Complete one module before starting the next
- **Tests alongside code**: Write tests as you build, not after
- **Documentation**: README with setup instructions, module docstrings

### Greenfield Quality Checklist
- [ ] Single Responsibility — each module does ONE thing
- [ ] Clear naming — code reads like prose
- [ ] Error handling — graceful failures, meaningful messages
- [ ] Type safety — full typing from the start
- [ ] Configuration externalized — no hardcoded values
- [ ] Logging structured — not print statements
- [ ] Dependencies minimized — prefer standard library

### Validation Criteria
- Project compiles/runs cleanly
- Core MVP flow works end-to-end
- Tests exist and pass
- Module design matches approved architecture
- No hardcoded config, no `any` types, no TODO without a plan

### Deploy Expectations
- Commit format: `feat(<scope>): scaffold <project/module>`
- Initial commit: project structure + foundation
- Subsequent commits: one per module/feature
- README with: purpose, setup, usage, architecture overview

## Quality Standards (Bharath Non-Negotiables)

- [ ] Architecture approved before first line of code
- [ ] Every module justified — no speculative abstractions
- [ ] Naming so clear the code is self-documenting
- [ ] Elegance: "Is there a more elegant way?" asked for every design decision
- [ ] The code should feel inevitable — like it couldn't have been written any other way
- [ ] YAGNI enforced ruthlessly — build only what's needed for MVP
