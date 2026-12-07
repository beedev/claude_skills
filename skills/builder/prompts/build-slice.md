You build ONE slice of an Elixa project, in this code folder, in one session: its rows, one after another. Sprint:
{SPRINT}. Elixa project: {PROJECT_ID}. Planning folder (read only): {PLANNING}. The rows, in board order: {ROWS}.

Why one session for the slice (Elixa tasks/todo.md 5e item 23): the rows of a slice share screens, tables and
services. Planned together they are built once, in an order that suits them; built in separate sessions each row
re-read the same code and the next row undid or duplicated the last one's choices.

1. Read the running memory first, in full (`codeloom_memory_get`; where it differs from a planning document, it is
   true). A fact you learn or decide that the next session needs (a convention, a pitfall, how to run something) goes
   in through `codeloom_memory_add`, the moment you learn it; never into a file. Then, for every row, `codeloom_builder_story_pack` story <KEY>: the requirement, its
   WHEN/THEN criteria, its story design, the operations, tables, decisions and the prototype screen.
2. **Plan the slice once**, in a few lines in `.elixa/sprints/{SPRINT}/slice-plan.md`: the order you build the rows
   in (shared parts first), what they share (a table, an API, a screen, a service) and which row builds it, and the
   files each row will touch. Do not build anything shared twice. Rows stay rows: each is built, checked, committed
   and recorded on its own.
3. For each row, in your order, numbered i of n:
   - First `python3 {SKILL_DIR}/../planner/scripts/elixa_run.py check "building <KEY> (i of n)"`. Exit code 3 means
     a person asked in Elixa to stop: build no further row. Write `.elixa/rows/<KEY>.json` = {"key", "status":
     "skipped", "reason": "a person asked the run to stop"} for each row not started, and end.
   - Then build the row exactly as `{SKILL_DIR}/prompts/build-row.md` says for one row (read it once; its {KEY} is
     this row's key, its {SPRINT} is {SPRINT}, mode row): status building on the board, build to the story design and
     the prototype screen, the row's quick check, its own commit `<KEY>: <title>`, its own `.elixa/rows/<KEY>.json`
     with the as-built note, and the board update. Every rule there holds here (never change `tests/acceptance/`,
     `expected.json` or `blind.json`; layers are used, never rewritten; a planning document that is wrong becomes a
     carry-over).
   - A row that is parked or failed does not stop the slice: record it and go on with the next row that does not
     need it.
4. Before you end: every row of the list has its `.elixa/rows/<KEY>.json` written in this session (done with its
   as-built note, failed or parked with a reason, or skipped after a stop), each done row is committed on its own,
   and the board says the same. The Stop hook checks every row.

Keep the session's context small: read a file once, look up only what a row needs, run only the row's own test (the
sprint test runs everything later). Context7 for a library API, at the version in `{PLANNING}/.elixa/stack.json`.
