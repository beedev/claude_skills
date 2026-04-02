# Orchestrate Lane: Performance Optimization

Profile first, optimize the critical path, prove improvement with numbers.
**Bharath base layer active**: Measure-driven. No premature optimization. Evidence over intuition.

---

## Detection

```yaml
triggers: ["slow", "optimize", "bottleneck", "latency", "memory", "profile", "fast", "speed up", "takes too long"]
context_signals: ["metrics data", "profiling output", "N seconds", "timeout", "OOM", "high CPU"]
confidence_boost: +0.3 if metrics/numbers provided, +0.2 if profiling data shared
```

## CLI Intake (AskUserQuestion)

**Skip if**: User provided specific metrics and target.

```
Q1: What's slow? (endpoint, page load, batch job, query, build)
Q2: Current performance? (response time, throughput, memory usage — numbers)
Q3: Target performance? (what would "fast enough" look like?)
Q4: When did it get slow? (always / after recent change / under load)
Q5: Have you profiled? (yes — share results / no — I'll help)
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: High — MUST capture current metrics before any changes
- **Key context**: Profile the slow path. Identify WHERE time is spent, not guess.
- **Baseline metrics**: Capture specific numbers (response time, memory, CPU, query time)
- **Critical**: If Q5 = "no", profile FIRST before proposing any optimization

## Persona + MCP Preferences

- **Primary persona**: Performance (optimization specialist, metrics-driven)
- **Secondary**: Backend (if server-side), Frontend (if client-side)
- **Bharath layer**: Measure first. No "I think this will be faster" — prove it.
- **MCP**: Playwright (browser metrics, Core Web Vitals), Sequential (systematic analysis)
- **Thinking depth**: `--think-hard` minimum (performance requires careful analysis)

## Bharath Approval Gates

### Gate 1: Profile Results + Optimization Plan (before optimizing)

Present measured data and proposed approach:

```
## Performance Analysis: [target]

**Current State** (measured):
- [metric]: [value] (target: [goal from Q3])
- [metric]: [value]

**Bottleneck Identified**:
- [where]: [what's slow and WHY — with evidence]
- [% of total time]: [this bottleneck accounts for X%]

**Proposed Optimization**:
1. [change]: [expected impact — with reasoning]
2. [change]: [expected impact]

**What NOT to optimize** (not the bottleneck):
- [area]: [why it's not worth touching]

**Risk**: [what could break]
**Verification**: [how we'll measure improvement]

Approve this plan? (yes/adjust/discuss)
```

**Do NOT optimize without profiling data.** Intuition-based optimization is not engineering.

### Gate 2: Results Review (before commit)

Show before/after metrics. Ask: "Results acceptable? Approve for commit?"

## Phase-Specific Guidance

### Investigation Protocol

1. **Measure**: Get current numbers. No optimization without a baseline number.
2. **Profile**: Use appropriate profiling tool:
   - Node.js: `--prof`, `clinic.js`, Chrome DevTools
   - Python: `cProfile`, `py-spy`, `line_profiler`
   - Java: JFR, async-profiler, VisualVM
   - Browser: Lighthouse, Chrome Performance tab
   - Database: `EXPLAIN ANALYZE`, slow query log
3. **Identify hotspot**: Where is >80% of time/memory spent?
4. **Optimize the hotspot**: Not the code around it.
5. **Re-measure**: Prove the improvement with same methodology.

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- Optimize the CRITICAL PATH — the one thing that matters most
- Algorithmic improvements > micro-optimizations
- Caching: measure hit rate, not just "add a cache"
- Database: indexes, query rewriting, N+1 elimination
- I/O: batching, streaming, connection pooling
- Memory: reduce allocations, use appropriate data structures
- Do NOT sacrifice readability for marginal gains

### Validation Criteria
- **Metrics improved** vs baseline (numbers, not feelings)
- **No functional regressions** — all tests still pass
- **Improvement is reproducible** — not a fluke from caching/warm-up
- **No new resource issues** — didn't trade latency for memory, etc.

### Deploy Expectations
- Commit format: `perf(<scope>): <description>`
- Commit body: before/after metrics, optimization approach
- Include profiling methodology for reproducibility

## Quality Standards (Bharath Non-Negotiables)

- [ ] Measured before optimizing — numbers, not intuition
- [ ] Optimized the actual bottleneck — not adjacent code
- [ ] Before/after metrics prove improvement
- [ ] No readability sacrificed for marginal gains
- [ ] Functional behavior unchanged — tests prove it
- [ ] Improvement is reproducible and sustainable
