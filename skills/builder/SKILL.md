---
name: builder
description: Builds an Elixa project sprint by sprint from the AI SDLC Planner's documents, row by row from Elixa's work board - one short session per row from its exact pack, the prototype as the frontend's reference, a blind acceptance tester, one sprint test of at most 3 rounds against a stack that stays up, leftovers carried to the next sprint, scripted process checks, and a person's (or a scripted PO) approval. Paired (row by row with the person) or autonomous (claude -p per row). Use for "/builder init", "/builder sprint <S-n>", "/builder slice <SL-id>" or "/builder status".
---

# /builder — build a sprint from the board, checked by scripts, approved by a person

Design: Elixa `tasks/todo.md` section 5a items 1-23 (2026-11-24). The planner made the documents (the planning folder,
read only); the builder writes code in a separate code folder. `SKILL_DIR` = the real folder of this file.

**What keeps this honest is not this text.** Rules live where they cannot be skipped: scripts that fail
(`scripts/process_check.py`, `sprint_test.py`, `screen_check.py`, `stack_check.py`, `layer_check.py`, `doc_check.py`),
a Stop hook
(`hooks/row_guard.py`), harness permissions (`run_session.py`) and Elixa's board rules (done needs evidence; a
decision needs a person). This file is the order of work. A new rule replaces a line here, or becomes a check.

**The board** is Elixa's: one row per requirement (`codeloom_board_get`, `codeloom_board_update`), with WHEN/THEN
criteria, exact refs and the prototype screen; `codeloom_builder_story_pack` gives a row its full context. There is
one version of each requirement. `sprint_test.py` and `process_check.py` send each round and process check to
Elixa's Build tab themselves (`scripts/elixa_send.py`); never send them by hand. **Talking to people** goes through Elixa notifications (`codeloom_notify`, source
"builder", `resume_skill` "builder", the code folder absolute): kind **ask** for questions (all at once, with your
recommendation), **action** for the approval, **report** at the end. In the terminal, one line and the link.
**The run reports itself** (Elixa 5c item 20): `RUN = python3 SKILL_DIR/../planner/scripts/elixa_run.py`, from the code
folder. It shows the run on Elixa's Jobs page and Build tab however it was started ("started by hand on <machine>"),
keeps it alive with heartbeats, and carries a person's Stop. It never fails the build: if Elixa is unreachable it
prints one line and the build goes on. **Say each step** (Elixa 5c item 25): at every step change send
`RUN check "<the step, short>"`; the note is the Build tab's "Now: ..." line. The scripts send their own
(`run_session.py`: "writing the blind tests", "building RQ-038 (3 of 5)", "fixing RQ-038 (1 of 2)";
`sprint_test.py`: "sprint test, round 1"); you send the others named in the steps below. **Stop** in Elixa always
means "finish this step, then stop": any `RUN check` (or a script) exiting 3 (sprint_test.py: 4) means start nothing
new, save the board, send the report notification (rows done, rows left) and `RUN finish stopped "<rows done, rows
left>"`.

## /builder init

1. Take the planning folder and the code folder. Read `<planning>/.elixa/planner.json` (elixaProjectId). Check that
   `codeloom_board_get` answers for that project; if not, the code folder needs the planning folder's `codeloom` MCP
   entry (`claude mcp add codeloom --scope local …`): say so and stop.
2. Versions: `python3 SKILL_DIR/scripts/stack_check.py --init SKILL_DIR/stacks/<stack>.json <planning>/.elixa/stack.json`
   when it is missing. Any version other than the default is a question for the person; their answer goes in as
   `"decidedBy"`. What this machine has installed is never a reason: Docker or toolchains supply the version.
3. Create the code folder (`git init -b main`, README naming the planning folder and commit, `.gitignore`), copy
   `SKILL_DIR/scripts/doc_check.py` to `scripts/`, and write `.elixa/builder.json`:
   `{elixaProjectId, planningRoot, codeRoot, stack, environment: "persistent", frontend: true|false, sourceDirs: [..],
   rowModel: "sonnet", sprintTest: {start, architecture, acceptance, regression, unit}, criticalFlows: [..],
   screens: [{name, check: "pixels"|"tokens", prototype, app, maxDiff, mask, storageState}], designTokens?, tokenRoles?,
   refreshData?, layers: [], layersSource?}` (a screen the prototype has: "pixels", the default; one it has not mapped:
   "tokens", no "prototype", checked against the planning folder's prototype/tokens.json; commands and
   layers are filled in sprint zero).
