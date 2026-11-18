# /build — CodeLoom Forward Development (Agentic SDLC)

Claude Code CLI is the orchestrator. CodeLoom is the **notebook** (document source) + the
**record/display**. `/build` turns a notebook of documents into a working, tested app — forward
development (intent → code), with the human gated **here in this console** at every stage, and each
stage's output surfaced in the CodeLoom UI as it's produced.

`/build` **leverages `/orchestrate`** for the heavy code-gen — it does not replace it. It is a peer of
`/migrate` (which runs backward: code → intent); `/build` runs forward: docs → code.

## Prerequisites

**What the work needs**: documents describing what to build. A directory of them is enough.
Empty source, no build — that rule stands however they are stored.

**What CodeLoom adds**: the notebook makes those documents *searchable* rather than read in
full, and the Jobs page shows the gates. Without it, "read in full" is the only fallback left —
on every stage — which is the same unbounded read that cost 200M tokens on `/enhance`.

So build the index first, with or without CodeLoom:

```bash
~/.claude/commands/orchestrate/bin/docmap.sh --notebook <dir>
```

It writes `.claude/project/docmap.md`: every heading and requirement id with its line number.
Read it once. Then every stage opens the two or three sections it needs and **cites the
`path:line` it used** — see `shared:grounding-discipline`.

`/build` is greenfield, so it barely touches the code Fabric; of all these flows it is the least
affected by CodeLoom's absence.

## Recording and gates

The **gates are the point of this skill** — a human approves each stage before the next begins.
They happen whether or not CodeLoom is running; only where the decision is *recorded* changes:

| | with CodeLoom | without |
|---|---|---|
| start a run | `codeloom_start_build(project_id=<notebook_id>)` → `run_id` | create `./.build/run-<date>.md`; its path is the run id |
| stage awaiting review | `codeloom_record_stage(run_id, "<gate_id>", status="pending", …)` | append `## <gate_id> — PENDING` with the artifact path, then **stop and ask the human** |
| stage approved | `codeloom_record_stage(run_id, "<gate_id>", status="approved")` | append `## <gate_id> — APPROVED <timestamp>` |

**Never skip a gate because there is nowhere to report it.** Losing the Jobs page costs
visibility; losing the gate costs the guardrail, which is why this flow exists rather than just
asking for the code directly.

## Usage

```
/build [init] --project <notebook_id> [--output <dir>]
```

- `init` (default) — start the build, walk the stages.
- `--project <notebook_id>` — the notebook (knowledge project) that is the doc source. Required.
- `--output <dir>` — where code/artifacts are written. Default `build-output/<notebook_id>/`.

## The model (read this first)

- **Console = the conversation + the gates.** You review and approve each stage right here.
- **CodeLoom = the ledger + display.** Every stage is reported so the UI (Build → the notebook) shows
  the stage timeline + artifacts as they land. The UI is display-only for now.
- **The notebook is the source of truth.** Every stage grounds in it (`codeloom_search_knowledge`) and
  in the artifacts earlier stages produced — so Design builds on the approved Plan, not a stale start.

## Step 0 — Start + guard

1. `codeloom_start_build(project_id=<notebook_id>)`.
   - Error `notebook is empty …` → tell the user to upload docs in the CodeLoom UI first, then STOP.
   - Else → record the returned **`run_id`**. Every `codeloom_record_stage` call uses it.
2. Ground once: `codeloom_search_knowledge(<notebook_id>, "goals scope requirements constraints users")`.
   Read the docs. This is the source for every stage below.
