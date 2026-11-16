# Stage 7c: Designer report (heuristics, with gaps from the data model and the stories)

Read _shared.md ({{PROMPTS}}/). Output folder: {{ROLE_REPORTS}}/designer/ (create it, with a screenshots/ subfolder).

**Made on demand** (2026-11-16): this report is made only when a person asks for it, and it replaces the last one in its folder. Its first line says the date and which runs made the documents it read (from each document's build record in the planner state, or the run folder it came from).
Inputs: docs/analysis/heuristic-review.md, docs/analysis/traceability-and-gaps.md (requirements the prototype lacks: missing screens and states), docs/analysis/data-model-vs-prototype.md (screens showing data the model can't hold, and model concepts with no screen, e.g. regions), docs/analysis/nfr-persona-gaps.md (permission and non-functional gaps in the stories; role-dependent states to design: denied, read-only, masked codes, can't approve your own change), prototype/FIGMA-OPEN-QUESTIONS.md (number and flow errors in Figma, our closure decisions, conflicts after refresh), and {{SNAPSHOT}}/figma-diff.md.
Produce {{ROLE_REPORTS}}/designer/designer-report.html: one self-contained page with inline CSS (no external scripts), readable and printable, using the prototype's tokens (Roboto, the colours in prototype/styles.css). Screenshots are PNGs in screenshots/, rendered with headless Chrome (command in prototype/BUILD-GUIDE.md) and linked relatively. Sections:
1. Summary: the top 5 design actions.
2. Usability findings by severity, each with its screenshot, route, persona and suggested change.
3. Screens and states to design, from the requirements and permissions (each tied to story ids).
4. Data-model mismatches the design must resolve (each tied to DM/C ids).
5. Figma fixes needed (errors the prototype had to close itself), and conflicts after refresh.
6. What works well, so the team keeps it.
Return: the 5-line summary.

**Reference requirements.** If docs/requirements/stories.json exists (the dedicated stories, RS), it is the reference requirement set for this stage. The customer's Excel stories (XR/NR in docs/analysis/requirements-excel.json) are used only by the validation stage (docs/analysis/requirements-validation.md); cite them only where that document does.
Also read docs/analysis/requirements-validation.md (Excel vs stories), docs/analysis/req-coverage.md (prototype vs stories) and docs/analysis/architecture-review.md (architecture vs prototype, stories and model) where they exist, and report what matters to this reader. For the BA: the Excel gaps and new scope come first. For the architect: the architecture review comes first.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).
