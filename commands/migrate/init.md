---
description: /migrate init — pick the project, take the brief, gather intel, design the architecture, cluster MVPs, get the plan approved
---

# /migrate init — Project Discovery, Architecture, MVP Planning

Phase skill for `/migrate init`. Loaded by the dispatcher when subcommand is `init` (default).
Each step ends with an **exit checklist** — copy it into CHECKPOINT.md `## Step checklist`, tick every
item (or mark it N/A with a reason), and only then start the next step.

## Contents
1. Step 1 — Project selection
2. Step 2 — Migration brief (decisions, business context, lane architecture gates)
3. Step 2.5 — Reverse-engineering doc
4. Step 2.6 — BRD + approval (larger projects)
5. Step 3 — Intelligence gathering (intel, imports, units, lanes, registry, notebooks)
6. Step 4 — Architecture reasoning + migration manifest
7. Step 5 — MVP clusters + functional specs
8. Step 5.5 — Uncovered file audit
9. Step 6 — Plan approval (the main gate)
10. Step 7 / 7.5 — Save to CodeLoom, write CHECKPOINT.md
11. Step 8 — Begin transforms

## Prerequisites

CodeLoom MCP server running. Verify: `codeloom_list_projects`.

---

## Step 1 — Project Selection

1. `codeloom_list_projects` — display formatted table (name, ID, file count).
2. If exactly 1 project: auto-select, confirm with user.
3. If >1 projects: `AskUserQuestion` — pick by number.

**Exit checklist — Step 1**
- [ ] One project selected, and its `project_id` recorded

## Step 2 — Migration Brief (AskUserQuestion)

Collect migration decisions and business context that tooling cannot auto-detect.

**Phase 2a — Migration Decisions** (single multi-question call):

```
Q1: Migration goal? (free text — what are you migrating to and why?)
Q2: Target stack — TypeScript + Express / Python + FastAPI / Java + Spring Boot / .NET Core / Other
Q3: Migration style — Strangler Fig / Big Bang / Hybrid
Q4: Output directory — migration-output/<project_id>/ (Recommended) / Custom path
```

**Phase 2b — Business Context** (AskUserQuestion):

```
Q5: How would you like to provide business context?
    - Here in CLI (answer a few questions now)
    - Web UI (fill form in browser, then /migrate resume)
    - Skip (no business context)
```

**If "CLI"**: Ask Q6-Q11 in one call:
- Q6: Dead/unused programs to skip? (list or "none")
- Q7: Processing volumes — daily record counts for key batch jobs?
- Q8: External integrations — queues, files, shared databases?
- Q9: Known landmines — undocumented rules, workarounds?
- Q10: Compliance — PCI-DSS / SOX / GDPR / None / Other
- Q11: Deployment platform — AWS / Kubernetes / Azure / On-prem / Not decided

Then write `MIGRATION_BRIEF.md` and continue to Step 2.5.

**If "Web UI"**: Save draft plan via `codeloom_save_plan` with `status=draft`. Print instructions. STOP.

**If "Skip"**: Continue to Step 2.5 (no MIGRATION_BRIEF.md).

**Phase 2c — Write `MIGRATION_BRIEF.md`** (skip if no business context):

```markdown
# Migration Brief: <project_name>
Generated: <date>

## Migration Decisions
- **Goal**: <Q1>
- **Target Stack**: <Q2>
- **Strategy**: <Q3>

## Business Context
- **Dead Code / Skip List**: <Q6>
- **Processing Volumes**: <Q7>
- **Compliance**: <Q10>

## Integration Boundaries
<Q8>

## Known Landmines
<Q9>

## Target Environment
- **Deployment**: <Q11>
```

**Phase 2d — Lane Architecture Gates** (if the active lane defines them):

Some lanes inject **architecture-strategy gates** here that tooling cannot infer — record each answer in `MIGRATION_BRIEF.md` and honor it in Step 4 (manifest) + Step 5 (clustering). They default safely if unanswered.
- e.g., `php-to-springboot` **and** `struts` (both target Spring Boot): **Frontend Strategy Gate** (`frontend_strategy`: thymeleaf/react/angular/nextjs/none), **Backend Architecture Gate** (`backend_architecture`: monolith/microservices), **Build System Gate** (`build_system`: gradle/maven — default gradle), and **Target Platform Gate** (`spring_boot_version` default *latest*, `jdk` default 21, `packaging` default jar, `config_format` default yaml, `language` default java — the Foundation is scaffolded via the **Spring Initializr API**, so versions are never hardcoded and stay current). The Struts lane mirrors `frontend_strategy` into `target_stack.view_layer` (thymeleaf/react/angular/nextjs, with `none → rest`), which its CodeLoom code lane reads to pick the deterministic view generator.
- If a gate selects an option that activates another lane (e.g., `backend_architecture: microservices` → load `@lanes/microservices-decomposition.md`), load it now so it shapes Step 3 intel-gathering, Step 4, and Step 5.
- Auto-recommendation: if the project notebook / TDD names the option (a frontend framework, or specific services / a microservices mandate), mark it `(Recommended)` when presenting; docs override default ordering. The user still makes the final choice.

