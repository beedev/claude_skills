# Orchestrate: Foundation Phase

Context loading and baseline establishment. Depth scales with task complexity.
Runs BEFORE any real work begins. Writes `ORCHESTRATOR_CONTEXT.md` as shared artifact.

---

## Depth Scaling

| Complexity | Foundation Depth | Time Budget |
|------------|-----------------|-------------|
| Simple (single file fix) | Read target file, check if tests exist | ~30s |
| Moderate (multi-file feature) | Scan project structure, load patterns, run baseline | ~2min |
| Complex (architectural change) | Full dependency map, baseline metrics, design review | ~5min |

---

## Step 1 — Project Context Load

1. Read project CLAUDE.md files (if present)
2. Detect stack: scan `package.json`, `pyproject.toml`, `pom.xml`, `build.gradle`, `*.csproj`
3. Load existing `ORCHESTRATOR_CONTEXT.md` if resuming (see checkpoint.md)
4. Read `rules.md` if it exists — load learned patterns from prior sessions

**Skip for simple tasks** — if detect.md classified as simple, only read the target file(s).

## Step 2 — Lane-Specific Intake (CLI)

Based on detected lane(s) from detect.md, ask lane-specific questions via `AskUserQuestion`.

**Dispatch to lane intake**:
- `feature` lane → lanes/feature.md Section: CLI Intake
- `bugfix` lane → lanes/bugfix.md Section: CLI Intake
- `greenfield` lane → lanes/greenfield.md Section: CLI Intake
- `refactor` lane → lanes/refactor.md Section: CLI Intake
- `performance` lane → lanes/performance.md Section: CLI Intake
- `security` lane → lanes/security.md Section: CLI Intake

**Skip intake when**:
- Simple tasks (complexity < 0.3)
- User already provided sufficient context in their request
- Resuming from checkpoint (context already gathered)

Write responses to `TASK_BRIEF.md` in working directory.

## Step 3 — Baseline Establishment

Capture current state so validate phase can detect regressions:

```yaml
baseline_checks:
  always:
    - git_status: "clean or dirty, uncommitted changes"
    - branch: "current branch name"

  moderate_and_above:
    - lint: "run project linter, capture pass/fail + error count"
    - typecheck: "run type checker if configured"
    - test_snapshot: "run test suite, capture pass/fail counts"

  complex_only:
    - dependency_map: "key imports and module boundaries"
    - coverage: "test coverage percentage if available"
```

**Baseline command detection**: Auto-detect from project config:
- `package.json` scripts → `npm run lint`, `npm test`
- `pyproject.toml` → `ruff check .`, `pytest --co -q`
- `pom.xml` / `build.gradle` → `mvn compile -q` / `./gradlew check`

## Step 4 — Write ORCHESTRATOR_CONTEXT.md

```markdown
# Orchestrator Context
<!-- Auto-generated. Do not edit manually. -->

## Identity
- project: <name>
- branch: <current branch>
- working_dir: <path>
- timestamp: <ISO>

## Task
- description: <user request summary>
- lane(s): <detected lanes>
- complexity: <simple|moderate|complex>
- personas: <auto-activated personas>

## Baseline
- lint: <pass/fail (N errors)>
- typecheck: <pass/fail>
- tests: <N passed, M failed>
- git_status: <clean/dirty>

## Task Brief
<key points from lane intake, or "no intake — simple task">

## Progress
- current_phase: foundation
- last_completed: context-load
- next_action: <what to do next>

## Blockers
(none)
```

Keep under 80 lines. This is the checkpoint file read after `/clear`.

## Step 5 — Handoff

Pass control to the execution phase:
- Route via route.md for tool/persona/MCP selection
- If complex + needs delegation: delegate.md
- Otherwise: proceed directly to work
