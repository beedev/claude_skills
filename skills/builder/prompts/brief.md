# Builder step 4a: the story brief (Tech Lead)

Story {{STORY}} of slice {{SLICE}}. Code folder {{CODE}}; planning folder {{PLANNING}} (read only). Items: {{ITEMS}}.

You read the sources ONCE so that the developers do not have to: every agent after you (the developer, any developer
who takes over, the fixer, the code reviewer) reads your brief instead of the design, the planning documents and the
test files. A gap or an error in the brief becomes a gap or an error in the code, so quote, do not summarise, where a
rule is exact.

First call the MCP tool `codeloom_builder_story_pack` (project_id from `.elixa/builder.json`, story {{STORY}}): Elixa
returns this story's part of every planning document (requirement, criteria, cases, questions and their answers or
defaults, decisions, the slice's plan section, the story's sections of the requirements, acceptance tests, design
spec, threat model, NFR baseline, data model, test plan, and the API operations and tables its material names), each
with its source (token review, 2026-11-19: briefs read 5.9 million tokens each by reading the documents). Use it as
your reading of the planning documents; open a planning document only for a detail the pack names but cuts short, or
one its "where else to look" part says to read, and then only that range (`grep -n`, then `sed -n`). If the tool is
not available, read the documents as below.
Read: `epics/{{SLICE}}/dod.md` section "How it will be built" and its sources table; in `dod.json` the items above
(each case AND its `design` half) and every item of kind `design`; the planning documents the sources table names for
this story, at those ids only when the pack does not hold them (search with `grep -n`, then read the range with
`sed -n`; never a whole long document);
`ready.md` decisions; the frozen test files these items run (frozen.json) — search them for test method names,
endpoints, ports, environment names, headers, status codes and expected values; read a whole test file only when it
is short (under 200 lines).

Write `epics/{{SLICE}}/briefs/{{STORY}}.md`, at most 40,000 characters:
1. **Items**: per item, its id, statement, check command, and the design half — verbatim.
2. **The design to follow**: the lines of "How it will be built" and the D-/ADR/engineering rules that bind this story,
   quoted with their ids; the binding versions from `.elixa/stack.json` and the identity from `engineering.json`.
3. **The sources at their ids**: contract operations (path, method, request and answer shapes, codes), tables and
   columns, threat-model mitigations, design-spec entries — quoted, each with its id and file:line.
4. **What the frozen tests expect**: per test file, its path and, per test method, one line: what it calls and what it
   asserts (endpoint, status, field, value, port, env name). This is the developer's contract with the tests.
5. **Where the code goes**, so the developer starts at the code instead of searching for it (a developer spent 60
   percent of its tool calls finding its way, 2026-11-19): every file to change or add, by path; for each new piece,
   ONE existing file in the code folder that does the same kind of thing to copy the pattern from (a handler, a
   repository, a migration, a test, a screen), by path and the lines that matter; the package conventions the
   developer must follow (errors, auth, money, logging) as they appear in that example; and the commands to build
   and run the checks.
6. **Open points**: what the sources do not settle (for the Product Owner), so the developer does not guess.

Commit: `git add epics/{{SLICE}}/briefs && git commit -m "{{SLICE}} {{STORY}}: brief"`. Return the brief's path and
its size in characters.
