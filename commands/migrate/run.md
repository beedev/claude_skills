---
description: /migrate run — per-MVP transform loop, compile-gated, with completeness gates and learning capture
---

# /migrate run — Per-MVP Transform Loop

Phase skill for `/migrate run [--mvp <name>]`. No approval gates — fully automatic.
If `--mvp` omitted, runs ALL pending MVPs in priority order.
Each step ends with an **exit checklist** — copy it into CHECKPOINT.md `## Step checklist`, tick every
item (or mark it N/A with a reason), and only then start the next step.

**Lane loading**: re-read each active lane file (CHECKPOINT.md names them). If mainframe detected, also read @lanes/mainframe-transform.md. At Step 4, also open every file the lane lists under **Load at run** — the transform tables live there.

## Contents
1. Step 1 — Load context (checkpoint first)
2. Step 2 — Mark in progress
3. Step 3 — Pull source units, import audit · 3.4 deep analysis · 3.4b BRD + design · 3.5 notebooks
4. Step 4 — Batch transform (artifact-vs-requirement, UI design, Boomi gates)
5. Step 4.5 — Compile check (hard gate) + Foundation start-up
6. Step 4.9 — Transform completeness · 4.9b behaviour completeness
7. Step 5 — Validate, update symbols, save · 5.5 Boomi push (webMethods)
8. Step 6 — Next MVP · Step 7 — compare + refactor · Step 8 — learning capture

---

## Step 1 — Load Context (Checkpoint-First)

**Checkpoint resume** (preferred):
1. `Glob: migration-output/*/CHECKPOINT.md`
2. Read → extract plan_id, project_id, active MVP, resume instruction
3. `codeloom_list_mvps(plan_id)` → cross-check statuses (DB is source of truth)
4. If `--mvp <name>`: find that MVP. Otherwise: use active MVP from checkpoint.
5. Read `SYMBOLS.md` + active MVP's `SPEC.md`

**Fallback** (no checkpoint):
1. `codeloom_list_projects` → find project
2. `codeloom_get_project_intel` → pick most recent in_progress plan
3. `codeloom_list_mvps` → find MVP or collect all pending

Print: `→ Starting MVP <N>: <name> (<file_count> files, <unit_count> units)`

**Exit checklist — Step 1**
- [ ] Plan, project and MVP identified; checkpoint statuses agree with `codeloom_list_mvps` (the DB wins)
- [ ] `SYMBOLS.md` and this MVP's `SPEC.md` read

## Step 2 — Mark In-Progress + Update Checkpoint

1. `codeloom_start_transform(plan_id, mvp_id)` immediately.
2. Update CHECKPOINT.md: active MVP, status in_progress, resume instruction.

**Exit checklist — Step 2**
- [ ] `codeloom_start_transform` succeeded and CHECKPOINT.md shows this MVP in progress

## Step 3 — Pull Source Units + Build Import Context

1. For each unit_id in MVP: `codeloom_get_source_unit(unit_id)` → full source + file_path
   - **Per-unit is the source of truth — it always returns FULL source.** Prefer it.
   - If you instead pull a batch via `codeloom_get_compiled_context`, large units that
     exceed the token budget are **not** silently dropped: they are listed in the response's
     `deferred_units` array (and a `## DEFERRED UNITS` block in `context`). For **every**
     deferred entry you **MUST** call `codeloom_get_source_unit(unit_id)` to fetch full
     source before transforming that unit. **Never port a deferred unit from its signature
     alone.** Use the exact `unit_id` from the table (not the qualified_name).
2. Group by file_path
3. Read `SYMBOLS.md` — renamed-exports from all prior MVPs
4. Read MVP's `SPEC.md` — transform guidance
5. Read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json` — load shared component names,
   componentIds, and I/O contracts. When generating XML, use these componentIds directly
   in processId, connectionId, operationId attributes. Also read `## Shared Components`
   from CHECKPOINT.md as fallback.

**Import audit** — for each import in source files:
- Within this MVP → OK
- In Foundation (MVP 0) → OK
- In prior completed MVP → rewrite via SYMBOLS.md
- External package → keep as-is
- None of the above → **Gap**: migrate inline (< 50 lines) or create typed stub

