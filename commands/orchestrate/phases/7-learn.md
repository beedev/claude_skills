# Orchestrate — Phase 7: Learn

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Learning capture** (per @orchestrate:learn):

After ship completes, reflect on the session:

1. **Identify learnings**: What went wrong? What worked? User corrections?
2. **Classify**: `systemic` (will recur) vs `one-off` (project-specific)
3. **Update `@orchestrate:rules`**:
   - Existing rule triggered -> increment `hit_count`, update `last_triggered`
   - New systemic pattern -> add to appropriate gate section with `hit_count: 1`, tagged with lane
   - Bloat guard: if > 30 rules, remove lowest `hit_count`
4. **Demotion check**: Rules not triggered in 10 sessions -> move to Demoted section

Print: `Rules: N active, M new, K updated`

**Clean up**: Delete ORCHESTRATOR_CONTEXT.md (task complete). Delete TASK_BRIEF.md (consumed).

**DO NOT delete `.claude/project/`** — project memory persists across tasks. The manifest, bootstrap, progress log, and project README are cross-session ground truth, not per-run artifacts.

**Mark Phase 7 complete.** Print:
```
---
  Orchestration complete
  Branch:  <branch>
  Lane:    <lane>
  Commits: <count>
  PR:      <url or N/A>
  Audit:   .claude/runs/<branch-slug>.md
  Rules:   <N active, M new, K updated>
---
```

---
