# Stage R2: Validate the requirement stories against the customer's Excel

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
The customer's own Excel ("{{CUSTOMER_EXCEL}}" in the project root) is what the client asked for. Its needs are already itemised as XR/NR stories in docs/analysis/requirements-excel.json, each with its cell reference. The team's dedicated stories are in docs/requirements/stories.json (RS). Your job: prove the stories cover what the customer asked for, and flag every difference.

1. For every XR/NR item, find the RS stories that cover it, by meaning, not by keyword:
   - **Covered**: every case and value is in the stories;
   - **Partly**: say exactly what is missing (a case, a threshold, a channel, a negative rule);
   - **Missing**: no story covers it.
2. For every RS story with no XR/NR behind it, classify it:
   - **Refinement**: it details a customer need; name which.
   - **New scope**: a capability the customer never listed. The customer must confirm it.
   - **Non-functional or persona rule**: expected; we flagged these as missing from the Excel.
   - **Unclear**.
3. **Conflicts**: where an RS story and the Excel disagree (values, thresholds, priority, who may do something). Give both texts and their sources.
4. **Priority drift**: an Excel Must that is lower in the stories, or the other way round.
Write it all through a script, docs/analysis/build_requirements_validation.py, which writes docs/analysis/requirements-validation.md and .json (ids VG-001…, stable across runs). The md opens with a summary, then: Excel needs missing from the stories (by priority), partly covered, new scope to confirm, conflicts, priority drift, and questions for the client or the BA.
Return: coverage counts (Covered/Partly/Missing) by Excel priority, the new-scope count, and the conflict count.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).

**Stories from documents (2026-11-16).** When docs/analysis/requirements-documents.json exists (DR/DN, made from the
customer's documents by stories-from-documents) and docs/requirements/stories.json does not, the DR/DN stories are the
"RS" of this stage: validate them against the Excel exactly as above. A conflict between a story and the Excel also
becomes a question on that story in requirements-documents.json (`questions`, blocking when a value or a permission
differs; default = the story's version, with the Excel's text quoted), so it reaches the story in Elixa.
