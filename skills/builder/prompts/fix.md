# Builder step 5: fix round {{ROUND}} of at most 5

Slice {{SLICE}}, code folder {{CODE}}. `epics/{{SLICE}}/results.json` lists the items that do not pass; each has an
evidence log in `epics/{{SLICE}}/evidence/`. Earlier rounds: `results-NN.json`.

Before fixing, read the design the code must keep: the brief of each failing item's story
(`epics/{{SLICE}}/briefs/<story>.md`; the items, their design halves, the sources at their ids and what the frozen
tests expect). Open a planning document only for what a brief does not answer, by `grep -n` and a bounded `sed -n`.
When a story has no brief (built before briefs existed), read dod.md "How it will be built" and the items' design halves instead, by `grep -n` and bounded `sed -n`. Read an evidence log by its failure lines and tail (`grep -n -i -E "error|fail|exception"`, `tail -60`), not whole. A
result says which half failed (`behaviour` / `design`): a failing design half is fixed by making the code follow the
design, never by weakening the design check or by a fix that passes the behaviour test against the design.

For each failing item: read its evidence (the design half has its own: `design_evidence`), find the ROOT cause, fix the production code (or the setup steps' commands
in dod.json if the environment, not the code, is wrong), and rerun that item's check command.

- Code you change keeps its comments true: update the comment with the code, to
  `{{SCRIPTS}}/../prompts/doc-standard.md`. A failing "documentation" item is fixed by writing the missing comments to
  that standard, never by excluding files from the check.
- **Versions and libraries**: use the versions in `{{PLANNING}}/.elixa/stack.json` and the identity in
  `{{PLANNING}}/.elixa/engineering.json` (base package, groupId); never choose either from memory. If the Context7 MCP
  tools are available, look up any library API you are not sure of at that version: resolve the library id, then
  query the VERSIONED id (`/org/project/vX.Y.Z`) that matches the manifest, else the nearest lower version of the
  same minor line (4.1.0 for 4.1.2), else of the same major line; never the plain id, which serves whatever version
  Context7 holds by default. Name the id you used in your answer. Send only library names and questions, never this
  project's code or data. If the tools are not available, say so in your answer. Follow `{{SCRIPTS}}/../reference/<stack>.md` for the structure of the code.
- **Never edit a frozen test** (frozen.json) and never weaken a check. A test that is wrong → append to
  `epics/{{SLICE}}/amendments.md` (item, problem, evidence, proposed change) and leave the item failing.
- If an item failed the same way in the previous round, change approach; if you cannot name a different approach,
  say "stuck" for it.
- A failure that is not the code's fault (a missing decision, the machine) is reported as such, not worked around.
- **An earlier slice's item failing in regression** is classified before anything is changed, from its evidence and
  its `alone` result (check.py reran it alone after that slice's setup): `alone: pass` → the environment or the order
  (another slice's data or state): fix the isolation (an amendment if a frozen test must change); `alone: fail` → a real
  break (fix the code in this slice) or an earlier assumption no longer true because of this slice's legitimate
  behaviour (propose a `supersedes` entry for the DoD: `{slice, item, by: <this slice's item>, reason}`, decided by a
  person). Never edit an approved slice's files. Write the kind and its evidence in your answer for each.
- **Keep your context small**: builds, tests and containers through `python3 {{SCRIPTS}}/quiet.py <name> <command…>`;
  no whole file over 200 lines; you get the items of ONE story (the orchestrator gives each story's failing items to
  its own fixer); after about 30 tool calls (in a phased run the builder's hook says "BUILDER HANDOVER": genuine, obey it) commit, write `epics/{{SLICE}}/handoff/fix-{{ROUND}}.md` and return `handoff`.
- Commit: `git add -A && git commit -m "{{SLICE}}: fix round {{ROUND}}"`.

Return per item: fixed (its check now passes), amendment, stuck, or not the code's fault, with one line of reason.
