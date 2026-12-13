---
name: planner
description: AI SDLC Planner for an Elixa project. Takes stock of a project's inputs (stories, customer Excel, data model, architecture constraints, design docs, Figma, prototype), plans which SDLC deliverables can be made (a lean set by default: the requirements, the foundation, the designs; Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md) and stops for approval in Elixa, then makes the approved ones, the real work through a review, fix, review-again loop and the generated ones checked by their scripts. Use for "/planner init", "/planner plan", "/planner run", "/planner refs", "/planner status", "/planner review <target>" or "/planner kit" (Word, Excel and architecture-deck copies for customers) in a project folder.
---

# /planner — the AI SDLC Planner

**Elixa holds, this machine runs.** Every agent runs here, in this Claude Code, on this person's own plan.
Elixa (any install, including a shared server) stores the run, shows it in the project's **Planner** tab, and
is where a person approves the plan, answers questions and decides review issues. They talk through the
Elixa MCP server (`codeloom_planner_*` tools). Design: `docs/planner/MODULE-DESIGN.md` in the Elixa repo.

This skill keeps Claude Code features (the Workflow tool, the `egm:egm-*` reviewer agents). Teams on other
tools take this folder and adapt it; the catalog, prompts and scripts are plain files.

## Files in this skill

`SKILL_DIR` below is the real folder of this file (resolve symlinks: `realpath` of the folder holding SKILL.md).