**Exit checklist — Step 2**
- [ ] Goal, target stack, style and output directory recorded
- [ ] Business context captured in `MIGRATION_BRIEF.md`, or explicitly skipped (Web UI path stops here by design)
- [ ] Every architecture gate the active lane defines is answered or defaulted, and recorded in `MIGRATION_BRIEF.md`
- [ ] Any lane a gate activated (e.g. microservices-decomposition) is loaded

## Step 2.5 — Reverse Engineering Pre-Analysis (Auto-Generate)

Always generate a reverse engineering doc before migration. The 14-chapter analysis is vectorized into the RAG index, so every `codeloom_search_codebase` call during transform generation returns structured architecture knowledge alongside raw code — better context produces better migrations.

1. Check if a reverse engineering doc exists: `codeloom_list_reverse_docs(project_id)`
2. If no completed doc exists:
   a. Generate: `codeloom_generate_reverse_doc(project_id)` — blocks until complete (~60s)
   b. The doc is automatically vectorized into the RAG index for chat + search
   c. Print: `→ Reverse engineering doc generated (14 chapters, N chars)`
   d. If generation fails: print `⚠️ Reverse engineering doc generation failed. Migration will proceed but transform quality may be lower (no architecture enrichment in RAG) and accuracy report will lack risk cross-reference.` Continue to Step 3.
3. If a completed doc exists:
   a. Print: `→ Using existing reverse engineering doc (generated <date>)`
   b. If older than 7 days, regenerate automatically
4. Store `reverse_doc_id` in CHECKPOINT.md under `## Reverse Engineering` for use by compare phase

**How it helps migration**: Queries like "architecture overview", "business rules", "error handling patterns", or "integration boundaries" return pre-analyzed chapter content from the reverse doc alongside raw code chunks. This means Step 4 architecture reasoning and Step 6 transform generation receive richer context without extra MCP calls. Chapter 14 risks feed the risk cross-reference in `/migrate compare`.

**Exit checklist — Step 2.5**
- [ ] A completed reverse-engineering doc exists (generated or reused, regenerated if older than 7 days), or the failure is printed
- [ ] `reverse_doc_id` stored in CHECKPOINT.md `## Reverse Engineering`

## Step 2.6 — BRD Generation + Approval Gate (larger projects)

A recovered **Business Requirements Document** (capabilities → user stories → Given/When/Then acceptance criteria, each tracing to canonical business rules and source units) makes the rebuild requirement-driven instead of line-by-line. It also produces a **bidirectional completeness gate** so nothing in the source silently drops.

**Size gate — skip the BRD for small projects.** Read `unit_count` + COMPLEX-tier count from `codeloom_get_project_intel` (Step 3 also uses it; you may call it here first). Skip the BRD and go straight to file-based MVP planning when the project is small (heuristic: `total_units < 60` OR fewer than ~15 source files). Print `→ Small project — skipping BRD, using direct MVP planning.` and continue to Step 3. The BRD's value is grouping/traceability at scale; for a handful of files it is overhead.

**For larger projects:**

1. **Generate (one-shot):** `codeloom_generate_brd(project_id)`. This flattens deep-analysis rules → refines (dedup + triage, drops trivial/test) → LLM capability synthesis → stories with acceptance criteria → runs the completeness check. It returns a summary: `capabilities`, `stories`, `rule_coverage_pct`, and `completeness.{red_count, red_units, scores}`. Heavy (multiple LLM calls) — allow a minute or two. Requires deep analysis to have been run.
   - If it errors (`no LLM` / `no rules — run deep analysis first`): print the reason, note the BRD is unavailable, and continue to Step 3 (file-based planning). Never block the migration on BRD failure.

