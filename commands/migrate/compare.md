---
description: /migrate compare — source-first accuracy comparison, auto-fix, risk cross-reference, report for the UI
---

# /migrate compare — Source-First Accuracy Comparison

Phase skill for `/migrate compare [--mvp <name>] [--refactor]`. No approval gates.
Each step ends with an **exit checklist** — copy it into CHECKPOINT.md `## Step checklist`, tick every
item (or mark it N/A with a reason), and only then start the next step.

**Lane loading**: If mainframe detected, also read @lanes/mainframe-compare.md. Each lane's `compare` notes say what to count for that language.

## Contents
1. Source-First Methodology — the one definition every other file points to
2. Step 1 — Load context · Step 2 — comparison map
3. Step 3 — Per-file comparison (checks A–F)
4. Step 4 — Score and write the report (UI format)
5. Step 5 — Auto-fix + re-migration flagging
6. Step 6 — Risk cross-reference · Step 7 — persist · Step 8 — refactor

---

## NON-NEGOTIABLE: Source-First Methodology

This is the single definition of source-first scoring; migrate.md, the lanes and rules.md point here.

NEVER score accuracy by reading only target files. The process is:
1. Pull ALL source units via `codeloom_get_source_unit`
2. Count every source construct (paragraph, function, validator)
3. For each source construct, find the target equivalent
4. Score only after completing FULL paragraph-by-paragraph comparison

Scoring without source comparison produces hallucinated numbers.

**Conservative scoring**: When unsure between Correct and Gap, classify as Gap. False negatives (flagging correct code as a gap) are far less costly than missing real deficiencies.

---

## Step 1 — Load Context

If no active plan:
1. `codeloom_list_projects` → find project
2. `codeloom_get_project_intel` → pick most recent plan
3. `codeloom_list_mvps(plan_id)` → load MVPs and output_dir

If `--mvp <name>`: scope to that MVP only. Otherwise: all completed MVPs.

