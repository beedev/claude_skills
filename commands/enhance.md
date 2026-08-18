# /enhance — CodeLoom Enhancement (Agentic SDLC on EXISTING code)

Claude Code CLI is the orchestrator. CodeLoom is the **notebook** (SOW + design source) + the
**code Fabric** (the existing app, already ingested) + the **record/display**. `/enhance` takes a new
intent — a **SOW + a target design** — and grows an **existing** application to meet it. It is the peer
of `/build`: Build is greenfield (docs → new code); `/enhance` is brownfield (new intent → change to
code that already exists). The human is gated **here in this console** at every stage.

`/enhance` **leverages `/orchestrate`** for the heavy code-gen — in an **enhancement posture**
(`--lane feature`, targeting the existing repo), never a greenfield rewrite. It does not replace it.

## The one rule

**Build ON the structure that exists — never a parallel rewrite.** Every stage grounds in the code
Fabric (search, compiled context, import graph, blast radius) so the delta reuses existing components,
respects the dependency graph, and knows the blast radius before touching shared code.

## Prerequisites

- CodeLoom MCP server running. Verify: `codeloom_list_projects`.
- An **ingested CODE project** — the existing app you are enhancing (this is the code Fabric).
- A **notebook** (knowledge project) with the **SOW + design references** uploaded (the new intent).
  If either is missing, `/enhance` refuses to start — no existing code + no intent, no enhancement.

## Usage

```
/enhance [init] --code <code_project_id> --notebook <notebook_id> [--output <dir>] [--stop-at-prototype]
```

- `init` (default) — start the enhancement, walk the stages.
- `--code <code_project_id>` — the ingested existing app (the code Fabric). Required.
- `--notebook <notebook_id>` — the knowledge project holding the SOW + target design. Required.
- `--output <dir>` — where the branch/PR + artifacts are written. Default the existing repo's checkout.
- `--stop-at-prototype` — **halt after Design** (stage 4). The flow delivers the reconciled delta +
  the arc42 design + prototype and STOPS before touching code (per the KGI "stop at prototype" plan).

## The model (read this first)

- **Console = the conversation + the gates.** You review and approve each stage right here.
- **CodeLoom = the ledger + the two Fabrics.** The **notebook** is the *target* intent (SOW + design);
  the **code project** is the *current* reality (Fabric). Every stage is reported so the UI
  (Enhancement → the run) shows the stage timeline + artifacts as they land. Display-only for now.
- **The delta is the work.** Recover what the app does today → author the target from the SOW+design →
  reconcile → the **MISSING + EXTRA** buckets are the enhancement backlog. Nothing else gets built.

## Step 0 — Start + guard

1. `codeloom_start_build(project_id=<notebook_id>)`.
   - Error `notebook is empty …` → tell the user to upload the SOW + design in the CodeLoom UI, STOP.
   - Else → record the returned **`run_id`**. Every `codeloom_record_stage` call uses it.
2. Confirm the **code project** exists and is analyzed: `codeloom_list_projects` → find `<code_project_id>`.
   No ingested code → tell the user to upload + analyze the existing app first, then STOP.
3. Ground once, both Fabrics:
   - Intent: `codeloom_search_knowledge(<notebook_id>, "scope goals new requirements constraints")`.
   - Code: `codeloom_get_project_intel(<code_project_id>)` — stack, conventions, entry points.
4. Resolve `<output>` = `--output` or the existing repo's working checkout. It is an **existing repo** —
   do NOT `git init` a new one. Create a **feature branch** for the enhancement; every approved stage is
   committed + tagged LOCALLY on it (see the loop). **Never `git push`** — the human's opt-in step.

## The per-stage loop (EVERY stage)

1. **Ground** — re-read the notebook (intent) + the code Fabric (current reality) + prior stages'
   approved artifacts. Never start from a stale copy.
2. **Produce** the artifact.
3. **Report it as pending** — `codeloom_record_stage(run_id, "<gate_id>", status="pending",
   output="<one-line>", artifact_ref="<path>")` — the UI shows "awaiting your review in the console".
