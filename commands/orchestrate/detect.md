# Orchestrate: Detection Engine

Intent extraction, complexity scoring, and lane auto-detection.
First phase — classifies the task before any work begins.

---

## Step 1 — Intent Extraction

Parse user request for:
1. **Action verb**: what they want done (build, fix, optimize, audit, create, refactor)
2. **Target**: what they want it done to (file, module, endpoint, system)
3. **Constraints**: any explicit requirements (stack, timeline, approach)
4. **Context signals**: error messages, stack traces, metrics, screenshots

## Step 2 — Complexity Scoring

Score 0.0-1.0 based on:

```yaml
indicators:
  simple (0.0-0.3):
    - single file target
    - < 3 step workflow
    - clear, specific instruction
    - no architectural decisions

  moderate (0.3-0.7):
    - multi-file changes
    - requires reading existing patterns
    - 3-10 step workflow
    - some design decisions

  complex (0.7-1.0):
    - system-wide impact
    - architectural decisions required
    - > 10 step workflow
    - multiple domains involved
    - greenfield module/project
```

**Token budget by complexity**: simple=5K, moderate=15K, complex=30K+

## Step 3 — Lane Auto-Detection

Detect one or more active lanes. Multiple lanes can be active simultaneously.

### Detection Algorithm

```
1. Match user request against lane trigger keywords
2. Check context signals (error logs → bugfix, empty dir → greenfield)
3. Analyze file patterns if target specified
4. Score each lane 0.0-1.0
5. Activate lanes with confidence > 0.3
6. Log: "Detected lanes: [lane1 (0.8), lane2 (0.4)] — reasons"
```

### Lane Detection Matrix

| Lane | Trigger Keywords | Context Signals | Confidence Boost |
|------|-----------------|-----------------|------------------|
| `feature` | add, implement, build, create, new endpoint, integrate | feature branch, spec/PRD, "should do X" | +0.2 if on feature branch |
| `bugfix` | fix, bug, broken, error, failing, regression, crash | stack trace, error log, "used to work", issue # | +0.3 if error message present |
| `greenfield` | new project, scaffold, bootstrap, from scratch, init | empty/new directory, no existing code | +0.4 if no source files |
| `refactor` | refactor, restructure, clean up, extract, consolidate, rename | existing code, "no behavior change", tech debt | +0.2 if "don't change behavior" |
| `performance` | slow, optimize, bottleneck, latency, memory, profile, fast | metrics data, profiling output, "takes N seconds" | +0.3 if metrics provided |
| `security` | vulnerability, CVE, audit, harden, OWASP, auth, encrypt | scan results, compliance req, pen test report | +0.3 if CVE/scan referenced |

### Multi-Lane Examples

- "add authentication endpoint" → `feature` (0.8) + `security` (0.6)
- "fix the slow query on /users" → `bugfix` (0.7) + `performance` (0.5)
- "create a new microservice from scratch" → `greenfield` (0.9) + `feature` (0.4)
- "refactor auth to fix the token leak" → `refactor` (0.6) + `security` (0.7) + `bugfix` (0.5)

When multiple lanes active, the **highest-confidence lane is primary** — it controls foundation depth and validation criteria. Secondary lanes add their gate checks and quality standards.

## Step 4 — Domain Identification

```yaml
frontend:
  keywords: [UI, component, React, Vue, CSS, responsive, accessibility]
  file_patterns: ["*.jsx", "*.tsx", "*.vue", "*.css", "*.scss"]

backend:
  keywords: [API, database, server, endpoint, authentication, service]
  file_patterns: ["*.py", "*.go", "*.java", "controllers/*", "models/*"]

infrastructure:
  keywords: [deploy, Docker, CI/CD, monitoring, scaling, terraform]
  file_patterns: ["Dockerfile", "*.yml", "*.yaml", ".github/*"]

documentation:
  keywords: [document, README, wiki, guide, changelog]
  file_patterns: ["*.md", "*.rst", "docs/*"]
```

## Step 5 — Output

Pass to foundation.md with:
- `complexity_score`: 0.0-1.0
- `active_lanes`: [{lane, confidence, is_primary}]
- `domain`: frontend | backend | infrastructure | documentation | mixed
- `action_type`: analysis | creation | modification | debugging
- `estimated_tokens`: budget for this task
