# Stage 7d: Data modeler report (data model with gaps)

Read _shared.md ({{PROMPTS}}/). Output folder: {{ROLE_REPORTS}}/data-modeler/ (create it).

**Made on demand** (2026-11-16): this report is made only when a person asks for it, and it replaces the last one in its folder. Its first line says the date and which runs made the documents it read (from each document's build record in the planner state, or the run folder it came from).
Inputs: {{DATA_MODEL}}, docs/analysis/data-model-vs-prototype.md and .json, docs/analysis/traceability-and-gaps.md (requirements the model can't hold), docs/analysis/nfr-persona-gaps.md (actor, role, scope and audit data the stories need and the model must record), docs/requirements/register.json.
Write {{ROLE_REPORTS}}/data-modeler/data-modeler-report.md:
1. A summary in 5 lines.
2. Conflicts between the model and the prototype, each with the three positions and a recommendation (change the model, change the prototype, ask the client).
3. Requirements the model can't hold or compute (by story id), and the entities or fields needed.
4. Model concepts with no screen, and whether that's fine.
5. Open points the prototype answered implicitly, which the client must confirm.
6. A proposed model change list: table or field, purpose, and the stories it unblocks. DDL sketches are fine; label them proposals.
7. Changes since the last run.
Also write {{ROLE_REPORTS}}/data-modeler/data-model-gaps.xlsx (openpyxl: one sheet per section 2–6; header row frozen, auto-filter, wrapped text, sensible widths).
Do NOT edit the data model itself.
Return: the 5-line summary.

**Reference requirements.** If docs/requirements/stories.json exists (the dedicated stories, RS), it is the reference requirement set for this stage. The customer's Excel stories (XR/NR in docs/analysis/requirements-excel.json) are used only by the validation stage (docs/analysis/requirements-validation.md); cite them only where that document does.
Also read docs/analysis/requirements-validation.md (Excel vs stories), docs/analysis/req-coverage.md (prototype vs stories) and docs/analysis/architecture-review.md (architecture vs prototype, stories and model) where they exist, and report what matters to this reader. For the BA: the Excel gaps and new scope come first. For the architect: the architecture review comes first.

**When a supplied data model is in effect:** the report is about the SUPPLIED model. Put "Supplied model vs our default model" (DMX-… from the data-model review) in its own section and its own xlsx sheet, so the modeler can see what our default would add.

**Constraint changes:** a section "Changes forced by architecture constraints" (AC-… → model section → the rule before → the rule after → the cost and the mitigation), also as its own xlsx sheet.
