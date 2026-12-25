# planner skill: changes

## 2026-12-25: Service integration and Deployment plan come with the architecture answers
- Why: the owner of a service and the customer's platform team need a page each. Elixa writes both from the answers; no model does.
- `scripts/elixa_upload.py architecture` writes them to `docs/deliverables/`; `--all` uploads them, only when this Elixa has them.
- `scripts/design_check.py`: a story may rest on G8 and G9 of a service. Prompts: `feature-design`, `_shared`, `delivery-plan`, `architecture-prefill`.

## 2026-12-25: a story's design says which architecture answers and services it rests on
- Why: when an answer changed, nobody could say which stories it touched, and nothing was planned.
- `prompts/feature-design.md`: `- Services:` and `- Facts:` in "Where it goes", `factsContract` in index.json.
- `scripts/design_check.py`: fails a design without the lines, or naming an answer or service that does not exist. Older designs
  (no `factsContract`) are checked as before.
- `SKILL.md`: the plan takes in Elixa's `fact_changes`: stories not built are designed again, built ones get a change story in a
  later sprint. `start-run` tells Elixa when the answers were read, so one changed later is planned next time.

## 2026-12-25: answers for one environment or one service
- Why: Elixa now holds where test runs apart from where production runs, and the details of each outside service.
- `prompts/_shared.md`: how to read `scoped` in architecture.json. `prompts/architecture-prefill.md`: `environment` and `service` on a proposal.

## 2026-12-25: a build typed by hand waits for the facts Elixa never assumes
- Why: Elixa held a build from its screen while nobody had said where the system runs, but not one typed in a terminal.
- `elixa_run.py start` exits 3 when Elixa answers "checkpoint": say its words and stop. Every other error still lets the run go on.

## 2026-12-25: an answer nobody has given is never filled in
- Why: Elixa's default hosting (Azure) went into plans although nobody chose it. Elixa now sends `status: "open"` with no value.
- `prompts/_shared.md`: for an open answer name no cloud, platform or cloud product; write "not decided yet". The build waits, planning does not.
- `prompts/review-targets.md`: a platform chosen where the answer is open is a blocker; an assumed mandatory answer must be in the assumptions list.

## 2026-12-14: the delivery plan says what can be built at the same time; outside services last
- Why: the builder moves to the Cowork shape (Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md): helpers build
  stories at once, each as soon as what it needs is built. Bharath: the dependencies are the delivery plan's job,
  not the builder's. And "you cannot develop login first; a dummy login, finish everything, then integrate the
  enterprise login": CRM's sign-in was story one and blocked the build all night.
