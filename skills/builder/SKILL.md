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
(builds the report from results). They are the only judges of "done": never claim a check passes, run it.

## Rules that do not bend

- **One slice per run.** The unit is a delivery-plan slice (SL-01 …); its epics are built only in it.
- **Tests are written by a different agent from the one that writes the code**, before the code, and then frozen.
  No agent may edit a frozen test. A test that is wrong becomes a **DoD amendment** (`<slice>/amendments.md`: item,
  problem, evidence, proposed change) for a person; only after approval is it changed and refrozen.
- **Every DoD item has a check** (a command whose exit code decides, or `manual` with how a person checks it).
- **Fix rounds: at most 5.** Stop earlier when the same item fails twice in a row with the same error and the fixer
  cannot name a different approach, or when the failure is not the code's fault (a wrong test → amendment; a missing
  decision → a question). A stopped slice goes to the report as NOT DONE, failures first. Never weaken a check.
- **No `VAR=value` before a command, no shell loops with variables**: a run started from Elixa refuses them.
- **Commit locally** after each story and each step (`git commit` in the code folder). Never push.
- Gates: `<slice>/gates.json` (a list of `{gate, decision, by, at, note}`). With `auto-approve` in the request, write
  `decision: "auto-approved"`, `by: "<who authorised it>"`, and carry on; otherwise stop at the gate and tell the
  person what to approve and where.

## Files (in the code folder, `<slice>` = `epics/<SL-id>`)

`.elixa/builder.json` (the profile: planningRoot, codeRoot, elixaProjectId, stack) · `<slice>/ready.md` ·
`<slice>/dod.json` + `dod.md` · `<slice>/frozen.json` · `<slice>/results.json`, `results-NN.json`, `evidence/` ·
`<slice>/amendments.md` · `<slice>/gates.json` · `<slice>/report.md`.

`dod.json`: `{slice, title, planningCommit, setup: [{run, cwd?, timeoutSec?}], teardown: [...], howToRun: [cmd],
items: [{id: "DOD-01", kind: story|done-when|permission|contract|nfr|security|engineering|manual, statement,
source: [story / AT / NFR / TM / ADR ids], check: {type: command|manual, run, cwd?, timeoutSec?, tests: [test file
paths], how?}}]}`. Checks run from the code folder root.

## /builder init

1. Ask for (or take from the request) the planning folder, the code folder and the slice order. Read the planning
   folder's `.elixa/planner.json` (elixaProjectId) and `docs/deliverables/delivery-plan.md` (the slices).
2. Create the code folder if missing: `git init -b main`, a README naming the planning folder and its commit
   (`git -C <planning> rev-parse HEAD`), `.gitignore`, `.elixa/builder.json`. Commit.

## /builder slice <SL-id> [auto-approve] [by "<name>"]

Use the Agent tool for each step below, one fresh agent per step (model sonnet). Each agent's prompt is
"Read and follow SKILL_DIR/prompts/<file> exactly", followed by the placeholder values: `{{PLANNING}}` (planning
folder, absolute), `{{CODE}}` (code folder, absolute), `{{SLICE}}`, `{{SCRIPTS}}` (= SKILL_DIR/scripts), and for
build-story `{{STORY}}` and `{{ITEMS}}`, for fix `{{ROUND}}`. Give each the files it needs by path. Wait for each; read what it wrote; then go on. Keep your own context small: you orchestrate, the agents work.

0. **Branch.** In the code folder: `git checkout -b build/<SL-id>` (or switch to it if it exists).
1. **Ready** — agent with `prompts/ready.md`. Output `<slice>/ready.md`. If it lists a blocker that is not
   answered by a stated default: without auto-approve, stop and ask; with auto-approve, accept the default, record
   the gate `ready` in gates.json with the accepted defaults in `note`.
2. **DoD** — agent with `prompts/dod.md` writes `dod.json` and `dod.md`. Then a DIFFERENT agent with
   `prompts/dod-review.md` checks it; if it reports problems, the first agent fixes them; at most 3 review rounds.
   Gate `dod`: approve (auto or a person). Commit.
3. **Tests first** — a NEW agent with `prompts/tests.md` (it never sees the build prompt) writes every automated
   check's test files and the `setup`/`teardown` steps, and runs `check.py` once: before any code, the checks must
   fail (an item that already passes is flagged in its report). Then `python3 SKILL_DIR/scripts/freeze.py <slice>`.
   Commit ("tests frozen").
4. **Build** — for each story of the slice in dependency order, a NEW agent with `prompts/build-story.md` (the
   story id, the DoD items it serves, the frozen test files it must make pass; it may not edit them). Commit per story.
5. **Verify and fix** — run `python3 SKILL_DIR/scripts/check.py <slice>`. If all automated items pass, go to 6.
   Otherwise a NEW agent with `prompts/fix.md` gets the failing items and their evidence logs; then check again.
   Up to 5 fix rounds, with the stop rules above. Commit after each round.
6. **Report** — `python3 SKILL_DIR/scripts/report.py <slice>`; then add at the top of report.md a three-sentence
   plain-English summary written ONLY from results.json (what passes, what does not, what a person must tick).
   Commit.
7. **Approve** — gate `slice`: with auto-approve, record it and `git tag <SL-id>-approved`; otherwise stop and ask.
   Merge only if the person asks.
8. Tell the person: the verdict line from report.md, the counts, the path of report.md, and anything waiting
   (amendments, manual items, blockers). Nothing else is claimed.

## /builder status

For each `epics/*/`: the last gate, the last results counts, and the verdict line of report.md if any.
