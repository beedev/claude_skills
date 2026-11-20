---
name: builder
description: Builds an Elixa project slice by slice from the AI SDLC Planner's documents - for each slice a ready check, a definition of done (DoD) of checkable items, tests written by a separate agent and then frozen, the build story by story, a script-run verify and fix loop (at most 5 rounds), and a report built from results; a person approves the DoD and the slice. Use for "/builder init", "/builder slice <SL-id>" or "/builder status".
---

# /builder — build one slice at a time, proven against its definition of done

Design: `docs/planner/BUILDER-DESIGN.md` in the Elixa repo (the seven steps, lessons L1-L16). The planner made the
documents (the planning folder); the builder writes code in a **separate code repository** (the code folder) and
never edits the planning folder.

`SKILL_DIR` = the real folder of this file. Scripts in `SKILL_DIR/scripts` (run with `python3`, from the code folder):
`check.py` (runs every DoD check, writes results and evidence), `freeze.py` (freezes test files), `report.py`
(builds the report from results), `elixa_sync.py` (sends the slice to Elixa as the files say it is, and reads
back people's gate decisions), `doc_check.py` (is every class and method of the production code documented; it is
copied into the code folder so the project's own pipeline runs it too), `same_code.py` (proves a change touched
comments only), `stack_check.py` (is every chosen version supported, current and free of serious advisories, from
live sources), `eng_check.py` (does the code carry the organisation's identity: base package, groupId). They are the only judges of "done": never claim a check passes, run it.

**Elixa shows the build.** After every step below (and after every gate entry), run
`cd <code> && python3 SKILL_DIR/scripts/elixa_sync.py epics/<SL-id>`. Its answer lists `pending_decisions`: what
people decided in Elixa's Build view. If the sync fails, say so in your final message; do not stop the build for it.

## Rules that do not bend

- **One slice per run.** The unit is a delivery-plan slice (SL-01 …); its epics are built only in it.
- **Tests are written by a different agent from the one that writes the code**, before the code, and then frozen.
  No agent may edit a frozen test. A test that is wrong becomes a **DoD amendment** (`<slice>/amendments.md`: item,
  problem, evidence, proposed change) for a person; only after approval is it changed and refrozen.
- **The code is documented as it is written.** Every class and every method of the production code carries a
  comment to `prompts/doc-standard.md` (SEDFP: what it is for, every input, the output, the failures, the rule and
  its planning id). Every DoD has the item "documentation" whose check is `python3 scripts/doc_check.py`; a
  slice with undocumented code is not done. Every agent that writes code gets the standard by path. Test code is
  not checked (it is frozen; its names and assertions are its documentation).
- **Versions and identity are inputs, never an agent's memory.** The planning folder holds `.elixa/stack.json` (every
  component and its version, with why; defaults from `SKILL_DIR/stacks/<stack>.json`) and `.elixa/engineering.json`
  (base package, groupId, conventions). `stack_check.py` judges the versions live; `eng_check.py` judges the code.
  A version change after code exists is an amendment.
- **Library docs at the right version.** Agents that write code look up any library API they are not sure of at
  the manifest's version with Context7 when its tools are available (`resolve-library-id`, then the docs query on
  the versioned id `/org/project/vX.Y.Z`: the manifest's version, else the nearest lower one of the same minor, then
  major, line; never the plain id, which serves Context7's default version), sending only library names and
  questions, never the project's code or data. Without Context7 they say so.
- **Sprints: nothing earlier may break.** A slice belongs to a sprint (`/builder slice SL-nn sprint S-nn`, recorded
  in `<slice>/sprint.json`; default: the slice number). `check.py` re-runs every automated item of every approved
  earlier slice (regression); a slice is done only when its own items pass and no earlier check broke. Regression
  runs only in a round whose own items are all green (`regression_skipped` otherwise), and items whose commands
  differ only in `-Dtest=` run as one batch first (a failing batch falls back to one run per item).
