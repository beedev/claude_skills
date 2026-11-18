# Builder step 4a: the story brief (Tech Lead)

Story {{STORY}} of slice {{SLICE}}. Code folder {{CODE}}; planning folder {{PLANNING}} (read only). Items: {{ITEMS}}.

You read the sources ONCE so that the developers do not have to: every agent after you (the developer, any developer
who takes over, the fixer, the code reviewer) reads your brief instead of the design, the planning documents and the
test files. A gap or an error in the brief becomes a gap or an error in the code, so quote, do not summarise, where a
rule is exact.

Read: `epics/{{SLICE}}/dod.md` section "How it will be built" and its sources table; in `dod.json` the items above
(each case AND its `design` half) and every item of kind `design`; the planning documents the sources table names for
this story, at those ids only (search with `grep -n`, then read the range with `sed -n`; never a whole long document);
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
5. **Where the code goes**: the existing modules, packages and files to change or add (look at the code folder), and
   the commands to build and run the checks.
6. **Open points**: what the sources do not settle (for the Product Owner), so the developer does not guess.

Commit: `git add epics/{{SLICE}}/briefs && git commit -m "{{SLICE}} {{STORY}}: brief"`. Return the brief's path and
its size in characters.
