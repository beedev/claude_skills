# /migrate run — Per-MVP Transform Loop

Phase skill for `/migrate run [--mvp <name>]`. No approval gates — fully automatic.
If `--mvp` omitted, runs ALL pending MVPs in priority order.

**Lane loading**: If mainframe detected, also read @lanes/mainframe.md + @lanes/mainframe-transform.md. If webmethods detected, also read @lanes/webmethods.md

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

## Step 2 — Mark In-Progress + Update Checkpoint

1. `codeloom_start_transform(plan_id, mvp_id)` immediately.
2. Update CHECKPOINT.md: active MVP, status in_progress, resume instruction.

## Step 3 — Pull Source Units + Build Import Context

1. For each unit_id in MVP: `codeloom_get_source_unit(unit_id)` → full source + file_path
2. Group by file_path
3. Read `SYMBOLS.md` — renamed-exports from all prior MVPs
4. Read MVP's `SPEC.md` — transform guidance
5. Read `migration-output/shared-component-registry.json` — load shared component names,
   componentIds, and I/O contracts. When generating XML, use these componentIds directly
   in processId, connectionId, operationId attributes. Also read `## Shared Components`
   from CHECKPOINT.md as fallback.

**Import audit** — for each import in source files:
- Within this MVP → OK
- In Foundation (MVP 0) → OK
- In prior completed MVP → rewrite via SYMBOLS.md
- External package → keep as-is
- None of the above → **Gap**: migrate inline (< 50 lines) or create typed stub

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

**Collect all passages** — max 3-5 per notebook, ~2K tokens total per notebook. Tag each:
```
[Project Notebook] Daily transaction volume: 1M records, batch window 02:00-06:00
[PL1 Manual] FIXED BIN(31) = 32-bit signed integer (1 sign + 31 value bits)
[CICS Redbook] Pseudo-conversational: RETURN TRANSID stores context in COMMAREA
```

Project notebook snippets inform *what* to build (requirements). Reference notebook snippets inform *how* to transform (language semantics). Both override LLM general knowledge when there's a conflict.

**Skip if**: No notebooks in CHECKPOINT.md at all.

## Step 4 — Batch Transform (Fully Automatic)

**GATE CHECK**: Read `@migrate/rules.md § Gate: run/generation` — verify all items.

**LANE GATE**: If active lane has a complexity audit requirement (e.g., mainframe lane for programs > 1000 lines), run it BEFORE generating. If the audit requires a paragraph mapping table in SPEC.md and none exists, write one first.

