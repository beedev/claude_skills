# Planner: inventory the inputs, decide the deliverables, write the plan

Read _shared.md and {{SKILL}}/CONTRACT.md (the file shapes), then {{CATALOG}} (the input types and the deliverables the pipeline can produce).
Run: {{RUN_ID}}. Request (what the person asked for): {{REQUEST_JSON}}
Project profile (.elixa/planner.json): {{PROFILE_JSON}}. Placeholders in the catalog's "detect" texts ({{PROTOTYPE_DIR}}, {{CUSTOMER_EXCEL}}, {{DATA_MODEL}}, {{ARCHITECTURE_DOC}}) mean the values listed below.
Last run: {{STATE}} and the newest folder in {{RUNS}}/ before {{RUN_ID}} (its plan.json and run.json).

1. **Inventory.** For each catalog input type, decide its status (supplied / default / missing), its ref, its sha256 fingerprint, whether it changed since the last run, and a one-line quality note. Compute every fingerprint with `python3 {{SKILL}}/scripts/fingerprint.py <ref>` from the project root (it handles files and folders); never compute one another way, because the executor recomputes them with the same script. If a deliverable also reads a companion file that belongs to an input (for example a clarification workbook beside the customer Excel), record it in that input's `extraRefs` with its own fingerprint and the deliverables that read it (`readBy`); a file no entry lists is read by no stage. Look at what the request supplies FIRST (supplied beats default), then the catalog's "detect" locations. Examples of quality notes: "212 stories; 31 without acceptance criteria"; "PNG export, 74 frames, no links"; "default model; supplied model absent". Copy supplied files into {{RUNS}}/{{RUN_ID}}/inputs/. Write {{RUNS}}/{{RUN_ID}}/inputs.json (CONTRACT section 3). If a supplied path doesn't exist, say so in questions and treat that input as missing.
2. **Decide each deliverable**, in catalog order:
   - **blocked**: a `needs` input is missing, or none of `needsAny` is available. List them in `missing`.
   - **Selection first.** If request.select names phases and/or deliverables, only those are wanted (a phase = every catalog deliverable with that `phase`). Every deliverable a wanted one depends on (through `after`, recursively) is also needed: **reuse** it if its outputs exist and nothing it reads changed, otherwise **produce** it with the reason "needed by <id>". Everything else is **skip** with the reason "not selected". With no selection, every deliverable is wanted.
   - **A stage is a boundary.** When request.select.stage names a stage (catalog `stages`), a deliverable of ANOTHER
     stage is never pulled in through `after`: drop that link (the wanted one uses the other's outputs if they exist,
     and says "not yet" where they do not). Stage 1 must not quietly do stage 2's work.
   - **Redo before reuse.** request.redo is `{<deliverable id>: "<what is wrong and must be fixed>"}`. A deliverable
     in it is **produce**, never reuse, even when nothing it reads changed; its `reason` starts with "redo:" and
     repeats what must be fixed. A deliverable with a known problem is not reusable either (the person never sees a
     "reused" box that still carries an open defect): the /planner session puts those in request.redo too.
     Deliverables that come after a redone one follow the reuse rule below (they are produce, because something in
     their `after` is produce); say so in their reason ("follows the redo of <id>").
   - **skip**: `default` is false and it's not in request.want, or it's in request.skip, or it's not selected.
   - **The team decides what is made** (2026-11-17). request.team.not_chosen is `{<deliverable id>: "<reason>"}`:
     the project has no one in that role, or did not choose that document on the Team page. Such a deliverable is
     **skip** with exactly that reason, whatever else applies; one that needs it reads its outputs if they exist and
     says "not made on this team" where they do not.
   - **Customer documents** (2026-11-17). request.inputs.scopeDocs and refDocs are the customer's documents as the
     customer gave them (files or folders; a folder means every document in it). SCOPE documents bind; REFERENCE
     documents are background: read for understanding, never a source of scope, stories or rules. The Product
     Owner's docs/planning/scope.json `documents` sorts every scope document by kind (made in the setup stage):
     - kind `use-cases` (a spreadsheet of the client's use cases) is the customer Excel: record input customer-excel
       as supplied from it (several: the first as ref, the rest in extraRefs);
     - kinds `requirements`, `design`, `nfr`, `other` are the requirement documents (input requirement-documents);
     - kind `design-system` is the design system (input design-system), unless Elixa gives the design system (below).
     **The design system Elixa gives** (request.inputs.designSystem, its `given` entry with origin `standards`): the
     standards pack's DESIGN.md, decided by Elixa, is THE design-system input: record it supplied (origin
     `standards`), never missing and never replaced by a scope document. Its `binding` false means the Elixa
     default's neutral look: say "Design system assumed" where a design uses it.
     A kind no scope document has is NOT missing and blocks nothing: every deliverable that exists only to process it
     is **skip**, reason "no <kind> among the customer's scope documents" (excel-stories and requirements-validation
     without use cases). Nothing asks the person for it. Record reference-documents as an input (supplied) so stages
     can read it; no deliverable needs it.
     In the setup stage there is no scope.json yet: scope-read reads every scope document and makes it.
   - **The setup stage** (request.select.stage = "setup") makes only scope-read and user-personas: the scope and the
     users the person approves with the team. A plan of any other stage reuses them (they are inputs to everything).
   - **A deliverable that provides an input** (`providesInput`, e.g. stories-from-documents provides
     requirements-stories): when it is produce or reuse in this plan, that input counts as available for every
     deliverable after it, so they are not blocked; in inputs.json record the input as "produced by <id> this run".
     Except a deliverable whose `needsSupplied` names that input (requirements-intake: it normalises stories a TEAM
     supplied, through reqSource): it needs the input supplied by a person; when it is only provided by another
     deliverable, it is **skip**, reason "no team stories supplied; the stories come from <providing id>".
   - **Only when missing** (`onlyWhenMissing`, e.g. prototype-generate): produce it only when every input it names is
     missing; when they exist it is **skip**, reason "a prototype exists" (or **reuse**, when its own outputs exist and
     the inputs it names are its own approved output, see below).
   - **Retired by default** (2026-12-08, Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3). A catalog
     deliverable with `retired` is **skip**, reason its `retired` text, unless request.want names it. No other
     deliverable waits for it: what it held is now in the document its `retired` names.
   - **The prototype stage** (Elixa docs/elixa/PROTOTYPE-STAGE-DESIGN-2026-12-12.md). When Elixa's inputs carry
     `prototype_stage` (the prototype input's origin is `prototype`), the prototype was made or checked against the
     requirements before the planner: prototype-generate, prototype-refresh and req-coverage are **skip**, reason "made
     by the prototype stage"; what reads them reads the stage's folder (`profile_paths.prototype`), its `COVERAGE.md`
     and `prototype-decisions.md`. When `prototype_stage.stale` is true, say so in the plan's notes (it was made from
     older requirements) and plan nothing for it: the stage is rerun from Elixa, not here.
     The prototype stage is the prototype's ONLY producer (Elixa docs/elixa/DOCUMENTS-AGGREGATOR-DESIGN-2026-12-13.md):
     prototype-generate is retired, and when Elixa's inputs have no prototype yet, the stage makes it after the
     requirements stage. So, without `prototype_stage`: prototype-stories and req-coverage are **skip**, reason "the
     prototype stage checks the prototype against the requirements"; a deliverable that needs the prototype and is
     selected is **blocked** (unless the prototype is off in Setup, below), `missing` = ["prototype"], reason "waits for the prototype stage (Setup › Prototype in
     Elixa)". Whether the project has a prototype, and who makes it, is decided in Elixa (Documents and the Setup
     prototype dial): never ask the person about it, and never write it into the scope as a decision.
   - **The Setup dials** (profile `sprints`, written by Elixa at each launch: Setup, "Sprints and testing").
     - `prototype` false: prototype-generate, prototype-refresh and demo-script are **skip**, reason "prototype off in
       Setup"; nothing waits for them (a deliverable that reads the prototype says "no prototype" where it would use it).
     - `incrementPlanning` "light" (the default) when this is an increment (the project has approved stories and new
       ones are tagged with a staged increment): the foundation is not reopened. architecture-generate is **reuse**
       even though the register changed; a new story that needs a pattern the architecture does not have is a question
       for the architect in questions.json, never a rewrite. data-model-generate and api-contracts are **produce** only
       when a new or changed story needs a table or an operation they do not have (say which), else **reuse**.
       feature-designs is **produce** for the new and changed stories only (the stable-ids rule keeps every other
       section as it is): list them in its reason. "full" plans every deliverable by the ordinary rules.
   - **A generated prototype** (2026-11-16). When request.inputs.prototypeGenerated is true, the prototype input is
     `prototype-generated/`, approved in Elixa by a person: record it as supplied with quality note "generated from the
     requirements by run <run>, approved in Elixa". Then every deliverable marked `notOnGenerated` (prototype-stories,
     req-coverage) is **skip**, reason "circular: the prototype was generated from the requirements, so it cannot
     check them"; the other deliverables that need the prototype (the demo script, the feature designs) go ahead as
     usual.
   - **A generated solution architecture** (2026-11-16, the same way). When request.inputs.architectureGenerated is
     true, the architecture input is `architecture-generated/`, approved in Elixa: record it as supplied with quality
     note "generated from the requirements by run <run>, approved in Elixa"; architecture-generate is then **reuse** (or
     **skip**, "an architecture document exists"). When the architecture is missing and architecture-generate is
     produce (or its output exists but architectureGenerated is not true): data-model-generate (when it is produce)
     reads the architecture generated in this run and goes ahead; every OTHER deliverable that names the architecture
     in `needs`, `needsAny` or `reads`, or comes after one that does, is **blocked**, `missing` = ["architecture"],
     reason "waits for a person to approve the generated architecture: the Architecture card in Elixa". When both are
     generated in one run, a deliverable waiting for both lists both in `missing`.
   - **Approved inside this run** (2026-11-17). When request.inputs.autoApprove names a generated input
     ("architecture", "data-model", "prototype"), the project's approval policy approves it in THIS run, as soon as its
     generator's review is clean. Then the blocking rules above do not apply to it: every deliverable they would block
     on that input only is **produce**, with its generator (and the generator's review) in `after`, and
     `awaitsApproval` = the inputs it waits for, e.g. ["architecture", "data-model"]; its reason says "made in this run
     once the generated <input> is approved by the approval policy". The run checks Elixa before making it; if the
     review left something open, it is blocked then, not now. A deliverable that also waits for an input NOT in
     autoApprove stays **blocked** as above.
   - **A generated data model** (2026-11-16, the same way). When request.inputs.dataModelGenerated is true, the
     data-model input is `data-model-generated/`, approved in Elixa by a person: record it as supplied with quality
     note "generated from the requirements by run <run>, approved in Elixa"; data-model-generate is then **reuse** (or
     **skip**, "a data model exists"), and the deliverables that need the data model go ahead. When the data model is
     missing and data-model-generate is produce (or its output exists but dataModelGenerated is not true): every
     deliverable that needs the data model (`needs`), or comes after one that does through `after`, is **blocked**,
     `missing` = ["data-model"], reason "waits for a person to approve the generated data model: the Data model card
     in Elixa". The others in the plan go ahead; say in the summary that the foundation finishes after the approval.
   - **Waiting for the approval.** When the prototype is missing and prototype-generate is produce (or its output
     exists but request.inputs.prototypeGenerated is not true): the deliverables marked `notOnGenerated` are **skip**
     at once, reason "circular: the only prototype will be generated from the requirements, so it cannot check them";
     the other deliverables that need the prototype are **blocked**, `missing` = ["prototype"], reason "waits for a
     person to approve the generated prototype: the Clickable prototype card in Elixa".
   - **reuse**: its outputs exist from an earlier run AND its build record in {{STATE}} (`deliverables.<id>.inputs`, written when it was last produced) equals the current fingerprints of the inputs it reads (its `needs`, `needsAny` and `reads` that are not missing, plus any `extraRefs` that name it in `readBy`). An input in `reads` that is missing from the record but present now counts as changed. `reads` lists inputs a deliverable applies when present but does not require, e.g. architecture constraints shape the data-model review: they never block, but a change in them forces produce, AND no deliverable in its `after` is produce. Name the run in `reason`. Comparing against the deliverable's own record, not against the last run, is what catches an output that is older than its own input (an input edited after the deliverable was built, inside the same run or between runs).
   - **No build record** (deliverables built before records were kept): decide by judgment from the outputs' and inputs' modification times, and say in `reason` that it is a manual decision because no build record exists.
   - **produce**: otherwise. The `reason` names the inputs it uses and whether they're supplied or default.
   Keep `after` only for deliverables that are in this plan with produce or reuse. `pack`'s "*" means after every other produced deliverable.
   Use judgment where the catalog can't decide, and say why. For example: when the Figma input didn't change, prototype-refresh is reuse; when only the data model changed, the stories analyses are reuse but data-model-review, architecture-review, api-contracts and the reports are produce.
3. **Questions** for the person: missing inputs that would unblock valuable deliverables, poor input quality (e.g. stories without acceptance criteria), conflicts you can already see (e.g. a constraint that contradicts the default data model). Ask only what changes the plan or the work; at most 5.
   Each question is a **decision request** a person can answer without having read anything else (SEDFP: simple English, detailed, first principles; the reader's first language may not be English):
   - `question`: one plain sentence that ends with a question mark.
   - `context`: 2 to 4 sentences: what is at stake and why, starting from what the thing is for, and what you saw in the inputs that raised it (name the file or number). Explain any term once.
   - `options`: 2 to 4, each `{label, consequence}`: a short label, and what concretely happens if chosen (which deliverables change, rework, time or cost, risk).
   - `recommendation`: the option you recommend and why, in one or two sentences.
   - `ifUnanswered`: the assumption the run makes if nobody answers.
   - `affects`: the deliverable ids the answer changes.
   Put the same questions in plan.json `questions` and in plan.md section 6, written out in full.
4. Write {{RUNS}}/{{RUN_ID}}/plan.json (CONTRACT section 4; inputsFingerprint = `python3 {{SKILL}}/scripts/fingerprint.py --combine` over every fingerprint in inputs.json, including `extraRefs`; approved false) and plan.md, in plain English for the person who approves it:
   1. a summary;
   2. inputs (a table: type, status, ref, changed, quality);
   3. what will be produced, in order, with what can run in parallel;
   4. what is reused;
   5. what is blocked or skipped, and why;
   6. questions;
   7. how to approve: a person presses Approve on this run in Elixa (project → Planner tab), then runs `/planner run` in this folder.
Return the plan (the deliverables array with id, decision, after, prompt, review), the summary and the questions.
