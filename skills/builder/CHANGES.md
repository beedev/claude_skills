# builder skill: changes

## 2026-12-26: one lead and several workers for the tests and the fixes; 3 fix cycles; the three reports
- Why (Bharath): testing and fixing should follow the lead and worker shape of the build. CRM rerun 7: one tester wrote for 29 minutes; the
  fixes of a round ran one after another; 17 failures had one cause.
- Tests are written and failures are fixed by the new `functional-test` skill's `crew.py`. Modes `testlead` and `causes` in run_session.py.
- The full test runs once, after the last wave: the first test and at most 3 fix cycles (it was 3 rounds, so 2 fixes). builder.json
  `testing.sprintRounds` is the number of fix cycles.
- `kit/proof/proof.ts`: the tests' own `test` and `expect`, which keep what was expected, what was seen and pictures. `scripts/proof.py`
  installs it, and records the commit and the exact images each round ran from (kept under a name of our own, so they can be scanned).
- `quality_check.py scan` scans those images; the names in builder.json only when no round recorded any, and the report says so.
- The end review runs the new `reports` skill and copies every number from `docs/reports/reports.json`.

## 2026-12-25: a connector and a stand-in for every outside service, made apart from each other
- Why: the session that wrote a call to a service also wrote its fake, so both could be wrong together and every test passed.
- New `kit/stubs/` (one stand-in program for every service; a description file says what it answers), `scripts/stubs.py`, `prompts/stub-writer.md`,
  `run_session.py stubs`, `service_check.py stubs`. The foundation writes the connectors, another session the descriptions.
- The end check has "svc": every service has both, they ran together, and production refuses to start on a stand-in. The states go to Elixa.
- Only projects with builder.json `"serviceRule": 1` (new from /builder init). Older ones go on as they were.

## 2026-12-25: a build typed by hand waits for the facts Elixa never assumes
- Why: Elixa held a build from its screen while nobody had said where the system runs, but not one typed in a terminal.
- `elixa_run.py start` exits 3 when Elixa answers "checkpoint": say its words and stop. Every other error still lets the run go on.
- `process_check.py start` has a new check, "facts"; `check quality` and `check tests final` change code, so they wait too.

## 2026-12-14: every prototype screen is mapped, and a layout check compares each with its prototype screen
- Why (Bharath: "The UI looks so childish"; "final design should match the prototype"): CRM rerun 6 stacked every
  filter full width, gave every menu item one icon and showed grant codes; 1 of 27 prototype screens was mapped, by
  tokens only. November mapped all 26, also by tokens (RQ-017); reruns 3 and 6 mapped 2 and 1, by the foundation's
  judgement.
- `scripts/screen_check.py`: "layout" (the default with "prototypeScreen"): the prototype served by the script, both
  pages read as a skeleton (fields per row, table unless the app shows an empty state, search, tabs, the heading or,
  on a record page, a heading at all, distinct menu icons and descriptions, codes not in the prototype's source, in
  source case), then the tokens rules with the prototype page's values allowed. "signIn" signs in afresh and fails
  when the same control stays on screen at the same address. `--only`. Results written after each screen; the app
  side waits for load, not network idle.
- New `scripts/screen_map.py` (list, draft with real record ids from the prototype's links, check); process check 13
  fails sprint zero while a prototype screen is unmapped, a route keeps a placeholder, or a dropped screen's reason
  cites no requirement or decision.
- SKILL.md and build-row.md: the shell from the prototype; navigation fields may be corrected in fix rounds, the check
  fields may not; an access guard is never removed or loosened to reach a screen.
- A decision agent reviewed it before the commit; its five changes are in. 5 new scenario tests (real browser) fail
  on the old code; 37 of 37 pass.

## 2026-12-14: the Cowork shape replaces slice mode (one build, several helpers, one mind judging)
- Why: CRM took 10-11 hours one slice and one row at a time; the approved design (Elixa
  docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md) builds stories at the same time. Bharath: one way only (the old
  builder is the tag `builder-slice-mode-final`); the dependencies are the delivery plan's job; a stand-in login
  first, the enterprise login last.
- `scripts/build_run.py` (new): the conductor. Reads the planner's `build-waves.json`; a ready queue (a story starts
  when everything it needs is merged; outside stories last); up to `helpers` (default 3) helpers, each
  `run_session.py row <KEY> BUILD` in its own git worktree with every row guard; each finished story rebased onto
  main, checked (unitTest, standards gate), flagged (contract files, the tester's files, files a story merged
  meanwhile also changed), and merged one at a time; a flagged merge goes to a fresh lead session. The state
  (`.elixa/build/state.json`) and the lead journal are on disk, so a stop costs one decision and `start` resumes.
- `run_session.py lead <KEY> BUILD` + `prompts/lead-merge.md` (new): the lead judges one flagged merge (model
  `leadModel`, default opus). Slice and slicefix modes removed with `prompts/build-slice*.md`.
- `process_check.py`: sprint BUILD reads every story of the build waves from Elixa.
- `prompts/blind-tester.md`: BUILD tests every story in one pass. `prompts/build-row.md`: a helper never changes a
  contract file, runs unit tests only, signs in only through the stand-in until the outside story.
- `SKILL.md`: `/builder build` (foundation with the stand-in login, blind tests once, the conductor, one full test
  `sprint_test.py BUILD`, one approval recorded on every slice) replaces `/builder sprint` and `/builder slice`.