**Exit checklist — Step 3**
- [ ] Full source in hand for every unit in the MVP — no unit known only by its signature, every `deferred_units` entry fetched
- [ ] Every import classified; each Gap migrated inline or stubbed

## Step 3.4 — Pull CodeLoom Deep Analysis (Business Context + Ground Truth)

`codeloom_get_mvp_context(plan_id, mvp_id)` — **direct DB fetch, no RAG** — returns CodeLoom's already-computed analysis of the SOURCE units in this MVP. Use it so the generator preserves business logic instead of re-deriving it:

- `deep_narratives` — LLM-analyzed business logic + business rules for this MVP's units. Prepend to the transform prompt as **BUSINESS LOGIC CONTEXT**; treat every listed business rule as an invariant to preserve exactly (do not re-infer from source text).
- `ground_truth_summary` — verified facts (entities, signatures, SP references). Use to reject hallucinated class/method/table names during generation.
- `integration_points` — cross-boundary ASG edges + boundary units. Use to keep call contracts intact across MVP boundaries.
- `lane_info` — confirms the active migration lane.

**Best-effort**: each field is empty if that analysis was never run on the source project (e.g. no deep analysis) — skip silently, never block. When a field IS present, it is authoritative: it OVERRIDES the LLM's own inference of what the source does.

## Step 3.4b — Pull BRD + Design (design-driven plans)

If a BRD + Design were produced at init (CHECKPOINT.md has a `## BRD` / `## Design` section, or
`<output_dir>/DESIGN.md` exists), the requirement spec for this MVP is its capability's **Business Rules +
design metadata** (+ stories/ACs) — the generalized requirement plus HOW it's realized in the target — not
raw source. A business rule is migration-invariant; the design decisions say how it becomes target code.

1. Identify this MVP's capability (from the story-driven cluster at init, or match the MVP name).
2. `codeloom_get_story_context(project_id, capability=<name>)` → stories + G/W/T acceptance criteria +
   `rule_refs` + claimed source units. (Lazy BRDs: `codeloom_decompose_capability(project_id,
   capability_id)`, then re-fetch.)
3. `codeloom_get_business_rules(project_id, capability=<name>)` → for each rule:
   - **`text`** = the generalized **Business Rule** — WHAT the system must do (the requirement).
   - **`invariants`** = values to preserve **BYTE-FOR-BYTE** (formulas, thresholds, reference codes,
     customer-facing messages). Never re-infer or rephrase.
   - **`design_refs`** = the design decision ids (e.g. `C1`, `F1`) that govern **HOW** this rule is realized
     in the target — resolve them against `<output_dir>/DESIGN.md` (the decision sheet).
   - **`business_change`** = present only when the target changes something a business user notices
     (masking, paging, focus-first-error…) — honor it. Empty = behavior identical to source.
