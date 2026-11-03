# /migrate rerun — Re-Migrate with Updated Lane Instructions

Phase skill for `/migrate rerun [--mvp <name>]`. No approval gates — fully automatic.
Use after lane instructions have been updated to validate quality improvement.

**Purpose**: Re-generate migration output using improved lane knowledge, then produce a before/after quality delta report. Generic — works with any lane.

## Contents
1. Step 1 — Load Context + Validate Preconditions
2. Step 2 — Backup Previous Output
3. Step 3 — Reset MVP State
4. Step 4 — Re-Run Transforms
5. Step 5 — Run Accuracy Comparison
6. Step 6 — Delta Report (Unique to Rerun)
7. Step 7 — Cleanup + Update Checkpoint
8. Step 8 — Chain (if no --mvp scope)
9. When NOT to Use Rerun
10. Argument Reference

---

## Step 1 — Load Context + Validate Preconditions

1. `Glob: migration-output/*/CHECKPOINT.md`
2. Read CHECKPOINT.md → extract plan_id, project_id, lane, MVPs
3. **Precondition check**: ALL target MVPs must have status=migrated (cannot rerun incomplete migration — use `/migrate run` instead)
4. If `--mvp <name>`: scope to that single MVP. Otherwise: all MVPs.
5. Read existing accuracy report if present (`MIGRATION_ACCURACY.md`)

Print: `→ Rerun: <project_name> | Lane: <lane_file> | Scope: <N> MVPs`

## Step 2 — Backup Previous Output

1. Rename `src/` → `src-prev/` in the output_dir
   ```bash
   mv <output_dir>/src <output_dir>/src-prev
   mkdir <output_dir>/src
   ```
2. If `MIGRATION_ACCURACY.md` exists, copy to `MIGRATION_ACCURACY-prev.md`
3. Record backup timestamp in CHECKPOINT.md under `## Rerun History`

**Never delete src-prev** — it's needed for the delta report in Step 6.

## Step 3 — Reset MVP State

For each MVP in scope:
1. `codeloom_start_transform(plan_id, mvp_id)` — resets DB status to in_progress
2. Update CHECKPOINT.md: MVP status → pending, clear output file counts

Update checkpoint:
```
- current_phase: rerun-in-progress
- rerun_reason: lane instructions updated (<date>)
- prev_accuracy: <score from Step 1>
```

## Step 4 — Re-Run Transforms

Delegate to the standard transform flow (same logic as @run.md Steps 3–5):

1. Pull source units via `codeloom_get_source_unit` for each MVP
2. Read `SYMBOLS.md` + MVP's `SPEC.md`
3. Read KB notebooks (Step 3.5 from run.md) if configured in checkpoint
4. Generate all output files using:
   - Full source
   - SYMBOLS.md for import renames
   - Architecture doc
   - SPEC.md functional spec
   - **Updated lane instructions** (the whole point of rerun)
   - KB snippets (if available)
5. Write files to `<output_dir>/src/<target-path>`
6. Run compile/validation check (Step 4.5 from run.md)
7. `codeloom_complete_transform` for each MVP
8. Update SYMBOLS.md + CHECKPOINT.md

**Key difference from fresh run**: SPEC.md and SYMBOLS.md already exist and are reused as-is. Only the generated output changes.

## Step 5 — Run Accuracy Comparison

Invoke the standard compare workflow (@compare.md):
1. Source-first comparison for all re-migrated MVPs
2. Auto-fix where possible
3. Save report to `MIGRATION_ACCURACY.md`
4. `codeloom_save_accuracy_report` to DB

## Step 6 — Delta Report (Unique to Rerun)

Generate `RERUN_DELTA.md` comparing previous output vs new output:

### 6a — Structural Diff

```bash
# Count files in each version
find src-prev -type f | wc -l   → prev_file_count
find src -type f | wc -l        → new_file_count

# Identify added/removed/changed files
diff <(cd src-prev && find . -type f | sort) <(cd src && find . -type f | sort)
```

Report:
- Files added (new artifacts generated that were missing before)
- Files removed (consolidated or eliminated)
- Files changed (improved content)

### 6b — Content Quality Diff

For each file that exists in both versions, assess:
1. **Size change**: significant expansion may indicate richer artifact (MAP details, Groovy logic)
2. **Structure change**: JSON/XML structure additions (new fields, shapes, connections)
3. **Template compliance**: does new output follow lane templates? (check XML namespace, shape structure)

### 6c — Accuracy Delta

| Metric | Previous | Current | Delta |
|--------|----------|---------|-------|
| Overall score | {prev} | {new} | +/- |
| Correct constructs | {prev} | {new} | +/- |
| Gaps | {prev} | {new} | +/- |
| Deviations | {prev} | {new} | +/- |

### 6d — Improvement Categories

Classify improvements into:
- **Template adherence**: output now uses proper Boomi/target XML structure
- **Field mapping completeness**: MAP steps fully extracted (was flattened before)
- **Script quality**: Groovy/target code uses lane templates (was ad-hoc before)
- **Missing artifacts**: new files generated that were absent before (connections, profiles)
- **Error handling**: proper Try/Catch structure (was missing or stub before)

Print summary:
```
→ Rerun complete: <project_name>
  Previous accuracy: <prev>%
  Current accuracy:  <new>%
  Delta: +<diff>% (<N> constructs improved)
  New artifacts: <count>
  Improved artifacts: <count>
  See RERUN_DELTA.md for full report.
```

## Step 7 — Cleanup + Update Checkpoint

1. Update CHECKPOINT.md:
   ```
   - current_phase: rerun-complete
   - rerun_count: <N>
   - last_rerun: <timestamp>
   - prev_accuracy: <old_score>
   - current_accuracy: <new_score>
   ```
2. Keep `src-prev/` for reference (user can delete manually)
3. If `--mvp` was specified and more MVPs remain, print which are still on old output

## Step 8 — Chain (if no --mvp scope)

If all MVPs were re-run:
1. Print: `→ All MVPs re-migrated. Delta: <summary>`
2. If delta shows regression (new score < prev score): **WARN** — lane changes may have introduced issues
3. If `--refactor` flag present: invoke @refactor.md

---

## When NOT to Use Rerun

- Migration never completed → use `/migrate run` instead
- Want to change architecture/MVPs → use `/migrate init` to re-plan
- Want to change target stack → new plan needed
- Source code changed → re-ingest in CodeLoom first, then full `/migrate init`

## Argument Reference

```
/migrate rerun              — re-migrate all MVPs for the active project
/migrate rerun --mvp <name> — re-migrate a single MVP only
/migrate rerun --refactor   — also run refactor pass after rerun
```
