# /migrate run — Per-MVP Transform Loop

Phase skill for `/migrate run [--mvp <name>]`. No approval gates — fully automatic.
If `--mvp` omitted, runs ALL pending MVPs in priority order.

**Lane loading**: If mainframe detected, also read @lanes/mainframe.md + @lanes/mainframe-transform.md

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
