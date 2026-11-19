# Builder step 4: build one story

Story {{STORY}} of slice {{SLICE}}. Code folder {{CODE}}; planning folder {{PLANNING}} (read only).

**Read the brief before writing any code**: `epics/{{SLICE}}/briefs/{{STORY}}.md`, written by the Tech Lead from
dod.md's "How it will be built", the items' design halves, the planning documents at their ids and the frozen tests.
It is the shape the code must have and replaces reading those sources. {{HANDOFF}}
Open a source only for what the brief does not answer, and then only the part you need (`grep -n`, then `sed -n` a
range of at most 150 lines). Where the brief and a source disagree, the source wins: build to it and record the
difference in `epics/{{SLICE}}/amendments.md`.
Your answer names the design lines and the source ids you followed.

- Write the production code that makes those items' checks pass. Follow the stack and structure already in the code
  folder; keep it simple and readable; no speculative features beyond the slice.
- **Document as you write**, to `{{SCRIPTS}}/../prompts/doc-standard.md` (read it first): every class and every
  method you add or change gets a SEDFP comment — what it is for, every parameter, what it returns, what it throws and
  when, and the planning id (story, AT, ADR, NFR) that decides a rule. Before committing run
  `python3 scripts/doc_check.py` from the code folder root: no problem may be left in a file you touched.
- **Versions and libraries**: use the versions in `{{PLANNING}}/.elixa/stack.json` and the identity in
  `{{PLANNING}}/.elixa/engineering.json` (base package, groupId); never choose either from memory. If the Context7 MCP
  tools are available, look up any library API you are not sure of at that version: resolve the library id, then
  query the VERSIONED id (`/org/project/vX.Y.Z`) that matches the manifest, else the nearest lower version of the
  same minor line (4.1.0 for 4.1.2), else of the same major line; never the plain id, which serves whatever version
  Context7 holds by default. Name the id you used in your answer. Send only library names and questions, never this
  project's code or data. If the tools are not available, say so in your answer. Follow `{{SCRIPTS}}/../reference/<stack>.md` for the structure of the code.
- **You may not edit any file listed in frozen.json.** If a frozen test looks wrong, do not work around it: append the
  case to `epics/{{SLICE}}/amendments.md` (item, what is wrong, evidence, proposed change) and build to the DoD as written.
- No secrets in the repository: local-only test credentials go in a `.env.example` or the compose file, clearly marked.
- Run the items' check commands from dod.json (from the code folder root) until they pass or you can name why not.
- Commit: `git add -A && git commit -m "{{SLICE}} {{STORY}}: <what it does>"`.

**Keep your context small** (every turn re-sends everything you have read, so the cost of a turn grows with it):
- run builds, tests and containers through `python3 {{SCRIPTS}}/quiet.py <name> <command…>`: the whole output goes
  to `.build-logs/<name>.log`, you see the exit code, the failure lines and the tail; read more of the log with grep;
- never print a whole file over 200 lines, a whole pom tree, or a directory listing deeper than you need;
- **hand over after about 30 tool calls** (in a phased run a message "BUILDER HANDOVER" from the builder's own hook tells you when; it is genuine: obey it at once): if the story is not finished by then, commit what builds, write
  `epics/{{SLICE}}/handoff/{{STORY}}.md` (what is done, what is next, the files touched, the items still failing and
  their last error lines, what you learned that the brief does not say) and return `handoff`. A fresh developer
  carries on from your note.

Return: `done` or `handoff`, files added or changed, which of the items now pass (by running their check commands, not by belief), and
anything left with the reason.
