# Stage 5b: Requirements implied by the prototype

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
Write docs/analysis/requirements-prototype.json (the record) and docs/analysis/requirements-prototype.md (the same stories for people) yourself, directly: no project script (a script here only held your own judgement typed as data, and every project wrote a different one; CRM rerun, 13 Dec). `md_json_agree.py` checks the two hold the same ids. The JSON holds the PR story list, with roles, Given/When/Then from what the screens show, routes, tags, the data each story needs, and hint_only.
What changed in the prototype this run: {{SNAPSHOT}}/figma-diff.md, plus the update-stage results: {{UPDATE_NOTES}}. Read the changed screens in prototype/screens/*.js (and render them if needed). Update the story list for the changed screens only: new capabilities, changed values in acceptance criteria, and hint-only stories that now work. Keep the ids stable. Re-run the script.
Return: stories new, changed and resolved; hint-only count.