3. Resolve `<output>` = `--output` or `build-output/<notebook_id>/`. `mkdir -p` it.
4. **Local git backbone + layout** (credential-free — LOCAL only, never a remote):
   - `<project>` = the project's **top-level folder** (the parent that holds the app + its
     requirement/design). `<output>` = where **code** is written (the app, e.g. `<project>/<app>/`).
   - **Requirement + design artifacts live at the PROJECT level, not buried in the app:**
     - `<project>/requirement/` — the authored **`brd.json`** (persisted into the shared BRD tables in
       Stage 2; the reviewable document + workbook come from the shared `/brd` layer, not a file here) +
       `PLAN.md` / `COVERAGE.md` / `DESIGN.md` (+ `DESIGN.docx`) / `TEST_RESULTS.md` (the human narrative).
     - `<project>/design/` — **design references** (a design guide, `design.md`, a Figma link file, or
       an HTML prototype): stored + rendered + realized by Design — NEVER chunked/embedded.
     - `<output>/` (the app) — generated **code**; `<project>/docs/` — knowledge that grounds Plan/BRD.
   - `mkdir -p <project>/{requirement,design,docs}`. If `<project>` is not a git repo, `git init` it.
   - Each approved stage's artifact is committed + tagged LOCALLY (see the loop). **Never `git push`**
     — a remote is the human's manual, opt-in step.

## The stages (drive 1–6 now; 7–9 are later)

**For EVERY stage, follow this loop:**
1. **Ground** — re-read the notebook + the prior stages' artifacts (read from `build/` — the approved
   intent survives there; never start from a stale copy).
2. **Produce** the artifact — write it under `<output>/build/` (docs/specs) or `<output>/src/` (code).
3. **Report it as pending** — `codeloom_record_stage(run_id, "<gate_id>", status="pending",
   output="<one-line>", artifact_ref="<path>")` — the UI now shows "awaiting your review in the console".
