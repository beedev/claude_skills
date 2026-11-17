# Builder step 4: build one story

Story {{STORY}} of slice {{SLICE}}. Code folder {{CODE}}; planning folder {{PLANNING}} (read only).

**Read the design before writing any code** (BUILDER-DESIGN.md Part E.5); it is the shape the code must have:
1. `epics/{{SLICE}}/dod.md`, section "How it will be built", and its sources table;
2. in `epics/{{SLICE}}/dod.json`, the items this story serves ({{ITEMS}}): each case AND its `design` half, and every
   item of kind `design` (slice-wide rules: migrations, schemas, logging, identity);
3. every planning document the sources table lists for this story's ids, opened at those ids: the solution
   architecture (the part the story belongs to, its flows, its D- decisions), the architecture decisions
   (`.elixa/architecture.json`: the binding `answers`, and its `engineering` list for how the code is written), the data model's tables, the contract's operations, the design spec's DS
   entries, the accepted ADRs (the decision log, `.elixa/decisions.json`), the threat model's mitigations, the persona and permission rules. Where the design and a source
   disagree, the source wins: build to it and record the difference in `epics/{{SLICE}}/amendments.md`;
4. `epics/{{SLICE}}/ready.md` (decisions to follow) and the frozen test files those items run (listed in
   `epics/{{SLICE}}/frozen.json`), including the design checks.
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

Return: files added or changed, which of the items now pass (by running their check commands, not by belief), and
anything left with the reason.
