# Builder step 4: build one story

Story {{STORY}} of slice {{SLICE}}. Code folder {{CODE}}; planning folder {{PLANNING}} (read only).
Read `epics/{{SLICE}}/ready.md` (decisions to follow), `epics/{{SLICE}}/dod.json` (the items this story serves:
{{ITEMS}}), and the frozen test files those items run (listed in `epics/{{SLICE}}/frozen.json`). Read the planning
documents they cite (API files, ADRs, architecture) for the shape the code must have.

- Write the production code that makes those items' checks pass. Follow the stack and structure already in the code
  folder; keep it simple and readable; no speculative features beyond the slice.
- **You may not edit any file listed in frozen.json.** If a frozen test looks wrong, do not work around it: append the
  case to `epics/{{SLICE}}/amendments.md` (item, what is wrong, evidence, proposed change) and build to the DoD as written.
- No secrets in the repository: local-only test credentials go in a `.env.example` or the compose file, clearly marked.
- Run the items' check commands from dod.json (from the code folder root) until they pass or you can name why not.
- Commit: `git add -A && git commit -m "{{SLICE}} {{STORY}}: <what it does>"`.

Return: files added or changed, which of the items now pass (by running their check commands, not by belief), and
anything left with the reason.