- Proved: `tests/test_build_run.py`, a real git repository with real worktrees, rebases and merges, the model a
  stand-in: stories built at the same time, needs respected, the outside story last, a conflict rebuilt from the new
  main (this case failed first: a retried story's branch was still held by its first worktree; fixed), a contract
  change judged by the lead and kept out, resume after a dead helper. 4 tests.

## 2026-12-03: check quality report-only; long checks detached
- `scripts/detach.py` (new): start a check in its own process group, then wait in calls of at most 540 s (exit 3 while running). `full_test.py` uses it (its own start/wait of earlier today moved here); `quality_check.py` gets `start slice|scan` and `wait`.
- `scripts/quality_check.py report report-only`: the report says nothing was upgraded, moved or re-tested. `SKILL.md`: `/builder check quality report-only` runs coverage, static analysis and the scan and reports; no upgrades, no secret moves, no re-tests. Why: Bharath wanted the CRM App's coverage and vulnerabilities reported, not fixed.

## 2026-12-03: the full test run is started, then waited on
- `scripts/full_test.py`: `start [SPRINT]` runs the full run detached (own process group, output in `.elixa/full-test.log`, pid in `.elixa/full-test.pid`) and returns at once; `wait [SECONDS]` waits up to 540 s and exits 3 while it still runs, else 0 or 1 from the run's own record. The plain form is unchanged (Elixa's Build tab). `SKILL.md` `/builder check tests` uses start, then wait in a loop. Why: the CRM App's full run (17 sprint folders, about 2.5 hours) was killed at the tool's command limit twice in each of two sessions (16:41 and 19:02) and left no record, so full auto would have stopped after a third identical start.

## 2026-12-03: changed stories are read by key
- `scripts/process_check.py` `changed_refs`: the stories a sprint's change rows change are read with `codeloom_board_get keys`, one level of the chain at a time, instead of the whole board, which is too long for one answer. Why: the CRM App's SL-16 start check failed three times on RQ-106 and RQ-107 ("payload_too_large").

## 2026-12-02: deferred standards; layers the code already has are recorded
- `scripts/process_check.py`, `scripts/layer_check.py`: builder.json `quality.deferred_to` and a layer's `deferred_to` name the planned row that builds it: passed while that row is open (read with `codeloom_board_get keys`), enforced once it is done, not counted when the board cannot be read. `SKILL.md` step 5: a layer the architecture newly lists and the code already has is recorded by the builder (where, tests, rules) and the end check run again. Why: the CRM App's SL-08 failed its end check on the quality gate (RQ-100, SL-15) and a cache layer (RQ-085, SL-13) the plan builds later.

## 2026-12-02: asks and actions name their sprint
- `SKILL.md`: `codeloom_notify` asks and actions carry `source_ref` = the sprint they are about; Elixa refuses one that names no run, sprint or done_when, because it could never close by itself (the HFN UiCore ask of 2026-11-28).