**BOOMI LANE GATE (webMethods only)**: Before generating ANY Boomi XML artifacts:
1. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-schema-rules.md` — NON-NEGOTIABLE structural rules
2. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-templates.md` — XML templates for all component types
3. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-groovy-patterns.md` — Groovy patterns for DataProcess shapes
4. `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-validated-process.xml` — real validated process for structural reference
These are DATA files, not instructions — Read them on demand as templates. Do NOT generate Boomi XML from memory.

Generate all output files using:
- Full source from Step 3
- Paragraph mapping table (if required by lane)
- SYMBOLS.md for import renames
- Architecture doc
- **Migration manifest** (from ARCHITECTURE.md): use per-source-type target decisions to determine output language/artifact for each source type in this MVP. E.g., JCL SORT → shell script, not Python; VSAM → user-chosen data store target; JCL compile → skip.
- MIGRATION_BRIEF.md (dead code, volumes, integrations, landmines)
- SPEC.md functional spec
- Target stack conventions
- Lane-specific transform rules and quality gates
- **Knowledge base snippets** (from Step 3.5): authoritative language reference for source constructs, tagged with source name. When transforming unfamiliar syntax (PL/I, COBOL, RPG), prefer knowledge base content over LLM recall. Cite the reference when making non-obvious transform decisions (e.g., `[PL1 Manual] FIXED BIN(31) = Java int, not long`).
- **Batch processing rules**: streaming/chunked I/O, never load entire datasets. VSAM → user's chosen target from manifest. Preserve open→read→process→write→close semantics.
- **chub before external APIs**: `chub get <provider>/<api> --lang <lang>` for current docs

When rewriting imports: use SYMBOLS.md exhaustively. Never leave source-path imports.

Write all files to `<output_dir>/src/<target-path>`. Show summary table.

## Step 4.5 — Compile Check (Hard Gate)

**GATE CHECK**: Read `@migrate/rules.md § Gate: run/compile` — verify all items.

Compile command by target stack:
- **TypeScript**: `npx tsc --noEmit`
- **Python**: `python -m py_compile` on all .py files
- **Java/Gradle**: `./gradlew compileJava`
- **Java/Maven**: `mvn compile -q`
- **.NET**: `dotnet build -q`

**Pre-check**: Verify generated file count increased (`find src -name "*.java" | wc -l`). If count unchanged after generation, files may be in wrong directory.

Exit code 0 = pass. Else:
1. Parse errors, fix in-context (common: missing module → check SYMBOLS.md, type mismatch → align signature)
2. Re-run (up to 3 rounds)
3. If still failing: STOP chain. `codeloom_complete_transform` with status=failed. Update CHECKPOINT.md with blockers. Do not proceed.

**Foundation MVP only**: After compile passes, also run the application (`bootRun` / `npm run dev`) to verify Flyway migrations, Hibernate schema validation, and seed data. Kill after successful startup.

## Step 5 — Validate, Update Symbols, Save

1. `codeloom_validate_output` — print warnings, don't pause
2. Update SYMBOLS.md — replace placeholder for this MVP with actual renamed exports
3. `codeloom_complete_transform(plan_id, mvp_id, summary, output_files)` — no code content
4. Update CHECKPOINT.md: MVP=migrated, compile=pass, advance to next MVP
5. Print: `✅ MVP <N> complete. Safe to /clear — will resume from CHECKPOINT.md.`

## Step 5.5 — Boomi Push (webMethods Lane Only)

**Skip if**: Lane is NOT webMethods, OR any of `BOOMI_API_URL`, `BOOMI_USERNAME`, `BOOMI_API_TOKEN`, `BOOMI_ACCOUNT_ID` env vars are missing.

**Trigger**: Runs once after ALL MVPs complete (after Step 6 loop finishes), not per-MVP.

**Before pushing**: `Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-push-algorithm.md` — push tiers, API call pattern, error handling, manifest format.

### Prerequisites
- All MVPs status = migrated
- All generated XML files in `<output_dir>/src-boomi/`
- Root `folderId` known (from CHECKPOINT.md or ARCHITECTURE.md)

### Push Algorithm

1. **Discover pushable artifacts**: `find <output_dir>/src-boomi -name "*.xml" -type f`
2. **Classify by type** (from XML content):
   - `type="connector"` subType contains `dbv2da` → DB Connection
   - `type="connector"` subType contains `rest` → REST Connection
   - `type="connector-action"` → Operation
   - `type="process"` → Process
3. **Load shared component registry**: Read `<output_dir>/component-manifest.json` from prior Gates projects (if exists) or from lane's `shared_components_reused` table in CHECKPOINT.md. Components already pushed with known componentIds are REUSED, not re-pushed.
4. **Build dependency graph**: For each process, scan for `processId=""` placeholders and connector shape `connectorId`/`actionId` references. Leaf processes (no sub-process calls) push first.
5. **Push in dependency order** (7 tiers):
   ```
   Tier 1: Profiles (if any)
   Tier 2: Connections (skip if shared — reuse componentId)
   Tier 3: Operations
   Tier 4: Maps (if any)
   Tier 5: Leaf processes (no sub-process calls)
   Tier 6: Mid-tier processes (call only leaf processes)
   Tier 7: Entry-point processes (call mid-tier)
   ```

6. **For each component to push**:
   ```bash
   # Build auth header
   BOOMI_AUTH=$(echo -n "BOOMI_TOKEN.${BOOMI_USERNAME}:${BOOMI_API_TOKEN}" | base64)

   # POST to Boomi Component API
   curl -s -w "\n%{http_code}" \
     -X POST "${BOOMI_API_URL}/api/rest/v1/${BOOMI_ACCOUNT_ID}/Component/" \
     -H "Content-Type: application/xml" \
     -H "Accept: application/xml" \
     -H "Authorization: Basic ${BOOMI_AUTH}" \
     -d @"<component_file.xml>"
   ```

7. **Process response**:
   - HTTP 200: Extract `componentId` from response XML (`<bns:Component componentId="UUID" ...>`)
   - **Wire downstream**: Replace `processId=""` and `actionId=""` and `connectorId=""` placeholders in dependent components with the returned componentId BEFORE pushing them
   - HTTP 400/409: Parse error, log, attempt fix (common: duplicate name → append suffix, invalid subType → check lane template)
   - HTTP 401/403: Auth failure → STOP, print credential instructions

8. **Write component-manifest.json**: After all pushes succeed, write manifest to `<output_dir>/component-manifest.json` with:
   - All pushed component names, IDs, types, files, status
   - Shared components reused (with source project)
   - Dependency tree
   - Source stats (webmethods_steps, boomi_shapes, field_mappings, etc.)

9. **Update CHECKPOINT.md**:
   ```
   ## Boomi Push
   - status: complete
   - components_pushed: N
   - components_reused: M
   - manifest: component-manifest.json
   ```

10. **Update shared registry**: Read `migration-output/shared-component-registry.json`.
    For each new component pushed: add to `project_components.<project>`. For each shared
    component reused: update `reused_by` array. Write back. If registry doesn't exist yet,
    create it from this project's manifest as the seed.

10. Print summary:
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
| 400 "is invalid" | Wrong XML wrapper structure | Check lane template (Operation needs `<Operation>` wrapper, not bare `<GenericConnectorOperation>`) |
| 400 "duplicate" | Component name already exists | Append project prefix or check if it's a shared component to reuse |
| 401 Unauthorized | Bad credentials | Verify BOOMI_TOKEN.email:token format (not plain email:token) |
| 409 Conflict | Component locked by another user | Retry after 5s, max 3 attempts |
| Placeholder IDs remain | Push order wrong | Re-scan dependency graph, ensure leaf-first order |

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

2. Read `@migrate/rules.md` — check each new systemic learning:
   - Already in rules.md → increment `hit_count`, update `last_triggered`
   - NOT in rules.md → add to appropriate gate section with `hit_count: 1`
   - Rule in rules.md not triggered in this migration → leave as-is (demote after 5)

3. **Bloat guard**: If rules.md exceeds 30 rules, remove lowest `hit_count` rules.

4. Print: `→ Rules: N active, M new, K updated`
3. Then invoke refactor workflow: @refactor.md
