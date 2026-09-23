# Orchestrate — Phase 0: Initialize + Lane Foundation

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

Set up todo tracking:

```
TodoWrite([
  "Phase -1 — Project Memory Check",
  "Phase 0 — Lane Detection + Foundation",
  "Phase 0b — Code Map",
  "Phase 1 — Ultrathink & Plan",
  "Phase 2 — Craft",
  "Phase 3 — Prove It Works",
  "Phase 4 — Security Scan",
  "Phase 5 — Leave It Better",
  "Phase 6 — Ship",
  "Phase 7 — Learn"
])
```

Record run start:
```bash
START_TIME=$(date +%s)
START_LABEL=$(date '+%Y-%m-%d %H:%M')
BRANCH_NAME="orchestrator/<dev>/<slug>-$(date +%Y%m%d-%H%M)"
```

**Lane detection**: Match task against lane triggers (see Lane System above). Load the primary lane skill file. Log: `Lane: <name> (confidence: X.X) — loading @orchestrate:lanes:<name>`

**GATE CHECK**: Read `@orchestrate:rules § Gate: foundation/baseline` — apply any learned rules.

**Lane CLI intake** (unless `--skip-intake`):
Read the active lane's "CLI Intake" section. Ask the lane-specific questions via `AskUserQuestion`. Write responses to `TASK_BRIEF.md` in working directory.

Skip intake when:
- `--skip-intake` flag given
- User request already contains sufficient detail for all lane questions
- Task is simple (single-file, obvious change)

**Baseline capture** (per @orchestrate:foundation):
```bash
# Always
git status --short
git branch --show-current

# Moderate+ complexity
# Run project linter, typecheck, tests — capture pass/fail counts
# Auto-detect commands from package.json / pyproject.toml / pom.xml
```

Surface parallel work before touching anything:
```bash
git branch -r --list 'origin/orchestrator/*' 2>/dev/null
```

**Write ORCHESTRATOR_CONTEXT.md** (checkpoint — see @orchestrate:checkpoint):
```markdown
# Orchestrator Context
## Identity
- project: <name> | branch: <BRANCH_NAME> | working_dir: <path> | timestamp: <ISO>
## Task
- description: <task> | lane: <detected lane(s)> | complexity: <level> | tool_stack: <TOOL_STACK>
## Baseline
- lint: <result> | typecheck: <result> | tests: <N pass, M fail> | git_status: <clean/dirty>
## Task Brief
<key points from lane intake>
## Progress
- current_phase: 0-initialize | next_action: create branch, begin planning
## Blockers
(none)
## Resume Instruction
Run Phase 1 — Ultrathink & Plan for task: <task>
```

Create an isolated feature branch (unless `--no-git`):
```bash
git checkout <base> && git pull origin <base>
git checkout -b $BRANCH_NAME
```

**Mark Phase 0 complete.** Update ORCHESTRATOR_CONTEXT.md progress.

---