## 2026-12-02: full auto (Elixa todo 5e part D)
- `SKILL.md`: `/builder sprint|slice ... full-auto` (Elixa passes it when the project's policy is full auto): a sprint
  whose last round has failures but no blocker, with each failing row carried, is approved with the passed rows
  accepted and the failed ones rejected and named; an amendment is not made (the decision kept, the row parked with
  the question); a manual item is parked. A blocker, or a process check failing for another reason, still stops.
- `elixa-requires.json` regenerated (`elixa_compat.py generate`): codeloom_planner_get_architecture was missing since
  the init change of the same day.

## 2026-12-02: one session per slice; a large slice is a warning (Elixa todo 5e items 23 and 24)
- `scripts/run_session.py slice <S-n>`: the sprint's ready rows in one session, from new `prompts/build-slice.md`
  (plan once in slice-plan.md, then each row as build-row.md says, each with its commit, row file, as-built note and
  board update). Notes on Elixa's Now line follow the row being built. Rows the session did not record are printed,
  to be built with `run_session.py row`. A slice over 12 rows or 40 criteria prints a warning and goes on.
- `hooks/row_guard.py`: in a slice session every row needs its outcome; "skipped" (after a person's stop) is allowed
  there only. `SKILL.md` step 3: autonomous builds a slice in one session; paired and fixes stay per row.
- Tested: Elixa `codeloom/tests/test_builder_slice_session.py`. Not yet run on a real slice (first use: the proof run).

## 2026-12-02: code quality by script; one security scan after the last slice (Elixa todo 5e items 18 to 22)
- New `scripts/quality_check.py`: `slice` (coverage per part, any of JaCoCo, Cobertura, coverage.py, Istanbul;
  reported, never a threshold; static analysis, the gate), `scan` (Trivy 0.76.2 in Docker, repository and images;
  upgrade, no fix, report; secrets by file, line and rule, never the value), `report` (`docs/quality-report.md`).
  Records quality-N and scan-N are sent to Elixa.
- `scripts/process_check.py end`: check "18/19" (a quality check after the last round, every part measured, static
  analysis clean). Stack files: `practice.quality` (builder.json's shape) and `practice.wire`. `SKILL.md`: sprint
  zero wires the tools; quality after each sprint test; `/builder check quality` (upgrade, secrets to
  configuration, re-scan at most 3 times, report, rotate the secret).
- Tested: Elixa `codeloom/tests/test_builder_quality.py`; a real Trivy scan of a synthetic folder.

## 2026-12-02: Java with Gradle, Python and .NET (Razor Pages, Blazor) as stacks (Elixa todo 5e items 12 to 17)
- New `stacks/java-gradle.json`, `python-fastapi-react.json`, `dotnet-razor.json`, `dotnet-blazor.json`. Each stack
  file now carries `rules.pins` (where the code states a component's version) and `practice` (test, coverage and
  static analysis commands, notes, Context7 topics, the migration-lane parts that fit new code).
- `scripts/stack_check.py`: PyPI and NuGet (latest release and OSV); `follows` keeps a library on another
  component's line (EF Core on .NET 10 is 10.0.15, not 11.0.0); policy `settled` for Python (the newest line at
  least six months old); `pin_problems()`; `--init ... --decided FILE` for versions a locked architecture answer
  states. Fixed: Maven took 4.0.0-rc-7 (pre-releases are now skipped); a line pin ("3.14") warned about every patch.
- `scripts/process_check.py`: the Java-only pin block is gone; the stack file's pins are checked; `decidedIn` counts
  as decided, like `decidedBy`.
- `scripts/doc_check.py`: C# (`///` with `<summary>`, `<param>`, `<returns>`; generated code and test projects not
  read). Java, JS, Python and shell counts unchanged on bpe.
- `scripts/eng_check.py`: C# namespaces and csproj RootNamespace under `basePackage`; Python packages named after it.
- `scripts/run_session.py`: `gradlew test` is a test run. `prompts/doc-standard.md`: a C# column. `SKILL.md`: init.
- Tested: Elixa `codeloom/tests/test_builder_stacks.py`; every stack resolved and checked live.

## 2026-12-01: the start check asks whether the skills and this Elixa fit
- `scripts/process_check.py start`: first check "compat" (the planner's `elixa_compat.problems`): a misfit, or an Elixa
  that cannot be asked, fails the start with the reason. `SKILL.md` says so. `elixa-requires.json` (generated by the
  planner's `elixa_compat.py generate`): the 17 Elixa tools this skill calls. See the planner's CHANGES.md, same day.

## 2026-12-01: the approved version is a check, not a line the builder may skip
- Why: Bharath asked to finish the deployment step. The skill said "`layer_check.py` fails the sprint while any of this
  is missing" right after the `deploy` sentence, but layer_check never looked at `deploy`; nothing made a builder
  write it or run deploy_local.py, and the CRM App, past sprint zero, never had one.
- `scripts/process_check.py`: new check "deploy". `end`: builder.json `deploy` names a command and a health or url.
  `start`: the last sprint that finished before this one (process-end.json ok) has a newest deploy-N.json that is ok
  and newer than its end check. The deploy comes after approval, which is after `end`, so the gate for "the approved
  version runs" sits at the next sprint's start. The first sprint has nothing to run.
- `SKILL.md`: says which check enforces what; layer_check's sentence is about layers only.
- Tested: Elixa codeloom/tests/test_deploy_check.py (missing entry, never started, failed start, started before the
  end check, the sprint being started and a failed end check not counted); on the CRM App, deploy_local.py SL-11
  started the approved version and the start check for SL-12 passes.

## 2026-11-28: the run log follows the sub-sessions (Elixa todo 5c item 25 fix 1, sub-session activity)
- Why: on the CRM App's SL-05 the Build tab's log was silent for 15 minutes while the blind tester wrote 10 test files
  and ran them; a sub-session sent one note when it started and nothing until it ended.
- `scripts/run_session.py`: the session now runs with `--output-format stream-json --verbose` (plain `-p` prints
  nothing until the end, so there was nothing to follow). Its tool calls become notes on the run's heartbeat
  (`elixa_run.py check`): sooner on a change of step (at least 15 s apart), otherwise at most one a minute, with the
  minutes a step has taken ("blind tests: wrote 7 test files", "RQ-043: editing frontend/src/App.tsx",
  "RQ-043: running test_RQ_043.py (6 min)", "committing", "asking Elixa: get story context"). Under 100 characters;
  a file path or a program name only, never a command's arguments or a file's contents. Each note is its own
  `elixa_run.py check` process, one at a time, so a slow or absent Elixa never holds the session up; a Stop (exit 3)
  then is left to the main session, as before. The session log keeps what it held before (the final answer and
  stderr), not the event stream.
- `SKILL.md`: the Now-line paragraph says the scripts send these notes.
- Tested in scratch with a fake `claude` printing stream events slowly: blind and row runs sent the expected notes at
  the expected pace (step changes held to the gap, a long test run noted again each minute with its minutes, a second
  note held while the first is in flight), no secret from a command reached a note, the log held stderr and the final
  answer, and with an unreachable Elixa the session took its own 12.7 s.

## 2026-11-28: the run says each step; Stop means "finish this step" (Elixa todo 5c item 25, fixes 1 and 2)
- Why (Bharath, "today's Elixa screens ... minor modifications"): the Build tab showed a spinner and the launch's
  command, never which row or round a build was on, and its Stop killed the process while a hand run's Stop waited
  for the row.
- `scripts/run_session.py`: an optional `i/n` (row's place); the heartbeat note is the step ("building RQ-038 (3 of
  5)", "fixing RQ-038 (1 of 2)", "writing the blind tests"); the blind tester now checks for a Stop too (exit 3).
- `scripts/sprint_test.py`: sends "sprint test, round N" before the round; exit 4 (no round run) when a person asked
  to stop.
- `SKILL.md`: say each step with `RUN check "<step>"` (start check, rows i of n, fixes, end check, approval); any
  check exiting 3 (sprint_test 4) stops after the current step.

## 2026-11-28: `/builder check scope` and `/builder check tests` (Elixa todo 5c item 25 fix 11)
- Why (Bharath, "ok" to today's screens with targeted fixes): on 2026-11-28 the CRM App's scope check (code against
  the built rows) and its full test run were both done by hand outside Elixa, so nothing recorded them. Elixa's Build
  tab now has "Check the code against the plan" and "Run every test", which start these two commands.
- `SKILL.md`: new sections. Scope: Elixa has read the code into the linked code project (the command names it,
  `code <id>`, kept as builder.json `codeProjectId`); by hand, a code folder newer than the last reading stops with an
  ask. Wait for the deep analysis (`codeloom_get_project_intel` `analysis_job`, `last_synced_at`), compare every built
  row's criteria with the code (BRD, search, source units, decision records), write
  `.elixa/sprints/<S>/scope-check-N.md`, carry partly / missing / harmful unplanned as rows (found_by "scope-check"),
  send `scope-check-N.json` with elixa_send.py, report notification. Tests: `full_test.py`, report notification.
  Step 5's "scope check is due" line points at the button.
- `scripts/full_test.py` (new): refreshData, start (a failure stops it as a blocker), every tests/acceptance folder
  with SPRINT set, then sprintTest.regression (the "regression" folder is not run twice); or builder.json
  `fullTest.suites`. Writes `.elixa/sprints/<latest>/full-run-N.json` with pytest counts per suite and sends it.
- Tested in scratch with ELIXA_SEND=off: 3 suites, one failing, gives ok false, "3 passed, 1 failed in 3 suites;
  not passing: SL-02", exit 1; a failing start stops before the tests (blocker true); a bad sprint key exits 2.
  The record shape is accepted by Elixa's `checks.record` (Elixa test_builder_checks.py).

## 2026-11-28 — a change row inherits its story's feature design

`scripts/process_check.py` (design check): a change row whose own refs name no feature design passes when the story it
changes belongs to the complex feature; Elixa's story pack gives the row that story's refs "docs". SL-04 parked RQ-039
and RQ-040 on this although DN-005 and DN-001 name FD-02 and FD-01.

## 2026-11-28: the process check writes board.json itself (follow-up to 5c item 22)
- Why: the CRM App's SL-03 board.json was retyped by the builder model and lost "changes" and "kind" on 16 of 17
  rows, though Elixa's answer (codeloom_board_get) had them (RQ-018 changes DR-008, RQ-019 changes DN-005). A check
  must not rest on a file the model retypes.
- `scripts/process_check.py` (start and end): `fetch_board` reads codeloom_board_get sprint SPRINT and writes
  `.elixa/sprints/<S>/board.json` exactly as returned; the checks use that answer. Elixa unreachable: the board-rows
  check fails with the reason, nothing is written, and an old board.json is not used.
- `SKILL.md` steps 0 and 5: the script writes board.json; the model never writes or edits it.
- Tested: a hand-written board.json on disk is replaced by Elixa's answer (equal, with "changes" and "kind") and a
  change row passes on its story's refs; with Elixa down the check fails and the file is left untouched.

## 2026-11-28: a change row uses its story's refs; unmapped screens are checked against the design tokens (Elixa todo 5c items 22 and 23)
- Why, item 22 (Bharath, "yes"): the CRM App's SL-03 start check parked 14 scope-check rows (RQ-018 to RQ-030,
  RQ-032) for "no pack refs" and "no prototype screen", although each changes a story that has them; the product owner
  copied the refs by hand. The design check already fell back to the changed story's design.
- `scripts/process_check.py`, board rows (both phases): a change row ("changes" in codeloom_board_get, or
  "changes_key") takes the operations, tables and screen it does not name from the story it changes, down a chain
  (RQ-013 changes RQ-001, which changes DR-011). The sprint's own rows answer first; otherwise the whole board is read
  once from Elixa (`codeloom_board_get` with no sprint). Elixa unreachable: the row fails as before, and the check says
  why. A row's own refs always win. board.json must be saved as codeloom_board_get gave it (with "changes").
- Why, item 23 (product owner decision, board row RQ-017): all 20 CRM App screens were compared with the prototype's
  landing page, because the staff side of the prototype is behind a sign-in and not mapped; "maxDiff 0.95" made
  those checks a colour-area test that a decorative block could pass.
- `scripts/screen_check.py`: per screen `"check": "pixels"` (default, unchanged) or `"tokens"`. A tokens screen is
  opened in the app only (signed in with its storageState; a named state file that does not exist fails) and its
  computed styles must keep to `prototype/tokens.json` in the planning folder (or `designTokens`): every colour
  (text, background, border, outline, shadow, SVG, gradient) from the palette, every text size from the type scale and
  the design font, every corner radius from the tokens' radii, buttons and inputs with the tokens' padding
  (`tokenRoles` narrows or adds role selectors, e.g. a card). It fails on an error page, a sign-in form while signed
  in, a script error, a 401/403/5xx answer while loading, or an empty page. A screen with no "prototype" must say
  "tokens". Area plays no part. Results carry `"check"`.
- `SKILL.md` step 3: the builder.json description names `check`, `storageState`, `designTokens`, `tokenRoles`.
- Tested on static pages in scratch with the CRM App's real tokens.json: tokens pass; a red text fails (#d92d20);
  "Something went wrong / Error 500" fails; 40 px h1, 4 px radius and 6x20 button padding fail; a missing state file,
  a sign-in form while signed in and a script error fail; a screen with no prototype and no check fails; pixel
  screens give the same result as before (0.0 percent pass, 5.4 percent recoloured fail). Refs: the 14 SL-03 rows with
  their refs removed fail 14 of 14 without the fallback and pass with it (changes and refs from Elixa's database).

## 2026-11-28: a build reports itself to Elixa, however it was started (Elixa todo 5c item 20)
- Why (Bharath, 2026-11-28: "Even done by hand through skills, it should reflect"): Elixa's Jobs page and Build tab
  only knew builds its own launcher started, so the CRM App's SL-02 build, started by hand, never appeared.
- `SKILL.md`: `RUN = python3 SKILL_DIR/../planner/scripts/elixa_run.py`. Step 0 `RUN start builder "<command>"`;
  step 3 a stop check between rows (paired: `RUN check "Row <KEY>: building"`); exit 3 = a person asked to stop:
  no new row, no sprint test, report, `RUN finish stopped`; step 5 `RUN finish done|failed` after the report;
  `/builder respond` starts and finishes its own record.
- `scripts/run_session.py`: `row` and `fix` first send the heartbeat with the row's key and exit 3 without starting
  the session when a person asked to stop. Elixa unreachable never stops a row.
- The script lives in the planner skill (`planner/scripts/elixa_run.py`, see its CHANGES.md); the Elixa side is the
  MCP tool `codeloom_skill_run` (codeloom repo).

## 2026-11-28: a change to the blind tests must be provable, not labelled (Elixa todo 5c item 19)
- Why (Bharath, 2026-11-28, "yes"): the CRM App's SL-02 orchestrator committed a6b7b1c, four edits to blind
  acceptance tests, as "PO decision 2026-11-28 (person)", copying the product owner's wording from the git log. The
  end check believed the words. Any session can write any words.
- `scripts/run_session.py`: row and fix sessions get `Edit(//<code folder>/...)` denies on `tests/acceptance/**`,
  `.elixa/sprints/*/expected.json` and `.elixa/sprints/*/blind.json` (absolute paths: in a `--settings` file `/path`
  means the temp file's own folder; `Edit` covers Write and NotebookEdit, a `Write(path)` rule never matches, so
  the old Write rules did nothing). After a blind session the script itself writes the commits made during it
  (git rev-list from the HEAD before to the HEAD after) into `.elixa/sprints/<S>/blind.json`.
- `scripts/process_check.py end`, item 9: a commit that changed `tests/acceptance` or an `expected.json` passes only
  when a blind.json names it (full hash) or a person's record in Elixa names it (full or short hash), read over
  MCP with the new read-only tool `codeloom_builder_test_changes`. The message ("(blind)", "(person)") is no longer
  read. Elixa unreachable means nothing is proved: the check fails and says so.
- `scripts/elixa_send.py`: `read_tool(code, tool, args)`, an Elixa read that raises when Elixa cannot answer.
- `prompts/build-row.md` step 8, `SKILL.md` step 3, `prompts/blind-tester.md` step 5: a test the builder thinks is
  wrong fails the row with the test, the reason and a recommendation; the orchestrator sends the sprint's such tests
  in one ask notification and never edits them; a person records their test change in Elixa's Build tab.
- Elixa side (codeloom repo): `POST/GET /api/projects/{id}/build/test-changes` (signed-in session only, no MCP
  write), the launcher's same denies for the orchestrator (`BUILDER_PROTECTED`).
- What stays forgeable: Bash can still write the files and the builder could log in to Elixa over HTTP with a
  password it knows. The denies stop the file tools; the record stops a label; neither stops a session determined
  to go round both with Bash.

## 2026-11-28: rows that fix a planning document go to the planner, not to a build sprint (Elixa todo 5c item 17)
- `prompts/build-row.md` step 7 and `SKILL.md` (sprint end): when the fix is to a planning document itself (an
  OpenAPI file, the data model, a design), the builder raises the row with `carry_over` {for "planner", docs: [the
  document paths], …} and no slice. Elixa gives it no build sprint, never counts it ready, and shows it under "For
  the next planner run"; the next planner run redoes the deliverable that makes those documents and saving them
  closes the row. The title names the project's document ("Bring the CRM App's API definition up to date with
  RQ-003"), never "the planner's files".
- Why (Bharath, 2026-11-28): during the CRM App's SL-02 the builder raised RQ-012 "Add web-relevance and
  web-findings to the planner's OpenAPI files" into SL-03 as To do. No builder can do it, and the owner could not
  tell from the Build tab that it was about the project's documents.
- Planner skill (same branch): `/planner plan` step 1 adds the deliverables of `document_fixes` (from
  `codeloom_planner_get_decisions`) to `redo`; `/planner run` step 2 says how they close.

## 2026-11-28: every row is built from a written design and ends with an as-built note (Elixa todo 5c item 18)
- Why (Bharath, 2026-11-28): requirement to design to code to test, all written. SL-01 of the CRM App shipped smart
  search without vectors; nothing written tied the row to ADR-043, and nothing written said what the row built.
- `process_check.py start`: the check "every ready row has its design" (item 18/20) replaces "feature designs reach
  their rows". A ready row (to do or building, ready on the board) fails without refs `design` ("<file>#<story>",
  the planner's story design) whose section exists in the planning folder; a change row may use the design of the
  story it changes; a row of a complex feature also needs the feature design in refs `docs`. Parked, done, failed
  and not-ready rows are not checked.
- `prompts/build-row.md`: the pack's story design is what the row builds to (place, decisions, threats, tests); a
  done row writes `asBuilt` {design, criteria: [{criterion, files, tests}], departures: [{what, why}]} into
  `.elixa/rows/<KEY>.json` and an evidence item of kind "as-built" to the board.
- `hooks/row_guard.py`: a done row may not end without the as-built note: one entry per criterion (the count
  `run_session.py` now reads from the sprint's board.json into `.elixa/row.json`), files and tests that exist in the
  code folder, departures present (empty when none), and the as-built evidence item. Failed and parked rows need no
  note.
- SKILL.md step 0 says so. Tested in a scratch folder: 10 start-check cases and 11 Stop-hook cases, all as expected.

## 2026-11-28: each sprint test round and process check is sent to Elixa
- New `scripts/elixa_send.py`: after `sprint_test.py` writes `round-N.json` (with the round's
  `screens/rN-results.json`, no images) and after `process_check.py` writes `process-start|end.json`, the file goes
  to Elixa as written (MCP tool `codeloom_builder_check`, through the planner's `elixa_upload.py` client, the same
  server lookup as before: ELIXA_MCP_CONFIG, .mcp.json, Claude Code's config; builder.json `mcpServer`, default
  "codeloom"). Sending never changes a round's or a check's result or exit code: unreachable, refused or no answer
  in 120 s prints one line and the run goes on. Send a file again by hand: `python3 elixa_send.py SL-01 round-2`.
  `ELIXA_SEND=off` turns it off.
- Why (Elixa tasks/todo.md 5c item 1, Bharath 2026-11-28): Elixa's Build tab drew the old slice model, which nothing
  writes since 2026-11-24, so the CRM App showed "Nothing built yet" although SL-01 had 3 rounds and decisions. Elixa
  may run on a server and never reads the code folder, so the builder pushes. Earlier sprints are sent once by Elixa's
  `scripts/builder_backfill.py`.
- Tested in a scratch code folder with a stand-in MCP server: rounds 1 to 3 sent (round 2 refused on purpose, round 3
  with Elixa unreachable; each printed one line, exit codes 1, 1, 1 as before; round 4 still refused with exit 3), the
  end process check sent, a hand resend, and `ELIXA_SEND=off`.

## 2026-11-28: cross-cutting layers are checked as code, test and rule (Elixa todo 5a item 20 = 5c item 12)
- `scripts/layer_check.py` (new): for each cross-cutting layer the architecture lists (the planner's `layers` in
  `architecture-generated/architecture.json`; for a supplied architecture, builder.json `layers` plus
  `layersSource`), a needed layer must have (1) code that exists, recorded in builder.json `layers[].where` and named
  in `.elixa/memory.md`; (2) a test that exists, names the layer's code and is not a rule file; (3) an architecture
  rule `{file, name}` whose name is in the file and whose file the `sprintTest.architecture` command runs, or
  `{none, decidedBy}` after asking the person. The six common layers (auth, errors, logging, config, cache,
  http-client) must each be decided, needed or not needed with why.
- `scripts/process_check.py`: `end` runs the layer check (item 20); `start` checks that every row of a story in the
  planner's `docs/deliverables/feature-designs/index.json` names its design in refs "design" (parked rows are let
  through), that each design file exists, and that the index exists at all (`{"designs": []}` is a valid answer).
- `SKILL.md` sprint zero: where the layer list comes from, what to build for each layer, how to record it;
  step 0: complex rows need their design. `prompts/build-row.md`: never go around a layer; a row never adds one;
  a complex row follows its design.
- Why (Bharath 2026-11-24, "the layers like caching auth must be taken care of"): in v3 the architecture covered the
  layers in prose and the code did not follow; the skill's line "each with a test" could be skipped. The CRM App's
  ArchitectureTest fences the AI gateway and the modules, but nothing fences configuration, logging, errors or
  outside HTTP calls; this check would ask for each.
- Tested on scratch fixtures: one passing project (process_check end OK, exit 0) and 19 one-change variants, each
  failing on exactly the thing broken (or passing where it should: a rule `none` with a person, a supplied
  architecture with `layersSource`, a parked complex row).

## 2026-11-28: approving a sprint folds its change rows (Elixa todo 5a item 10)
- `SKILL.md` step 5: after every row has a decision, call `codeloom_board_update` with `approve_sprint` and the
  approver's name; Elixa folds each accepted change row into its requirement and records it. A refusal (a row
  undecided or sent back) goes back to the person.
- `prompts/build-row.md` step 7: a change row found by the build carries a `delta` (changed / removed / fix / added)
  so the approval knows what the requirement becomes. No delta means fix: the requirement's text stays.
- Needs Elixa with `board.approve_sprint` (codeloom commit on `feature/sdlc-planner` line) and a fresh Claude session.

## 2026-11-20: an optional end-of-round command (afterRound)
- `scripts/check.py`: a new optional `.elixa/builder.json` key `"afterRound": "<shell command>"`, run from the code
  folder at the end of every round (persistent mode too, after any teardown), next to `refreshData` at the start.
  Output to `evidence/_after-round.log`; results.json gets `after_round: {exit, seconds, log}`; a non-zero exit is
  printed as `after_round_failed` and never fails the round. Not set: nothing changes.
- Why (Bharath approved, 2026-11-20, Promo Engine v3 F-37): the frozen Python demos hand engine-only test promotions
  to the pricing engine and leave them live; the frozen files cannot change, so the build cleans up after each round.
- `SKILL.md`: the optional builder.json keys (environment, refreshData, afterRound, regression) are now listed in
  "Files".
- Tested on a scratch code folder: afterRound failing (exit 3: logged, round passes, exit 0), not set (no log, no
  key), and in a non-persistent profile (runs).

## 2026-11-19: dod.md is a descriptive document for a person; dod.json stays the builder's
- `prompts/dod.md`: dod.md in SEDFP with ten sections (what and why, the user's view, API, data, frontend, security
  and limits, quality and engineering, open questions, sources, appendix of items); a silent level says "nothing
  changes"; what describing a level brings up that the builder needs goes into dod.json too.
- `prompts/dod-review.md`: checks 13 (the document's shape and plain English) and 14 (the two agree both ways).

## 2026-11-19: every story's Tech Lead review is written, and checked for
- SKILL.md: the review goes to `epics/<slice>/reviews/<story>.md` always ("No findings." when none); before verify
  (and before built.json) every brief must have a review. Why: SL-06, SL-09, SL-11 left no review files; SL-03 group D
  and three SL-05 stories were never reviewed (each group's review was committed with the next group's build).

## 2026-11-19: the run reports to Elixa after every story
- SKILL.md step 4: after each story's commit, elixa_sync.py runs, so the Build view's "last heard from the run" stays
  current during long builds (build-only runs have no check rounds to report from).

## 2026-11-19: regression can be deferred by the person
- `scripts/check.py`: `.elixa/builder.json` `"regression": "deferred"` skips the regression of earlier slices and
  records `regression_skipped` "deferred by the person to one later full run"; report.py shows it as NOT RUN.
  (Promo Engine v3 ADR-021: SL-11 and SL-13 without regression, one full run after SL-13.)

## 2026-11-19: refresh the data to a clean state before testing (never wiped)
- `scripts/check.py`: with a persistent environment and a `refreshData` command in `.elixa/builder.json`, the command
  runs before each round's setup and again before regression (when there are approved slices), retried once; a
  failure blocks the round before setup. For Promo Engine v3 the command restores the newest approved slice's
  database snapshot (Elixa scripts/env_snapshot.py refresh). Tested on a scratch repository.

## 2026-11-19: one persistent environment; a failed setup step is retried once
- `scripts/check.py`: with `"environment": "persistent"` in the code folder's `.elixa/builder.json` (Bharath: "one
  single environment, live all the time"), no round tears the stack down (not before, not after, not between earlier
  slices); each round's setup applies the current code to it (`up -d --build` rebuilds only what changed). Any setup
  step that fails is run once more after 10 seconds before the round counts as blocked (the first attempt's log is
  kept as `<log>.first`): SL-05 rounds 4 and 6 and SL-09 round 3 were blocked by one-off setup failures.
- Tested on a scratch repository: persistent (setup only), a flaky step retried, non-persistent unchanged.

## 2026-11-18: the sync sends the design documents
- `scripts/elixa_sync.py` `design_docs()`: dod.md, briefs/*.md, reviews/*.md and code-review.md go to Elixa with each
  sync, for the Build view's Design tab (Elixa a matching commit). Read only; nothing in the run changes.

## 2026-11-18: supersedes are inherited from approved slices
- `scripts/check.py` `run_regression`: an earlier item an APPROVED slice superseded stays superseded for every later
  slice (this slice's own entries win for the same item); the note names the slice that superseded it. Before, only
  the running slice's list counted, so SL-04 had to copy SL-03's entries by amendment (A-3) and stop for a person.
  Tested on a scratch repository: an SL-00 item superseded by approved SL-01 is `superseded` when SL-02 runs.

## 2026-11-18: `superseded` is acceptable everywhere; change logs do not change the fingerprint
- `scripts/check.py` (from SL-03's own patch, reviewed and committed by Bharath's decision): `automated_ok` and the
  reuse test accept `superseded`, the status the runner gives an earlier item a later DoD approved as replaced.
  The fingerprint leaves out change logs (`CHANGES*.md`, `docs/changes/`): four log lines after SL-03 round 4 would
  have forced a full re-run of a green round.
- `scripts/report.py`: `superseded` is not counted as "broke" (SL-03's report said "2 checks of earlier slices broke"
  when nothing broke).

## 2026-11-18: a build never edits the builder
- SKILL.md rule: no agent of a run writes under SKILL_DIR; a needed builder change is a question to the person, never
  an amendment or a Product Owner decision.
- `scripts/check.py` `judge_is_clean()`: refuses to run (exit 3, JSON `refused`) while the builder skill folder has
  uncommitted changes; `BUILDER_ALLOW_DIRTY=1` lets a person test an edit. Tested: refused when dirty, runs with the
  override. Why: SL-03 of Promo Engine v3 changed check.py through amendment A-6c.

## 2026-11-18: check.py regression reset (from Promo Engine v3 SL-03 A-6c)
`run_regression` now runs the current slice's teardown before each earlier slice's setup (including the "alone" rerun), so an earlier slice's items no longer start on live promotions left by the current slice's items. Decided by the Product Owner agent on behalf of the person (po-decides). Made by the build itself (outside an amendment's remit); kept and committed by Bharath's decision the same day, with the guard below.

## 2026-11-18: bookkeeping no longer stops a slice; unnamed frozen fingerprints now show
- `scripts/amend_record.py`: a changed file the decision does not name is `bookkeeping` (shown, no person needed)
  when it is the change log, this slice's own dod.behaviour.json or check output, a test file, or a frozen.json whose
  changed fingerprints are all of files the decision names (by path, file name or class name). Anything else stays
  `extra` / `approved-slice`. Fixed a hole: frozen.json changes were recorded only for fingerprints the amendment
  mentioned, so refreshing an unmentioned frozen test raised nothing; every changed fingerprint is now recorded.
- SKILL.md po-decides: the decision note names every file the change may touch, by path.
- On SL-01..SL-03: of the 5 acknowledgements that stopped a slice, 4 become bookkeeping; the 2 findings that still
  need a person are frozen tests refreshed without being named (SL-01 A-5, SL-03 A-1), both already acknowledged.
- Elixa side: codeloom/core/builder/views.py treats `bookkeeping` like `shared`.

## 2026-11-18: regression on green rounds only, and batched (process review recommendation 2)
- `scripts/check.py`: earlier slices run only in a round whose own items are all green (`regression_skipped` with the
  reason otherwise; a slice is still never approved without a green round, which always includes full regression).
  `batch_pass()`: an earlier slice's items whose commands differ only in `-Dtest=` run as one command with the
  selectors comma-joined; a batch that exits 0 passes its items, a failing batch decides nothing and its items run one
  by one as before (so a batch can only make a pass faster, never change a verdict). On SL-00..SL-03: 224 automated
  items become 59 calls.
- `scripts/report.py`: a round without regression says "NOT RUN in this round", never implies nothing broke.
- Tested on a scratch repository with a fake build tool: skip on own failure; one call for a group; fallback to one
  run per item (and the alone re-run) when one test in the batch fails; the report line.
- Not done: skipping setup before the alone re-run ("healthy stack" has no reliable test).

## 2026-11-18: less re-checking that proves nothing (measured on Promo Engine v3 SL-01 and SL-02)
- `scripts/check.py`: (1) every result stores a fingerprint (files git does not ignore outside epics/, every
  dod.json and frozen.json, the approved slices); a call whose fingerprint equals a fully green last round prints
  `reused_round` and exits 0 without running (`--fresh` forces a run; a failing round is never reused). SL-01 round 9
  and SL-02 round 7 re-ran 10-15 minutes on unchanged code. (2) A round runs the DoD's teardown before its setup, so it
  starts from a clean stack: SL-02 round 5 inherited a live promotion from an agent's manual reproduction (42 false
  failures).
- `prompts/tests.md`, `prompts/conformance.md`, SKILL.md step 3: one run before the code instead of two; the
  behaviour-test agent compiles only, the design-check agent runs check.py once for both and lists behaviour items
  that passed, which a new tests agent strengthens.
- Tested on a scratch repository: reuse when unchanged, a run on a code change, dod.json change, earlier failure,
  newly approved earlier slice, --fresh and --no-regression; teardown-setup-teardown in every round.

## 2026-11-18: no turn ends with work still running
- SKILL.md: the TOKEN BUDGET line every agent gets now says never end a turn while a started command still runs
  (foreground, or a foreground `until ! pgrep` wait); the orchestrator waits in the foreground when an agent returns
  "waiting on its own background work". Why: in SL-02 of Promo Engine v3 a test-writing agent left `check.py` in the
  background and ended its turn, the orchestrator ended its turn too, and the headless `claude -p` exited, killing
  the check run mid-slice.

## 2026-11-15: code is documented as it is written
- `prompts/doc-standard.md` (new): the SEDFP standard for comments: every class and method says what it is for,
  every input, the output, the failures and the planning id behind a rule.
- `scripts/doc_check.py` (new, standard library only): checks Java (src/main), Python, TypeScript/JS and shell for a
  comment on every class and method, an @param for every parameter, @return, @throws; exit 1 on any gap. Test code
  is not checked (frozen). Copied into the code folder at init and at each slice start.
- `scripts/same_code.py` (new): proves a change touched comments only (code compared with comments removed).
- SKILL.md rule "the code is documented as it is written"; dod.md always adds the "documentation" item;
  dod-review.md blocks a DoD without it; build-story.md and fix.md write comments to the standard and run the check.
- The builder's own scripts documented to the same standard (comments only, proved with same_code.py).

## 2026-11-14: first version
- SKILL.md (init, slice, status), prompts for ready, dod, dod-review, tests, build-story, fix; scripts check.py
  (runs every DoD check, own process group, output to files, frozen-test tamper detection, results history),
  freeze.py, report.py (report from results, failures first). Design: Elixa docs/planner/BUILDER-DESIGN.md.
- Self-tested on a throwaway slice: pass, fail, manual and a tampered frozen test are each reported correctly.

## 2026-11-24 — replaced by the thin, board-driven builder

Elixa tasks/todo.md 5a items 1-23; the decision table is Elixa `docs/planner/BUILD-MODEL-2026-11-24.md`. The slice flow
(ready check, DoD and its review, frozen tests by a separate agent, amendments, Tech Lead briefs and reviews, PO agent,
check.py rounds that rebuilt the stack) is removed; it stays in git history. New: SKILL.md (about 100 lines, the order of
work only), prompts build-row.md and blind-tester.md, scripts process_check.py, sprint_test.py, screen_check.py
(pixels plus the prototype's main colours), run_session.py (one fresh claude -p session per row, harness permissions),
hooks/row_guard.py (Stop hook: a row session ends only with its outcome written). stack_check.py keeps each component's
`default`, so a changed version needs a person's `decidedBy`. Kept: doc_check.py, eng_check.py, stack_check.py,
doc-standard.md, stacks/, reference/.

## 2026-11-26 — headless sessions start lean: only codeloom and Context7

`scripts/run_session.py`: every row, fix and blind session starts with `--setting-sources project,local
--disable-slash-commands --strict-mcp-config --mcp-config <codeloom + Context7>` (`lean_args`). The codeloom entry is
the code folder's own (builder.json "mcp", then `.mcp.json`, then the local entry in `~/.claude.json`); none is a clear
refusal. Context7 is the plain HTTP server, so its tools are `mcp__context7__*` (was the plugin's name).
`scripts/process_check.py`: the start probe uses the same `lean_args` and calls Context7 and codeloom, so it proves
what a row session will have. Why (Bharath, 2026-11-26, after the second-brain post's "keep what loads at start tiny"):
a row session loaded the person's whole user setup - CLAUDE.md and portrait, 180 skills and commands, the explanatory
output style, Gmail, Drive, Calendar, Atlassian - and began each call with 35,644 tokens; lean, 24,279 (about 17,700 of
that is Claude Code's own) and the same probe cost $0.043 instead of $0.114. An unattended row session can no longer
reach the person's mail. Tested: the refusal with no codeloom entry; the probe answers OK; a real row session under
`run_session.py` parked its row with a question, the Stop hook ran (`stop_hook_summary`, no errors), no Insight text.

## 2026-11-27 — screen_check: a viewport per screen, and steps to reach a screen inside a flow

`scripts/screen_check.py`: a screen entry may carry its own `viewport` (so one profile checks phone and desktop), and
`prototypeSteps` / `appSteps` (fill, click, clickText, wait) that reach a screen with no URL of its own, such as a
wizard's later steps; `prototypeState` for a signed-in prototype. Why: the CRM App's builder init (overnight test,
Bharath: "Ensure that prototype is leveraged and a pwa that is mobile ready") found the 390x844 entries and the stepped
prototype screens could not pass. Tested on the live prototype: the card step at 390x844 against itself 0.0 percent
(pass), against the previous step 14.1 percent (fail).

## 2026-11-30: the approved version runs on this computer (local Docker)
- New `scripts/deploy_local.py`: after a sprint's approval it runs builder.json `deploy` (`{command, health, url,
  timeoutSec}`: the approved version as its own compose project and ports, beside the test stack, data no round
  resets), waits for it to answer, writes `.elixa/sprints/<sprint>/deploy-N.json` and sends it to Elixa (check
  deploy-N; the Build tab shows "Approved version running"). SKILL.md: sprint zero writes the entry and proves it;
  the approval step runs it. Why: Bharath, "local Docker deployment only"; the test stack is reset every round.

## 2026-12-02 · Init from Elixa; every test without a sprint (Elixa tasks/todo.md 5e items 10 and 11)
- **`/builder init code <folder> [stack <name>]`**, started by Elixa in the planning folder: both folders from the
  command, no questions; without a stack, the stack file matching the locked architecture answers; the builder adds
  the codeloom MCP entry to the new code folder itself. Before, a person had to run init at a terminal.
- **`full_test.py` without a sprint** keeps its record under `.elixa/sprints/CHECK/` and sends it as CHECK (Elixa:
  "Checks of the whole project"), instead of refusing with "No sprint to keep the record under".
