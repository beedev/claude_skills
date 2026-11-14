# Planner: inventory the inputs, decide the deliverables, write the plan

Read _shared.md and {{SKILL}}/CONTRACT.md (the file shapes), then {{CATALOG}} (the input types and the deliverables the pipeline can produce).
Run: {{RUN_ID}}. Request (what the person asked for): {{REQUEST_JSON}}
Project profile (.elixa/planner.json): {{PROFILE_JSON}}. Placeholders in the catalog's "detect" texts ({{PROTOTYPE_DIR}}, {{CUSTOMER_EXCEL}}, {{DATA_MODEL}}, {{ARCHITECTURE_DOC}}) mean the values listed below.
Last run: {{STATE}} and the newest folder in {{RUNS}}/ before {{RUN_ID}} (its plan.json and run.json).

1. **Inventory.** For each catalog input type, decide its status (supplied / default / missing), its ref, its sha256 fingerprint (of the file, or of the folder's file list + contents for prototype/), whether it changed since the last run, and a one-line quality note. Look at what the request supplies FIRST (supplied beats default), then the catalog's "detect" locations. Examples of quality notes: "212 stories; 31 without acceptance criteria"; "PNG export, 74 frames, no links"; "default model; supplied model absent". Copy supplied files into {{RUNS}}/{{RUN_ID}}/inputs/. Write {{RUNS}}/{{RUN_ID}}/inputs.json (CONTRACT section 3). If a supplied path doesn't exist, say so in questions and treat that input as missing.
2. **Decide each deliverable**, in catalog order:
   - **blocked**: a `needs` input is missing, or none of `needsAny` is available. List them in `missing`.
   - **Selection first.** If request.select names phases and/or deliverables, only those are wanted (a phase = every catalog deliverable with that `phase`). Every deliverable a wanted one depends on (through `after`, recursively) is also needed: **reuse** it if its outputs exist and nothing it reads changed, otherwise **produce** it with the reason "needed by <id>". Everything else is **skip** with the reason "not selected". With no selection, every deliverable is wanted.
   - **skip**: `default` is false and it's not in request.want, or it's in request.skip, or it's not selected.
   - **reuse**: its outputs exist from an earlier run AND nothing it depends on changed (no input it reads changed, and no deliverable in its `after` is produce). Name the run in `reason`.
   - **produce**: otherwise. The `reason` names the inputs it uses and whether they're supplied or default.
   Keep `after` only for deliverables that are in this plan with produce or reuse. `pack`'s "*" means after every other produced deliverable.
   Use judgment where the catalog can't decide, and say why. For example: when the Figma input didn't change, prototype-refresh is reuse; when only the data model changed, the stories analyses are reuse but data-model-review, architecture-review, api-contracts and the reports are produce.
3. **Questions** for the person: missing inputs that would unblock valuable deliverables, poor input quality (e.g. stories without acceptance criteria), conflicts you can already see (e.g. a constraint that contradicts the default data model).
4. Write {{RUNS}}/{{RUN_ID}}/plan.json (CONTRACT section 4; inputsFingerprint = sha256 of the sorted input fingerprints; approved false) and plan.md, in plain English for the person who approves it:
   1. a summary;
   2. inputs (a table: type, status, ref, changed, quality);
   3. what will be produced, in order, with what can run in parallel;
   4. what is reused;
   5. what is blocked or skipped, and why;
   6. questions;
   7. how to approve: a person presses Approve on this run in Elixa (project → Planner tab), then runs `/planner run` in this folder.
Return the plan (the deliverables array with id, decision, after, prompt, review), the summary and the questions.
