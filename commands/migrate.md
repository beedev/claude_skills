# /migrate — CodeLoom Full-Autonomy Migration Skill

Claude Code CLI is the orchestrator. CodeLoom is a read-only intelligence source (AST, ASG, code units, RAG).
Claude drives: discovery, architecture design, MVP clustering, functional specs, and automated transforms.

## Prerequisites

CodeLoom MCP server must be running. Verify: `codeloom_list_projects`.
If not found: `./dev.sh setup-mcp` in the CodeLoom directory, restart Claude Code.

---

## Usage

```
/migrate [init]              — Discover, architect, plan, begin transforms
/migrate brd                 — Generate/review the recovered BRD only (stop after the gate)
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

**@migrate/rules.md** — learned rules from past migrations, organized by gate (skill step). Read at GATE CHECK points in init/run/compare. Updated by the learning capture step after each migration. Max 30 rules with hit counts — auto-demoted after 5 migrations without trigger.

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
| `cobol_to_pli` OR {cobol} + target=PL/I | @lanes/cobol-to-pli.md | — |
| `php_to_springboot` OR {php} + target mentions Spring | @lanes/php-to-springboot.md | — |
| `mysql_to_postgres` OR mysql-dialect tables + target mentions Postgres | @lanes/mysql-to-postgres.md | — |
| `microservices-decomposition` — **gate-activated** (not file-detected): `backend_architecture: microservices` | @lanes/microservices-decomposition.md | — |

**Algorithm**:
1. Read `detected_lanes` from `codeloom_get_project_intel`
2. Check `file_breakdown` for mainframe languages
3. If target brief mentions "PL/I" or "PL1" and source is COBOL: load `cobol-to-pli` lane
4. If `file_breakdown` contains php and target brief mentions "Spring" or "Java": load `php-to-springboot` lane (`detected_lanes` is registry-based and stays empty for PHP — detect from file_breakdown + composer.json/artisan/.blade.php markers)
5. If `table` units carry `dialect: mysql` (or DDL shows backticks/ENGINE=) and the target DB is PostgreSQL: load `mysql-to-postgres` lane
6. If the Backend Architecture Gate records `backend_architecture: microservices`: load `microservices-decomposition` lane (gate-driven, not file-detected; if `monolith`, it stays inert and the app lane behaves as before)
7. Load lanes with confidence > 0.3
8. Multiple lanes can be active (e.g., mainframe + stored procs for COBOL+DB2; **php + mysql-to-postgres + microservices-decomposition for Laravel+MySQL → Spring microservices + PG**)

---

## Quality Standards

- **Source-first accuracy** (NON-NEGOTIABLE): NEVER score migration accuracy by reading only target files. Pull actual source. Count every construct. Find its target equivalent. Score only after full comparison.
- **Conservative scoring**: When unsure between Correct and Gap, classify as Gap.
- **Re-migration trigger**: Program below 40% accuracy → re-migrate from scratch, not surgical fixes.
- **Shared infrastructure first**: import fan-in >= 3 → Foundation MVP.
- **Every file accounted for**: uncovered file audit before plan saves.
- **SYMBOLS.md is source of truth** for cross-MVP renames.
- **Compile gate per MVP**: not complete until target compiles cleanly.
- **Unified output tree**: all MVPs write into single `src/`.
- **Preserve parity**: migrated code maintains functional equivalence.
- **Streaming for batch**: 10K-100K+ records → streaming I/O, never load all into memory.
- **Code stays on disk only**: never pass code content to `codeloom_complete_transform`.
- **chub before external APIs**: fetch current docs before writing external service calls.

## Approval Gates

| Phase | Gate |
|-------|------|
| init Step 6: MVP list + specs | `AskUserQuestion` — only gate |
| run: transforms, compile, fix | None — fully automatic |
| run: compile fails after 3 rounds | Chain stops, report errors |
| compare + auto-fix | None — fully automatic |

## Error Handling

- `codeloom_list_projects` fails → MCP not running. `./dev.sh setup-mcp`, restart.
- `codeloom_get_import_graph` empty → small codebase or ASG not built.
- `codeloom_list_units` returns 0 → check ingestion.
- `codeloom_save_plan` "No users found" → run `./dev.sh local`.
- `codeloom_save_mvps` file_count: 0 → check exact paths from list_units.
- Compile "Cannot find module" for file not in any MVP → re-run uncovered file audit.
- `codeloom_start_transform` error → phase 3 not found, check save_mvps.

ARGUMENTS: $ARGUMENTS