| File | What it is |
|---|---|
| `catalog.json` | the input types, phases and deliverables (15 retired on 2026-12-08: each says where its content went) |
| `CONTRACT.md` | the JSON shapes of the run files (request, inputs, plan, progress, run) |
| `planner.js` | the workflow: `mode` plan, review (and the classic run, for a plan with the Figma intake) |
| `run.js` | the run, area by area (one step at a time, the lead between steps): author, render, designs, review, fix, solo |
| `prompts/areas/` | the area authors (`requirements.md`, `foundation.md`, `delivery.md`, `_author.md`), `render.md`, `designs.md`, `review.md`, `fix.md` |
| `prompts/` | one prompt per stage, plus `_shared.md`, `review.md` (the full review, round 1), `fix-check.md` (rounds 2 and 3), `fix.md`, `review-targets.md` |
| `scripts/` | deterministic steps: `figma_diff.py`, `build_register.py`, `build_start_page.py`, `fingerprint.py` (input fingerprints, used by the planner and the executor), `elixa_upload.py` (every upload), `diagram_check.py`, `overview_check.py` and `overview_deck.py` (the architecture overview's check and its HTML deck), `design_check.py` (the story and feature designs' check; `--brief <story>` prints a story's design beside the accepted decisions that bind it), `office_kit.py` (the deliverable kit: Word, Excel and the architecture deck; `/planner kit`) (they work on the folder given in `PLANNER_ROOT`) |

## Before anything: the project profile and the connection

The project folder (the current directory) holds `.elixa/planner.json`:

```json
{ "contract": 2, "elixaProjectId": "<uuid>", "elixaUrl": "http://localhost:3005", "projectName": "PromoEngine",
  "mcpServer": "codeloom",
  "paths": { "prototype": "prototype/", "dataModel": "docs/design/model.md", "customerExcel": "Client use cases.xlsx",
             "architectureDoc": "docs/architecture/architecture.md",
             "runs": ".elixa/planner/runs", "state": ".elixa/planner/state.json" },
  "figma": { "fileKey": "", "pageId": "" } }
```

`mcpServer` is the name the Elixa MCP server has in this Claude Code (`claude mcp list`); tools are then
`mcp__<mcpServer>__codeloom_planner_*`. If the tools are missing, tell the person how to connect, and stop:
`claude mcp add --transport http elixa <elixa address>/mcp --header "Authorization: Bearer <Elixa API key from Settings>"`.
A server added during this session is only visible in a NEW Claude Code session.

Then, before any work, check that these skills and this Elixa fit (they come from different places and meet here):
`cd <project folder> && python3 SKILL_DIR/scripts/elixa_compat.py check`. Exit 1: they do not fit; tell the person the
printed reasons word for word (they say what to update) and stop. Exit 2: Elixa could not be asked; the connection
advice above applies. `elixa-requires.json` in this skill is generated (`elixa_compat.py generate`): never edit it by
hand, and run `generate` after adding a call to a new Elixa tool.

**This skill's own files are read-only during a run** (SKILL_DIR, everything in it: prompts, scripts, catalogs).
A run on a tester's computer once fixed a skill script in place (2026-12-11). The fix was right, but it stayed on
that one computer and blocked its next update. When a skill script fails on this project's files, do not patch the
skill: work around it in the project (a project-local script, or the step by hand), and tell the person with
`codeloom_notify` (kind "report", title starting "Skill defect:") saying the script, the error and the fix you would
make, so it is fixed in the skills repository for everyone.

## Running the workflow: the rules

- **The model is a setting.** Every workflow agent follows this session's model. Elixa starts the session on the
  project's planner model (How Elixa runs; default Opus). Started by hand, choose it with `/model` first. A full run
  starts about 100 agents, and every Claude Code session on the account shares one allowance: on a plan with a
  5-hour limit, Sonnet is the safe choice (on 2026-11-14 a run on a larger default model used up the allowance).

- **Never paste, copy or edit `planner.js`.** Always start it by `scriptPath`. If the Workflow tool refuses the path
  because the folder is not allowed, stop and tell the person to allow it once: add SKILL_DIR to
  `permissions.additionalDirectories` in `~/.claude/settings.json` (or start Claude Code with `--add-dir SKILL_DIR`).
  A hand-edited copy is a different pipeline that nobody reviewed.
- **Uploads are a script, never a copy.** Documents and the register reach Elixa only through
  `scripts/elixa_upload.py` (run from the project folder), which reads the files itself and checks every checksum
  Elixa stored. Never read a file and paste its text into a `save_outputs` or `save_register` call: a model's copy
  dropped every file above about 130 KB and shortened others (audit of run 2026-11-14-3).
- **No `VAR=value` before a command.** A run started from Elixa's screen refuses commands that begin with an
  environment assignment. Write `cd <project> && python3 <script>`; the scripts take the project folder from the
  current directory and the project name from `.elixa/planner.json`.
- **The running memory: read it first, write facts to it** (Elixa, 2026-12-07; RESOLVER-DESIGN section 6.4). Before a
  plan or a run, read `codeloom_memory_get`: what is true now, one line per fact; where it differs from a document,
  it is true. When the run settles something every later session must know, add one entry through
  `codeloom_memory_add` the moment it is settled: a conflict between documents decided (kind `override`, naming the
  document and section it overrides, e.g. the brief's Python stack over locked answer H1: Study Anchors' Q-012 sat
  "open" for six sprints because nobody wrote it down), a decision a document leaves open (`decision`), a convention.
  Approved documents are never edited for this; the entry says what changed. Never write the memory folder's files.
- **Wait for it.** A plan takes 10 to 20 minutes, a full run hours. In a non-interactive run (`claude -p`), set the
  environment variable `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`; without it Claude Code stops background work 10
  minutes after the last turn.

## The run reports itself (Elixa 5c item 20, 2026-11-28)

Every command that does work (plan, run, review, report, redo, prefill, respond) is shown on Elixa's Jobs page and
Planner tab however it was started, also by hand on a laptop while Elixa runs on a server. First:
`cd <project folder> && python3 SKILL_DIR/scripts/elixa_run.py start planner "<the command as given>"`; last:
`cd <project folder> && python3 SKILL_DIR/scripts/elixa_run.py finish <done|failed|stopped> "<two or three sentences>"`
(the same status as `codeloom_planner_finish`, when there is one). A run Elixa launched has ELIXA_RUN_ID set and the
script reports to that record. It sends heartbeats by itself. **Stop:** a person's Stop in Elixa reaches the planner
run as its own stop request, so the workflow stops before the next deliverable as it always has; finish as
`stopped`. The script never fails the run: if Elixa is unreachable it prints one line and the run goes on.

**Say each step** (Elixa 5c item 25): Elixa's Planner tab shows the run's "Now: ..." line. Inside the workflow, each
deliverable's own events (`codeloom_planner_event` started, review, fix) become that line by themselves ("making
the data model (3 of 12)", "reviewing the data model, round 2"); send nothing more per deliverable. Outside it, at
each step change, send `cd <project folder> && python3 SKILL_DIR/scripts/elixa_run.py check "<the step, short>"`:
"taking stock of the inputs", "planning the deliverables", "reviewing the plan", "waiting for the plan's approval",
"uploading the documents", "writing the report". Exit 3 from `check` means a person asked the run to stop: start
nothing new and finish as `stopped`. Stop in Elixa always means "finish this step, then stop".

## Talking to people: notifications in Elixa (2026-11-16)

What you would tell the person in the terminal goes to Elixa as a notification (the bell and the Notifications page;
docs/planner/NOTIFICATIONS-DESIGN.md in the Elixa repo), so they read it and reply there; a run started from Elixa has
no terminal anyone reads. Call `codeloom_notify` with `project_id`, `source` "planner", `source_ref` (the run key),
`folder` (this project folder, absolute), `resume_skill` "planner", and:
- **kind report** at the end of plan, run, prefill and respond: what was done and what it means, in plain English for
  someone who was not in the room (counts, what needs a person, where to look). Give a `link` to the place.
- **kind ask** where you would ask the person something (a choice between options, a missing fact): the question, the
  context, each option with what happens if chosen, your recommendation; `choices` = one shortcut per option
  (`{label, reply, recommended}`). Then stop; the reply comes back to you (below).
- **kind action** for a step the person takes in Elixa (approve the plan, lock the architecture, approve a generated
  input): a `link` there and `done_when` so it closes itself. Pick the check that IS the step you ask for: approving
  the plan is `run_approved` with run_id; approving generated inputs is `input_approved` with `types` naming every one
  you ask about (never `architecture_locked`: locking the foundation is a different act); `architecture_locked` only
  when you ask for the lock; `no_blocking_questions` for blocking questions; `team_approved` for setting up or approving
  the team; `no_architecture_proposals` for deciding prefill proposals. Never send kind action without `done_when`: one
  stayed open for hours after its step was done (2026-11-27). Always give `source_ref` = the run key:
  a question or action about a run closes by itself once a later run is approved.
In the terminal print one line per notification: its title and `<elixaUrl><link>`.

**Replies.** At the start of `/planner plan` and `/planner run`, `codeloom_get_responses` (`project_id`, source
"planner"): put each reply into `request.notes` ("<who> replied to '<title>': <reply>") and apply what it asks within
the command; then `codeloom_mark_responses_applied` with this run key. A reply is that person's instruction, but it
never stands in for a control Elixa has: approving a plan, a gate decision, an issue decision or an architecture
answer is made in Elixa itself; when a reply asks for one, send an action notification with the link instead.

## /planner init

1. If `.elixa/planner.json` exists, show it and ask what to change.
2. Otherwise: list projects (`codeloom_list_projects`) and ask which Elixa project this folder belongs to.
3. Draft `paths` from what is in the folder (prototype folder, data-model document, the customer's Excel,
   an architecture document) and show the draft. Write it only after the person confirms.
4. Check the Workflow tool may read SKILL_DIR (see the rules above); if not, show the person the one-time setting.
5. Check one Planner tool answers (e.g. `codeloom_planner_get_run` with a made-up id must answer `not_found`, not "unknown tool").

## /planner plan [options]

**The team comes first** (2026-11-17, Elixa docs/planner/TEAM-AND-PERSONAS-DESIGN.md). Before step 0, call
`codeloom_planner_get_team` (`project_id`). Write its `markdown` to `docs/planning/team.md` (exactly as sent; never by
hand). Keep the whole answer as `team`: it goes into the workflow's args in EVERY mode (plan, run, review, report,
redo) as `team`, and its `not_chosen` decides skips. If `approved` is false and this is not `stage setup`, do not plan:
send a notification (kind action, link `/project/<id>/planner?view=team`, title "Set up the team before planning",
done_when `{"check": "team_approved"}`),
say the same in one line, and stop. (Elixa refuses the run anyway.)

