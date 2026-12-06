# Stage R1: Requirements intake (the dedicated requirement stories)

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
From now on the reference requirements are the dedicated stories the team supplies. The original customer Excel is used only to validate them (stage R2).

Input: {{REQ_SOURCE}}. It is one of:
- **Jira export**: a CSV or JSON file exported from Jira (path given). Read every issue.
- **Jira live**: a JQL query. Load the Atlassian tools with ToolSearch ("atlassian"). If they need sign-in (only `authenticate` tools are present), STOP and return problem "jira-auth-needed" (a person must sign in through /mcp). Never guess issues.
- **Excel**: an .xlsx file (path given). Find the header row and read every row.

Normalise into ONE story set, written by a script you create and keep: docs/requirements/build_stories.py (read the source → write the outputs), so a re-run gives the same result.
- docs/requirements/stories.json: an array of {id, title, story, acceptance:[...], priority, persona, area, labels:[...], status, nfr:bool, source_ref, source_url?, last_seen:"{{DATE}}", epic_key, epic_name, feature_key, feature_name, tree_from}.
  - The story tree (Epic, then Feature, then story; the same shape for every input, Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 3): Jira: the issue's Epic is the Epic (its key as epic_key when it is short, else "EP-nn" with the Jira key in epic_name), its component (or first functional label) the Feature ("FE-nn"). Excel: an area or module column is the Epic, a sub-area column the Feature. `tree_from` = "source". Where the source gives none, propose them from the stories (a Feature is one business capability; an Epic a business area) and set `tree_from` = "proposed". Keys stable across runs.
  - id = the Jira key (e.g. PROMO-123). For Excel: the sheet's own id column if it has one, else "RS-" + the row number (stable as long as rows don't move).
  - acceptance = the acceptance criteria as written. If they're missing, use an empty list and add the note "no acceptance criteria"; NEVER invent them.
  - priority = the source's own priority, mapped to Must/Should/Could/Future. Keep the original value in labels.
  - persona = the role in "As a …", or the source's field.
- docs/requirements/stories.md: a readable view grouped by area, with counts, plus a "Quality of the stories" section. It lists stories with no acceptance criteria, no persona, no priority, duplicates, stories that bundle several needs, vague words ("fast", "easy"), and missing negative criteria where a permission is involved.
Keep ids stable against the previous stories.json (if one exists): a story that disappeared from the source is marked status "removed-from-source", never deleted.
**Increments** (Elixa docs/elixa/PLANNER-TABS-DESIGN-2026-12-06.md section 9). A new source given for a project that
already has stories is an increment: make stories from the new source only, joining the existing Epics and Features
by their keys (a new Feature only for a capability none of them holds). An item that alters an earlier story that is
built (its slice approved or started: `slices` in `codeloom_planner_get_decisions`) becomes a **change story**, never
an edit of the old one: a new id, `changes` = the old story's id, `supersedes` = the old story's criteria it replaces
as "AC-n" (AC-1 is its first criterion), and its own criteria. Add `changes` and `supersedes` to that story's entry in
stories.json. An earlier story not built yet is updated in place, keeping its id.
Return: source type, story count by priority, the counts of the quality issues, and any problem.
