# Stage A2: Prototype → requirement stories

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
Reference requirements: docs/requirements/stories.json (RS). The prototype's own stories (PR, from the prototype-stories stage) are in docs/analysis/requirements-prototype.json; the prototype itself is prototype/ (routes in BUILD-GUIDE.md).
1. For every RS story, decide its prototype coverage by meaning:
   - **Full**: every acceptance criterion is visible and working;
   - **Partial**: name the criteria that are missing;
   - **Hint-only**: a control with nothing behind it;
   - **None**.
   Cite the routes. Check at least one negative criterion per permission story: is the refusal shown?
2. For every PR story no RS story asks for, classify it: confirm with the client / adopt as a requirement / drop.
3. Screens and states the stories need that don't exist (by story id).
Write docs/analysis/req-coverage.json (items with stable ids RC-…) and docs/analysis/req-coverage.md (the same items for people, one table row per RC id) yourself, directly: no project script. `md_json_agree.py` checks the two hold the same ids. Return: coverage by priority, the prototype-only count by class, and the top missing screens and states.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).