2. **Present the completeness gate (RED-first).** Show the RED gaps FIRST — these are business-logic units the analysis mapped to no requirement (the real review). Never lead with a percentage.
   ```
   → BRD recovered: {capabilities} capabilities, {stories} stories, {rule_coverage_pct}% rules covered.
     Completeness gate: forward {forward_fidelity}% · reverse {reverse_coverage}%
     ⛔ RED gaps ({red_count}) — business logic mapped to no requirement:
        - <qualified_name>  (<file>)
        ...
   ```
   The full document is readable via `codeloom_get_brd(project_id)` → `markdown` (also written to `<output_dir>/BRD.md` if you choose to save it).

3. **Approval (manual OR auto).** `AskUserQuestion`:
   - **Review the BRD** (open `BRD.md`, inspect RED gaps, edit/accept) — then continue.
   - **Auto-approve and continue** — the human chooses not to review; the machine completeness gate still ran and is recorded. (This is a valid, first-class choice.)
   - **Skip BRD** — discard and use file-based MVP planning.
   The BRD is NOT push-button perfect: the target is a strong, traceable requirement base a human dev team finishes — RED gaps and uncovered rules are surfaced honestly, not hidden.

4. On approval, store the `brd_id` in CHECKPOINT.md under `## BRD` and prefer **story-driven MVP clustering** in Step 5 (cluster by capability/story, `codeloom_get_story_context`) over pure file grouping. Target-driven ADD-ONS (new requirements not in the source) are allowed but must be labeled `addon` and are NOT counted against source completeness.

**Exit checklist — Step 2.6**
- [ ] Small project skipped with the message printed, OR the BRD was generated, its RED gaps shown first, and the user chose review / auto-approve / skip
- [ ] On approval, `brd_id` stored in CHECKPOINT.md `## BRD`

## Step 3 — Intelligence Gathering

Run all in parallel:

1. `codeloom_get_project_intel(project_id)` — language breakdown, unit count, existing plans
2. `codeloom_get_import_graph(project_id)` — import fan-in analysis: shared files + full import edges
3. `codeloom_search_codebase(project_id, "entry point main application startup")`
4. `codeloom_search_codebase(project_id, "authentication middleware API routes")`
5. `codeloom_search_codebase(project_id, "database configuration data models")`
6. `codeloom_list_units(project_id)` — paginate until exhausted (call until `page * page_size >= total`)
   - Group by: language, unit_type, file path prefix (first 2 segments)
   - Build `all_source_files` = complete set of every `file_path`

After gathering:
- **`shared_files`**: files with importer_count >= 3 — candidates for Foundation (MVP 0); the decision is made in Step 5.
- **`import_edges`**: used in Step 5.5 for coverage audit.

7. **Check existing asset strategies**: If most recent plan has `asset_strategies`, extract and honor them.

8. **Auto-detect migration lanes**: Check `detected_lanes` (confidence > 0.3) and `file_breakdown` for mainframe languages or webmethods. Load matching lane sub-skills. Log which lanes and why.

9. **Lane external dependency scan**: If the active lane defines cross-package or external dependency detection rules, apply them against the gathered unit metadata now. Store results as `external_deps` grouped by target package with I/O contracts. These feed into Step 5 MVP clustering (Foundation MVP) and Step 4 architecture reasoning.

10. **Shared Component Registry + Boomi Inventory** (webMethods lane only): read and follow Step 3.10 in `~/.claude/commands/migrate/lanes/webmethods-ref/init-steps.md`.

9b. **Reverse engineering context** (from vectorized doc):
   - `codeloom_search_codebase(project_id, "system architecture patterns processing")` — returns Ch 1+2 chunks
   - `codeloom_search_codebase(project_id, "error handling recovery patterns")` — returns Ch 9 chunks
   - `codeloom_search_codebase(project_id, "integration external systems")` — returns Ch 8 chunks
   These searches now return structured analysis alongside raw code, improving architecture reasoning.

