# Stage R1: Requirements intake (the dedicated requirement stories)

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
From now on the reference requirements are the dedicated stories the team supplies. The original customer Excel is used only to validate them (stage R2).

Input: {{REQ_SOURCE}}. It is one of:
- **Jira export**: a CSV or JSON file exported from Jira (path given). Read every issue.
- **Jira live**: a JQL query. Load the Atlassian tools with ToolSearch ("atlassian"). If they need sign-in (only `authenticate` tools are present), STOP and return problem "jira-auth-needed" (a person must sign in through /mcp). Never guess issues.
- **Excel**: an .xlsx file (path given). Find the header row and read every row.

Normalise into ONE story set, written by a script you create and keep: docs/requirements/build_stories.py (read the source → write the outputs), so a re-run gives the same result.
- docs/requirements/stories.json: an array of {id, title, story, acceptance:[...], priority, persona, area, labels:[...], status, nfr:bool, source_ref, source_url?, last_seen:"{{DATE}}"}.
  - id = the Jira key (e.g. PROMO-123). For Excel: the sheet's own id column if it has one, else "RS-" + the row number (stable as long as rows don't move).
  - acceptance = the acceptance criteria as written. If they're missing, use an empty list and add the note "no acceptance criteria"; NEVER invent them.
  - priority = the source's own priority, mapped to Must/Should/Could/Future. Keep the original value in labels.
  - persona = the role in "As a …", or the source's field.
- docs/requirements/stories.md: a readable view grouped by area, with counts, plus a "Quality of the stories" section. It lists stories with no acceptance criteria, no persona, no priority, duplicates, stories that bundle several needs, vague words ("fast", "easy"), and missing negative criteria where a permission is involved.
Keep ids stable against the previous stories.json (if one exists): a story that disappeared from the source is marked status "removed-from-source", never deleted.
Return: source type, story count by priority, the counts of the quality issues, and any problem.
