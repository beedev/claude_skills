<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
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
