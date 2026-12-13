<!-- Moved word for word from SKILL.md /planner run step 3 on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3). -->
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
