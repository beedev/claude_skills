<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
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