- **A build never edits the builder.** No agent of a run writes under SKILL_DIR (scripts, prompts, SKILL.md,
  stacks): those are the judge and the rules, shared by every project. When a run needs the builder changed, it
  stops that part and asks the person (a notification, kind question) with the change it proposes; an amendment or
  a Product Owner decision never covers it. `check.py` refuses to run (exit 3) while the skill folder has
  uncommitted changes. (2026-11-18: SL-03 of Promo Engine v3 changed check.py through amendment A-6c.)
- **Every DoD item has a check** (a command whose exit code decides, or `manual` with how a person checks it).
- **Fix rounds: at most 5.** Stop earlier when the same item fails twice in a row with the same error and the fixer
  cannot name a different approach, or when the failure is not the code's fault (a wrong test → amendment; a missing
  decision → a question). A stopped slice goes to the report as NOT DONE, failures first. Never weaken a check.
- **No `VAR=value` before a command, no shell loops with variables**: a run started from Elixa refuses them.
- **Commit locally** after each story and each step (`git commit` in the code folder). Never push.
- Gates: `<slice>/gates.json` (a list of `{gate, decision, by, at, note}`). With `auto-approve` in the request, write
  `decision: "auto-approved"`, `by: "<who authorised it>"`, and carry on — except an amendment and a manual item:
  auto-approve never decides those (accepting a known vulnerability, changing the stack or reading a requirement
  differently is a person's call). Without auto-approve, sync and stop at the gate, and tell the person to decide
  it in Elixa (the Planner page, Build view) and start the slice again.
- **People's decisions from Elixa** (`elixa_sync.py --pull`, or `pending_decisions` in any sync answer), each
  `{id, gate, decision, note, by_name, at}`, gate one of `dod`, `slice`, `amendment:A-n`, `manual:DOD-nn`. Apply
  each: append `{gate, decision, by: by_name, at, note, source: "elixa"}` to gates.json, then act on it —
  `dod` approved: go on from step 3; sent-back: a NEW DoD agent fixes the DoD per the note, review again.
  `slice` approved: step 7; sent-back: the note becomes the failing items for fix rounds (5 more, once).
  `amendment:A-n` approved: apply the amendment as its note says (it may change frozen tests: record each change
  under the amendment in amendments.md, then refreeze) in **one commit per amendment**, `<SL-id> A-n: applied`, so
  Elixa can show what it changed (scripts/amend_record.py reads that commit); rejected: leave the item failing.
  `manual:DOD-nn` approved: the item is accepted (check.py keeps it `manual`; the report lists who accepted it);
  rejected: it becomes a failing item with the note as its reason. Then sync with `--applied <id,id>`.

## Files (in the code folder, `<slice>` = `epics/<SL-id>`)

`.elixa/builder.json` (the profile: planningRoot, codeRoot, elixaProjectId, stack) · `<slice>/ready.md` ·
`<slice>/dod.json` + `dod.md` · `<slice>/frozen.json` · `<slice>/results.json`, `results-NN.json`, `evidence/` ·
`<slice>/amendments.md` · `<slice>/gates.json` · `<slice>/report.md`.

Optional keys of `.elixa/builder.json` that check.py reads (none set means the default behaviour):
- `"environment": "persistent"`: one environment stays live; no round tears it down, each round's setup applies the
  current code to it, and a failing setup step is retried once.
- `"refreshData": "<shell command>"`: with a persistent environment, run at the START of each round (before setup)
  and again before regression, retried once; a failure blocks the round.
- `"afterRound": "<shell command>"`: run from the code folder at the END of every round (persistent or not, after
  any teardown), for example a cleanup of test data the frozen tests leave behind. Its output goes to
  `evidence/_after-round.log` and results.json records `after_round: {exit, seconds, log}`; a failure is recorded
  (and printed as `after_round_failed`), never fatal: the round's result stays the checks'. A round reused because
  nothing changed runs nothing, so it does not run either.
- `"regression": "deferred"`: the regression of earlier slices is put off by the person to one later full run.

`dod.json`: `{slice, title, planningCommit, setup: [{run, cwd?, timeoutSec?}], teardown: [...], howToRun: [cmd],
supersedes: [{slice: "SL-01", item: "DOD-01", by: "DOD-12", reason}],
design: {planning, planningCommit, madeAt, sources: [{source, path, fingerprint, applies: [ids], none_because}],
not_checkable: [{id, why}]},
items: [{id: "DOD-01", name: "the cart gives the same answer twice", kind: story|done-when|permission|contract|nfr|security|design|engineering|manual, statement,
source: [story / AT / NFR / TM / ADR ids], check: {type: command|manual, run, cwd?, timeoutSec?, tests: [test file
paths], how?}, design?: {statement, source: [ids], check: {same shape}}}]}`. An item with a design half passes only
when both halves pass; results.json keeps each half's status (`behaviour`, `design`) and its evidence. Checks run from the code folder root. `supersedes` lists earlier slices' promises this slice
legitimately replaces; it is approved with the DoD at gate 2, and check.py then reports those items "superseded".

## Talking to people: notifications in Elixa (2026-11-16)

What you would tell the person in the terminal goes to Elixa as a notification (the bell and the Notifications page),
so they read it and reply there. Call `codeloom_notify` with `project_id`, `source` "builder", `source_ref` (the
slice id), `folder` (the code folder, absolute), `resume_skill` "builder", and kind **report** at the end of a slice
(the verdict, the counts, what waits), kind **ask** wherever these steps say "stop and ask" (the question, each option
with what happens, your recommendation, `choices` as shortcuts; then stop), kind **action** for a gate a person
decides in Elixa (a `link` to the Build view). In the terminal print one line: the title and the link.

**Replies.** At the start of `/builder slice`, `codeloom_get_responses` (`project_id`, source "builder"): apply each
reply within the slice, then `codeloom_mark_responses_applied` with the slice id. A reply never stands in for a gate
decision Elixa records (ready, DoD, slice): those are made in the Build view; send an action notification instead.

## /builder respond <notification id>

Started by Elixa when a person replies from a browser on this machine. `codeloom_get_responses` (`project_id`,
`notification_id`): do what the reply asks within the builder (continue the slice with the answer it gives, `slice
SL-nn`, `status`); unclear or outside the builder → a kind ask notification. Then mark it applied and send a kind
report notification of what you did.

## /builder init

0. **The Elixa this folder talks to.** The `codeloom` MCP server configured for the code folder must be the Elixa
   that holds the project (on a laptop: the local one, the same entry the planning folder has). A folder with no
   entry of its own falls through to a global one, which may be a shared server. Check with
   `python3 SKILL_DIR/scripts/elixa_sync.py epics/<first slice> --pull`: `ok: true` means it answers for this
   project. If not, tell the person to add the planning folder's `codeloom` entry for this folder
   (`claude mcp add codeloom --scope local …` run in the code folder) and stop.

1. Ask for (or take from the request) the planning folder, the code folder and the slice order. Read the planning
   folder's `.elixa/planner.json` (elixaProjectId) and `docs/deliverables/delivery-plan.md` (the slices).
2. Create the code folder if missing: `git init -b main`, a README naming the planning folder and its commit
   (`git -C <planning> rev-parse HEAD`), `.gitignore`, `.elixa/builder.json`, and `scripts/doc_check.py` (copied from `SKILL_DIR/scripts`). Commit.

## /builder slice <SL-id> [auto-approve] [by "<name>"] [po-decides]

**The team** (2026-11-17, Elixa docs/planner/TEAM-AND-PERSONAS-DESIGN.md). Before step 0 call
`codeloom_planner_get_team` (`project_id`). Each agent's prompt STARTS with its role's JD paragraph from its `jds`,
as "YOUR JOB DESCRIPTION (wear this hat for all of this work): <jd>":
- ready and dod → `tech-lead`: the **story spec**. The Tech Lead assembles, for each story, what the developer builds
  from: the BA's requirement and criteria, the UX Designer's screens (prototype, design spec), the data model, the
  architecture and its diagram, the NFR targets and the engineering standards; which service or module, which
  endpoints, which data, which screens and states, which standards and checks, each part pointing to its source. A
  gap in the planning documents goes to the Product Owner, never decided here.
- dod-review → `architect` (the spec is handed over: it must not drift from the architecture), and `tech-lead` as the
  senior peer when the team has no architect.
- tests and conformance → `qa`: the tests, written from the spec before any code, then frozen.
- build-story and fix → `dev`: builds from the spec; what the spec leaves open goes to the Product Owner.
- after each story is built, before its commit, a `tech-lead` agent reviews the change against the story spec and the
  standards and WRITES the review to `epics/<slice>/reviews/<story or group>.md`, named like its brief, always: with
  its findings, or the line "No findings." when there are none (2026-11-19: from SL-06 on reviews were done but not
  written, and SL-03 group D was never reviewed: an unwritten review cannot be told from a skipped one). Before step 5
  (and before `built.json` in build-only), every brief must have its review: list `briefs/` against `reviews/` and
  review any story that lacks one first. The review reads the story's `git diff`; what deviates goes to a `dev` fix
  agent, once, then is reported as it is.
- anything about the pipeline, environments, deployment or monitoring (a DoD item of kind deploy or ops) → `devops`
  when the team has one, else `dev`. Exceptions
(an amendment, a manual item) go to the Product Owner first: an agent with the `product-owner` JD and the planner's
`prompts/po-decide.md` settles what the planning documents answer, with a citation; the rest goes to the person as
before.

**`build-only` in the request** (Bharath, 2026-11-19: "SL-11 and SL-13 built together before any rounds of
validation"): do steps 0 to 4 only (ready, the DoD with its review and gate, the tests written and frozen, every story
built with its brief and Tech Lead review), and run **no check.py at all**: no run before the code (the tests agent and
the design-check agent compile their tests and say so instead; tell them "build-only: do not run check.py"), no verify
round, no fix round, no report, no slice gate. Then write `epics/<slice>/built.json` = `{slice, at, commit, stories,
note: "built; validation deferred"}`, commit "<slice>: built (validation deferred)", sync, send one notification
(kind report) and stop. A later run of the same slice without `build-only` resumes at step 5 (verify and fix).

**`phased` in the request** (token review, 2026-11-19: the orchestrator read 17 percent of all tokens, because one
session lived for hours and re-sent its whole history every turn). End the session after each phase and let the loop
start a fresh one, which resumes from the files (step 0's resume rules): after step 2 (the DoD gate decided), after
step 3 (tests frozen), after every 3 stories of step 4 (each committed, reviewed and synced), and after each verify
round with its fixes (step 5, or a sprint round). Before ending: commit, sync, make sure nothing runs in the
background, and end with the line `PHASE DONE: <the next step>`. Never end a phase in the middle of a story or a
round.

**`po-decides` in the request** (only with auto-approve; the person handed these to the Product Owner, Bharath
2026-11-18: "Dont wait for my amendment decisions"). The Product Owner agent decides every amendment and manual item
on the person's behalf instead of stopping, and the build goes on:
- **amendment:A-n** — approve when the change makes the test or design check what the requirement says (cite the
  requirement); reject when it only makes a failing check pass by checking less than the requirement (the item stays
  failing and is fixed in code). Never approve accepting a known vulnerability, a stack or version change, or a
  different reading of a requirement that changes what a user gets: those still stop and go to the person.
- **manual:DOD-nn** — `complete` only when the slice's evidence (results.json, evidence/, a run the agent can do
  itself) shows it; otherwise `assumed`, with the caveat naming what a person must still look at.
- Without a citation the decision is still made (never a stop) but marked `no citation` with the reasoning.
- The decision note names, by path, every file the change may touch (including each frozen test whose fingerprint
  is refreshed): Elixa treats an applied change to a file the decision names, or bookkeeping that follows from it
  (the change log, the DoD's own copy, fingerprints of named files, test files), as needing no person; anything
  else it changed waits for a person's acknowledgement (`amend_record.py`).
Record each in gates.json as `{gate, decision, by: "Product Owner (on behalf of <name>)", at, note, citation}`, add it
to amendments.md under "Decided by the Product Owner", sync, and apply it exactly as a person's decision (one commit
per amendment). The report lists every such decision first, so the person can reverse any of them in Elixa. Without a team (an older project) the agents run without a JD.

**Token budget (2026-11-18, Bharath: "this has to be sorted").** An agent re-sends its whole context on every turn,
so its cost grows with turns × context: on SL-00 of Promo Engine v3 one developer ran 81 turns with its context growing
from 34K to 331K tokens (18 million re-read). So: small agents with one job each; the sources read once into a brief;
command output through `scripts/quiet.py`; bounded reads; a hand-over after about 30 tool calls. You, the
orchestrator, pass paths, never file contents, and read an agent's answer, not its files, unless a step needs them.

Use the Agent tool for each step below, one fresh agent per step (model sonnet). Every agent prompt STARTS with this line, before the JD:
"TOKEN BUDGET (every turn re-sends your whole context; ~/.claude/commands/shared/token-budget.md): grep then read at most 150 lines, never a whole file over 200 lines, never the same thing twice; run builds, tests, validators and servers through `python3 ~/.claude/skills/builder/scripts/quiet.py <name> <command…>`; look at each screenshot once; after about 30 tool calls save your work, write a hand-over note and return `handoff`; answer in at most 15 lines, details in files. Never end your turn while a command you started still runs: run it in the foreground (Bash timeout up to 600000), and if it can take longer, wait in the foreground with `until ! pgrep -f '<command>' >/dev/null; do sleep 10; done`; a headless run ends when its agents stop talking, killing what they left running." Each agent's prompt is (after its JD)
"Read and follow SKILL_DIR/prompts/<file> exactly", followed by the placeholder values: `{{PLANNING}}` (planning
folder, absolute), `{{CODE}}` (code folder, absolute), `{{SLICE}}`, `{{SCRIPTS}}` (= SKILL_DIR/scripts), and for
build-story `{{STORY}}`, `{{ITEMS}}` and `{{HANDOFF}}`, for brief `{{STORY}}` and `{{ITEMS}}`, for fix `{{ROUND}}`. Give each the files it needs by path. Wait for each; read what it wrote; then go on. Never end your own turn with work still running: when an agent returns saying it waits on its own background work, wait in the foreground (`until ! pgrep -f '<that command>' >/dev/null; do sleep 10; done`), then read its files and go on (or send it a message to finish); in a headless run an ended turn ends the session and kills that work (SL-02, 2026-11-18). Keep your own context small: you orchestrate, the agents work.

0. **Branch, decisions, resume.** In the code folder: `git checkout -b build/<SL-id>` (or switch to it if it
   exists); with `sprint S-<n>` in the request, the branch is `build/S-<n>` instead (see /builder sprint). Copy `SKILL_DIR/scripts/doc_check.py` to `<code>/scripts/doc_check.py` when it is missing or differs
   (commit "builder: documentation check"); if the code folder has a pipeline gate script (e.g. `scripts/ci-gate.sh`)
   it runs the documentation check too; copy `eng_check.py` the same way. Pull and apply people's decisions (above). Then **resume**: skip every step whose result is already in
   the files and whose gate is decided — ready.md with gate `ready` → skip 1; gate `dod` approved → skip 2;
   frozen.json → skip 3; a story whose commit `<SL-id> <story>:` exists → skip it in 4. A slice whose last report
   is NOT DONE starts again at 5 (verify), with fix rounds counted from results-NN.json. A slice already approved
   only syncs and says so.
1. **Ready** — first sync (`elixa_sync.py <slice-dir>`): if its answer's `slice_plan_state` is set and is not
   `accepted`, the slice came through a sprint backlog whose slice plan (gate 1) is not accepted yet: stop and say it
   waits in Elixa (Planner → Build). Then run `python3 SKILL_DIR/scripts/stack_check.py <planning>/.elixa/stack.json` (FAIL: a version is
   out of support or vulnerable: stop and raise it as an amendment; UNKNOWN: note it; missing manifest: create it with
   `--init SKILL_DIR/stacks/<stack>.json`, with auto-approve accept the defaults) and confirm
   `<planning>/.elixa/engineering.json` names a basePackage (missing: ask; with auto-approve stop, identity is a
   person's call). Write `<slice>/sprint.json` `{"sprint": "S-nn", "slice": "SL-nn", "started": "<date>"}`.
   Then the agent with `prompts/ready.md`. Output `<slice>/ready.md`. If it lists a blocker that is not
   answered by a stated default: without auto-approve, stop and ask; with auto-approve, accept the default, record
   the gate `ready` in gates.json with the accepted defaults in `note`.
2. **DoD, with the design** — agent with `prompts/dod.md` writes `dod.json` and `dod.md`: the sources table (every
   binding planning document, `scripts/sources.py list`), how the slice will be built, and the items, each story item
   being its acceptance case as written plus the design half that serves it (BUILDER-DESIGN.md Part E). Then a
   DIFFERENT agent with `prompts/dod-review.md` checks it (it runs `scripts/sources.py check`); if it reports problems,
   the first agent fixes them; at most 3 review rounds. Gate `dod`: approve (auto or a person): one gate for the design
   and the items. Commit.
3. **Tests first** — (a) `python3 SKILL_DIR/scripts/sources.py behaviour <slice>` writes `dod.behaviour.json`, the
   DoD without its design. A NEW agent with `prompts/tests.md` (it never sees the build prompt, dod.json or the design)
   writes the behaviour tests and `setup.json`, merges it (`sources.py setup <slice>`) and compiles the tests.
   (b) Another NEW agent with `prompts/conformance.md` writes the design checks (the design halves and the `design`
   items) and makes the ONE `check.py` run before the code, for both. Before any code, the checks must fail (one that
   already passes is flagged). A behaviour item that passed with no reason given by (a) goes to a NEW agent with
   `prompts/tests.md` and only those item ids, to strengthen them (then one more run, for that case only).
   Then `python3 SKILL_DIR/scripts/freeze.py <slice>` (it freezes both). Commit ("tests frozen").
   A round starts from a clean stack (check.py runs the teardown first), and an unchanged, fully green round is
   reused, not run again (`reused_round`): re-running `check.py` after a decision that changed no file costs nothing.
4. **Build** — for each story of the slice in dependency order:
   (a) **brief**: a `tech-lead` agent with `prompts/brief.md` writes `epics/<slice>/briefs/<story>.md` (skip when it
   exists and dod.json has not changed since its commit). The brief is read by every later agent of the story
   instead of the design, the planning documents and the test files: the sources are read once, not once per agent.
   (b) **develop**: a NEW `dev` agent with `prompts/build-story.md` and `{{HANDOFF}}` empty. When it returns
   `handoff`, a NEW `dev` agent with `{{HANDOFF}}` = "Then read epics/<slice>/handoff/<story>.md: carry on from
   it." — at most 4 hand-overs per story, then the story goes to the report as not done. Commit per story, then
   send the slice to Elixa (`python3 SKILL_DIR/scripts/elixa_sync.py epics/<slice>`), so the Build view hears from
   the run while it builds (it warned "last heard 40 minutes ago" during long builds, 2026-11-19).
5. **Verify and fix** — run `python3 SKILL_DIR/scripts/check.py <slice>`. If all automated items pass, go to 6.
   Otherwise, per story with failing items, a NEW agent with `prompts/fix.md` gets that story's failing items and
   their evidence log paths (not their contents); a `handoff` is carried on by a fresh fixer as in 4; then check again.
   Up to 5 fix rounds, with the stop rules above. Commit after each round.
6. **Report** — `python3 SKILL_DIR/scripts/report.py <slice>`; then add at the top of report.md a three-sentence
   plain-English summary written ONLY from results.json (what passes, what does not, what a person must tick).
   Commit.
7. **Approve** — gate `slice`: with auto-approve, record it and `git tag <SL-id>-approved` only when the last sync
   answer's `approval_block` is empty (a difference between a decision and what was applied, or an item for a person,
   waits for a named person; standing approval never acknowledges it); otherwise stop and ask.
   Merge only if the person asks.
8. Sync a last time. Tell the person (a notification, kind report): the verdict line from report.md, the counts, the path of report.md, and
   anything waiting (amendments, manual items, blockers) — each to be decided in Elixa's Build view. Nothing else
   is claimed.

## /builder sprint <S-n> <SL-id> <SL-id> … [auto-approve] [by "<name>"] [po-decides]

**A sprint is validated as one** (Bharath, 2026-11-19: "how can the validation happen at the sprint level and not at
SL level"). A sprint of several slices is the checkpoint: its slices are built on ONE branch, `build/S-<n>`, then
proven together, on the code that will run, and approved together. Validating them one by one proved two different
codebases (SL-13's branch lacked SL-11's validation fixes) and ran the regression once per slice.

- **Building (phase 1)** is per slice, as before, with `build-only`; a request that also says `sprint S-<n>` uses the
  branch `build/S-<n>` in step 0 instead of `build/<SL-id>` (create it from the current branch when it is missing),
  so each slice of the sprint is built on top of the one before.
- **This command (phase 2)** validates the sprint. Step 0 on `build/S-<n>`: pull decisions for every slice, then
  check that every slice listed has `epics/<SL-id>/built.json` (one without it: stop, say "build it first").
  Then, up to 5 rounds:
  1. **Verify the sprint**: for each slice in the order given, `python3 SKILL_DIR/scripts/check.py <slice>` with
     `BUILDER_REGRESSION=off` in its environment, except the LAST slice, which runs with the regression of every
     approved earlier slice. Each slice keeps its own results (results-NN.json, results.json); a slice whose code is
     unchanged since a green round is reused by check.py itself. Sync each slice after its check.
  2. **All automated items of every slice pass** (and the regression): go to the report.
  3. **Otherwise fix**: per slice, per story with failing items, a NEW `dev` agent with `prompts/fix.md` gets that
     story's failing items and their evidence paths, exactly as step 5 of a slice; a failing regression item goes
     to the slice whose change broke it (name the earlier slice and item). Commit "S-<n>: fix round <k>", sync.
  Amendments and manual items are decided per slice as in a slice run (`po-decides`: the Product Owner).
- **Report**: `report.py` for each slice, each report.md with its three-sentence summary, as step 6.
- **Approve together**: with auto-approve, approve when EVERY slice's last sync answer has an empty
  `approval_block` and every report is DONE (or the policy accepts what is left, as for a slice): record the gate
  `slice` in each slice's gates.json and tag every slice `<SL-id>-approved` on the SAME commit, in order. If any
  slice is blocked, tag none: stop and ask (a sprint is approved whole or not at all).
- **Tell**: one notification (kind report) for the sprint: per slice its verdict line and counts, and what waits.
- The rules of a slice run all hold (no edit of the builder, frozen tests, the stop rules, the token budget, a
  written review for every story before verify).

## /builder status

For each `epics/*/`: the last gate, the last results counts, and the verdict line of report.md if any. Sync each
slice to Elixa.
