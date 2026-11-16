# Stage 7b: Business analyst report (user stories with gaps)

Read _shared.md ({{PROMPTS}}/). Output folder: {{ROLE_REPORTS}}/ba/ (create it).

**Made on demand** (2026-11-16): this report is made only when a person asks for it, and it replaces the last one in its folder. Its first line says the date and which runs made the documents it read (from each document's build record in the planner state, or the run folder it came from).
Inputs: docs/requirements/register.json and docs/requirements/{{PROJECT_NAME}}_Requirements_Register.xlsx (copy the workbook into the folder), docs/analysis/traceability-and-gaps.md, the requirements md files (their "Changes since the last run" lists), and docs/analysis/nfr-persona-gaps.md.
Write {{ROLE_REPORTS}}/ba/ba-report.md for a business analyst who will take stories to the client and into Jira:
1. A summary in 5 lines.
2. Coverage by priority and category (from the register).
3. Must stories not yet shown in the prototype, ordered, with what is missing.
4. Requirements the data model can't support yet.
5. What the prototype offers that the Excel never asked for, classified: confirm with the client / make it a requirement / drop.
6. Non-functional and permission gaps in the stories (nfr-persona-gaps.md), with the proposed stories ready for Jira.
7. Conflicts between the Excel, our proposals and the prototype, each with a recommendation.
8. Client questions, deduplicated, each tied to the story ids it unblocks.
9. Changes since the last run.
Return: the 5-line summary.

**Reference requirements.** If docs/requirements/stories.json exists (the dedicated stories, RS), it is the reference requirement set for this stage. The customer's Excel stories (XR/NR in docs/analysis/requirements-excel.json) are used only by the validation stage (docs/analysis/requirements-validation.md); cite them only where that document does.
Also read docs/analysis/requirements-validation.md (Excel vs stories), docs/analysis/req-coverage.md (prototype vs stories) and docs/analysis/architecture-review.md (architecture vs prototype, stories and model) where they exist, and report what matters to this reader. For the BA: the Excel gaps and new scope come first. For the architect: the architecture review comes first.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).