4. Write `.elixa/memory.md`, at most about 150 lines, facts only: what the system is and for whom; the stack and
   versions; where each cross-cutting layer lives (by the class or file name builder.json `layers` gives) and how a
   feature uses it; conventions; how to start the stack and run one test; test users; the critical
   flows; where the prototype is and how it is served. Sessions read it first; keep it current. Commit.

## /builder sprint <S-n> [paired|autonomous] [auto-approve by "<name>"] [po-decides]

`/builder slice <SL-id> …` is the same with the slice as a one-slice sprint. Default: paired for the first sprint,
then what the person chose. `SPRINT` below is the key given.

0. **Start.** `RUN start builder "<the command as given, e.g. /builder sprint S-3 autonomous>"`. `codeloom_get_responses` (source "builder") and apply them. `RUN check "start check"`, then run
   `python3 SKILL_DIR/scripts/process_check.py start SPRINT`: it reads `codeloom_board_get` sprint SPRINT itself and
   writes `.elixa/sprints/SPRINT/board.json` exactly as Elixa returned it (never write or edit board.json yourself;
   if Elixa cannot be read the check fails). Fix what you can (configuration, memory file), ask for the rest.
   **Every row is built from a written design** (5c item 18): the planner's story design
   (`<planning>/docs/deliverables/feature-designs/index.json` "stories"; board refs `design`), and for a complex
   feature (an outside dependency, AI, money, background work, security) also its feature design (refs `docs`).
   The check fails while a ready row has no design: park it with that question, or have the planner make the
   designs and board refs first. Each done row ends with its as-built note (files and tests per criterion,
   departures from the design), which the Stop hook requires. **Questions up front:** every row not ready (an open blocking question), every row with no refs,
   anything unclear: one **ask** notification with all of them. Those rows are parked
   (`codeloom_board_update` status parked, the question as note); the others go ahead. Nothing waits for an answer.
