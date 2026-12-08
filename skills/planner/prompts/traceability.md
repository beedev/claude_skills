# Stage 6: Traceability, gaps and the requirements register (deterministic)

Read _shared.md ({{PROMPTS}}/).
1. `python3 docs/analysis/build_traceability.py`: rebuilds docs/analysis/traceability-and-gaps.md and traceability-matrix.xlsx from requirements-excel.json, requirements-prototype.json and data-model-vs-prototype.json. If it fails because an input's shape changed, fix the SCRIPT (not the outputs), keep the ids stable, and re-run.
2. The mapping of new or changed stories: the script holds a mapping table (XR/NR/PS → PR, plus a reason). For every story new or changed this run (see the "Changes since the last run" lists at the top of each requirements md), add or update its mapping row by meaning, not by keyword, then re-run.
3. `cd {{ROOT}} && python3 {{SCRIPTS}}/build_register.py {{DATE}}`: builds the single requirements register docs/requirements/register.json and the formatted workbook docs/requirements/{{PROJECT_NAME}}_Requirements_Register.xlsx.
4. Check: every XR/NR/PS id appears exactly once in the register, and every PR id is either mapped or listed as prototype-only. The summary counts match.
Return: coverage numbers by priority, the gap counts (prototype, data model, prototype-only), the client-question count, and the changes since the last run.

**Reference requirements.** If docs/requirements/stories.json exists (the dedicated stories, RS), it is the reference requirement set for this stage. The customer's Excel stories (XR/NR in docs/analysis/requirements-excel.json) are used only by the validation stage (docs/analysis/requirements-validation.md); cite them only where that document does.
With RS present: build_traceability.py and {{SCRIPTS}}/build_register.py must take RS as the requirement rows (prototype coverage from docs/analysis/req-coverage.json, model support from data-model-vs-prototype.json and architecture support from architecture-review.json, each only when it exists: both reviews are retired since 2026-12-08). Add a column "Customer Excel" with the XR/NR ids each story traces to (from requirements-validation.json). Excel needs missing from the stories go on their own register sheet, "Excel gaps"; the gaps from docs/analysis/nfr-persona-gaps.json, when an older run made it, go on a sheet "Non-functional and persona gaps" (with the proposed story text); since 2026-12-08 the permission rules are the requirements' "Who may do what" section. Adapt the SCRIPTS (keeping the current XR-based path working when RS is absent), re-run them, and keep their self-checks.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).

**A new project.** If docs/analysis/build_traceability.py does not exist yet, write it first: it builds the same two
outputs from the requirement sets that exist (requirements-excel.json, requirements-documents.json, stories.json,
requirements-personas.json), and records "not yet" in the prototype, data model and architecture columns when those
analyses do not exist. Stories from documents (DR/DN) are reference requirements like RS. The register carries each
story's `questions` and its `assumed` criteria unchanged (build_register.py passes them through).