Options (all optional, from the person's words): `stage setup`, `stage requirements` or `stage foundation` (design 17.3: then
`select.deliverables` = `catalog.stages[stage]` and `select.stage` = the stage; without a stage everything is planned, the complete-feature way),
stories source (`jira-export:<file>`, `excel:<file>`), a supplied data
model, design docs, an NFR file, `skipFigma`, select phases or
deliverables, `want`, `skip`, `notes`, `egm: false` (cheaper: our reviewer only), `maxRounds`.
**`redo <ids>`** (Elixa puts it in the command when a person's setup changes wait, 2026-12-06): each id is made again,
never reused, whatever the inputs' fingerprints say. Its reason in `request.redo` is the person's decisions on it:
`issue_decisions` with key `setup-item:*` and that target from `codeloom_planner_get_run` of the newest run that
PRODUCED it (not one that reused it); each note spells out the change (edit, removal or answer). The maker changes
only what those decisions ask.

0. **The architecture questionnaire**: run `cd <project folder> && python3 SKILL_DIR/scripts/elixa_upload.py architecture`.
   It writes `.elixa/architecture.json` (what the stages read) and `docs/deliverables/architecture-decisions.md` (the
   same decisions as a document for people: every answer, answered or ASSUMED, who decided it, the other constraints,
   the history), both exactly as Elixa sends them; never write either by hand. Its one-line answer gives
   `foundation_locked` and `undecided_proposals`. The architect stages design within the questionnaire.
   **It is the only source of architecture constraints** (2026-11-16): set `request.inputs.archConstraints` to
   `[".elixa/architecture.json"]` and nothing else, so the "Architecture constraints" input is the questionnaire
   (its answers, their notes, and the accepted `other_constraints`). A constraints document given anywhere (the
   command, `prefill_sources`) is NOT a constraint by itself: it is what `/planner prefill` reads. If
   `undecided_proposals` > 0, say in the plan summary that that many proposals wait on the Architecture page.
   The same command writes **the decision log** (docs/planner/DECISION-LOG-DESIGN.md in Elixa): `.elixa/decisions.json`
   (what the stages and the builder read: every ADR with its status) and `docs/deliverables/decision-log.md` (for
   people). Elixa holds the log; a run never writes an ADR file. Accepted records bind the design; a decision a stage
   finds necessary is PROPOSED with `codeloom_propose_decision` and a person accepts or rejects it in Elixa. If its
   answer has `decision_log.proposed` > 0, say in the plan summary that that many decisions wait on the Decisions page.
0b. **Where people said the inputs are**: `codeloom_planner_get_input_locations` (`project_id`). People type a location
   on an input's card in Elixa ("What we have"). Apply it before building the request: `profile_paths` override the
   profile's `paths`, `figma` overrides the profile's `figma`, `request_inputs` fill `request.inputs`. Order of
   precedence: an option written into this `/planner plan` command, then these locations, then `.elixa/planner.json`,
   then what the folder search finds. Report each one in inputs.json with the origin Elixa gives it (`supplied`, or
   `discovery` for what /discovery made from the customer's material). A location that does not
   exist is reported as missing with a note naming it ("given in Elixa: docs/nfr.xlsx, not found"); never replace it
   silently with something else.
   **`standards`** (the customer's pack, or the Elixa default when `none`): read `standards.resolved` (each rule says
   what it covers and how it is checked) and the pack's `design_md` before any design work, and follow its rule. The
   architecture answers marked "from standards" are locked; going against any rule is a recorded exception in the
   decision log (`codeloom_propose_decision`, naming the rule), never a silent deviation.
   When `prototype_generated` is true (a person approved the generated prototype on the Clickable prototype card),
   set `request.inputs.prototypeGenerated` = true; `profile_paths.prototype` is then `prototype-generated/`.
   When `architecture_generated` is true (the generated solution architecture approved on the Architecture card), set
   `request.inputs.architectureGenerated` = true; `profile_paths.architectureDoc` is then `architecture-generated/`.
   When `data_model_generated` is true (the generated data model approved on the Data model card), set
   `request.inputs.dataModelGenerated` = true; `request_inputs.dataModel` is then `data-model-generated/`.
   Set `request.inputs.autoApprove` = `auto_approve_in_run` (the generated inputs the project's approval policy
   approves inside the run that makes them): what needs one of them waits in that run instead of being blocked
   (prompts/planner.md, "Approved inside this run").
   An approval is of one version (2026-11-16). An input in `changed_since_approval` was made again by a later run
   after a person approved it, so its flag is false and its location is left out: it is a generated input waiting
   for approval (block what needs it, naming the card), never the approved input. Say so in its inputs.json note:
   "approved as made by run <approved_version>; run <newest_version> made it again; approve it again in Elixa".
0c. **Standing decisions**: if `.elixa/planner/notes.md` exists in the project folder, put its text at the start of
   `request.notes` (a person's decisions for every run, e.g. which document wins a conflict).
1. Read the profile (with 0b applied). Build `request` = `{ inputs: {reqSource, dataModel, archConstraints, designDocs, nfrs, pngDir, skipFigma, reqDocs, scopeDocs, refDocs}, select: {phases, deliverables}, want, skip, notes, redo }`. `scopeDocs` and `refDocs` are the customer's documents from 0b (2026-11-17): scope documents bind, reference documents are background; a folder means every document in it (list them in inputs.json), except the copied standards pack (`inputs/standards/`, `inputs/standards-<stamp>/`): that is the customer's rules, read from for_planner's `standards`, never scope text. How they become the customer Excel, the requirement documents and the design system: prompts/planner.md, "Customer documents".
   **`redo`** = `{<deliverable id>: "<what is wrong and must be fixed>"}`, from two sources:
   - `.elixa/planner/redo.json` in the project folder, if it exists (a person or a reviewer writes it);
   - **known problems in Elixa**: `codeloom_planner_list_runs`, then `codeloom_planner_get_run` of the newest run that
     made deliverables. A deliverable with `converged` false and `open_issues` > 0, or with an issue a person decided
     `fix_again` (in `issue_decisions`), is a known problem: add it with the issues' problems as the reason. Issues a
     person decided `accept` or `wont_fix` are settled: not a reason to redo.
   - **documents the build found out of date** (Elixa todo 5c item 17): `codeloom_planner_get_decisions`
     (`project_id`), its `document_fixes`. Each names planning documents (`docs`, e.g.
     `docs/deliverables/api/contacts.yaml`) and says what they must say (`title`, `story`, `acceptance`, the
     requirement it changes in `changes_key`). Add the deliverable whose catalog outputs make each document, with the
     reason "<row key>: <story>" (several rows on one deliverable: join their reasons). They are not requirements:
     never add them to the register.
   A redone deliverable is made again even when nothing it reads changed; this is the only way to fix a document's
   content when its inputs did not change.
2. Pick the run key: today's date `YYYY-MM-DD`; if `<runs>/<that key>` already exists in this folder, try `-2`, `-3`, …
   until the folder does not exist. (Only this machine can see the folders; Elixa cannot.)
3. Write `request` to `<runs>/<run key>/request.json`, then register the run with the script (it reads the catalog from
   disk; never paste the catalog into a tool call — an agent once sent a shortened copy):
   `cd <project folder> && python3 SKILL_DIR/scripts/elixa_upload.py start-run --run-key <run key> --request <runs>/<run key>/request.json`.
   It prints one JSON line with `planner_run_id`, `run_key` and `link`. If it answers `conflict`, take the next key
   and run it again. Keep `planner_run_id` and `run_key`.
4. Run the workflow: `Workflow({scriptPath: "SKILL_DIR/planner.js", args: {mode: "plan", root: <absolute project folder>,
   skillDir: SKILL_DIR, runId: run_key, plannerRunId, profile, request, team, egm, maxRounds, mcpServer}})`. Wait for it.
5. Read `<runs>/<run_key>/plan.json` and `inputs.json`. Call `codeloom_planner_save_plan` with:
   `summary`; `deliverables` = each plan deliverable `{id, decision, reason, missing, after, review}`;
   `inputs` = each `{type, status, ref, fingerprint, changed, quality, note, extraRefs}` (extraRefs as in inputs.json:
   Elixa lists every file of the input; write `note` for a person, never "ref" or "extraRefs") plus `origin`: "supplied" when it came from
   the request, else "found"; `questions` = the WORKFLOW's returned `questions` as they are (each a decision request
   with question, context, options, recommendation, ifUnanswered, affects, and `po` where the Product Owner decided it
   with a citation: Elixa binds or recommends it as the Product Owner's JD says); `inputs_fingerprint` = plan.json's `inputsFingerprint`.
6. If the plan's own review left issues open, call `codeloom_planner_save_issues` with target "planner" and them.
6a. Upload the architecture decisions document and the decision log (step 0) so they are in Documents with this run:
   `cd <project folder> && python3 SKILL_DIR/scripts/elixa_upload.py outputs --run <planner_run_id> docs/deliverables/architecture-decisions.md`
   and `… outputs --run <planner_run_id> --deliverable decision-log docs/deliverables/decision-log.md`.
6b. Upload the documents of every **reuse** deliverable, so the team can read them in Elixa now: for each, run
   `cd <project folder> && python3 SKILL_DIR/scripts/elixa_upload.py outputs --run <planner_run_id> --deliverable <id> --catalog --run-key <run_key>`
   and keep its one-line JSON answer (`ok`, `sent`, `missing`). Never paste file text into a tool call yourself.
   Spreadsheets, images and prototype code stay in the folder. Produced deliverables are uploaded by the run, one batch per phase.
7. Read `codeloom_planner_get_run` of this run. **If its status is `approved`** (the project's approval policy approved
   the plan when it was saved), do not stop and send no "waits for approval" notification: go straight on with
   `/planner run` from its step 1, for this run, in this same session (2026-12-06, the delay exercise: a second
   session spent 1m48s repeating this session's start-up before its first document). Otherwise tell the person (a
   notification, kind action with done_when run_approved, see "Talking to people"): the counts (produce / reuse /
   skip / blocked), the questions, and `<elixaUrl><link>` where it waits for approval. **Then stop. Do not start the
   run.**

**After a setup stage** (`stage setup`): when its run is done, the notification (kind action, link
`/project/<id>/planner?view=team`, done_when `{"check": "team_approved"}`) says: "The Product Owner read the scope and the BA drafted the users. Read them,
then approve the team: planning starts after that."

## /planner run

1. Find the run with `codeloom_planner_list_runs` (`project_id` = `elixaProjectId` from `.elixa/planner.json`): the
   newest run that is `approved`, or that was approved and then stopped part-way (`running`, `failed`, `stopped`), or
   the run key the person named. Then `codeloom_planner_get_run` with its id. If it was never approved, say who must
   approve it where, and stop. If `stop` is true, stop. With `resume` (`/planner run resume`), Elixa started this
   session only after checking that no other session of the project runs, because the run was left part-way (a
   killed or timed-out session): take the run over at once with `alreadyDone` (step 2). Do not ask whether another
   session still works on it, and do not stop because its last progress line is old.
2. Show the person's answers and issue decisions from Elixa. Pass `codeloom_planner_get_run`'s `answers` (the plan
   questions people answered, and the ones the approval policy answered) as the workflow argument `answers`, exactly as
   they are (step 3): the workflow gives them to every producer, reviewer and fixer, and they win over a redo reason
   written before them. Do not rely on `request.notes` for them: a run's agents read request.notes from request.json,
   written before the plan raised its questions (run 2026-11-28-3 of the CRM App: the "channels" question was
   answered, the data model still raised it as Q-020; Elixa todo 5c item 21).
   **People's requirement decisions** (Elixa holds them; this run is the one bridge to the files):
   `codeloom_planner_get_decisions` (`project_id`). **A long answer comes in parts** (`part`, `parts` in the answer;
   2026-12-02, the CRM App's was 380,885 characters, over MCP's limit): call it again with `part` 2, 3, … up to
   `parts`, and join each list before acting on any of it. For every entry in `changes` (an edited criterion, an answered
   question, a test case accepted, edited or rejected, a requirement created), write it into
   `docs/requirements/register.json` and `docs/deliverables/acceptance-tests.md` exactly as decided (an edited case
   replaces its text; a rejected one is removed and listed under "Rejected cases" with its reason; an answer marked
   `default_assumed` is written as an assumption). **The BA's approval** (Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md
   section 4): an `approval_changes` entry is the BA asking for a change to a story, its `reason` says what: rewrite
   the story (and its criteria) in the story deliverable that owns it (requirements-documents.json, -excel.json or
   stories.json: add that deliverable to `redo` with the reason), keeping its id, so Elixa asks the BA to approve the
   new text. An `approval_rejected` entry is a story the BA rejected, `reason` says why: remove it from the story
   deliverable and list it under "Rejected by the BA" with the reason (Elixa then shows it as no longer listed, never
   deleted). Review each `new_requirements` entry against the architecture and
   the locked answers; record a conflict as a question. Write `.elixa/board-slices.json` = `{"slices": <the call's
   slices>, "rows": <every requirement key in slices' rows, new_requirements and changes>}` (replace it each run): the
   delivery plan numbers new slices after the board's, and scripts/plan_check.py checks it. Write the call's `needs_cases` (Board requirements with no
   planner case yet, whatever run reviewed them) to `docs/requirements/board-requirements.json` as
   `{"items": needs_cases}` (replace the file each run; an empty list empties it). When it is not empty, the
   acceptance-tests deliverable must run: add `acceptance-tests` to `redo` with the reason "write the cases of the Board
   requirements in docs/requirements/board-requirements.json". It writes their cases and `scripts/acceptance_check.py`
   fails a run that leaves one out (Elixa gives a Board requirement only one "Criterion" case per criterion until
   then; CRM App 2026-11-30: 83 Board changes had no case at all). Then `codeloom_planner_mark_applied` (`run_key`, the
   `event_ids` you wrote, `reviewed_keys`). Never write a decision you did not get from this call.
   `document_fixes` are done by redoing their deliverables (plan step 1, `redo`). Pass them to the workflow as
   `documentFixes` = `[{key, docs}]` (step 3). Each deliverable whose redo reason names a row says per row whether it
   fixed it; at the end the workflow reports one verdict per row to `codeloom_planner_save_outputs`
   (`document_fixes`: `{key, fixed, why}`; fixed only when every deliverable it was handed to was made, says it fixed
   it, and its review converged). Elixa closes a row only when the run reports it fixed and saved every document it
   names (answer `document_fixes_closed`); a row reported not fixed stays open with the reason as its note. Saving the
   documents alone closes nothing. Name in the run's report each row from the workflow's `documentFixes`: fixed, or
   not fixed and why.
3. **Make the run, area by area** (Elixa docs/elixa/COWORK-SHAPE-PLANNER-BUILDER-DESIGN-2026-12-12.md section 3).
   You are the lead: you start each step of `SKILL_DIR/run.js`, and between steps you make every Elixa call and run
   every script yourself (no agent exists only to make a call). One author decides each area; hands render from the
   foundation master; one independent review per area; one fix pass.
   Every Workflow call below is `Workflow({scriptPath: "SKILL_DIR/run.js", args: {step, root: <absolute project
   folder>, skillDir: SKILL_DIR, runId: run_key, runs: <paths.runs>, egm, answers, ...}})`, where `egm` is true only
   when the project's reviewers are "every reviewer", and `answers` is step 2's answers.
   a. **Load**: `python3 SKILL_DIR/scripts/run_state.py load <run_key> --approved-by "<approver>"` (add `--own
      <ids>` on a resume: the ids Elixa shows done). Exit 1 with `stale` true: the plan is stale, go to step 4's
      stale case. Keep its answer: `areas` (the ids per area), `solo`, `scripted`, `classic_only`, `review` (each
      id's review target) and `prompts`. **If `classic_only` is not empty** (the Figma intake), make this run the
      classic way instead, section "The classic run" below, and skip the rest of this step.
   b. **What each id must also do** (`extra`, an object of id → text): the redo reason of each id in `request.redo`
      ("REDO: this deliverable is being redone, not reused, to fix this: <reason>. Change what that needs and keep
      the rest; say per point in the document's 'Changes since the last run' whether it is fixed"), and for an id
      whose redo reason names board rows from `documentFixes`, "DOCUMENT FIXES: the rows <keys> are handed to you:
      return documentFixes, one entry per row, fixed only when the documents now say what the row asks".
   c. **Requirements** (when `areas.requirements` is not empty): `codeloom_planner_event` `started` for each id,
      then the step `author` with `area: "requirements"`, `ids`, `extra`. If it returns `remaining`, run `author`
      again with only those ids and `extra.requirements` = "continue from <runs>/<run_key>/handoff-requirements.md".
      Then run `python3 SKILL_DIR/scripts/build_register.py <run_key>` when the stories changed (the later areas
      read the register).
   d. **Foundation** (when `areas.foundation` or `areas.experience` is not empty): `started` events; the step
      `author` with `area: "foundation"` and `ids` = the foundation ids (it writes the master,
      docs/deliverables/foundation.md). Then ONE step `render` with `ids` = the foundation ids plus
      `prototype-generate` when planned, and `prompts` from (a). Each result may hold `gaps`: settle each yourself in
      the master (you are the lead: decide from the requirements and the decisions; a gap only a person can settle is
      a question for the register, with the master saying "open: Q-n"), then run `render` again with only the ids
      whose gaps changed the master. At most one such pass; a gap left is a review finding.
   e. **Delivery** (when `areas.delivery` is not empty): `started` events; the step `author` with `area:
      "delivery"` and `ids` = the delivery ids other than feature-designs, demo-script and architecture-deck, plus
      `extra.delivery` = "feature-designs is to be made: write _shape.json" when it is planned. Run
      `python3 SKILL_DIR/scripts/plan_check.py` and give any FAIL back to a fresh `author` step for delivery to fix.
      Then, at the same time: the step `designs` with `groups` from
      docs/deliverables/feature-designs/index.parts/_shape.json, and the step `render` with demo-script and
      architecture-deck when planned. Then `python3 SKILL_DIR/scripts/run_state.py merge-designs` and
      `python3 SKILL_DIR/scripts/design_check.py`; its FAIL lines are review findings for delivery.
   f. **Solo** ids (an extra deliverable outside the four areas): the step `solo` with them and `prompts`, after the
      area it belongs to.
   g. **Review**: ONE step `review` with `areas` = each area that made something, `{area, targets: the distinct
      review targets of its ids (null left out), previous: its redo points as issues}`. Then ONE step `fix` with
      `fixes` = each area's blockers and majors (plus the scripts' FAIL lines above). A finding left `disputed` or
      `not-fixed` is open: `codeloom_planner_save_issues` with its target and those issues, as today. An area is
      converged when no blocker or major is left open. Do the save_issues after g2.
   g2. **Outside review, one round by Codex** (only when Codex is installed): `python3 SKILL_DIR/scripts/outside_review.py
      --root <project folder> --prompt SKILL_DIR/prompts/areas/review.md --fill AREA=all --fill "TARGETS=<every
      target of g>" --fill PREVIOUS= --out <runs>/<run_key>/outside-review.json --done docs/reviews/<run_key>`.
      `ok` true: ONE step `fix` with each area's blockers and majors from it (the area is the one whose target the
      finding names), then the save_issues of g for what is still open, Claude's and Codex's together. `ok` false
      with `skipped`: say so in the run's README in one line and go on. It never stops the run.
   h. **Finish each deliverable**: `python3 SKILL_DIR/scripts/build_register.py <run_key>` and
      `python3 SKILL_DIR/scripts/elixa_upload.py register --run <planner_run_id> docs/requirements/register.json`
      (when `register` is planned or the stories changed); then for each made id `codeloom_planner_event` `done` with
      payload `{summary, converged, rounds: 1}` (its author's or renderer's summary, recounted from the files when a
      fix changed them); then ONE upload of every made deliverable:
      `python3 SKILL_DIR/scripts/elixa_upload.py outputs --run <planner_run_id> --deliverables <ids> --catalog --run-key <run_key>`.
      Then `pack` when planned: `python3 SKILL_DIR/scripts/build_start_page.py <run_key>` and
      `python3 SKILL_DIR/scripts/elixa_upload.py outputs --run <planner_run_id> --all --run-key <run_key>`.
   i. **Document fixes**: per row key, fixed only when every id it was handed to returned it fixed and that id's
      area converged; report them with `codeloom_planner_save_outputs` (`files: []`, `document_fixes`).
   j. **The run record** (what the classic workflow's finish step did): write `<runs>/<run_key>/run.json` (CONTRACT
      section 6), update `<paths.state>` (last_run, the input fingerprints, and the build record of every made
      deliverable, CONTRACT section 6), write `docs/reports/<run_key>/README.md` (open issues and failures first,
      then each deliverable in one line), the questions register `docs/planning/open-questions.md` (every question
      the authors returned, said once, ranked by what it blocks), and a run entry in `docs/changes/CHANGES-<today>.md`.
   The `results` that step 4 talks about are what these steps returned: each made id with its summary, whether it
   was redone, and its area's review (converged, open issues).

   **The classic run** (only for a plan with the Figma intake): run `SKILL_DIR/planner.js` with `mode: "run"`, the
   same args as plan, `approvedBy` = the approver, `answers` and
   `documentFixes` (step 2), and `catalogReviews` = the
   catalog's review target of every deliverable, from `python3 -c "import json;print(json.dumps({d['id']: d.get('review') for d in json.load(open('SKILL_DIR/catalog.json'))['deliverables']}))"`
   (a target the plan loader's copy drops is filled from it; run 2026-11-16-6 of v2 lost one and skipped a review), and
   `catalogPhases` = each deliverable's phase, from `python3 -c "import json;print(json.dumps({d['id']: d.get('phase') for d in json.load(open('SKILL_DIR/catalog.json'))['deliverables']}))"`
   (documents are saved to Elixa in one batch per phase, when the phase's last deliverable is done; without it, in one
   batch at the end). Rounds 2 and 3 of every review loop are a short fix check of the issues the fixer was given;
   pass `fullRecheck: true` only when the person asks for a full review in every round. If this run stopped
   part-way before (status still `running`, or `failed`/`stopped` by a limit), pass `alreadyDone` = the ids of the
   deliverables whose `state` in `codeloom_planner_get_run` is `done`: they are kept, not made again. Also pass
   `alreadyDoneInfo` = `{<id>: {converged, rounds, open_issues}}` from the same deliverables, so a kept deliverable
   keeps its review result (an unconverged review must not disappear from the run's report).
4. When it returns:
   - `stopped: "stale"` → `codeloom_planner_event` (`_run`, `stale`, payload `{detail}`) and tell the person to plan again;
   - otherwise `codeloom_planner_finish` with status `stopped` if it stopped, `failed` if any deliverable failed,
     else `done`, and a two or three sentence summary. Deliverables in `blocked` waited for a generated input the
     review did not leave clean: not a failure (status stays `done`); name them and the card that waits.
     Elixa refuses `done` (`not_ready`) while a requirement created in Elixa before this run, or a change, is still
     not marked: the answer names them. That means step 2's `codeloom_planner_mark_applied` was skipped or left some
     out: call it now with what you did write and review, then finish again; never mark what you did not write.
     What you could not write is a `failed` finish that says why.
   **The summary states only what the workflow's `results` show**: for each deliverable its own `summary`, whether it
   was `kept` or `redone`, and its `review` (`converged`, `openIssues`). Never say an issue was closed or a point was
   fixed unless that deliverable's review converged with `openIssues` 0; never repeat what the plan intended. (Run
   2026-11-14-5's summary said rows were fixed that the file still showed unchanged.)
   - Then `.elixa/planner/redo.json`: remove the entries whose deliverable was redone and converged; delete the file
     when none is left. An entry that did not converge stays for the next plan. (Delete it with a command of its own,
     not inside `cd … && …`: a run started from Elixa refuses compound commands that remove files.)
   - **Commit the run** when the project folder is a git repository: `git add -A docs .elixa <paths.runs> <paths.state>` (the run
     records and state, wherever `.elixa/planner.json` puts them) then
     `git commit -m "Planner run <run key>: <made deliverables>"`. The builder records the planning commit each slice
     is built from, so an uncommitted run would be invisible to it (found 2026-11-15, run 2026-11-15). Never push.
   - **Board references** (2026-11-24, Elixa tasks/todo.md 5a item 14), **before** `codeloom_planner_finish` with
     `done`, whenever the run made feature-designs or a slice changed: one agent with `SKILL_DIR/prompts/board-refs.md`
     (fill {PROJECT_ID} and {RUN_KEY}) gives every board row its exact references (operations, tables, prototype
     screen, document sections), so the builder fetches a row's context instead of searching. It changes no
     document. It is not optional: Elixa refuses a `done` finish while a row in a slice has a design but no
     references, and names them (2026-12-02: both CRM runs of the day skipped this step and full auto stopped).
   - **Deliverable kit** (Bharath 2026-11-29; Elixa todo 5a item 18 and 5c item 16), when the run ended `done`: run
     `/planner kit` below, so every run leaves customer-ready Word, Excel and PowerPoint copies beside its sources.
5. Tell the person (a notification, kind report) what was made, what failed, and the unresolved review issues waiting for a decision in Elixa,
   from the same `results`, and each document-fix row from the workflow's `documentFixes` (fixed, or not fixed and why).

## /planner refs

Only the board references step of `/planner run`, on its own: after a run that skipped it, or when rows lack their
references (Elixa's full auto starts it when that is the only gap before a build). It reports itself like every
command: `elixa_run.py start planner "/planner refs"` first and `elixa_run.py finish done "<rows given refs>"` (or
`failed` with why) last.
1. Read `<planning>/.elixa/planner.json` (elixaProjectId) and the newest run key under `<runs>`.
2. One agent with `SKILL_DIR/prompts/board-refs.md` (fill {PROJECT_ID} and {RUN_KEY}).
3. One **report** notification (`source_ref` the run key): rows given refs, rows still without a design (by key, with why).

## /planner kit

The deliverable kit: Office copies of the planning documents for customers (Markdown and JSON stay the source that
Elixa, the builder and the planner read; the copies are made fresh each time and never edited, a customer's change
comes back as feedback and changes the source).
1. **The architecture deck outline** is the foundation deliverable `architecture-deck` (prompts/architecture-deck.md),
   made and reviewed once the architecture is approved; the kit only draws it. When
   `docs/deliverables/architecture-deck.json` is missing, the kit says so on its error output and makes no deck: say
   it in the report (plan the deliverable at the next run), never write the outline here.
2. **Brand.** `.elixa/kit.json` (product, client, vendor, brand colours, a PNG logo, confidentiality line); ask the
   person once when it is missing, else the script uses neutral defaults.
3. **Make it:** `cd <project> && python3 SKILL_DIR/scripts/office_kit.py` → `docs/kit/<date>/` (word/, excel/,
   `<Product>-Architecture.pptx`, data-model/, README.md) and `docs/kit/<Product>-Deliverable-Kit-<date>.zip`.
4. **Check it:** `officecli validate` passes for every .docx, .xlsx and .pptx; look at the deck with
   `officecli view <deck> screenshot --page 1-10 --grid 2` (a stale view is officecli's cache: `officecli close <file>`
   first) and fix the outline, not the file, when a slide is wrong.
5. Commit with the run (`git add docs .elixa/kit.json`), and tell the person where the zip is.

## /planner slice <SL-id>

The slice plan of a sprint backlog people sent from Elixa's Board (stage 2b; gate 1). One sprint backlog = one slice.
1. `codeloom_planner_get_decisions` (`project_id`, `slice_key`). Its sprint backlog must be `sent` (else say who must
   send it, where, and stop). `codeloom_planner_get_architecture` → `.elixa/architecture.json`.
2. Run key: as for plan (`YYYY-MM-DD[-n]`, a folder that does not exist yet under `<runs>`).
3. One agent with `SKILL_DIR/prompts/slice-plan.md` ({{SLICE}}, {{RUN_KEY}}, {{ROOT}}, {{PROMPTS}}, {{MAX_ROUNDS}}=3) and the
   decisions JSON. It writes the slice section, the decided acceptance cases and the contract changes, with its review loop.
4. Commit: `git add docs && git commit -m "Planner slice <SL-id> (<run key>): slice plan"`. Never push.
5. `codeloom_planner_submit_slice_plan` (`project_id`, `slice_key`, `plan_md` = the slice section verbatim, `run_key`),
   then `codeloom_planner_mark_applied` with the `event_ids` of the changes written for these requirements.
6. Tell the person: the plan waits at gate 1 in Elixa (Planner → Build, the slice); the builder starts only after it is
   accepted, and it is accepted only when every test case of the slice is decided (Test cases view).

## /planner report <role>

One role report, made on demand (2026-11-16: reports are optional and "created on demand"). `<role>` is ba, designer,
architect or data-modeler. Started from Elixa ("Make the … report" in Documents), where the click is the approval;
from a terminal, a person must approve its one-line plan in Elixa as usual.
1. Step 0 of `/planner plan` (the architecture questionnaire and the decision log).
2. Run key as for plan. Copy the newest run's `inputs.json` into the new run folder (a report reads the documents in
   effect; it takes no new inputs), and write `request.json` with that run's `inputs`, `select.deliverables` =
   `["report-<role>"]`, `want` = the same, and `onDemandReport` = `"<role>"`.
3. Register it: `elixa_upload.py start-run --run-key <run key> --request <run folder>/request.json`.
4. Write `plan.json` yourself (CONTRACT section 4): one deliverable, `report-<role>`, decision produce, `after` [],
   its catalog `review`, reason "made on demand by <person>"; nothing else. Save it with `codeloom_planner_save_plan`
   (`summary` "The <role> report, made on demand", the one deliverable, the copied inputs). Then
   `codeloom_planner_get_run`: Elixa approves it itself only when it was started by the click in Elixa. If its status
   is not `approved`, tell the person where to approve it and stop.
5. Run the workflow with `mode: "run"`, as `/planner run` step 3, `approvedBy` = the approver.
6. Finish as `/planner run` step 4 (finish, commit with `git commit -m "Planner report <role> (<run key>)"`), and a
   notification (kind report): the report is ready, with its link in Documents.
The report goes to `docs/reports/<role>/`, one stable folder per role: asking again replaces it, git keeps the earlier
ones, and its first line says the date and which runs made the documents it read.

## /planner redo <feedback id>

Regenerate one document with a person's feedback (the feedback space in Elixa, 2026-11-17). Started from Elixa, where
the click on Regenerate is the approval.
1. The team, as for plan (its JDs go into the args). `codeloom_planner_get_feedback` (`feedback_id`): the document
   (`deliverable_id`, its `title`), the planner `steps` that make it, and the `text`.
2. Step 0 of `/planner plan`. Run key as for plan. Copy the newest run's `inputs.json` into the new run folder, and
   write `request.json` with that run's `inputs`, `select.deliverables` = the steps, `want` = the same,
   `redo` = `{<each step>: <the feedback text>}` and `onDemandRedo` = `<feedback id>`.
3. Register it (`elixa_upload.py start-run …`), then write `plan.json` yourself: each step that was made before (its
   outputs exist), decision produce, `after` = the other steps of the document it follows in catalog order, its
   catalog `review`, reason "redo: <the feedback text>"; a step that was never made (its input is not in this project)
   is skip with that reason. Save it with `codeloom_planner_save_plan`.
   `codeloom_planner_get_run`: if its status is not `approved` (it was not started by the click), tell the person where
   to approve it and stop.
4. Run the workflow with `mode: "run"` as `/planner run` step 3 (with `team`). Its owner wears its JD and makes it again
   with the feedback; its reviewer checks the feedback was met (the redo issue).
5. Finish as `/planner run` step 4, commit with `git commit -m "Planner redo <document> (<run key>)"`, and a
   notification (kind report): the document was regenerated with the feedback, with its link in Documents.

## /planner prefill [documents]

Read the project's architecture documents and PROPOSE answers for the architecture questionnaire in Elixa; a person
accepts each one on the Architecture page ("Prefill from documents" there starts this). Follow
`prompts/architecture-prefill.md`. No workflow and no files: read, propose through
`codeloom_planner_propose_architecture`, report.

## /planner respond <notification id>

Started by Elixa when a person replies to a planner notification from a browser on this machine. Read it with
`codeloom_get_responses` (`project_id`, `notification_id`): the notification you sent (title, body, choices) and the
person's reply. Do what the reply asks, within the planner:
- a planner command ("plan the foundation", "run it", "prefill", "review the register") → do that command's steps as
  written above, with the options the reply gives (for example `stage foundation`);
- an answer to a question you asked → record it where it belongs (request.notes of the next plan, `.elixa/planner/notes.md`
  when it is a standing decision the person says applies to every run) and carry on with what waited for it;
- unclear, or outside the planner → a kind ask notification that says what you understood and asks the one thing
  missing. Never guess.
Then `codeloom_mark_responses_applied` (`by_ref`: the run key, or `respond-<date>`), and a kind report notification of
what you did. The rule in "Talking to people" holds: Elixa's own controls are never replaced by a reply.

## /planner status

`codeloom_planner_list_runs` (`project_id` = `elixaProjectId` from `.elixa/planner.json`) for the project's runs, then
`codeloom_planner_get_run` for the newest: status, approval, open questions, undecided issues, and what the Planner tab
will show as "needs you". Never guess a run id from local files: Elixa's list is the source.

## /planner review <target>

Re-run one review loop on the current files: the workflow with `mode: "review"`, `only: [<target>]`, `team` (the
team, as for plan), and the latest run's key and id. Targets are the section names in `prompts/review-targets.md`.
