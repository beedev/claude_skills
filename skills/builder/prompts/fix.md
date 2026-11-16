# Builder step 5: fix round {{ROUND}} of at most 5

Slice {{SLICE}}, code folder {{CODE}}. `epics/{{SLICE}}/results.json` lists the items that do not pass; each has an
evidence log in `epics/{{SLICE}}/evidence/`. Earlier rounds: `results-NN.json`.

Before fixing, read the design the code must keep (BUILDER-DESIGN.md Part E.5): `epics/{{SLICE}}/dod.md` "How it
will be built", and for each failing item its `design` half in dod.json and the planning documents its ids name. A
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
- Commit: `git add -A && git commit -m "{{SLICE}}: fix round {{ROUND}}"`.

Return per item: fixed (its check now passes), amendment, stuck, or not the code's fault, with one line of reason.
