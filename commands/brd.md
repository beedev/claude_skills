# /brd — Recover the Business Requirements Document from code

First-class capability. Produces the **Business Requirements Document** (capabilities → user
stories → Given/When/Then acceptance criteria, each traced to canonical business rules and
source units) from a project's deep analysis, and stops at the bidirectional completeness gate.

`/brd` is the **shared requirement spine** of the platform: it stands directly on ingest +
deep analysis, and both `/migrate` and `/test` consume its output. Run it to see what the system
understood before committing to a rebuild or a test suite, or to regenerate after re-analysis.
It never transforms or tests code.

**What the work needs**: an existing system, and a way to examine it one part at a time.

**What CodeLoom adds**: deep analysis. The BRD is built from `deep_analyses` — per-entry-point
summaries computed once — rather than from raw source, which is precisely what makes recovery
affordable.

**Without it, recovery is still possible but must be bounded.** Work module by module: locate a
module, read only it, extract its rules, record them, move on. Never hold the system in context
at once. This is the flow where ignoring `shared:grounding-discipline` is most expensive — read
it before starting, and expect a slower, coarser BRD than the analysed path gives.

---

## Step 1 — Select project

`codeloom_list_projects` → if one project, confirm; if many, `AskUserQuestion` to pick.

## Step 2 — Generate (one-shot)

`codeloom_generate_brd(project_id)`. Chains: flatten deep-analysis rules → refine (dedup +
triage, drop trivial/test) → LLM capability synthesis → stories with Given/When/Then acceptance
criteria → bidirectional completeness check. Heavy (multiple LLM calls); allow a minute or two.

If it errors:
- `no rules — run deep analysis first` → tell the user to run deep analysis, stop.
- `no LLM configured` → environment issue, stop.

## Step 3 — Present the completeness gate (RED-first)

Lead with the RED gaps, never a percentage. RED = business-logic units mapped to no requirement
— the real human review.

```
→ BRD recovered: {capabilities} capabilities · {stories} stories · {rule_coverage_pct}% rules covered
  Completeness gate: forward {forward_fidelity}% · reverse {reverse_coverage}%
  ⛔ RED gaps ({red_count}):
     - <qualified_name>  (<file>)
```

Then offer the full document: `codeloom_get_brd(project_id)` → `markdown`. Write it to
`migration-output/<project>/BRD.md` so the user can open and edit it. The same content is
viewable in-app (Project Wiki → BRD, read-only) and downloadable as the migration workbook
(`/api/understanding/{project_id}/workbook.xlsx`); the editable download → upload → baseline
approval round-trip lives in the Understanding tab, not here.

## Step 4 — Review / accept

`AskUserQuestion`:
- **Looks good** — record `brd_id`; done. (`/migrate init` and `/test init` will reuse it.)
- **Regenerate** — e.g. after re-running deep analysis with richer prompts → back to Step 2.
- **Inspect a capability** — `codeloom_get_story_context(project_id, capability=...)` or
  `codeloom_get_business_rules(project_id, capability=...)` to drill in.

Stop here. This skill never transforms or tests code — it hands the recovered requirements to
whatever runs next.

## Notes

- **One-shot by design**: the BRD is generated once, not iterated to convergence. The gate
  reports RED gaps + uncovered rules honestly rather than hiding them behind a score.
- **Invariants**: rules carry verbatim invariants (formulas, constants, thresholds) — only
  populated when deep analysis ran with the schema-v2 prompt. If empty, invariants still live in
  the rule text; re-run deep analysis to populate the structured field.
- **Enumerator, not oracle**: the BRD is a strong, traceable *enumeration* of behaviors + exact
  invariants — trust it to trace and to carry invariants verbatim, but human-review the RED gaps
  and the semantic paraphrase. Downstream (`/migrate`, `/test`) uses the source as ground truth,
  not the BRD prose, for correctness.
- **Small projects**: `/migrate init` skips the BRD automatically for small codebases; this
  standalone skill will still generate one on request.
- **`/migrate brd`** is a thin alias for this skill (backward compatible).

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