- `scripts/pack_sprints.py`: writes `## Build waves` in the delivery plan (each story's wave, the longest chain) and
  `docs/deliverables/build-waves.json` for the builder. A story marked `"outside": true` is built last in its own
  sprint; a need on it is met by the foundation's stand-in (`stand_in` in the JSON), not an order.
- `prompts/delivery-plan.md`: the planner marks outside services (enterprise sign-in, payments, AI providers); roles
  and grants are never outside.
- Proved on a copy of CRM's real order: 43 stories in 9 waves, widest 11, longest chain 9 (8 with sign-in outside);
  sign-in alone in the last sprint; Elixa's `parse_plan` reads the 5 sprints and ignores the new section.
  `tests/test_pack_sprints_waves.py`, 4 tests.

## 2026-12-09: the prototype review's blind walk is blind by construction
- Why: the review was told to walk the scenarios "before reading DESIGN-BRIEF.md"; it read the brief first and re-ran
  the generator's own walk, so the walk checked the design against itself. Bharath approved making it truly blind.
- `planner.js`: `blindWalk(round, phaseTitle)` is one more reviewer in `reviewLoop` for `prototype-generated`. A pack
  agent runs `scripts/blind_walk_pack.py`, which copies only the prototype's own files plus PERSONAS.md and
  SCENARIOS.md into a folder outside the project; the walker (`prompts/blind-walk.md`) is told only that folder.
  Its issues are keyed `blind-walk:`.
- `scripts/proto_walk.py` (new): `look` and `shot` with `--do` actions (click, type, press, choose, scroll) in
  Playwright's Chromium, over a local address. A blank (one-colour) picture is a FAIL; a screen that scrolls itself
  is pictured again with `?noscroll`. Found on Study Anchors: the reader draws nothing from file://, and three of
  the generator's own screenshots were blank without anyone noticing.
- `prompts/review-targets.md`: check A now belongs to the walker; check D pictures with `proto_walk.py shot`.
- `prompts/prototype-generate.md`: each screen carries `data-screen="<name>"` (the review service files feedback under
  it) and honours `?noscroll`; step 10 verifies with `proto_walk.py shot` and treats a blank picture as a failure.
- Proved: a first walker with a text-only helper reported clipped screens at 390 pixels and missing commentary, which
  the screens did not have; the helper could not click or choose, so it guessed. The helper now acts like a person.

## 2026-12-09: the prototype is designed first; the stories are the check
- Why: the builder builds what the generated prototype shows, and Study Anchors' prototype came out as forms and
  lists (personas that were roles, journeys that were acceptance criteria, story wording as layout, the data model
  on screen, one-line invented content). Bharath asked how Elixa can make good, persona-based prototypes. Design:
  Elixa docs/elixa/PROTOTYPE-DESIGN-2026-12-09.md.
- `prompts/prototype-generate.md`: rewritten in ten steps: design personas, scenarios, a design brief (core activity,
  the person's model, a pattern per primary screen, a reference app), real content with worst cases, two or three
  directions for the primary screen, build (stories translated, not transcribed), states, coverage as the check, a
  walk of each scenario, verify (also at 390 pixels). A prototype made before this method is moved to
  `prototype-generated.prev-<date>/` on a redo and remade. Other prototype folders are not inputs.
- `docs/patterns/ui-patterns.md` (new): ten UI patterns with layout, conventions, mistakes and reference apps.
- `prompts/review-targets.md` "prototype-generated": six experience checks first (a blind walk, personas as people,
  the brief holding on screen, real content, directions, stories translated), then the old coverage checks.
- `catalog.json`: the prototype's purpose says so.

## 2026-12-02: board references are not optional; /planner refs
- `SKILL.md`: the board references step runs before a `done` finish whenever designs or slices changed (Elixa refuses `done` while a designed row in a slice has no references); new `/planner refs` runs that step alone (full auto starts it when it is the only gap). `prompts/board-refs.md`: a row's own design entry comes first, a change row takes its changed story's design only when it has none; a technical row's screen is "none". Why: both CRM runs of the day skipped the step and full auto stopped at "17 rows without a design".

## 2026-12-02: the start page takes an open issue written as plain text
- `scripts/build_start_page.py`: `issue_text()` for every open review issue (a dict or a string). The CRM App's run 2026-12-02 failed at its last step, the pack: a review had recorded an issue as plain text and the script crashed with "'str' object has no attribute 'get'", so nothing was uploaded.

## 2026-12-02: new slices are numbered after the board's
- `SKILL.md` step 2 writes `.elixa/board-slices.json` (Elixa's `slices`); `prompts/delivery-plan.md`: a new slice is numbered after the highest board or plan slice, an approved or started sprint keeps only its rows; `scripts/plan_check.py` fails a plan that breaks either rule and counts the board's rows as known. Why: the CRM App's run numbered its three new slices SL-02 to SL-04, sprints approved in November.

## 2026-12-02: the decisions answer in parts; a run cannot finish while decisions stay unmarked
- `SKILL.md` step 2: `codeloom_planner_get_decisions` may answer in parts (`part`, `parts`); read them all and join
  the lists. Step 4: Elixa refuses a `done` finish while what waited for the run is not marked with
  `codeloom_planner_mark_applied`; mark what was written and finish again, or finish `failed` with the reason.
- Why: the CRM App's run 2026-12-02 could not start: the answer was 380,885 characters (71 unreviewed requirements
  with every test case, 200 unwritten changes), because runs since 2026-11-28 never called mark_applied.

## 2026-11-14: first version, ported from bp_promo

- Moved from bp_promo (`tools/pipeline/` and `.claude/workflows/promo-refresh.js`) into this skill: catalog, contract,
  34 prompts, the workflow (now `planner.js`) and three scripts. bp_promo becomes the first project it runs on.
- Project-agnostic: the project folder, this skill's folder and the project profile (`.elixa/planner.json`) are inputs;
  prompts use placeholders ({{ROOT}}, {{PROMPTS}}, {{SCRIPTS}}, {{CATALOG}}, {{RUNS}}, {{STATE}}, {{PROJECT_NAME}},
  {{DATA_MODEL}}, {{CUSTOMER_EXCEL}}, {{PROTOTYPE_DIR}}, {{ARCHITECTURE_DOC}}). The scripts work on `PLANNER_ROOT`;
  on bp_promo they give byte-identical register.json and START-HERE.md and the same workbook cells as the originals.
- Elixa is the record and the publishing surface: the session creates the Elixa run and saves the plan; agents report
  progress over MCP and say whether they did, with a small reporter agent covering any miss; `sheets-sync` and
  `publish-pack` became the deterministic `register` and `pack` steps that upload to Elixa.
- Not yet generic: several deliverable prompts call bp_promo's own generators (`docs/analysis/build_*.py`,
  `docs/requirements/build_stories.py`, ...) and a few prompts keep PromoEngine examples. A new project needs those
  generators moved into `scripts/` and made generic.

## 2026-11-14: the audit's fixes (Elixa repo docs/planner/AUDIT-2026-11-14-3.md)

- **Uploads are a script, never a copy** (`scripts/elixa_upload.py`, new): an MCP client of the same Elixa server
  (stdio or HTTP, settings from ELIXA_MCP_CONFIG / .mcp.json / ~/.claude.json) that sends files from disk to
  `save_outputs` / `save_register` and checks every checksum Elixa stored. `--catalog` uploads a deliverable's
  catalog outputs, so a missing promised output fails. Proven on run 2026-11-14-3: the 4 documents that never
  arrived (up to 241 KB) and the 3 damaged ones now match byte for byte.
- `planner.js`: register, pack and every deliverable upload through that script; a deliverable kept on resume keeps
  its review result (`alreadyDoneInfo`) and is uploaded; a summary is rewritten from the files after any fix round;
  upload failures are listed first in the run's README and returned as `notUploaded`.
- One copy of every script: `prompts/fix.md` forbids running a same-named copy in the project folder;
  `build_start_page.py` no longer tells readers to run a project copy.
- No `VAR=value` command prefixes (a run started from Elixa's screen refuses them): commands are
  `cd <project> && python3 …`; the scripts read the project name from `.elixa/planner.json`.
- `/planner status` and `/planner run` find the run with `codeloom_planner_list_runs` (new in Elixa).
- `scripts/build_register.py`: compares against the committed register (git HEAD) and includes prototype_stories
  (made by run 2026-11-14-3's traceability fix, kept).

## 2026-11-28: the delivery plan's slice lines are a contract with Elixa (Elixa todo 5b item 11, 5c item 4)

- Why: on the CRM App, run 2026-11-28 wrote one slice that said "Every story above" and listed the story ids only
  under its build steps. Elixa reads a slice's stories only from the `- **Stories:**` line inside its `### SL-nn`
  section, so all 30 board rows had no slice and `/builder sprint S-1` found nothing.
- `prompts/delivery-plan.md`: names the three lines Elixa reads (`- **Stories:**`, `- **Needs first:**`,
  `- **Shown at the end:**`) with an example, and says every register story goes in exactly one slice, also when
  the plan has only one slice.
- `scripts/plan_check.py` (new): reads the plan the way Elixa does and fails a register story in no slice or in
  two, a slice that names a story the register does not hold, and a slice with no readable stories. Exit 0 / 1 /
  2 (could not run). Its parser copies Elixa's `parse_plan`; Elixa's test `codeloom/tests/test_plan_contract.py`
  runs both on the same plans, so a change to one side that the other does not follow fails there.
- `planner.js`: the delivery-plan reviewer runs `plan_check.py` after `diagram_check.py`; each FAIL is a blocker
  (key `plan-slices:...`), CANNOT CHECK a major. `prompts/review-targets.md`: the delivery-plan type check now says
  every register story, not every Must story.

## 2026-11-28: cross-cutting layers as a list, and feature designs for complex features (Elixa todo 5a item 20)
- `prompts/architecture-generate.md`: a new section 13 "Cross-cutting layers" (id, needed, part, job, and a rule a
  test can check), the six common layers always decided, and the same list as `layers` in
  `architecture-generated/architecture.json`, which the builder's `layer_check.py` reads.
  `prompts/review-targets.md` architecture-generated check 10 reviews it (blockers `layers-<id>`).
- New deliverable `feature-designs` (`prompts/feature-design.md`, catalog phase architecture, stage foundation after
  the threat model): one short design per feature with an outside dependency, AI, money, background work or a
  security change (parts and screens, call order, what goes out and comes back, failure behaviour, layers used,
  tests, open questions), and `docs/deliverables/feature-designs/index.json` (designs and the stories judged not
  complex). Reviewed with the design, zoom-out and implementation-readiness lenses (`planner.js`), and by
  `review-targets.md` deliverable:feature-designs.
- `prompts/board-refs.md`: a row of a story in a design gets refs "design" (and the same path in "docs", so the pack
  carries it); the builder's `process_check start` parks complex rows without it.
- Why: the builder's rule "no design means the row is parked" had nothing to read; the architecture's layers were
  prose only (PromoEngine v3).

## 2026-11-28: batch saves with the same review quality; the architecture overview (Elixa todo 5c items 10 and 16)

- **Review loop** (`planner.js`, new `prompts/fix-check.md`, `prompts/review.md`): round 1 stays the full review (our
  reviewer, the handed-to roles, the EGM lenses). Rounds 2 and 3 become a fix check by ONE fresh reviewer, the owner's
  senior peer: each issue the fixer was given (fixed, disputed, not fixed), what the fixes changed, and the target's
  scripted checks; no fresh review of the whole target. Evidence: in the v3 run round 1 found 22 majors in 13 of 18
  documents, rounds 2 and 3 found 1 new major in total. The fixer's answer now reaches the checker. `fullRecheck: true`
  brings back the full panel in every round. Round history records `kind` (full or fix-check).
- **Saves to Elixa in one batch per phase**, not one agent per deliverable: `planner.js` groups the run's deliverables
  by catalog phase (`catalogPhases` in the args, from the catalog on disk; SKILL.md run step 3) and, when a phase's last
  deliverable is done, runs one command, `elixa_upload.py outputs --deliverables a,b,c --catalog`. The script sends
  their files in as few calls as the limits allow, using Elixa's new batch form of `codeloom_planner_save_outputs`
  (each file names its deliverable), and answers `per_deliverable`. An Elixa without the batch form is detected by its
  answer and served one deliverable at a time. `--all` (the pack's final sweep) uses the same batching. `pack` waits
  for the phase batches. No deliverable is dropped.
- **New deliverable `architecture-overview`** (owner: the Architect; phase planning; after the delivery plan, risks,
  threat model, NFR baseline, traceability, architecture, acceptance tests): a presentation, one slide per requirement
  group (each epic, each main NFR area) with five parts (the need, how the architecture meets it, what it rests on, the
  risks and how each is handled, how it is built and tested), opened by what the system is and the big picture, closed
  by what was rejected and what is still open; made only from the planner's own documents.
  Prompt `prompts/architecture-overview.md`; review target `deliverable:architecture-overview` (EGM lenses
  comprehension, zoom-out, design). New `scripts/overview_check.py` (every epic and NFR area covered, every requirement
  cited, the five parts present, every cited ADR, RK, TM, NFR, EP, SL, B, story and flow id exists; FAIL lines are
  review blockers) and `scripts/overview_deck.py` (the Markdown as one self-contained HTML deck: arrow keys, slide list,
  print one slide per page, light and dark, no network, the same bytes for the same Markdown).
- SKILL.md: the honest counts (13 input types, 8 phases, 32 deliverables) and the new scripts.

## 2026-11-28: documents the build found out of date are redone (Elixa todo 5c item 17)
- `SKILL.md` `/planner plan` step 1: a third source of `redo`, the `document_fixes` of
  `codeloom_planner_get_decisions` (board rows the builder raised because a planning document is out of date, e.g.
  the CRM App's RQ-012: two API operations built and missing from `docs/deliverables/api/*.yaml`). The deliverable
  that makes each named document is redone with the row's story as the reason. `/planner run` step 2: saving every
  document a row names closes the row in Elixa with the run as its evidence (`document_fixes_closed` in the
  save_outputs answer); the run's report names closed and still-open rows. They never go into the register.

## 2026-11-28: a written design for every story (Elixa todo 5c item 18)
- Why (Bharath, 2026-11-28): the earlier build's Tech Lead brief "merged arch with the story and provided a complete
  link"; the thin builder dropped it, and the CRM App's SL-01 shipped smart search without vectors although req.md and
  ADR-043 say vectors. No written design tied the story to the decision.
- The `feature-designs` deliverable (same id, folder, index and board refs key; title now "Story designs for every
  story, and feature designs for the complex features") also writes a **story design for every story**: one file per
  epic (`SD-<epic>-<name>.md`), one `## <story>` section each, with eight parts: parts and flows, the accepted
  decisions it rests on (quoted with ids), operations and tables (`- Operations:` / `- Tables:` lines), risks and
  threats with their mitigations, layers (`- Layers:`), where it goes in the code, how each criterion is tested, open
  questions. Made only from the planner's documents; a gap is an open question. Complex features keep their fuller
  FD- design; their stories name it. index.json gains `stories: [{story, file, epic, feature}]`. Still one agent and
  one review loop: no agent per story.
- New `scripts/design_check.py`: fails a story with no design or a missing part; a cited ADR, RK, TM, NFR or flow id,
  part, operation, table or layer that does not exist; a design resting on a superseded or rejected ADR; and an
  accepted ADR that binds the story (its record names the story, or a flow carrying the story cites it as ADR-nn or
  D-nn) and is not cited. `--brief <story>` prints the design beside the binding decisions' text, for the writer and
  for the reviewer's contradiction check. On a copy of the CRM App's documents it fails an SL-01-style DR-013 design
  (full-text only) for not citing ADR-043, and passes the design that quotes it.
- review-targets: `deliverable:feature-designs` runs the script (FAIL = blocker) and reads 5 designs against their
  `--brief` (a design that does what an accepted decision rules out is a blocker). board-refs: refs `design` is now
  `"<file>#<story>"`, the row's story design (a change row takes the changed story's); the feature design goes in
  `docs`. catalog: feature-designs comes after risks, acceptance tests and the delivery plan; the architecture
  overview comes after feature-designs and points each epic slide at its story-design file.

## 2026-11-28: a document-fix row closes only when the run reports it fixed; answers reach a run's agents (Elixa todo 5c item 21)

- Why. CRM App run 2026-11-28-3: Elixa closed RQ-015 ("define the directory channels filter") because DATA-MODEL.md
  was saved, though the file still raised it as Q-020 and the run's own log said "RQ-015 not fixed (Q-020)". And the
  plan's question "What does the directory 'channels' filter mean" had been answered (option 1, by the one-touch
  approval policy) before the run: the session put the answer into args.request.notes, but `planner.js` never hands
  request.notes to a run's agents (they read it from request.json, written before the plan raised the question), and
  the plan-time redo reason said "raise it as a question".
- `planner.js`: new args `answers` (codeloom_planner_get_run's `answers`) and `documentFixes` (get_decisions'
  `document_fixes`, `[{key, docs}]`). Every producer, reviewer, fix checker and fixer prompt carries the answers,
  which win over a redo reason or issue written before them. A deliverable whose redo reason names a row key is asked
  for `documentFixes` (`{key, fixed, why}` per row; a fixer may change it). At the end the run reports one verdict
  per row to `codeloom_planner_save_outputs` `document_fixes`: fixed only when every deliverable it was handed to was
  made, says fixed, and its review converged; otherwise not fixed with the reasons. Returned as `documentFixes`.
- SKILL.md `/planner run` steps 2, 3 and 5: pass `answers` and `documentFixes`; the closing rule; name each row's
  verdict in the report.
- Tested by the Elixa repo's codeloom/tests/test_planner_run_answers.py (runs planner.js under node with a fake agent).

## 2026-11-28: every run reports itself to Elixa, however it was started (Elixa todo 5c item 20)
- Why (Bharath, 2026-11-28: "Attached to Elixa on server but running locally will be that scenario only"): runs
  started by hand (two planner runs, a review and a scope check that day) never appeared on Elixa's Jobs page or the
  Planner tab, which only knew runs Elixa's launcher started.
- New `scripts/elixa_run.py` (standard library; MCP client of elixa_upload.py), used by the planner and the builder:
  `start <planner|builder> "<command>"` registers the run with the MCP tool `codeloom_skill_run` (machine, folder,
  the person's git name) and keeps its id in `.elixa/skill-run.json`; `check ["<note>"]` sends a heartbeat and exits
  3 when a person asked the run to stop; `finish <done|failed|stopped> "<summary>"`. With ELIXA_RUN_ID set (a run
  Elixa launched) it reports to the launch's own record, so there is one. A run started by hand gets a watcher
  process (`watch`, detached) that beats every 2 minutes while the Claude Code session lives, and finishes the record
  as failed, saying why, if the session ends without `finish`. Never fails a run: Elixa unreachable is one line and
  exit 0. ELIXA_SEND=off turns it off.
- `SKILL.md`: new section "The run reports itself": `start` first and `finish` last in every working command. A
  person's Stop reaches the planner run as its own stop request, which the workflow already checks before each
  deliverable, so `planner.js` is unchanged.

## 2026-11-28: the run says each step (Elixa todo 5c item 25, fix 1)
- Why: Elixa's Planner launch line showed the launch's command and a spinner, never which deliverable a run was on.
- Elixa now turns each deliverable's own events (started, review, fix) into the run's "Now: ..." line ("making the
  data model (3 of 12)"), so `planner.js` is unchanged.
- `SKILL.md`, "The run reports itself": outside the workflow, `elixa_run.py check "<step>"` at each step change
  (taking stock of the inputs, planning, reviewing the plan, waiting for approval, uploading, writing the report);
  exit 3 means stop after this step.

## 2026-11-29: the deliverable kit (/planner kit)
- New `scripts/office_kit.py`: Word copies of the planning documents in one house template (cover, header, footer with
  page numbers, contents, heading/table/code styles), Excel from the JSON (register, NFRs, scope and personas, an API
  endpoint list from the OpenAPI files) and one workbook per table-heavy document, the architecture deck (5 to 10
  slides, PowerPoint shapes for the diagram) from `docs/deliverables/architecture-deck.json`, the data model, a README
  and a zip. Brand from `.elixa/kit.json`. Every file passes `officecli validate`.
- SKILL.md: `/planner kit` (the Architect writes the deck outline from the documents, with sources per slide; the
  script renders it), and a step at the end of `/planner run`. Elixa todo 5a item 18 and 5c item 16 (Bharath:
  "a complete arch kit, 5-10 slides: brief scope, constraints used, arch diagram, risks and how they are addressed,
  login, scalability, extensibility, deployment").
- First use: CRM App (HCRM), 30 Word documents, 18 workbooks, a 10-slide deck.

## 2026-11-30: acceptance cases have one layout, checked the way Elixa reads it

- Why: the prompt named no layout, so four projects wrote four; Elixa read only bp_promo's bullets and the CRM App's
  249 table cases imported as 0, silently.
- `prompts/acceptance-tests.md`: the `| Id | Kind | Given | When | Then | Test data | Source |` table under each
  story heading; Withdrawn rows kept; cross-cutting matrices and vague stories under their own `## ` headings.
- New `scripts/acceptance_check.py` (copies Elixa's `parse_acceptance`; Elixa's test_plan_contract.py runs both);
  `planner.js` runs it in the acceptance-tests review, each FAIL a blocker issue `acceptance-cases:<id>`.

## 2026-11-30: Board requirements get planner test cases

- SKILL.md step 2 writes the reviewed `new_requirements` to `docs/requirements/board-requirements.json`;
  `prompts/acceptance-tests.md` gives each a `### RQ-nnn` table (criteria, plus Negative and Boundary);
  `acceptance_check.py` reads that file and fails a run that leaves one out. Elixa holds one "Criterion" case per
  criterion until then (codeloom/core/db/criteria_cases.py). Why: the CRM App's 83 Board changes had no case.

## 2026-11-30: test cases in plain words (SEDFP)

- `prompts/acceptance-tests.md`: a case is written for a tester who never saw the planning documents: one check per
  case, whole sentences, real test accounts, numbered steps, an exact result; new Title and Why columns; ids only in
  Source. The table is `| Id | Kind | Title | Why | Given | When | Then | Test data | Source |`.
- `scripts/acceptance_check.py` fails a case with no Title or Why, an id or persona code (N1) in its words, or
  "as expected"-style results. Why: the CRM App's cases read "person N1 ... holds no submit grant ... 403".

## 2026-12-01: the skills and Elixa are checked when they connect
- Why: Bharath decided the Elixa image and the skills stay separate (image from Elixa's repository, skills downloaded
  from this one) and meet at run time; a mismatched pair must stop in the first second, in plain words, not fail an
  hour in with "tool not found". Design: Elixa's docs/planner/WORKSTATION-AND-RUNNER-DESIGN.md, "Skills and Elixa:
  separate, checked when they connect".
- `scripts/elixa_compat.py` (new): `generate` writes `planner/elixa-requires.json` and `builder/elixa-requires.json`
  from the tools each skill's text names (the `mcp__<server>__` prefix dropped, names a skill defines itself left
  out); `stale` fails while a file is out of date; `check [folder]` asks the folder's Elixa (`tools/list`,
  `codeloom_contract`) and prints what does not fit and which side to update (exit 1), or that Elixa could not be
  asked (exit 2). `CONTRACT = 1`: raised together with Elixa's on a breaking change.
- `SKILL.md`: the check is the first thing after the connection; `elixa-requires.json` is generated, never edited.
- Tested: Elixa's codeloom/tests/test_skills_contract.py (generated and not stale, every tool offered, same contract,
  the plain-words messages, the generator's own-name and prefix rules; it found the `mcp__codeloom__` form was missed
  at first) and test_workstation_runner.py (the runner refuses a misfit); `check` against this Mac's Elixa: fit
  (contract 1, 87 tools); against an Elixa that cannot start: exit 2.

## 2026-12-02 · From the simple-rag run on a new Mac (Elixa tasks/todo.md 5e items 2, 4, 5, 6)
- **delivery-plan in the foundation stage** (after risks, before feature-designs, which read it). Before, it was in no
  stage, so a project planned stage by stage never got slices and the builder had nothing to run.
- **`args` as a JSON string.** `planner.js` reads `args` as an object or a JSON string; the setup run failed at once
  with "runId undefined" when the Workflow tool passed a string.
- **A review sends a changed register.** `/planner review` ends with `elixa_upload.py register --if-changed`: Elixa
  builds the board from the last register it received, so a review that rebuilt register.json (26 rows) left the
  board at 25. The upload writes `.elixa/register.sent.json` (its sha256) so an unchanged file is not sent again.
- **`scripts/md_json_agree.py`.** The story documents' md and json hold the same ids (`--stories <root>`); it is check
  1 of `analysis:*` and part of check 2 of `trace`, so the md-only DN-005 of the simple-rag run is an issue, not a
  reviewer's miss.