4. **Gate the human here** — `AskUserQuestion`: **Approve** · **Revise** (feedback → re-produce → back to 3).
5. **Report approved** — `codeloom_record_stage(run_id, "<gate_id>", status="approved")`.
6. **Commit + tag LOCALLY** on the feature branch (the git history is the enhancement's audit trail):
   ```
   cd <output> && git add -A && git commit -m "enhance(<gate_id>): <one-line>" && git tag enhance/<run_id>/<gate_id>
   ```
   Prefer the **provenance MCP** when available (`generate_commit_context` → `git commit` →
   `mark_committed`). **Never `git push`.** On a *Revise*, re-produce and re-commit.

## The stages

### Stage 1 — `intake` · Request Intake
Distill the **enhancement request** from the SOW + design references in the notebook: what new capability
is being asked for, scope, constraints, users. Name the **code project to enhance** and confirm it is the
right app. Artifact: a one-line request (no file needed). Report `output="<request> → enhance <app>"`.

### Stage 2 — `recover` · Recover  → **what the app does today**
Get the existing code's BRD — the *current* reality:
```
codeloom_get_brd(<code_project_id>)          # if a recovered BRD already exists
codeloom_generate_brd(<code_project_id>)     # else recover it now (reverse-BRD from code)
```
This is the baseline: capabilities / stories / rules the app **already** has. Report
`output="<N capabilities recovered>"`, `artifact_ref="<the recovered BRD>"`. Also fetch the recovered
**arc42 / reverse-doc** for the repo's conventions (`codeloom_get_reverse_doc(<code_project_id>)`) —
Stage 4 grounds its design in it so the delta matches the existing architecture.

### Stage 3 — `reconcile` · Reconcile  → **the enhancement delta**
1. **Author the TARGET BRD** from the SOW + design (this stage's LLM job, grounded in the notebook) —
   same canonical BRD dict shape `/build` uses (capabilities, stories, acceptance_criteria,
   business_rules, design_decisions, target_stack, manifest, mvps). Persist it:
   ```
   codeloom_persist_build_brd(project_id=<notebook_id>, brd=<the target brd dict>)
   ```
2. **Reconcile the design** against the target BRD: `codeloom_reconcile_design(...)`.
3. **Reconcile target ⋈ recovered** — target BRD (what we WANT) against the recovered BRD (what we HAVE):
   - **PRESENT** — in both → already done, leave it alone.
   - **MISSING** — in target, not in recovered → **build it** (new capability/story).
   - **EXTRA** — in recovered, not in target → **out of scope / to retire** (flag, don't silently drop).
   The **MISSING + EXTRA** buckets = the **enhancement backlog**. Everything else is untouched.
   Report `output="<P present / M missing / E extra>"`, `artifact_ref="<reconciliation>"`.
   **Gate: the human approves the delta** before any design or code. This is the pivotal gate.

### Stage 4 — `design` · Design & Specs  (the "stop at prototype" line)
An **arc42 architecture design for the DELTA only** — grounded in the recovered arc42/reverse-doc so it
matches the repo's existing conventions (same layering, same patterns), not a green-field ideal.
```
python -m codeloom.core.build.design_arc42 scaffold "<App> — <enhancement>" <output>/requirement/DESIGN_DELTA.md
```
Author each section text-intensively for the delta: how the MISSING capabilities slot into the existing
building blocks (§5), the runtime/data changes (§6/§8), the architecture decisions for the change (§9),
and the invariants the change must not break (§10). Export `DESIGN_DELTA.docx` for the Word round-trip
(`python -m codeloom.core.build.design_docx to-docx …`). Report `artifact_ref="<…>/DESIGN_DELTA.md"`.

**If `--stop-at-prototype`:** on approval here, pass `run_status="done"` to `codeloom_record_stage`,
print the stop-at-prototype summary, and STOP. The delta + design + prototype are the deliverable.

### Stage 5 — `build` · Dev & Build  → **the delta, ON the existing repo**
Invoke **`/orchestrate`** in an **enhancement posture** — `--lane feature` (NOT greenfield), targeting
the EXISTING repo, grounded in the code Fabric so it reuses components + respects the dependency graph:
```
/orchestrate "Enhance <app> in <output>: implement the MISSING backlog per DESIGN_DELTA.md.
Reuse existing components; respect the import graph; open a branch + PR." --lane feature --skip-intake
--notebook <notebook_id>
```
Before editing any **shared** code, know the impact:
- `codeloom_search_codebase(<code_project_id>, "<the thing to change>")` — find where it lives.
- `codeloom_get_compiled_context(...)` / `codeloom_get_mvp_context(...)` — the grounded context to edit against.
- `codeloom_blast_radius(<code_project_id>, <unit>)` — who breaks if you change it.
- `codeloom_get_import_graph(<code_project_id>)` — the dependency graph to respect.
Build **ON** the structure — extend, don't fork. Open a **branch + PR** (never commit straight to main).
Report `output="<files touched, tests, pass/fail>"`, `artifact_ref="<output>"`.

### Stage 6 — `review` · Code Review
Summarize the diff / open (or update) the PR. Human reviews the change against the delta + blast radius.
Report the PR/diff summary.

### Stage 7 — `verify` · Test & Validate
Run the suite (existing + new for the delta); fix failures (Fix loop); write `<output>/TEST_RESULTS.md`.
Confirm the **PRESENT** (untouched) capabilities still pass — the enhancement must not regress what
worked. Report `output="<N passed / M fixed / regressions: none>"`, `artifact_ref="<…>/TEST_RESULTS.md"`.
On approval, pass **`run_status="done"`** to complete the run.

## Finish

Print: `✅ Enhancement complete — {stages} stages. View in CodeLoom → Enhancement → {run}.`

## Quality standards (non-negotiable)

- **Ground everything in the code Fabric** — reuse existing components, respect the import graph, check
  the blast radius before editing shared code. Never invent structure the repo doesn't have.
- **Never rewrite what exists** — extend the existing app; a parallel greenfield build is a failure here.
- **Honest reporting** — a MISSING gap, an EXTRA to retire, a regression, a failed test is reported to
  the stage, never hidden.
- **The human gates every stage** — no stage advances without an explicit Approve in this console; the
  **Reconcile delta gate** is the pivotal one.
- **Leverage `/orchestrate`** (`--lane feature`) for code-gen; don't re-implement it.
