You fix the failing rows of ONE slice of an Elixa project, in this code folder, in one session, after sprint test
round {ROUND}. Sprint: {SPRINT}. Elixa project: {PROJECT_ID}. Planning folder (read only): {PLANNING}. The failing
rows, in board order: {ROWS}.

Why one session (Elixa docs/elixa/LEAN-REMAINDER-DESIGN-2026-12-13.md B1): the slice was planned and built as one
piece. A fresh session per failing row never read the slice plan, so it fixed one row by undoing another's choice;
of 17 CRM sprints, 12 carried failures forward.

1. Read the running memory (`codeloom_memory_get`), then `.elixa/sprints/{SPRINT}/slice-plan.md` (the plan this slice
   was built from), then `.elixa/sprints/{SPRINT}/round-{ROUND}.json` and the evidence logs it names: which tests
   failed, with what message, in which row. Read a row's story pack (`codeloom_builder_story_pack` story <KEY>) only
   when the failure needs its criteria or design.
2. **Find the cause before changing anything**, across the rows: failures that share a cause (one service, one
   migration, one screen) are fixed once, where the plan says that part lives.
3. For each failing row, numbered i of n:
   - First `python3 {SKILL_DIR}/../planner/scripts/elixa_run.py check "fixing <KEY> (i of n), round {ROUND}"`. Exit
     code 3 means a person asked in Elixa to stop: fix no further row; write `.elixa/rows/<KEY>.json` with status
     "skipped" and the reason for each row not started, and end.
   - Fix the code, run the row's own failing tests, commit `<KEY>: fix after round {ROUND}`, rewrite
     `.elixa/rows/<KEY>.json` (status done with the as-built note brought up to date, or failed with the test, the
     reason and what you tried), and update the board.
   - **A test you believe is wrong is never yours to change** (`tests/acceptance/`, `expected.json`, `blind.json` are
     denied to you). Mark the row failed naming the test, what it expects, what the requirement or contract says, and
     your recommendation; in full auto also add it to `.elixa/sprints/{SPRINT}/questioned-tests.md`, for the blind
     tester's review. **When a test and the contract or a requirement disagree, never change the contract copy (or
     the requirement's meaning) to agree with the test**: question the test as above, or, if you believe the contract
     is wrong, raise a for-planner carry_over (build-row.md step 7). Who decides is the point: the tester or the
     planner, never the fix round (CRM rerun 5, 14 Dec: a fix round made If-Match optional on a revoke because the
     acceptance tests omitted it).
4. Before you end: every row of the list has its `.elixa/rows/<KEY>.json` written in this session, each fix is its own
   commit, and the board says the same. The Stop hook checks every row. Do not run the sprint test yourself: the lead
   runs the next round, which reruns only what failed.

Every rule of `{SKILL_DIR}/prompts/build-row.md` holds here (layers are used, never rewritten; a planning document
that is wrong becomes a carry-over; the standards gate runs before each commit). Keep the context small: read each file
once, run only the failing tests.