11. **Knowledge notebooks** (project-specific + reference docs):

    a. **Project notebook** (auto-created with every code project):
       - `GET /api/projects/{project_id}/migration-notebook` or scan `codeloom_list_projects` for `parent_project_id == project_id`
       - This is the project-specific notebook — SOW, business rules, data models, mapping docs
       - If found and has documents (file_count > 0), store as `project_notebook_id`
       - If found but empty: print `→ Project notebook exists but is empty. Upload project-specific docs (SOW, data models, business rules) to enrich migration.`
       - Always store the ID regardless — user may upload docs mid-migration

    b. **Reference notebooks** (shared — config-driven or user-selected):

       **Config-driven auto-selection** (preferred):
       - If `shared-component-registry.<BOOMI_ACCOUNT_ID>.json` has a `reference_notebooks` section:
         - For each notebook entry, check if any `auto_select_when` pattern matches
           the source project name, detected cross-package dependencies (Step 3.9),
           or detected lane
         - Matching notebooks are auto-selected WITHOUT prompting the user
         - Print: `→ Auto-selected reference notebook: "<name>" (matched: <pattern>)`
         - Still show the full list so user can add more if desired

       **Fallback (manual selection)**:
       - `codeloom_list_projects` — filter to `project_type: "knowledge"` AND `parent_project_id IS NULL` (excludes project notebooks)
       - If none exist → print `→ No reference notebooks available.` → skip selection.
       - Display available notebooks:

       ```
       Available reference notebooks:
         1. PL1 Manual           (525 chunks)   id=e6c53ae6-...
         2. IBM CICS Redbook      (803 chunks)   id=8208d164-...
       * 3. Gates Common Services (3 files)      id=c09c23c0-...  [auto-selected]

       Add more notebooks? (comma-separated numbers, or "none"):
       ```

       **Auto-suggestion** (webMethods lane): If Step 3.9 detected cross-package
       dependencies and a reference notebook name matches the external package name
       (e.g., "Gates Common Services" matches GatesOracleBasware_Common calls),
       mark it as `(Recommended)` in the selection list.

       - `AskUserQuestion` — user picks by number. E.g., `1, 2` or `all` or `none`.

    c. Store in CHECKPOINT.md:

    ```
    ## Knowledge Notebooks
    ### Project Notebook
    | Name | Project ID |
    | carddemo — Migration Notebook | abc123-... |

    ### Reference Notebooks
    | Name | Project ID |
    | PL1 Manual | e6c53ae6-... |
    | IBM CICS Redbook | 8208d164-... |
    ```

    d. Print: `→ Project notebook: <name> (<N> docs) | Reference notebooks: N selected`

    e. **Boomi Standards grounding** (webMethods lane only): read and follow Step 3.11e in `~/.claude/commands/migrate/lanes/webmethods-ref/init-steps.md`.

**Exit checklist — Step 3**
- [ ] `all_source_files` is complete — `codeloom_list_units` paged to the end
- [ ] `shared_files` and `import_edges` computed
- [ ] Active lanes chosen, each with the reason logged
- [ ] External / cross-package dependencies recorded, if the lane defines a scan
- [ ] webMethods only: registry bootstrapped or read, and a REUSE/BUILD decision for every planned component in CHECKPOINT.md `## Shared Components`
- [ ] Project notebook id and chosen reference notebooks in CHECKPOINT.md `## Knowledge Notebooks`

## Step 4 — Architecture Reasoning

