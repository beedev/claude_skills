# Orchestrate: Delegation & Wave Orchestration

Sub-agent strategy and multi-phase wave orchestration for complex tasks.
Only activated when complexity > 0.6 or scale exceeds single-agent capacity.

---

## When to Delegate

### Delegation Scoring

| Factor | Score | Condition |
|--------|-------|-----------|
| Complexity | +0.3 | complexity > 0.6 |
| Parallelizable work | +0.4 | independent subtasks > 2 |
| Token pressure | +0.2 | estimated > 15K tokens |
| Multi-domain | +0.1/domain | domains > 2 |
| File count | +0.2 | files > 50 |

**Threshold**: delegation_score > 0.6 → delegate. Otherwise single-agent.

### Delegation Strategies

```yaml
parallel_files:
  when: "> 50 files need similar analysis"
  how: "One sub-agent per file batch"

parallel_dirs:
  when: "> 7 directories to analyze"
  how: "One sub-agent per directory"

parallel_focus:
  when: "> 2 independent focus areas"
  how: "Specialized sub-agent per domain (security, quality, perf)"

sequential_phases:
  when: "Work has hard dependencies between steps"
  how: "Sub-agents in sequence, each receiving prior output"
```

## Sub-Agent Specialization Matrix

| Specialist | Persona | Focus | Tools |
|-----------|---------|-------|-------|
| Quality | qa | complexity, maintainability | Read, Grep, Sequential |
| Security | security | vulnerabilities, compliance | Grep, Sequential, Context7 |
| Performance | performance | bottlenecks, optimization | Read, Sequential, Playwright |
| Architecture | architect | patterns, structure | Read, Sequential, Context7 |
| API | backend | endpoints, contracts | Grep, Context7, Sequential |

## Wave Orchestration

For complex multi-phase operations. Like migrate's `run → compare → refactor` chain.

### Wave Activation

```yaml
auto_activate:
  condition: "complexity >= 0.7 AND files > 20 AND operation_types > 2"

strategies:
  progressive: "Iterative enhancement — each wave improves on prior"
  systematic: "Methodical analysis — review → plan → implement → validate"
  adaptive: "Dynamic — adjust strategy based on wave results"
```

### Wave Execution Pattern

```
Wave 1: Assess
  - Sub-agents analyze current state
  - Produce findings report
  - Gate: findings reviewed before proceeding

Wave 2: Plan
  - Design changes based on findings
  - Gate: approach validated

Wave 3: Execute
  - Apply changes (parallel sub-agents where possible)
  - Gate: changes compile/lint clean

Wave 4: Validate
  - Run verification (see validate.md)
  - Gate: no regressions, acceptance criteria met

Wave 5: Refine (if needed)
  - Address gaps found in validation
  - Re-validate
```

### Wave-Lane Integration

Lanes influence wave strategy:

| Lane | Preferred Strategy | Wave Focus |
|------|-------------------|------------|
| `feature` | progressive | build → test → polish |
| `bugfix` | systematic | investigate → fix → verify → regression |
| `greenfield` | progressive | scaffold → core → integrate → validate |
| `refactor` | systematic | analyze → restructure → verify behavior |
| `performance` | progressive | profile → optimize → measure → iterate |
| `security` | systematic | audit → harden → verify → penetration |

## Concurrency Control

```yaml
concurrency:
  default: 5
  max: 10
  auto_adjust: true  # reduce under resource pressure

resource_awareness:
  green (0-60%): "full concurrency"
  yellow (60-75%): "reduce to 3"
  red (85%+): "sequential only"
```

## Sub-Agent Communication

Each sub-agent receives:
- Task description with explicit scope
- Relevant files from TASK_BRIEF.md
- Lane-specific gate checks from active lane
- Output format expectations

Each sub-agent returns:
- Structured results (not free text)
- Files modified (paths + summary)
- Issues found (if any)
- Confidence score for its work

## Handoff

After delegation completes → pass to validate.md for verification.
Update ORCHESTRATOR_CONTEXT.md with delegation results.