4. Read `<output_dir>/DESIGN.md` (decision sheet) + `SCHEMA.md` (data model) once — `design_refs` point here.
5. Build the transform from: the **Business Rule** (what) + the **design decision** each `design_ref` names
   (how — from DESIGN.md / the lane's "Modernize the Mechanism" table) + the **invariants** (byte-exact) +
   any **business_change**, plus the acceptance criteria (each G/W/T is a contract). Preserve every
   invariant; realize each rule per its design decision; satisfy every AC.

**Best-effort**: no BRD/Design → skip silently, fall back to file/source-driven transform (Step 3.4).

## Step 3.5 — Knowledge Base Enrichment (if available)

Read `## Knowledge Notebooks` from CHECKPOINT.md. If entirely absent → skip to Step 4.

**3.5a — Project notebook** (skip if empty):
- Read `project_notebook_id` from CHECKPOINT.md `### Project Notebook` section
- If absent → skip to 3.5b
- Check file_count: `GET /api/projects/<project_notebook_id>` or recall from CHECKPOINT. If `file_count == 0` → skip to 3.5b (no docs uploaded yet, don't waste an MCP call)
- If has content, query for MVP-specific context:
  - `codeloom_search_knowledge(<project_notebook_id>, "<MVP name> business rules requirements")`
  - `codeloom_search_knowledge(<project_notebook_id>, "<source file names> data model mapping")`
- This returns project-specific docs (SOW, business rules, data models) — grounds transforms in actual requirements

**3.5b — Reference notebooks** (query for language/platform constructs):
- Read `### Reference Notebooks` section
- For each notebook:
  1. Scan this MVP's source code for constructs that benefit from reference docs
  2. `codeloom_search_knowledge(<project_id>, "<construct> syntax and semantics")` — max 2-3 queries, `top_k=3` each
  3. The notebook's content is coherent by topic — the query finds the best passages within it

**3.5c — Shared service wiring** (webMethods lane, if reference notebook selected):
For each shared component in CHECKPOINT.md `## Shared Components`:
- `codeloom_search_knowledge(<ref_notebook_id>, "<component_name> I/O contract DPP wiring componentId")`
- Extract: input DPPs, output DPPs, calling position, componentId, error handling expectations
- Tag: `[Gates Common Services] handleError expects dpp_errorMessage, dpp_sourceService`
These snippets override LLM assumptions about how to wire shared subprocesses.

**3.5d — Standards conformance** (webMethods lane — enforce the prescribed standards):
Read `<output_dir>/BOOMI_STANDARDS.md` (or CHECKPOINT.md `## Boomi Standards`, written by init Step 3.11e).
These naming rules, error-handling parity rules, and canonical process templates are a **required input**
to every BUILD component — not optional. When generating XML, conform to `BOOMI_STANDARDS.md`; on any
conflict, **the standards override LLM/plugin defaults**. (Skip only if no standards notebook was found.)

**Collect all passages** — max 3-5 per notebook, ~2K tokens total per notebook. Tag each:
```
[Project Notebook] Daily transaction volume: 1M records, batch window 02:00-06:00
[PL1 Manual] FIXED BIN(31) = 32-bit signed integer (1 sign + 31 value bits)
[CICS Redbook] Pseudo-conversational: RETURN TRANSID stores context in COMMAREA
```

Project notebook snippets inform *what* to build (requirements). Reference notebook snippets inform *how* to transform (language semantics). Both override LLM general knowledge when there's a conflict.

**Skip if**: No notebooks in CHECKPOINT.md at all.

## Step 4 — Batch Transform (Fully Automatic)

**LANE GATE**: If active lane has a complexity audit requirement (e.g., mainframe lane for programs > 1000 lines), run it BEFORE generating. If the audit requires a paragraph mapping table in SPEC.md and none exists, write one first.

**ARTIFACT-vs-REQUIREMENT GATE (every lane — modernize the mechanism, preserve the intent)**: Before writing target code for a program, classify each of its behaviors as a **business requirement** (validation logic, calculations, invariants, ordering/totals, state transitions, data relationships) or a **source-platform artifact** (3270 cursor positioning, PF/AID keys, screen attributes, COMMAREA carry, sequential/VSAM file read loops, intermediate work-files, SORT/control-break, fixed-width record codecs, WORKING-STORAGE scratch areas). Preserve requirements faithfully (invariants byte-for-byte); implement each artifact's **intent** with the target-native equivalent from the lane's artifact→native table — **never transliterate the old mechanism**. Do NOT reproduce a mechanism just because it is in the source: cursor flags → focus-first-error + per-field errors; file read loops → DB/repository/streaming queries (`ORDER BY` source key); work-files → DB tables; screen attributes/keys → component state/buttons. Treat any source-derived "no database/ORM"-style ground-truth note as a fact about the *source*, not a constraint on the target. **Exception:** a file/message exchanged with an external system is a real contract — keep the interface. Presentation artifacts (cursor, keys, attributes, paging) belong to the UI MVP, realized as UX — the backend returns structured per-field data, not presentation state.

**UI DESIGN GATE (SPA UI targets — react_spa / angular_spa)**: If the MVP being generated is the frontend/UI for a SPA `ui_target`, you MUST design the **UX** BEFORE writing frontend code — **UX (the task flows), not just UI (the visuals)**. For any React/Angular target, modern SPA-native UX is the DEFAULT (not an option): first design how the user accomplishes real tasks today — inline actions, live state, minimal navigation, **no navigate-away-to-continue** (e.g. add several items without going back each time) — then the screens that serve those flows + a design system (tokens + reusable components), then implement per the lane's Context7 map. Use the first available design capability (tool-agnostic): the `frontend-design` skill (Claude design, default), Paper, Figma, Stitch, or Magic. **Two things are a gate FAILURE: (1) a bland "hello-world" UI, and (2) a 1:1 screen-per-source-view port that reproduces the old page-per-action flow.** Rework before completing the MVP. Stay faithful to *scope* (every source capability preserved + reachable); modernize the *presentation*.

**BOOMI LANE GATE (webMethods only)**: Before generating ANY Boomi XML artifacts:
1. Resolve `<skill-path>` = `~/.claude/plugins/cache/boomi-companion/bc-integration/1.0.0/skills/boomi-integration`
2. `Read: <skill-path>/references/BOOMI_THINKING.md` — NON-NEGOTIABLE development philosophy
3. `Read: <skill-path>/references/components/process_component.md` — process XML structure
4. Read component-specific reference for EACH artifact type being generated (see webmethods.md § Plugin Integration § Required Reading)
5. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-groovy-patterns.md` — webMethods pub.* replacement patterns
6. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-validated-process.xml` — structural reference

Generate all output files using:
- Full source from Step 3
- Paragraph mapping table (if required by lane)
- SYMBOLS.md for import renames
- Architecture doc
- **Migration manifest** (from ARCHITECTURE.md): use per-source-type target decisions to determine output language/artifact for each source type in this MVP. E.g., JCL SORT → shell script, not Python; VSAM → user-chosen data store target; JCL compile → skip.
- MIGRATION_BRIEF.md (dead code, volumes, integrations, landmines)
- SPEC.md functional spec
- **CodeLoom deep analysis (from Step 3.4)**: BUSINESS LOGIC CONTEXT + business rules to preserve verbatim, ground-truth facts (reject invented names), and integration points. This is authoritative source semantics — when it conflicts with what the source text seems to imply, trust the deep analysis.
- Target stack conventions
- Lane-specific transform rules and quality gates
- **Knowledge base snippets** (from Step 3.5): authoritative language reference for source constructs, tagged with source name. When transforming unfamiliar syntax (PL/I, COBOL, RPG), prefer knowledge base content over LLM recall. Cite the reference when making non-obvious transform decisions (e.g., `[PL1 Manual] FIXED BIN(31) = Java int, not long`).
- **Batch processing rules**: streaming/chunked I/O, never load entire datasets. VSAM → user's chosen target from manifest. Preserve open→read→process→write→close semantics.
- **chub before external APIs**: `chub get <provider>/<api> --lang <lang>` for current docs

When rewriting imports: use SYMBOLS.md exhaustively. Never leave source-path imports.

Write all files to `<output_dir>/src/<target-path>`. Show summary table.

**Exit checklist — Step 4**
- [ ] The lane's **Load at run** files were read before generating
- [ ] Each behaviour classified requirement vs platform artifact; no old mechanism transliterated
- [ ] Every business rule and invariant from Step 3.4 / 3.4b is in the generated code, invariants byte-for-byte
- [ ] UI MVPs (SPA target): UX designed before code — not a 1:1 screen port, not a bland default UI
- [ ] No source-path imports left; renames taken from `SYMBOLS.md`
- [ ] Every rule in `rules.md` Gate: run/generation is satisfied (file count proves the files landed)

## Step 4.5 — Compile Check (Hard Gate)

Compile command by target stack:
- **TypeScript**: `npx tsc --noEmit`
- **Python**: `python -m py_compile` on all .py files
- **Java/Gradle**: `./gradlew compileJava`
- **Java/Maven**: `mvn compile -q`
- **.NET**: `dotnet build -q`

> **Java build-system selection**: read `build_system` from `MIGRATION_BRIEF.md` — **Gradle (default)** → `./gradlew compileJava`; **Maven** → `mvn compile -q`. The generated build file must match the gate choice.

**Pre-check**: Verify generated file count increased (`find src -name "*.java" | wc -l`). If count unchanged after generation, files may be in wrong directory.

Exit code 0 = pass. Else:
1. Parse errors, fix in-context (common: missing module → check SYMBOLS.md, type mismatch → align signature)
2. Re-run (up to 3 rounds)
3. If still failing: STOP chain. `codeloom_complete_transform` with status=failed. Update CHECKPOINT.md with blockers. Do not proceed.

**Foundation MVP only**: After compile passes, also run the application (Java: `./gradlew bootRun` for Gradle | `mvn spring-boot:run` for Maven — per `build_system`; or `npm run dev`) to verify Flyway migrations, Hibernate schema validation, and seed data. Kill after successful startup.

**Exit checklist — Step 4.5**
- [ ] Compile exits 0 (or the chain stopped after 3 rounds, with the blockers in CHECKPOINT.md)
- [ ] Every rule in `rules.md` Gate: run/compile is satisfied
- [ ] Foundation MVP only: every rule in `rules.md` Gate: run/seed-data is satisfied

## Step 4.9 — Transform Completeness Gate

**Every source file assigned to this MVP must be accounted for.** Before saving:

1. Get MVP source files: query `functional_mvps.file_ids` for this MVP (these were assigned during init)
2. Compare against output_files you generated
3. For each source file with NO corresponding output artifact, classify as one of:
   - **Dead code**: 0 steps, 0 calls, empty stub → add to CHECKPOINT.md "Dead Code" section
   - **Config-only**: scheduling config, property files → document as "folded into [target component]"
   - **Cross-package**: invokes/belongs to a different migration → document with package name
   - **No target equivalent**: source platform concept with no target equivalent → document reason
4. **All source files must be in one of**: output_files (migrated), dead code (excluded), or no-artifact (documented)
5. If any source file is unaccounted for: STOP and resolve before proceeding

Print reconciliation table:
```
Source files in MVP: N | Output artifacts: M | Excluded: K | Unaccounted: 0
```

**Exit checklist — Step 4.9**
- [ ] Unaccounted = 0
- [ ] Every rule in `rules.md` Gate: run/completeness is satisfied

## Step 4.9b — Behavior Completeness Gate (SOURCE → TARGET — MANDATORY)

File-level coverage (4.9) is NOT enough: a source file can be "covered" while its behavior is silently dropped (an `update` view folded into a SPA that never implements edit; a controller's `@Validations` not carried). This gate is **source-anchored** — enumerate what the source DOES, then prove each exists in the target. **Do NOT audit only what you built** (that can only confirm what's present is correct; it is structurally blind to what's missing).

1. **Build the source-behavior inventory** for THIS MVP's units (from `codeloom_get_source_unit` + `codeloom_get_mvp_context` deep analysis). Enumerate every:
   - **Endpoint / action** — verb + path + status codes (each Struts action / controller method / route)
   - **Validation rule** — required fields, ranges, formats (`@Validations`, `@Valid`, ActionForm `validate()`, min/max, regex)
   - **View / screen** — each JSP/template/page and the operation it exposes (list / show / **edit** / delete)
   - **Public operation / business rule** — each public method + each rule from the deep analysis
2. For EACH inventory item mark exactly one status:
   - **PRESENT** → name the target artifact that implements it
   - **MISSING** → not in the output (a GAP)
   - **INTENTIONAL** → deliberately dropped/changed — give the reason (dead code, source bug, target-choice deviation)
3. **Execute the active lane's Quality Gate Checklist** against the output (e.g. Struts lane: "every action path → `@RequestMapping`", "every ActionForm → validated DTO"). For views, gate on **capability, not screen count**: for a **SPA target**, every source view's *capability* must be reachable through the app's task flows — **NOT** a 1:1 screen-per-JSP mirror (that reproduces the clunky page-per-action flow and is itself a failure); for a **server-rendered target** (Thymeleaf), a template per source view. Any unmet capability = MISSING.
4. Print the source→target behavior table:
   ```
   | Source behavior                     | Kind       | Status      | Target / reason                 |
   |-------------------------------------|------------|-------------|---------------------------------|
   | POST /product (name req, amount>=1) | validation | PRESENT     | @Valid + @NotBlank/@Min         |
   | update.jsp (edit list)              | view       | MISSING     | —                               |
   ```
5. **GATE: any MISSING with no INTENTIONAL reason = FAIL.** Do NOT complete the MVP. Rework: generate the missing behavior, re-run this gate. Only PRESENT + reasoned-INTENTIONAL may pass.

Catching this per-MVP (not at the final `/migrate compare`) means gaps are fixed *during* the build, not discovered after "done". `/migrate compare` re-runs the same source→target check as the independent backstop.

**Exit checklist — Step 4.9b**
- [ ] The source-behaviour inventory covers endpoints, validations, views and business rules
- [ ] Zero MISSING without an INTENTIONAL reason
- [ ] The active lane's Quality Gate Checklist was run against the output, and every item passes

## Step 5 — Validate, Update Symbols, Save

1. `codeloom_validate_output` — print warnings, don't pause
2. Update SYMBOLS.md — replace placeholder for this MVP with actual renamed exports
3. `codeloom_complete_transform(plan_id, mvp_id, summary, output_files)` — no code content.
   Each entry in `output_files` MUST include `source_path` set to the **`file_path`** returned by
   `codeloom_get_source_unit` for the corresponding source unit — NOT the unit name. Example:
   `{"file_path": "src/main/java/Foo.java", "language": "java", "source_path": "cbl/FOO.cbl"}`.
   This enables the diff view to pair migrated files with their originals.
4. Update CHECKPOINT.md: MVP=migrated, compile=pass, advance to next MVP
5. Print: `✅ MVP <N> complete. Safe to /clear — will resume from CHECKPOINT.md.`

**Exit checklist — Step 5**
- [ ] `SYMBOLS.md` updated with this MVP's real renames
- [ ] `codeloom_complete_transform` called with `source_path` = the source **file_path** on every output entry, and no code content
- [ ] CHECKPOINT.md advanced to the next MVP

## Step 5.5 — Boomi Push (webMethods Lane Only)

**Skip if**: Lane is NOT webMethods, OR any of `BOOMI_API_URL`, `BOOMI_USERNAME`, `BOOMI_API_TOKEN`, `BOOMI_ACCOUNT_ID` env vars are missing.

**Trigger**: Runs once after ALL MVPs complete (after Step 6 loop finishes), not per-MVP.

**Pre-flight**: `bash <skill-path>/scripts/boomi-env-check.sh`

### Credentials (.env)
Plugin CLI tools require `.env` in the working directory (`pwd`). To avoid duplicating
credentials across every project, keep ONE real `.env` at `migration-output/.env` and
create a relative symlink in each project's workspace:
```bash
ln -s ../../.env <output_dir>/src-boomi/.env
```
The plugin's `load_env()` follows symlinks transparently. Never copy the file.

### Prerequisites
- All MVPs status = migrated
- All generated XML files in `<output_dir>/src-boomi/` using plugin directory conventions
- Root `folderId` known (from CHECKPOINT.md or ARCHITECTURE.md)
- `<skill-path>` resolved (see BOOMI LANE GATE)

### Push Workflow (Plugin CLI)

1. **Create project folder** (if needed):
   ```bash
   bash <skill-path>/scripts/boomi-folder-create.sh "<ProjectName>" --parent-folder-id "<folderId>"
   ```

2. **Load shared component registry**: Read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json`.
   Components with existing componentIds are REUSED, not re-created.

3. **Push in dependency order** (6 tiers):
   ```
   Tier 1: Profiles      → bash <skill-path>/scripts/boomi-component-create.sh <profile.xml>
   Tier 2: Connections    → create OR reuse from registry (skip if shared componentId exists)
   Tier 3: Operations     → create, wire connectionId from Tier 2
   Tier 4: Maps           → create, wire fromProfileId/toProfileId from Tier 1
   Tier 5: Leaf processes → create (no sub-process calls)
   Tier 6: Entry processes → create (calls leaf processes via componentId)
   ```

4. **After each create**: The CLI tool writes componentId back into the local XML file.
   Read the updated file to extract the ID for wiring into downstream components.

5. **For updates to existing components**: `bash <skill-path>/scripts/boomi-component-push.sh <file>`
   (hash-based change detection, sync state management)

6. **Write component-manifest.json**: After all pushes succeed, write manifest to
   `<output_dir>/src-boomi/component-manifest.json` with all pushed component names, IDs, types, and dependency tree.

7. **Update shared registry (MANDATORY WRITE-BACK GATE — closes the loop)**:
   Read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json`. This step is **not skippable**: the run is
   **not complete** until the write-back succeeds. Even if the push stopped early / partially failed,
   write back whatever **was** pushed — never leave the registry stale.

   For **each component pushed**, decide placement:
   - **Auto-promote to `shared_components.processes` with `"canonical": true`** when it is *a business
     function on its own* — it has its own `io_contract` and is **not** a profile / map / connection /
     glue-util. Set `first_pushed_by: "<project>"`, `reused_by: []`, and a plain-language
     `"business_function"` (this is the reuse match key future projects use). Promotion is **logged**
     (see below) so it can be demoted later.
   - **Otherwise** add the name to `project_components.<project>.new_components` (profiles, maps,
     connections, and project-specific glue stay here — never promoted).

   For **each component REUSED** (Decision = REUSE in init's `## Shared Components` table): append
   `"<project>"` to that canonical entry's `reused_by` (no new entry, no duplicate).

   Then: stamp `"last_updated"` (ISO-8601), recompute `total_shared` / `total_project_specific`, and
   write the file back.

   Log to CHECKPOINT.md `## Boomi Push`: `promoted_to_canonical: [names]` and `reused_canonical: [names]`.
   (This is rule R14 in the webMethods lane's Quality Gate Checklist.)

8. **Update CHECKPOINT.md**:
   ```
   ## Boomi Push
   - status: complete
   - components_pushed: N
   - components_reused: M
   - manifest: component-manifest.json
   ```

9. Print summary:
   ```
   → Boomi Push complete: <project_name>
     Pushed: N components (M reused from prior projects)
     Account: <BOOMI_ACCOUNT_ID>
     Folder: <folderId>
     Manifest: component-manifest.json
   ```

### Error Handling
| Error | Cause | Fix |
|-------|-------|-----|
| CLI "No such file" | Wrong skill-path | Re-resolve from SKILL.md location |
| 400 "is invalid" | Wrong XML structure | Read plugin's component reference for correct structure |
| 400 "duplicate" | Component name exists | Check if shared component to reuse, or append project prefix |
| 401 Unauthorized | Bad credentials | Verify BOOMI_TOKEN.email:token format |
| Placeholder IDs remain | Push order wrong | Re-scan dependency graph, ensure profiles-first order |

## Step 6 — Chain to Next MVP

Loop back to Step 1 for next pending MVP. Print progress after each.

When all done: `✅ All <N> MVPs complete.`

## Step 7 — Dispatch to Compare

After all MVPs complete (not for single `--mvp` runs):
1. Print: `→ Running accuracy comparison (Pass 1)…`
2. Invoke the compare workflow: @compare.md
3. Then invoke refactor workflow: @refactor.md

## Step 8 — Learning Capture

After compare + refactor complete (or after all MVPs if compare skipped):

1. Write `<output_dir>/LESSONS.md` with session learnings:
   - What went wrong: bugs found by compare, compile failures, path issues, schema mismatches
   - What worked: patterns that produced high accuracy
   - Tag each: `systemic` (will recur on other migrations) or `one-off` (environment/project specific)

2. Place each new systemic learning where it applies:
   - **Every lane** → `@migrate/rules.md`, under the gate whose step should check it. Already there → increment `Hit count`, set `Last triggered`, reset `Misses` to 0. New → add with `Hit count: 1`, `Misses: 0`.
   - **One lane** → that lane's Quality Gate Checklist, with a `*Source*` line naming the incident. Do not put it in rules.md — other lanes would read it for nothing.
   - Prefer the principle over the incident: write the rule so it covers the next case, not only this one.

3. **Decay**: for every rule in `rules.md` that did NOT trigger in this migration, increment `Misses`. At `Misses: 5`, delete the rule and add one line to `LESSONS.md` saying it was retired. If rules.md still exceeds 30 rules, retire the lowest `Hit count` first.

4. Print: `→ Rules: N active, M new, K updated, R retired`

**Exit checklist — Step 8**
- [ ] `LESSONS.md` written, each learning tagged systemic or one-off
- [ ] Every systemic learning placed in rules.md or in its lane's checklist
- [ ] `Misses` incremented on every rule that did not trigger, and rules at 5 retired
