# Stage 7a: Architect report

Read _shared.md ({{PROMPTS}}/). Output folder: {{ROLE_REPORTS}}/architect/ (create it).

**Made on demand** (2026-11-16): this report is made only when a person asks for it, and it replaces the last one in its folder. Its first line says the date and which runs made the documents it read (from each document's build record in the planner state, or the run folder it came from).
Inputs: the architecture document in effect (inputs.json's `architecture` ref: a supplied document, or architecture-generated/ once a person approved it; a new project may have none yet), docs/analysis/data-model-vs-prototype.md (conflicts that change service behaviour, such as lifecycle, versioning, alternatives in the cart response, and limits per version), docs/analysis/traceability-and-gaps.md (the non-functional evidence plan), docs/analysis/nfr-persona-gaps.md (permission and non-functional gaps; where each rule would be enforced), and this run's change list {{SNAPSHOT}}/figma-diff.md.
Write {{ROLE_REPORTS}}/architect/architect-report.md:
1. A summary in 5 lines.
2. What changed since the last run that affects the architecture: new flows, APIs, events, data or roles. For each, the component that changes and why.
3. Decisions waiting in Elixa's decision log (.elixa/decisions.json, status proposed) and any accepted one this run's evidence puts in doubt: propose a superseding record with `codeloom_propose_decision`, never write an ADR.
4. The non-functional evidence plan: which proof exists now (a test, a dashboard, a document) and which is missing.
5. Permission enforcement points (Entra ID / API Management / service / data).
6. Recommended changes to the architecture document and its diagrams, each with the evidence and who should decide.
Return: the 5-line summary.

**Reference requirements.** If docs/requirements/stories.json exists (the dedicated stories, RS), it is the reference requirement set for this stage. The customer's Excel stories (XR/NR in docs/analysis/requirements-excel.json) are used only by the validation stage (docs/analysis/requirements-validation.md); cite them only where that document does.
Also read docs/analysis/requirements-validation.md (Excel vs stories), docs/analysis/req-coverage.md (prototype vs stories) and docs/analysis/architecture-review.md (architecture vs prototype, stories and model) where they exist, and report what matters to this reader. For the BA: the Excel gaps and new scope come first. For the architect: the architecture review comes first.

**The architecture document is not written here** (2026-11-16). It is the architecture in effect: a supplied
document, or architecture-generated/ made by architecture-generate and approved by a person. This report READS it and
says what this run's evidence means for it: proposed changes as a list (what, why, the evidence, who decides), never an
edit and never a second copy. If no architecture document is in effect, say so first and point to architecture-generate.
- Near the top, a "Constraints" table: the answers and other constraints from `.elixa/architecture.json` that shape the
  design, how the document honours each, and the quality it costs plus the recovery (or "none"); any place the document
  does not honour one is the first finding.

Library notes (`.elixa/library-notes.md`) are written by the architecture review, not here (2026-11-16: reports are
made on demand only, and the builder needs the notes every time).