**Lane target sub-options** (before reasoning): if the active lane defines presentation/UI or other target sub-options (e.g. the Struts lane's *REST + React / REST + Angular / Thymeleaf* choice), present them via `AskUserQuestion`, honoring the lane's stated default. Record the choice in `ARCHITECTURE.md` and the migration manifest (e.g. `ui_target: react_spa | angular_spa | thymeleaf`). This choice shapes the final UI MVP in Step 5 — decide it now, before clustering. Per-target coding standards come from the lane's Context7 Lookup Maps (never model recall).

**Notebook enrichment** (before reasoning — skip any notebook with file_count == 0):
- If `project_notebook_id` has content → `codeloom_search_knowledge(project_notebook_id, "business rules data model requirements")` + `"integration boundaries external systems"` — inject SOW/business context
- If project notebook is empty → skip (no MCP call wasted)
- If reference notebooks exist → `codeloom_search_knowledge(<ref_id>, "architecture patterns migration approach")` — inject reference guidance

Read `MIGRATION_BRIEF.md` + intel from Step 3 + notebook passages. **Honor any lane architecture-gate choices** (Phase 2d) — e.g., `backend_architecture: microservices` makes the Migration Manifest per-service and adds a Service Catalog + Seam Report (per `@lanes/microservices-decomposition.md`); `monolith` keeps the single-`src/` manifest. Produce architecture document covering:

**Enriched context**: If reverse engineering doc is available, architecture reasoning receives pre-analyzed knowledge about system patterns, component architecture, integration boundaries, error handling, and technology stack. If project notebook has content (SOW, data models), architecture decisions are grounded in actual project requirements rather than inferred from code alone.

- Source summary: framework, patterns, key design choices
- Target architecture: how codebase maps to target stack
- **PK strategy**: check original data model (ER diagrams, VSAM key definitions). Document which tables use business keys vs surrogate IDs.
- Key transforms: high-value mappings
- DI strategy
- Target file structure: unified `src/` layout
- **Batch pipeline data flow**: trace inter-program files. Every intermediate store -> Foundation entity.
- Integration mapping: external systems -> target patterns
- Dead code exclusions from brief
- Volume-aware design: high-volume batch -> streaming/chunked
- Landmine annotations from brief
- Risks: anti-patterns, tricky patterns

**Migration Manifest** (per-source-type target proposal):

Use `source_type_inventory` from `codeloom_get_project_intel` (Step 3) and `source_type_context` from `codeloom_get_lane_info` to propose a target for each detected source type. Include in ARCHITECTURE.md as a Migration Manifest table:

```markdown
## Migration Manifest

| Source Type | Count | Proposed Target | Language | Reasoning |
|-------------|-------|-----------------|----------|-----------|
| cobol_batch_program | 12 | Service modules | Python | ... |
| jcl_sort_merge | 5 | Shell scripts | Shell | Native sort utility |
| jcl_compile_link | 3 | Skip | — | No equivalent needed |
| vsam_ksds | 4 | ⚠️ User choice | ? | Data migration strategy |
```

Rules for the manifest:
- Use the lane's `source_type_context` to understand what each source type IS
- Propose targets based on the user's stated target ecosystem + project context
- Mark high-confidence proposals (> 0.9) as ✅ Auto
- Mark medium-confidence proposals (0.7-0.9) as 🔍 Review
- Mark items that genuinely depend on user strategy as ⚠️ User choice (VSAM targets, BMS maps, Assembler)
- JCL SORT/MERGE → always shell script, NOT application code
- JCL EXEC PGM run → always shell/batch script wrapper
- JCL compile → always Skip

**Exit checklist — Step 4**
- [ ] `ARCHITECTURE.md` covers every bullet above that applies to this project, including the PK strategy and batch data flow
- [ ] Lane target sub-options chosen and recorded (e.g. `ui_target`)
- [ ] Migration Manifest has a row for every source type in `source_type_inventory`
- [ ] Every rule in `rules.md` Gate: init/architecture is satisfied

## Step 5 — MVP Cluster Definition + Functional Specs

**Before clustering**: by default, files with `importer_count >= 3` go to MVP 0 — later MVPs need them to compile. Keep such a file with a feature MVP instead when all its importers belong to that one feature, and say why in the spec.

Cluster based on:
- Natural module groupings (path prefixes, shared imports)
- Dependency order: independent first, orchestration last
- Priority: Foundation -> Core Domain -> Integrations -> Orchestration -> Tests
- Tests are a dedicated final MVP

**Microservices mode** (`backend_architecture: microservices`): clustering is **one MVP per service** (from the Service Catalog), not domain-packages-in-one-`src/`. Foundation = shared contracts/events/gateway/config; then per-service MVPs ordered by the dependency DAG; contract-first (a consumer MVP waits for the producer's REST/event contract). `@lanes/microservices-decomposition.md` owns the full rules.

**Asset-Strategy-Aware Clustering** (when asset_strategies exist):
- `no_change` -> EXCLUDE from all MVPs
- `keep_as_is` -> synthetic "Keep As-Is" MVP
- Active strategies -> cluster normally
- JCL sub-types: compile_link=SKIP, sort_merge/data_mgmt="Batch Utilities", application_run=with program's MVP, proc_invoke="Job Orchestration"
- COBOL categories: batch->standard, cics_online->"Online Services", copybook->Foundation

**Lane Quality Gates** (if active): run each gate against output, log pass/fail, blocking gates prevent completion.

For each MVP, produce a **functional spec**:

```
MVP <N>: <Name>
  Description: <coverage>
  Source files: [exact paths from codeloom_list_units]
  Target path: <output_dir>/src/<target-subpath>/
  Depends on: [MVP names or "none"]
  Why this order: <rationale>

  Functional Spec:
    Purpose: <one sentence>
    Key transforms:
      - <source pattern> -> <target pattern>
    Renamed exports (consumed by dependent MVPs):
      | Old symbol | New symbol | Old import path | New import path |
    Acceptance criteria:
      - All source functionality preserved
      - No source-stack imports remain
      - Compiles without errors
      - Exports match interface contracts
```

**Renamed exports table is mandatory** for MVPs migrating orchestrators, graphs, or shared modules.

**Exit checklist — Step 5**
- [ ] Every MVP has a functional spec with exact source paths, target path, dependencies and acceptance criteria
- [ ] MVPs are ordered so that nothing depends on a later MVP
- [ ] Shared files placed in Foundation, or kept with a feature for a stated reason
- [ ] Asset strategies honoured (`no_change` excluded, `keep_as_is` in its own MVP)
- [ ] Every rule in `rules.md` Gate: init/clustering is satisfied

## Step 5.5 — Uncovered File Audit

```
uncovered_files = all_source_files - union(source_file_paths across all MVPs)
```

Auto-assign by pattern:
- `*.test.*`, `*.spec.*`, `evals/` -> Tests MVP
- Config files (`tsconfig`, `package.json`, `Dockerfile`, `*.yml`) -> Foundation

Remaining uncovered: show to user, require explicit assignment or confirmed skip.

**Exit checklist — Step 5.5**
- [ ] `uncovered_files` is empty — every file is in an MVP or explicitly skipped by the user

## Step 6 — Plan Approval (the main gate)

Show full MVP list with specs + uncovered file decisions.

**Migration Manifest confirmation** (present from ARCHITECTURE.md):

```
→ Migration manifest (LLM-proposed):

  ✅ Auto (high confidence):
     <source_type> (<count>) → <target> (<language>)
     ...

  🔍 Review (lower confidence):
     <source_type> (<count>) → <proposed target> [override?]

  ⚠️ Your input needed:
     <source_type> (<count>) → [option1 / option2 / other]
```

User confirms or overrides manifest entries as part of the approval.

Ask:
- Approve as-is -> save and begin
- Adjust -> re-propose
- Cancel

**Exit checklist — Step 6**
- [ ] The user approved the plan (an "Adjust" loops back to Step 5)
- [ ] Every ⚠️ manifest row has the user's choice

## Step 7 — Save to CodeLoom DB + Write Artifacts

1. `codeloom_save_plan(project_id, target_brief, target_stack_json, architecture_doc, discovery_doc, output_dir, migration_brief, target_manifest)` — include the confirmed migration manifest as JSON array. Carry the gate choices in `target_stack_json`, including `"build_system": "gradle|maven"` (default gradle) and the Target Platform knobs (`"spring_boot_version"` or `"latest"`, `"jdk"`, `"packaging"`, `"config_format"`, `"language"`), so the saved plan records the chosen build tool + platform.
2. `codeloom_save_mvps(plan_id, mvps[...])` — `{name, description, priority, source_file_paths, depends_on_names}`
3. Write `SPEC.md` per MVP to `<output_dir>/<mvp-slug>/SPEC.md`
4. Write `SYMBOLS.md` to `<output_dir>/SYMBOLS.md` with per-MVP placeholders
5. Report: "Plan saved. N MVPs created."

**Exit checklist — Step 7**
- [ ] `plan_id` returned, and the gate choices are in `target_stack_json`
- [ ] `codeloom_save_mvps` reports a non-zero `file_count` for every MVP
- [ ] `SPEC.md` written per MVP, and `SYMBOLS.md` written

## Step 7.5 — Write CHECKPOINT.md

```markdown
# Migration Checkpoint
<!-- Auto-generated by /migrate. Do not edit manually. -->

## Identity
- project_name: / project_id: / plan_id: / output_dir:

## Target
- brief: / languages: / frameworks:

## Progress
- current_phase: transform
- last_completed_step: init-complete
- timestamp: <ISO>

## MVPs
| # | Name | ID | Status | Priority |

## Active MVP
- index: 0 / name: / mvp_id: / compile_result: untested

## Knowledge Notebooks
| Name | Project ID |
<!-- Empty if none selected -->

## Architecture Summary
<5-10 lines>

## Blockers
(none)

## Accuracy
(not yet run)

## Resume Instruction
Init complete. Run `/migrate run` to start transforming MVP 0: <name>.
```

Keep under 120 lines. This is the ONLY file read after `/clear`.

**Exit checklist — Step 7.5**
- [ ] CHECKPOINT.md has the identity, MVP table, notebooks and resume instruction, and is under 120 lines

## Step 8 — Begin Transforms

No prompt. Proceed directly to the `run` workflow (invoke `/migrate run`).
