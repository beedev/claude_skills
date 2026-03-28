# Orchestrate: Learning & Rules System

Self-improving rules captured from past sessions. Checked at named gates.
Modeled on migrate's `rules.md` — hit counts, gate binding, auto-demotion.

---

## Rules File: `rules.md`

Located alongside this file in `commands/orchestrate/rules.md`. Created on first learning capture.
Max 30 rules. Auto-demoted after 10 sessions without trigger.

### Rule Format

```markdown
## Gate: <phase/step>

- [ ] **R<N>: <title>** — <actionable instruction>
  - *Source*: <what went wrong and when>
  - *Lane*: <which lane(s) this applies to, or "all">
  - *Hit count*: N | *Last triggered*: <date>
```

### Gate Names

Rules are bound to specific checkpoints in the orchestrator flow:

| Gate | Phase | When Checked |
|------|-------|-------------|
| `foundation/baseline` | foundation | Before capturing baseline |
| `foundation/intake` | foundation | Before asking lane questions |
| `route/persona` | route | Before persona activation |
| `route/mcp` | route | Before MCP server selection |
| `delegate/strategy` | delegate | Before choosing delegation strategy |
| `execute/generation` | execute | Before writing/editing code |
| `validate/checks` | validate | Before running verification |
| `validate/fix` | validate | Before applying auto-fixes |
| `deploy/commit` | deploy | Before staging/committing |
| `deploy/pr` | deploy | Before creating PR |

---

## Gate Check Protocol

At each named gate:

1. Read `rules.md`
2. Find rules matching current gate
3. Filter by lane (if rule is lane-specific, only check if that lane is active)
4. For each matching rule:
   - Verify the condition is satisfied
   - If violated: fix before proceeding
   - Log: "Gate check: R<N> — pass/fail"

---

## Learning Capture (after task completion)

### Step 1 — Identify Learnings

After validate + deploy complete, reflect on the session:

- **What went wrong**: compile failures, wrong approach, missed edge case, bad assumption
- **What worked**: patterns that produced clean results, good tool choices
- **User corrections**: anything the user had to fix or redirect

Classify each:
- `systemic` — will recur on similar tasks (worth a rule)
- `one-off` — specific to this project/context (skip)

### Step 2 — Update Rules

For each systemic learning:

1. **Already in rules.md** → increment `hit_count`, update `last_triggered`
2. **New pattern** → add to appropriate gate section:
   ```markdown
   - [ ] **R<N>: <title>** — <instruction>
     - *Source*: <what happened> (<project> <date>)
     - *Lane*: <applicable lane(s)>
     - *Hit count*: 1 | *Last triggered*: <date>
   ```
3. **Rule not triggered this session** → leave as-is

### Step 3 — Bloat Guard

If rules.md exceeds 30 rules:
1. Sort by `hit_count` ascending
2. Remove lowest-count rules until at 30
3. Log: "Pruned N low-value rules"

### Step 4 — Demotion Check

Rules not triggered in 10 sessions → demote:
1. Move to `## Demoted` section
2. If demoted rule triggers again → promote back with reset count
3. Demoted section pruned to max 10 rules

---

## Rule Quality Standards

Good rules are:
- **Actionable**: tells you what to DO, not just what happened
- **Gate-bound**: tied to a specific checkpoint where it's checked
- **Lane-aware**: specifies which task types it applies to
- **Evidenced**: includes what went wrong and when

Bad rules (don't save):
- Obvious best practices (already in PRINCIPLES.md)
- Project-specific quirks (put in project CLAUDE.md)
- One-off environment issues (not systemic)