1. **Sprint zero** (the project's first sprint; no platform layer yet). Build the walking skeleton and the platform
   layer before any feature: generate the starter from the chosen versions (e.g. Spring Initializr, `npm create`),
   never from memory; tables from `schema.sql`; API types and stubs generated from the OpenAPI files; the frontend
   shell from the prototype's code; one screen that calls one API that writes one table, end to end; the stack up
   and staying up. **The cross-cutting layers** (sign-in and grants, errors, logging, configuration, cache, HTTP
   client, AI gateway, audit, whatever else the architecture lists): the list is the planner's, `layers` in
   `<planning>/architecture-generated/architecture.json`, each needed or not needed with why. (A supplied
   architecture has no such list: write each layer's id, name and needed into builder.json yourself, from that
   document, name it in `layersSource`, and ask the person about any layer it does not decide.) For every needed
   layer build the code, at least one test that exercises it, and the architecture's rule for it as an architecture
   test (ArchUnit, dependency-cruiser or the stack's equivalent, run by `sprintTest.architecture`), e.g. no
   controller calls an outside HTTP client, only the AI gateway calls a model, no feature reads the environment.
   Record each in builder.json `layers`: `{id, where: [paths], tests: [paths], rules: [{file, name}]}`; a rule
   that cannot be written is `{none: "<why>", decidedBy: "<person>"}`, only after asking. Name each in the memory
   file. `layer_check.py` (run by `process_check end`) fails the sprint while any of this is missing. The rest of
   the compliance section's rules become architecture tests too. Fill in builder.json's commands.
2. **Blind tests.** `python3 SKILL_DIR/scripts/run_session.py blind SPRINT`. It writes `expected.json` and
   `tests/acceptance/SPRINT/` from the requirements without seeing the code. Its "unspecified" criteria go to the
   person in one ask notification. Write `.elixa/sprints/SPRINT/regression.txt`: the critical flows plus the earlier
   rows `codeloom_blast_radius` says this sprint's changes reach.
3. **Rows**, ready rows in board order, numbered i of n (n = the ready rows). **Stop between rows:** paired, run
   `RUN check "building <KEY> (i of n)"` before each row; autonomous, `run_session.py row <KEY> SPRINT i/n` makes
   that check itself. Exit 3 means a person asked in Elixa to stop: start no new row, skip the sprint test, save the
   board, send the report notification (rows done, rows left) and `RUN finish stopped "<rows done, rows left>"`.
   **Paired:** build the row here yourself, following
   `SKILL_DIR/prompts/build-row.md`; show the person the first finished row (the screen beside its prototype) before
   starting the second. **Autonomous:** `python3 SKILL_DIR/scripts/run_session.py row <KEY> SPRINT <i>/<n>` per row;
   read `.elixa/rows/<KEY>.json` after each.
   **A test that looks wrong is never yours to fix.** Nobody in a build (you, a row or fix session, a subagent)
   edits `tests/acceptance/`, `expected.json` or `blind.json`: the harness denies the file tools there, and doing it
   with Bash is the same breach. Only the blind tester (`run_session.py blind`, which records its commits in
   blind.json) or a person changes them. A row that fails on a test it thinks is wrong is marked failed with the
   test, the reason and a recommendation (build-row.md step 8). Collect every such test of the sprint into **one ask
   notification** to the person: per test the row, `path::name`, what it expects, what the requirement or contract
   says, and your recommendation. A person who changes a test (or adopts a commit that did) records it in Elixa's
   Build tab, signed in: commit, sprint, rows, why. `process_check.py end` accepts a commit that changed the tests
   only when blind.json or such a record names it; a commit message such as "(person)" or "(blind)" proves nothing
   and is not read.
4. **Sprint test**, once the sprint's rows are in: `python3 SKILL_DIR/scripts/sprint_test.py SPRINT` (it sends
   "sprint test, round N" itself). On failures, fix by row (`run_session.py fix <KEY> SPRINT <i>/<n>` over the failing
   rows, or here when paired after `RUN check "fixing <KEY> (i of n), round N"`) and run the next round. **At most 3 rounds**
   (the script refuses a fourth). What still fails becomes a row at the top of the next sprint:
   `codeloom_board_update` with `carry_over` {…, found_by "sprint-test", evidence: the round file}; mark the row
   failed. A **blocker** (the stack does not start; a security or money rule broken) means the sprint is not
   approvable: say so first.
5. **End.** `RUN check "end check"`, then run `process_check.py end SPRINT` (it reads the board from Elixa again and
   rewrites board.json; never write it yourself). Then the approval, after `RUN check "waiting for the approval"`
   (or `"PO agent approving"` when it decides):
   - Default: an **action** notification with the board counts, the round results, the screen images, carried rows
     and the process check. The person approves in reply; record their decision on each row
     (`codeloom_board_update` decision accepted|changes|rejected, by_name the person).
   - `po-decides` or `auto-approve`: only when the process check passed, the last round has no failure and no
     blocker, and nothing was skipped or assumed; record decisions with by_name "PO agent (scripted results)". In
     every other case it goes to the person as above.
   - Once every row has a decision and none is "changes": `codeloom_board_update` with `approve_sprint` SPRINT and
     by_name the approver. Elixa folds each accepted change row into its requirement (its delta) and records it, so
     the board holds one current version. A refusal names the rows still undecided or sent back: those go back to
     the person; never record a decision to get past it.
   - Then tell the person the scope check is due: re-ingest the code in Elixa and compare it with the sprint's rows
     (implemented / partly / missing / unplanned); gaps become carried-over rows (found_by "scope-check").
   - A planning document the build found out of date (the code's copy of an OpenAPI file, the data model or a design
     says more than the planning folder's) is the planner's work, never a sprint's: `carry_over` {for "planner",
     docs: [its paths], …} (prompts/build-row.md step 7), titled after the project's document ("Bring the CRM App's
     API definition up to date with RQ-003"). It is in no sprint and never ready; Elixa shows it under "For the
     next planner run" and the next planner run closes it. Never put such a row in a sprint.
   - A **report** notification closes the sprint. Then `RUN finish done "<two or three sentences: rows done, carried,
     the approval>"`; `RUN finish failed "<why>"` when the sprint ended on a blocker or an error.

## /builder status

`codeloom_board_get` (no sprint): rows by status, decisions, carried rows; the latest round and process check of
the current sprint from `.elixa/sprints/`.

## /builder respond <notification id>

Started by Elixa when a person replies. `RUN start builder "/builder respond <id>"` first and `RUN finish …` last;
rows it builds get `RUN check` first, as in a sprint. `codeloom_get_responses` (`project_id`, `notification_id`); do what it asks
(answer → un-park the row and build it; an approval → record the decisions); then `codeloom_mark_responses_applied`
and a short report notification.
