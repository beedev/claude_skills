# Stage 7a: Architect report

Read _shared.md ({{PROMPTS}}/). Output folder: {{REPORTS}}/architect/ (create it).
Inputs: the architecture document in effect (inputs.json's `architecture` ref: a supplied document, or architecture-generated/ once a person approved it; a new project may have none yet), docs/analysis/data-model-vs-prototype.md (conflicts that change service behaviour, such as lifecycle, versioning, alternatives in the cart response, and limits per version), docs/analysis/traceability-and-gaps.md (the non-functional evidence plan), docs/analysis/nfr-persona-gaps.md (permission and non-functional gaps; where each rule would be enforced), and this run's change list {{SNAPSHOT}}/figma-diff.md.
Write {{REPORTS}}/architect/architect-report.md:
1. A summary in 5 lines.
2. What changed since the last run that affects the architecture: new flows, APIs, events, data or roles. For each, the component that changes and why.
3. Architecture decisions still waiting for approval, and any that new evidence changes.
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

**Library notes at the pinned versions (Context7).** When `.elixa/stack.json` exists in the planning folder, write
`.elixa/library-notes.md` beside it; the builder's agents read it and call no documentation service themselves.
Rewrite it only when it is missing or a version in stack.json differs from the version it records.
- For each library or framework in stack.json that code is written against (not the database server, the JDK or
  the build tool), resolve its Context7 library id, then query the VERSIONED id `/org/project/vX.Y.Z` matching
  stack.json, else the nearest lower version of the same minor line (4.1.0 for 4.1.2), else of the same major line;
  never the plain id, which serves Context7's default version.
- Per library, in plain words: the version, the Context7 id used, and what code at this version must get right
  for this architecture: configuration properties and their names, APIs removed, renamed or deprecated since the
  previous major version, and the idioms the architecture relies on (security, persistence, migrations, tests).
  Short code shapes, not tutorials. Ask about these topics only.
- Send Context7 only library names and questions, never this project's code, data or requirements.
- If Context7 is not available, write that at the top of the file and leave the sections empty; do not fill them
  from memory.
Name the file in architect-report.md.
