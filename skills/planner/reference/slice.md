<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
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
