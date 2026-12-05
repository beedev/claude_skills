# Deliverable: delivery plan
Read _shared.md. Output: docs/deliverables/delivery-plan.md (epic ids EP-…, slice ids SL-…, stable). Inputs: docs/requirements/register.json, docs/analysis/traceability-and-gaps.md, docs/deliverables/api/, the decision log (.elixa/decisions.json and docs/deliverables/decision-log.md: an accepted ADR binds, a proposed one is a decision waiting) and docs/deliverables/risks.md.
1. Epics: **reuse the Epics the stories already carry** (`epic_key`, `epic_name` in register.json: the BA's story
   tree, Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 3.3), with the same keys and names, so the board, the
   requirements page and this plan show one Epic per area. Only stories that carry none are grouped by capability
   into new Epics, numbered after the highest key in use.
2. MVP slices in build order: each slice an end-to-end thin cut that can be demonstrated (e.g. "one percentage-off promotion priced in the cart"), with its stories, dependencies (APIs, data, decisions, client answers), a rough size (S/M/L with the reasoning) and its risks.
   **The slice lines are a contract with Elixa.** Elixa builds the work board from this file: it reads each slice's stories, what it needs and what it shows only from three lines directly under the slice's `### SL-nn Title` heading, written exactly like this:

   ```
   ### SL-02 Percent off, priced in the cart
   - **Stories:** DR-004, DR-005, DR-006 to DR-009, DN-002
   - **Needs first:** SL-01.
   - **Shown at the end:** an author creates a 10% order promotion and a cart of $100 is priced at $90.
   ```

   - `**Stories:**` lists the story ids of docs/requirements/register.json, separated by commas; "DR-006 to DR-009" is a range. Never write "every story above", "the rest" or a group name instead of the ids, and never put the only list of ids under build steps or in a table: Elixa does not read those, and a story it does not find in a slice is a board row the builder never sees.
   - `**Needs first:**` names the earlier slices (SL-01, SL-02), or "nothing.", or "every earlier slice.". Other dependencies (APIs, decisions, client answers) go in the text after it.
   - `**Shown at the end:**` is the one-line demonstration.
   - **Slice numbers continue after the board's.** `.elixa/board-slices.json` lists every slice Elixa already has, built,
     approved or planned, with its rows (the planner run writes it from Elixa). A slice the board has keeps its number
     and, when it is approved or started, only its rows. Any new slice, an enhancement's above all, is numbered after
     the highest slice in that file and in this plan, never reusing a taken number (2026-12-02: the CRM App's new
     slices were numbered SL-02 to SL-04, sprints approved in November). The rows Elixa holds (board changes, people's
     requirements, listed in the file's `rows`) may be placed in slices like register stories; Elixa takes their slice
     from this plan. scripts/plan_check.py fails a plan that breaks either rule.
   - **Every story in the register goes in exactly one slice**, also when the plan has only one slice (then its `**Stories:**` line lists every id). The review runs scripts/plan_check.py, which fails a story in no slice or in two, and a slice that names a story the register does not hold.
3. The critical path, and what blocks it (unanswered client questions, decisions waiting).
4. What is deliberately later, and why.
Plain English; a BA or PM must be able to turn it into sprints without a meeting.
