<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
## /planner refs

Only the board references step of `/planner run`, on its own: after a run that skipped it, or when rows lack their
references (Elixa's full auto starts it when that is the only gap before a build). It reports itself like every
command: `elixa_run.py start planner "/planner refs"` first and `elixa_run.py finish done "<rows given refs>"` (or
`failed` with why) last.
1. Read `<planning>/.elixa/planner.json` (elixaProjectId) and the newest run key under `<runs>`.
2. One agent with `SKILL_DIR/prompts/board-refs.md` (fill {PROJECT_ID} and {RUN_KEY}).
3. One **report** notification (`source_ref` the run key): rows given refs, rows still without a design (by key, with why).
