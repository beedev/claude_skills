---
description: Migrate a codebase ingested in CodeLoom/Elixa to a new stack — discovery, architecture, MVP plan, compile-gated transforms, source-first accuracy check
---

# /migrate — CodeLoom Full-Autonomy Migration Skill

Claude Code CLI is the orchestrator. CodeLoom is a read-only intelligence source (AST, ASG, code units, RAG).
Claude drives: discovery, architecture design, MVP clustering, functional specs, and automated transforms.

## Prerequisites — this is a CodeLoom flow, and it will not run without it

`/migrate` is **specialised**: it is designed to work with CodeLoom and only with CodeLoom. The
AST, the ASG, the code units and the lane registry are what make a migration traceable rather
than a rewrite from memory.

**Required:** CodeLoom MCP running. Verify with `codeloom_list_projects`.
If not found: `./dev.sh setup-mcp` in the CodeLoom directory, then restart Claude Code.

**If the MCP is not available, STOP. Say so, and stop.** Do not substitute reading the source
tree for the Fabric — on a codebase of any size that is how a run consumes hundreds of millions
of cached tokens while producing work that looks reasonable.

For structured engineering work without CodeLoom, use `/orchestrate` — the generic harness needs
none of this.

**Also read `shared:grounding-discipline`.** The Fabric makes locating cheap; it does not remove
the rule that you locate before you read. Migration touches more source than any other flow.

---

## Usage

```
/migrate [init]              — Discover, architect, plan, begin transforms
/migrate brd                 — Generate/review the recovered BRD only (stop after the gate)
/migrate design              — Design layer: architecture + decisions → Target BRs (2 human gates)
/migrate run [--mvp <name>]  — Per-MVP transform loop (compile-gated)
/migrate compare [--mvp <name>] [--refactor]  — Source-first accuracy comparison + auto-fix
/migrate refactor            — Idiomatic target patterns + Pass 2
/migrate rerun [--mvp <name>] — Re-migrate with updated lane instructions + delta report
/migrate status              — Show plan/MVP status + accuracy score
/migrate resume              — Checkpoint recovery, dispatch to correct phase
```

**Argument parsing**:
1. First word (if not a flag) is the subcommand. Default: `init`.
2. `--mvp <name>` targets a specific MVP (fuzzy match). Omit for all pending.
3. `--refactor` on compare: also run refactor + Pass 2.

**Phase dispatch**: Each subcommand loads its own phase skill from `~/.claude/commands/migrate/`:
- `init` → @migrate/init.md
- `brd` → @migrate/brd.md
- `design` → @migrate/design.md  (runs after BRD, before MVP clustering/run)
- `run` → @migrate/run.md
- `compare` → @migrate/compare.md
- `refactor` → @migrate/refactor.md
- `rerun` → @migrate/rerun.md
- `status` → @migrate/status.md
- `resume` → @migrate/resume.md

---

## Shared Artifacts

These files are created by init, used across all phases:

**CHECKPOINT.md** — resume bookmark surviving `/clear`. Contains: identity (project/plan/MVP IDs), progress, active MVP, blockers, accuracy, resume instruction. Keep under 120 lines.

**SYMBOLS.md** — cross-MVP renamed-exports map. Always read before generating. Always update after completing an MVP. Source of truth for import rewrites.

**SPEC.md** (per MVP) — functional spec with key transforms, renamed exports table, acceptance criteria. For complex programs (per lane guidance), includes paragraph mapping tables.

**@migrate/rules.md** — learned rules from past migrations that apply to every lane, organized by gate. Each workflow step ends with an **exit checklist** that names the gate it checks; lane-specific rules live in that lane's Quality Gate Checklist instead. Updated by the learning capture step (run Step 8). Max 30 rules.

**Exit checklists** — every step in init, run and compare ends with one. Copy the step's checklist into CHECKPOINT.md `## Step checklist`, tick each item, and move on only when all are ticked (or an item is marked N/A with a reason). This keeps the state across `/clear`.

---

## Lane Auto-Detection

During init Step 3 and run Step 1, auto-detect and load lane sub-skills:

| Lane ID / Source Language | Core Sub-Skill | Phase-Specific Sub-Skills |
|--------------------------|---------------|--------------------------|
| `mainframe_to_modern` OR {cobol, pli, jcl} | @lanes/mainframe.md | @lanes/mainframe-transform.md (run), @lanes/mainframe-compare.md (compare) |
| `struts_to_springboot` | @lanes/struts.md | — |
| `storedproc_to_orm` OR sql stored_procedure | @lanes/storedproc.md | — |
| `vbnet_to_dotnetcore` OR vbnet | @lanes/vbnet.md | — |
| `vbscript_to_powershell` OR {vbscript, vbs, wsh} | @lanes/vbscript-to-powershell.md | — |
| `webmethods_to_boomi` OR `file_breakdown` contains webmethods | @lanes/webmethods.md | — |
| `cobol_to_pli` OR {cobol} + target=PL/I | @lanes/cobol-to-pli.md | — |
| `dotnet_upgrade` OR csharp + an old target framework (`net462`, `netcoreapp1.x`–`3.x`, `net5.0`–`net9.0`, `project.json`, `packages.config`) | @lanes/dotnet-upgrade.md | — |
| `sqlserver_to_postgres` OR T-SQL units (`dialect: tsql`, the SQL parser's default) + target DB is PostgreSQL | @lanes/sqlserver-to-postgres.md | — |
| `php_to_springboot` OR {php} + target mentions Spring | @lanes/php-to-springboot.md | — |
| `mysql_to_postgres` OR mysql-dialect tables + target mentions Postgres | @lanes/mysql-to-postgres.md | — |
| `microservices-decomposition` — **gate-activated** (not file-detected): `backend_architecture: microservices` | @lanes/microservices-decomposition.md | — |

**Algorithm**:
1. Read `detected_lanes` from `codeloom_get_project_intel`
2. Check `file_breakdown` for mainframe languages
3. If target brief mentions "PL/I" or "PL1" and source is COBOL: load `cobol-to-pli` lane
4. If `file_breakdown` contains php and target brief mentions "Spring" or "Java": load `php-to-springboot` lane (`detected_lanes` is registry-based and stays empty for PHP — detect from file_breakdown + composer.json/artisan/.blade.php markers)
5. If `table` units carry `dialect: mysql` (or DDL shows backticks/ENGINE=) and the target DB is PostgreSQL: load `mysql-to-postgres` lane
6. If any `.csproj` targets an old framework (see the dotnet-upgrade row) and the target is current .NET: load `dotnet-upgrade` lane. If `table`/`stored_procedure` units carry `dialect: tsql` and the target DB is PostgreSQL: load `sqlserver-to-postgres` lane (it co-activates with `storedproc`, as `mysql-to-postgres` does)
7. If the Backend Architecture Gate records `backend_architecture: microservices`: load `microservices-decomposition` lane (gate-driven, not file-detected; if `monolith`, it stays inert and the app lane behaves as before)
8. Load lanes with confidence > 0.3
9. Multiple lanes can be active (e.g., mainframe + stored procs for COBOL+DB2; **php + mysql-to-postgres + microservices-decomposition for Laravel+MySQL → Spring microservices + PG**)

---

## Quality Standards

- **Modernize the mechanism, preserve the intent** (NON-NEGOTIABLE): The source's implementation *mechanics* — how the old platform did a thing — are not requirements. For every behavior, classify it: a **business requirement** (what the system must do — validation logic, calculations, invariants, state transitions, data relationships, ordering/totals) versus a **platform artifact** (how the source platform implemented it — screen cursor positioning, terminal/function keys, sequential-file read loops, in-memory work areas, session plumbing, sort/merge steps, fixed-width record layout). Preserve the **requirement** faithfully — byte-for-byte for invariants (formulas, thresholds, field-validity rules); implement the **artifact's intent** with the **target platform's native equivalent** — never transliterate the old mechanism into the new language. The source's shape (VSAM, flat files, 3270 screens, COMMAREA, Struts actions) describes what you migrate *from* and is never a constraint on the target design. If a source-derived signal appears to forbid a target-native choice (e.g. a ground-truth "no database/ORM" note that is really describing a VSAM/flat-file *source*), treat it as a fact about the source, not a mandate for the target. **Exception — external contracts:** when a file, message, or interface is exchanged with another system or party, the boundary itself is a requirement — keep it (do not collapse an external file feed into a DB-only flow). When in doubt whether a behavior is artifact or requirement, capture it in the BRD as intent and ask; never silently reproduce a 3270/dataset mechanism because it was in the source.
- **Source-first accuracy** (NON-NEGOTIABLE): accuracy is scored from the source, never from the target alone — the method is defined once, in `@migrate/compare.md`.
- **Re-migration trigger** (default): a program below ~40% accuracy is usually cheaper to re-migrate than to patch — at that level the gaps are structural, and surgical fixes keep the wrong structure. Above it, fix in place.
- **Shared infrastructure first** (default): a file imported by 3+ files usually belongs in the Foundation MVP, because every later MVP needs it to compile. Keep it with a feature instead when all its importers sit in that one feature.
- **Every file accounted for**: uncovered file audit before plan saves.
- **SYMBOLS.md is source of truth** for cross-MVP renames.
- **Compile gate per MVP**: not complete until target compiles cleanly.
- **Unified output tree**: all MVPs write into single `src/`.
- **Preserve parity**: migrated code maintains functional equivalence.
- **Streaming for batch**: 10K-100K+ records → streaming I/O, never load all into memory.
- **Code stays on disk only**: never pass code content to `codeloom_complete_transform`.
- **chub before external APIs**: fetch current docs before writing external service calls.

## Approval Gates

The principle: **ask the user when a choice changes what gets built and the code cannot answer it; otherwise continue.** Every place `/migrate` asks:

| Where | What is asked | Can be skipped? |
|-------|---------------|-----------------|
| init Step 1 | Which project (only if more than one) | Auto when exactly one |
| init Step 2 | Migration brief: goal, target stack, style, output dir; business context | Context may be skipped |
| init Step 2d | Lane architecture gates (Struts / PHP lanes: frontend, backend architecture, build system, platform) | Each has a safe default |
| init Step 2.6 | BRD review (larger projects only) | Auto-approve is a first-class choice |
| init Step 3.11b | Reference notebooks to add | Auto-selected by config |
| init Step 4 | Lane target sub-options (e.g. UI target) | Lane default |
| init Step 5.5 | Uncovered files the patterns could not place | No — every file must be placed |
| init Step 6 | **The plan: MVP list, specs, migration manifest** | No — the main gate |
| design | Architecture, then decisions (2 gates) | Auto-approve, recorded |
| run · compare · refactor | Nothing — fully automatic | Compile failing after 3 rounds stops the chain |

## Error Handling

- `codeloom_list_projects` fails → MCP not running. `./dev.sh setup-mcp`, restart.
- `codeloom_get_import_graph` empty → small codebase or ASG not built.
- `codeloom_list_units` returns 0 → check ingestion.
- `codeloom_save_plan` "No users found" → run `./dev.sh local`.
- `codeloom_save_mvps` file_count: 0 → check exact paths from list_units.
- Compile "Cannot find module" for file not in any MVP → re-run uncovered file audit.
- `codeloom_start_transform` error → phase 3 not found, check save_mvps.

ARGUMENTS: $ARGUMENTS

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