4. **Gate the human here** — `AskUserQuestion`: **Approve** · **Revise** (collect feedback → re-produce → back to 3).
5. **Report approved** — `codeloom_record_stage(run_id, "<gate_id>", status="approved")`.
6. **Commit + tag LOCALLY** (version every approved stage; the git history is the build's audit trail):
   ```
   cd <output> && git add -A && git commit -m "build(<gate_id>): <one-line>" && git tag build/<run_id>/<gate_id>
   ```
   Prefer the **provenance MCP** when available (`generate_commit_context` → `git commit` →
   `mark_committed`) so the commit is attributed to this session. **Never `git push`.** On a *Revise*,
   just re-produce and re-commit — the edit → commit → re-read loop keeps the repo the source of truth.

### Stage 1 — `intake` · Request Intake
Distill from the notebook: what to build, scope, constraints, users. Confirm the request with the human.
Artifact: a one-line request (no file needed). Report `output="<request>"`.

### Stage 2 — `plan` · Analyze & Plan  → **the BRD**
Produce the plan: **capabilities → user stories → Given/When/Then acceptance criteria**, traced to the
notebook. This is the richest stage — the enterprise "BRD". Gate carefully.

**The BRD is the platform's shared `/brd` artifact — author it, then persist it into the shared BRD
tables** (do NOT reinvent a Build-flow-only BRD file format). The Build flow is *forward* (docs → BRD);
`/brd` normally recovers a BRD *reverse* from code, but the storage + artifact layer is the same.

1. **Author the canonical BRD dict** (this stage's LLM job, grounded in the notebook) and write it to
   `<project>/requirement/brd.json`. Author **every collection** — each one lights up a workbook tab, so
   a thin BRD leaves tabs empty. Ground it all in the intake docs (invariants, chosen stack, design):
   ```json
   { "capabilities":[{"id","name","description","priority","scope"("IN"|"PARTIAL"|"BYPASSED"),"reason"}],
     "stories":[{"id","capability_id","as_a","i_want","so_that"}],
     "acceptance_criteria":[{"id","story_id","given","when","then","rule_refs"(→ business_rules ids),"unit_refs"}],
     "coverage":[{"requirement","status"("IN"|"PARTIAL"|"BYPASSED"),"reason","backing"}],
     "business_rules":[{"id","text","severity"("critical"|"major"|"minor"),"invariants":[{"kind","verbatim","meaning"}],"target_text"?,"design_category"?,"design_refs"?}],
     "design_decisions":[{"id"("A1"…),"category"("architecture"|"data-model"|"security"|"presentation"|"integration"|"cross-cutting"),"source_pattern","target_decision","rationale"?,"applies_to"?}],
     "target_brief":"…","target_stack":{"languages":[],"frameworks":[],"versions":{}},
     "manifest":[{"source_type","count","target_language","target_detail","version","confirmed","reasoning"}],
     "mvps":[{"id","capability_id","name","priority","description","status"}] }
   ```
   - **business_rules** = the app's **invariants / non-negotiables** (from the intake docs). Each AC's
     `rule_refs` cites the business-rule ids it realizes → the Business Rules, Requirements & Summary tabs
     all light up + traceability holds.
   - **design_decisions** (A–F) = architecture / data-model / security / UI rationale.
   - **target_stack + manifest** = the chosen stack (for a *completed* app, the real one) → Target Stack tab.
   - **mvps** = one per capability (or delivery slice) → MVP Plan tab; the writer aligns each story's MVP.
   - `coverage`/`scope`/`so_that` (no shared column) are stashed losslessly in JSONB by the writer.
   - **RED Gaps stays empty** — it measures *existing-code* completeness (units with no requirement); a
     forward/authored BRD has no code units, so that one tab is honestly blank. Everything else populates.
2. **Persist it into the shared BRD tables** — one MCP call:
   ```
   codeloom_persist_build_brd(project_id=<notebook_id>, brd=<the brd.json dict>)
   ```
   This maps capabilities/stories/AC into `brd_documents`/`brd_capabilities`/`brd_stories`/
   `acceptance_criteria` (via `core/understanding/brd_forward.py`), returns `{brd_id, counts}`, and is
   **replace-on-re-author**. From here the BRD is the shared `/brd` document — the same one `/migrate`
   and `/test` consume.
3. Also write a readable **`<project>/requirement/PLAN.md`** (a `COVERAGE.md` too if you narrowed scope).

Report `output="<N capabilities, M stories>"`, `artifact_ref="<project>/requirement/brd.json"`.

**Review + revise — through the shared BRD surface (no Build-flow-only tooling):**
- The **UI Plan stage** renders the shared **`BrdPanel`** (keyed on the notebook project): the BRD
  **document** (`GET /api/understanding/{project_id}/brd`, `render_brd_markdown`) + the rich
  **workbook** (`GET …/workbook.xlsx`, `build_workbook` — Functionality / Requirements / Coverage / …),
  with **Download → edit in Excel → Upload → validate → baseline** (`…/workbook/validate` +
  `…/workbook/baseline`). This is the SAME review flow the Understanding tab uses.
- To revise the *authored* content, re-edit `brd.json` and re-run `codeloom_persist_build_brd` (replace),
  or edit the workbook and baseline it via the shared validate/baseline endpoints.

### Stage 3 — `design` · Design & Specs
From PLAN + notebook + the Stage-2 BRD: a **text-intensive architecture design**, structured with the
**canonical arc42 12-section template, tailored for forward engineering**. The **BRD holds the
requirements** (capabilities, stories, AC, business rules); this DESIGN is the **architecture** — it
*references* the BRD for the "what" and describes the "how" (don't restate the business rules here).
Write `<project>/requirement/DESIGN.md`. Report `artifact_ref="<…>/DESIGN.md"`.

1. **Scaffold the arc42 structure**:
   ```
   python -m codeloom.core.build.design_arc42 scaffold "<Project Name>" <project>/requirement/DESIGN.md
   ```
   Empty skeleton — one `## N. <section>` per arc42 section (Introduction & Goals · Constraints · Context
   & Scope · Solution Strategy · Building Block View · Runtime View · Deployment View · Crosscutting
   Concepts · Architecture Decisions · Quality Requirements · Risks & Technical Debt · Glossary), each
   with a one-line intent.
2. **Author each section, text-intensively**, grounded in the notebook + the Stage-2 BRD (do NOT invent):
   §4 Solution Strategy + §9 Architecture Decisions draw on the BRD's design decisions; §8 Crosscutting
   on the DTOs/security/error model; §7 Deployment on the chosen stack; §10 Quality on the BRD's
   invariants-as-quality-scenarios. Replace every intent line with real prose — depth over brevity.

**DESIGN is prose → its editable projection is Word** (the prose twin of the tabular BRD's Excel):
also export **`DESIGN.docx`** from the markdown (`DESIGN.md` stays the git-diffable canonical form):
```
python -m codeloom.core.build.design_docx to-docx <project>/requirement/DESIGN.md <project>/requirement/DESIGN.docx
```
The UI's Design stage exposes this round-trip — **Download DESIGN.docx → edit in Word → re-upload**
(`POST …/gates/design/design-docx` → `parse_docx` writes back to `DESIGN.md`). docx→md is best-effort
(Word carries formatting markdown can't), so `DESIGN.md` remains the source of truth — never hand-merge.

**Design references** — provisioning + manifest:
1. **Scan** `<output>/design/` for provisioned references. Classify each by name/content:
   - `*.html`/`*.htm` → `html-prototype` (the experience contract to match 1:1).
   - `design.md` / any `*.md` → `design-md` (a design brief — a target, not a RAG chunk).
   - `*tokens*.json` / any `*.json` → `brand-tokens` (org palette/fonts → seeds the design system).
   - a `figma*` file or a `*.url` whose content is a figma link → `figma` (resolve via the Figma MCP).
   - image extension → `image`; anything else → `file`.
   (Provisioned via the CodeLoom UI's Design-references upload, or dropped into `design/` by hand.)
2. **Write/update `<output>/build.manifest.json`** — the typed index of the references:
   ```json
   { "run_id": "<run_id>",
     "design_references": [ {"kind": "html-prototype", "path": "design/prototype.html"},
                            {"kind": "brand-tokens",   "path": "design/brand-tokens.json"},
                            {"kind": "figma",          "url":  "https://www.figma.com/file/…"} ] }
   ```
   (File paths use `path`; a Figma link uses `url`. The file is the source of truth for the UI panel.)
3. **Realize vs generate:**
   - **Provisioned → realize *them*** — the HTML prototype is the experience contract; a Figma link →
     1:1 via the Figma MCP (`get_design_context`); brand tokens → expand to the design system.
   - **Nothing provisioned → generate** the design (via the `frontend-design` skill + any brand tokens).
   Design references are rendered/targeted — **never embedded**.

### Stage 4 — `build` · Dev & Build
Invoke **`/orchestrate`** grounded in the notebook + PLAN + DESIGN to produce code + unit tests:
```
/orchestrate "<request>. Build per PLAN.md + DESIGN.md in <output>; <db choice>; seed mock data;
a REST API + tests; verify it runs." --lane greenfield --skip-intake --no-git --tools auto
--notebook <notebook_id>
```
The `--notebook` flag makes `/orchestrate` ground Plan/Craft in the notebook + read PLAN.md/DESIGN.md
(see orchestrate.md → "CodeLoom Context Fabric grounding").
Report `output="<files, tests, pass/fail>"`, `artifact_ref="<output>"` (the code dir).

### Stage 5 — `review` · Code Review
Summarize the change / open a PR (if git). Human reviews. Report the PR/diff summary.

### Stage 6 — `verify` · Test & Validate
Run the suite; fix failures (Fix loop); write `<output>/build/TEST_RESULTS.md`. Report `output="<N passed / M
fixed>"`, `artifact_ref="<output>/TEST_RESULTS.md"`. On approval, pass **`run_status="done"`** to
complete the run.

### Stages 7–9 — Deploy · User Validation · Operate
Declared in the SDLC but **not driven in v1** (they need CI/CD + environments). Skip.

## Finish

Print: `✅ Build complete — {stages} stages. View in CodeLoom → Build → {notebook}.`

## Quality standards (non-negotiable)

- **Ground everything in the notebook** — never invent requirements the docs don't support.
- **Honest reporting** — a failed test, a gap, a deviation is reported to the stage, never hidden.
- **The human gates every stage** — no stage advances without an explicit Approve in this console.
- **Leverage `/orchestrate`** for code-gen; don't re-implement it.

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