Read CHECKPOINT.md `## Knowledge Notebooks` — if `project_notebook_id` exists AND has content (file_count > 0):
- `codeloom_search_knowledge(project_notebook_id, "acceptance criteria validation rules")` — grounds comparison in actual requirements, not just code parity
- These passages inform whether a GAP is truly a gap (requirement not met) or acceptable (requirement doesn't apply)
- If project notebook is empty or absent → skip, compare proceeds on source-target parity alone

Print: `→ Running accuracy comparison for <project_name> (N MVPs)`

**Exit checklist — Step 1**
- [ ] Plan, MVPs in scope and `output_dir` known
- [ ] Project-notebook acceptance criteria pulled, or skipped because the notebook is empty

## Step 2 — Build Comparison Map

1. Read SYMBOLS.md — source→target symbol mapping
2. For each MVP: get source_file_paths from `codeloom_list_mvps`
3. For each source file: find target file(s) via SYMBOLS.md or naming convention
4. Build pairs: `[(source_file, [target_files])]`

**Exit checklist — Step 2**
- [ ] Every source file in scope has a pair entry; a source file with no target is listed as a pair with an empty target, not left out

## Step 3 — Per-File Comparison (SOURCE-FIRST)

For each (source_file, target_files) pair:

1. `codeloom_get_source_unit(unit_id)` — pull ALL source units for this file
2. **Count source constructs** — every paragraph, function, validation routine. Write the count.
3. Read each target file via Read tool
4. **For each source construct**, find its target equivalent. No equivalent = Gap.
5. For each matched pair, check:

```
CHECK A — Presence:   target function covers this source construct?
CHECK B — Branching:  all IF/EVALUATE/ON branches represented?
CHECK C — Boundaries: comparison operators correct? (>= vs >, <= vs <)
CHECK D — Calls:      CALL/PERFORM → correct target function calls?
CHECK E — Data:       field/variable references → correct attributes?
CHECK F — Returns:    RETURN-CODE / output fields → exceptions or return values?
```

Classify each:
- `✅ Correct` — logic match confirmed
- `⚠️ Gap` — no equivalent in target
- `❌ Bug` — wrong logic (wrong operator, wrong call, missing branch)
- `📝 Deviation` — intentional architectural change (document reason)

**Exit checklist — Step 3**
- [ ] Source pulled for every file in scope (a file not read is UNKNOWN, never estimated)
- [ ] Construct count written per file, and every construct classified
- [ ] Checks A–F applied to every matched pair

## Step 4 — Score and Write Report

**Scoring weights**: main paragraphs ×3, entry points ×2, utility paragraphs ×1

**Score** = (correct + deviation) / total_weighted_constructs × 100

Write `<output_dir>/MIGRATION_ACCURACY.md` using **MANDATORY UI FORMAT**:

```markdown
# Migration Accuracy Report
Generated: <timestamp>
Overall Score: XX/100

### MVP N: Name
#### PROGRAM_NAME → `target/file/path.java`
| Paragraph | Status | Note |
|-----------|--------|------|
| MAIN-PARA | ✅ Correct | description |
| EDIT-FIELD | ⚠️ Gap | what's missing |
| PROCESS-X  | ❌ Bug | what's wrong |
| SEND-MAP   | 📝 Deviation | why it changed |
| FIXED-ITEM | ✅ **FIXED** | what was fixed |

**Bugs:**
- [SEVERITY] unfixed bug description
- ~~[SEVERITY] fixed bug description~~ ✅ **FIXED**

## Fixes Applied
| # | File | Source | Issue | Fix | Status |

## Remaining Manual Items
| # | File | Issue | Priority |
```

**FORMAT RULES** (parser contract — do NOT deviate):
- `### MVP N: Name` for MVP sections (H3)
- `#### PROGRAM → \`target\`` for program headers (H4 with arrow and backtick path)
- Status tokens: `✅ Correct`, `⚠️ Gap`, `❌ Bug`, `📝 Deviation`, `✅ **FIXED**`
- Bug items: `- [SEVERITY]` prefix, strikethrough `~~...~~` for fixed
- NO `---` horizontal rules inside program blocks (parser treats as bug item)

**Exit checklist — Step 4**
- [ ] Every rule in `rules.md` Gate: compare/scoring is satisfied
- [ ] Every rule in `rules.md` Gate: compare/report is satisfied

## Step 5 — Auto-Fix + Re-Migration Flagging

**First**: Check per-program scores. Any program below 40% (the default — see migrate.md Quality Standards for why) → flag for re-migration. List flagged programs with scores and construct counts. Instruct user to update SPEC.md with paragraph mapping tables (per lane guidance) before re-running `/migrate run --mvp "<name>"`.

For programs above 40%, apply fixes:

1. **Surgical** (auto-apply): ≤ 3 lines, deterministic (wrong operator, wrong name, missing raise)
2. **Structural** (manual): new function needed, multi-paragraph rewrite

Apply surgical fixes: Read → Edit → compile check → mark FIXED or ATTEMPTED.
Report structural fixes with instructions.

Rewrite MIGRATION_ACCURACY.md with FIXED markers and revised score.

**Exit checklist — Step 5**
- [ ] Programs below the re-migration threshold listed, with scores and construct counts
- [ ] Each surgical fix compiled and marked FIXED or ATTEMPTED; each structural fix reported with instructions

## Step 6 — Risk Cross-Reference (Mandatory)

Cross-reference Chapter 14 risks from the reverse engineering doc against concrete migration evidence.

1. Find reverse doc:
   - Read `reverse_doc_id` from CHECKPOINT.md `## Reverse Engineering` section
   - If not in checkpoint: `codeloom_list_reverse_docs(project_id)` → use latest completed doc
   - If no reverse doc exists: print `⚠️ No reverse engineering doc found — risk cross-reference skipped` and continue to Step 7 (this shouldn't happen if init gate worked)

2. Pull risks: `codeloom_get_reverse_doc(doc_id, chapter=14)` → parse risk table rows (area, description, severity)

3. For each risk, cross-reference against Step 3's comparison evidence:
   - Identify which migration output files and constructs address the risk
   - Cite specific construct counts, architectural decisions, and verified patterns
   - Classify:
     - `✅ MITIGATED` — migration output directly addresses the risk with verified constructs
     - `🔶 PARTIAL` — some aspects addressed, others need attention (list what's missing)
     - `⚠️ OPEN` — risk not addressed by migration — requires action
     - `🚫 ELIMINATED` — architecture change removed the risk category entirely

4. Compute risk mitigation score: `addressed / total` (MITIGATED + ELIMINATED count as addressed)

5. Append to `MIGRATION_ACCURACY.md` using this format:

```markdown
## Risk Cross-Reference

Source: Reverse Engineering Doc Chapter 14 (<doc_id>)

| Risk | Severity | Status | Evidence |
|------|----------|--------|----------|
| <area> | <sev> | <status> | <1-line summary citing files/constructs> |

**Risk Score: X/Y addressed (Z%)**

### Risk Details

#### <Risk Area> (<Severity>) → <Status>
- <specific evidence: files, construct counts, architectural decisions>
- <what in the migration output proves this risk is handled>
```

**Scoring rules**:
- High severity risks that are OPEN → flag prominently, recommend action items
- PARTIAL risks → list exactly what's missing with file references
- ELIMINATED risks → document the architectural decision that removed the category
- Risk score feeds into the overall accuracy narrative but does NOT change the construct-level score

**Exit checklist — Step 6**
- [ ] Every Chapter 14 risk classified with evidence, or the skip is printed because no reverse doc exists

## Step 7 — Persist to CodeLoom

`codeloom_save_accuracy_report`: plan_id, overall_score, fixed_score, fixes_applied, fixes_pending, report_markdown, per_mvp breakdown, risk_score, risk_details.

Update CHECKPOINT.md with accuracy section.

Print: `→ Score: XX → YY/100 | Fixed: N | Manual: M | Risks: X/Y addressed`

**Exit checklist — Step 7**
- [ ] `codeloom_save_accuracy_report` succeeded and CHECKPOINT.md `## Accuracy` is updated

## Step 8 — Dispatch to Refactor (if --refactor flag)

If `--refactor` set (or called from `/migrate run`): invoke @refactor.md
