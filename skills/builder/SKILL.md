---
name: builder
description: Builds an Elixa project from the AI SDLC Planner's documents in one build, the Cowork shape - the foundation first (with a stand-in login), blind acceptance testers (a lead and one tester per area) who write every test from the requirements, several helpers building stories at the same time in their own git worktrees in the planner's dependency order (build waves), each story merged one at a time after checks and judged by a lead when flagged, one full test after the last wave with at most 3 fix cycles, gates (a service that blocks access to the app, e.g. an enterprise sign-in) connected last and enablers (an AI model, web search, payments) wired by the first story that uses them, scripted process checks, and one approval. Use for "/builder init", "/builder build [full-auto]", "/builder check scope" (the code against the plan, report only), "/builder check tests [final]" (every test; final: up to 3 fix cycles at the end of a build), "/builder check final" (the end review: full-test bugs left, code compare, code against the requirements, vulnerabilities, coverage, as one report that fixes nothing), "/builder check quality [report-only]" (the security scan and the quality report; report-only reports and fixes nothing), "/builder intake <S-n>" (what people changed by hand since the last sprint's pull request, recorded before S-n is built) or "/builder status".
---

# /builder — build a sprint from the board, checked by scripts, approved by a person

Design: Elixa `tasks/todo.md` section 5a items 1-23 (2026-11-24). The planner made the documents (the planning folder,
read only); the builder writes code in a separate code folder. `SKILL_DIR` = the real folder of this file.

**How reports and documents are written:** `~/.claude/commands/shared/writing.md` (Simple English, detailed, first
principles, no AI jargon) for every report, record text, README and code comment a person reads.

**What keeps this honest is not this text.** Rules live where they cannot be skipped: scripts that fail
(`scripts/process_check.py`, `sprint_test.py`, `screen_check.py`, `stack_check.py`, `layer_check.py`, `doc_check.py`, `quality_check.py`),
a Stop hook
(`hooks/row_guard.py`), harness permissions (`run_session.py`) and Elixa's board rules (done needs evidence; a
decision needs a person). This file is the order of work. A new rule replaces a line here, or becomes a check.

**The board** is Elixa's: one row per requirement (`codeloom_board_get`, `codeloom_board_update`), with WHEN/THEN
criteria, exact refs and the prototype screen; `codeloom_builder_story_pack` gives a row its full context. There is
one version of each requirement. `sprint_test.py` and `process_check.py` send each round and process check to
Elixa's Sprints tab themselves (`scripts/elixa_send.py`); never send them by hand. **Talking to people** goes through Elixa notifications (`codeloom_notify`, source
"builder", `resume_skill` "builder", the code folder absolute, and `source_ref` the sprint it is about, e.g. SL-10):
kind **ask** for questions (all at once, with your recommendation), **action** for the approval, **report** at the
end. An ask or action with no sprint (and no `done_when`) is refused: name the sprint the answer is for, even when
the question comes between sprints, so it closes when that sprint is approved. In the terminal, one line and the link.
**The run reports itself** (Elixa 5c item 20): `RUN = python3 SKILL_DIR/../planner/scripts/elixa_run.py`, from the code
folder. It shows the run on Elixa's Jobs page and Sprints tab however it was started ("started by hand on <machine>"),
keeps it alive with heartbeats, and carries a person's Stop. It never fails the build: if Elixa is unreachable it
prints one line and the build goes on. **Say each step** (Elixa 5c item 25): at every step change send
`RUN check "<the step, short>"`; the note is the Sprints tab's "Now: ..." line. The scripts send their own
(`run_session.py`: "writing the blind tests", "building RQ-038 (3 of 5)", "fixing RQ-038 (1 of 2)", then while the session runs a note at most once a minute on what it does, e.g. "RQ-038:
editing src/App.tsx", "blind tests: running the S-2 tests (6 min)"; `sprint_test.py`: "sprint test, round 1"); you send the others named in the steps below. **Stop** in Elixa always
means "finish this step, then stop": any `RUN check` (or a script) exiting 3 (sprint_test.py: 4) means start nothing
new, save the board, send the report notification (rows done, rows left) and `RUN finish stopped "<rows done, rows
left>"`.

**This skill's own files are read-only during a run** (SKILL_DIR, everything in it: prompts, scripts, catalogs).
A run on a tester's computer once fixed a skill script in place (2026-12-11). The fix was right, but it stayed on
that one computer and blocked its next update. When a skill script fails on this project's files, do not patch the
skill: work around it in the project (a project-local script, or the step by hand), and tell the person with
`codeloom_notify` (kind "report", title starting "Skill defect:") saying the script, the error and the fix you would
make, so it is fixed in the skills repository for everyone.

## /builder init

1. Take the planning folder and the code folder. **From Elixa** (`/builder init code <code folder> [stack <name>]`,
   started in the planning folder, so the planning folder is the current one): take both from the command and ask
   nothing. Without `stack`, take the stack file in `SKILL_DIR/stacks/` whose components match the locked
   architecture answers for the backend and the frontend (`codeloom_planner_get_architecture`): java-spring (Maven)
   or java-gradle for Java with Spring Boot, python-fastapi-react for Python, dotnet-razor for ASP.NET Core Razor
   Pages, dotnet-blazor for a Blazor Web App (interactive server rendering); when none matches, say so in one **ask**
   notification and stop. The code folder may not exist yet. Add the `codeloom` MCP entry of the Elixa that started
   this run to the code folder yourself: when `ELIXA_MCP_CONFIG` is set, its file's `mcpServers.codeloom`; otherwise
   the planning folder's own entry (`claude mcp add codeloom --scope local ...` with the same command and arguments,
   run in the code folder). Never the user-wide fallback: on this laptop it is the shared server (CRM rerun 3,
   13 Dec: every row session went there and all of SL-01 was parked). Read `<planning>/.elixa/planner.json` (elixaProjectId). Check that
   `codeloom_board_get` answers for that project; if not, the code folder needs the planning folder's `codeloom` MCP
   entry (`claude mcp add codeloom --scope local …`): say so and stop.
2. Versions: `python3 SKILL_DIR/scripts/stack_check.py --init SKILL_DIR/stacks/<stack>.json <planning>/.elixa/stack.json`
   when it is missing. A version a **locked** architecture answer already states (Java 21, PostgreSQL 17, .NET 10)
   is decided: write those to a file `{"<component name>": {"version": "21", "decidedIn": "architecture <question
   id>, locked"}}` and pass it as `--decided <file>`; ask nothing about them. Any other version than the default is
   a question for the person; their answer goes in as `"decidedBy"`. What this machine has installed is never a
   reason: Docker or toolchains supply the version. `process_check.py` checks every place the code states a
   version against the manifest, by the stack file's `rules.pins`.
3. Create the code folder (`git init -b main`, README naming the planning folder and commit, `.gitignore`), copy
   `SKILL_DIR/scripts/doc_check.py` to `scripts/`, and write `.elixa/builder.json`:
   `{elixaProjectId, planningRoot, codeRoot, stack, environment: "persistent", frontend: true|false, sourceDirs: [..],
   rowModel: "sonnet", sprintTest: {start, architecture, acceptance, regression, unit, lastFailedFile, envFile}, criticalFlows: [..],
   screens: [{name, check: "layout"|"pixels"|"tokens", prototypeScreen, prototypeRole, prototypeRoute, app, storageState,
   viewport}], screensNotBuilt?: [{screen, why}], signIn?: [{state, url, steps}], designTokens?, tokenRoles?,
   refreshData?, serviceRule: 1, layers: [], layersSource?, quality: {coverage, static, images?}, accessibility?}`; commands and
   layers are filled in sprint zero. **Every screen the prototype has is mapped, by script**: `python3
   SKILL_DIR/scripts/screen_map.py draft` writes one "layout" entry per prototype screen (its persona, address and
   device size); fill in each "app" address and storageState, and put a screen the app will not build in
   "screensNotBuilt" with the requirement or decision that drops it. `screen_map.py check` (process check 13) fails
   sprint zero while any prototype screen is unmapped (Bharath 14 Dec 2026: reruns 3 and 6 mapped 2 and 1 of 27
   screens, and rerun 6 looked nothing like its prototype). "tokens" is only for a screen the prototype does not have.
   "signIn" signs each storageState in afresh before every screen check (a saved state expires; rerun 6's "signed-in"
   screens were the sign-in page): the stand-in login's steps, one entry per test user the screens use.
   **The shell is the prototype's shell**, built in the foundation before any helper: the app bar (with its search
   where the prototype has one), and each persona's menu from the prototype's window.ROLES menu, every item with its
   own icon and its one-line description; signing in takes the person to the persona's home screen, never back to
   the sign-in card. Before the foundation is committed, `screen_check.py S-0 0 --only <one mapped screen>` passes
   the menu and heading rules (a failure there would repeat in every screen). The `acceptance`, `regression` and `unit` commands pass the runner's "last
   failed" option when `$RERUN_FAILED` is set (pytest `${RERUN_FAILED:+--lf}`, Playwright `${RERUN_FAILED:+--last-failed}`,
   the runner's equivalent; none: the whole kind reruns), and `lastFailedFile` names the runner's list (Playwright
   `<outputDir>/.last-run.json`, pytest `.pytest_cache/v/cache/lastfailed`): sprint_test.py keeps each round's copy,
   because any later run overwrites it; without it a failed kind reruns whole. The `acceptance` command runs one
   sprint's folder, `tests/acceptance/$SPRINT` (full_test.py runs it once per sprint folder; one that ignores
   `$SPRINT` runs once for all). The `acceptance` and `regression` commands pass `$RETIRED_GREP` to the test
   runner as its exclude filter (Playwright `--grep-invert "$RETIRED_GREP"`; pytest, whose `-k` takes no regular expression:
   `PYTHONPATH="$ELIXA_PYTEST${PYTHONPATH:+:$PYTHONPATH}" python -m pytest -p elixa_retired ...`; or the runner's equivalent):
   sprint_test.py and full_test.py set it to the tests Elixa retired, and to a pattern that matches nothing when none
   is.
4. Record the project's facts in **the running memory** (Elixa, 2026-12-07; RESOLVER-DESIGN section 6.4), one
   entry per fact through `codeloom_memory_add` (kind `how-to` or `convention`, subject a short tag, at most 120
   words; never write the memory folder's files, Elixa generates them): what the system is and for whom; the stack and
   versions; where each cross-cutting layer lives (by the class or file name builder.json `layers` gives) and how a
   feature uses it; conventions; how to start the stack and run one test; test users; the critical
   flows; where the prototype is and how it is served; the stack file's `practice` (its test, coverage and static
   analysis commands, its notes, its Context7 topics, and the parts of a migration lane it names under `lanes`,
   read from `SKILL_DIR/../../commands/migrate/lanes/<lane>.md` and copied in as short rules, never the whole lane:
   a lane's checklists are about moving old code, most of it does not apply to new code). Every session reads it
   first (`codeloom_memory_get`: current.md, one line per fact; where it differs from a planning document, it is
   true). Keep it current: when a fact changes, add an entry that `supersedes` the old one; a decision that changes
   what a planning document says is an `override` naming the document and section. Commit.

## /builder build [auto-approve by "<name>"] [po-decides] [full-auto]

The whole plan in one build, the Cowork shape (Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md, approved by
Bharath 14 Dec; it replaced `/builder sprint` and `/builder slice`, whose last version is the skills repo tag
`builder-slice-mode-final`). One mind judges, many hands build: you lay the foundation and judge; the blind tester
writes every acceptance test once; `scripts/build_run.py` runs the helpers, several stories at the same time, in the
planner's dependency order (`docs/deliverables/build-waves.json`, written by the planner's pack_sprints.py), and
merges them one at a time; one full test at the end; one approval. The planner's slices stay the delivery increments
(what a person sees grow); they are no longer where the build stops and starts. `SPRINT` below is `BUILD`: the
build's records live in `.elixa/sprints/BUILD/`, and every step below that names SPRINT uses it. When the planning
folder has no `build-waves.json` (a plan made before 14 Dec), run the planner's
`python3 SKILL_DIR/../planner/scripts/pack_sprints.py` in the planning folder first; it changes no sprint.

0. **Start.** `RUN start builder "<the command as given, e.g. /builder build full-auto>"`. Exit 3 means Elixa waits for an
   answer nobody has given (where the system runs, how it is released, who approves production): say its words and stop,
   build nothing. The same holds for `check quality` and `check tests final`, which change code. `codeloom_get_responses` (source "builder") and apply them. `RUN check "start check"`, then run
   `python3 SKILL_DIR/scripts/process_check.py start SPRINT` (its first check: the skills and this Elixa fit, see
   the planner's `elixa_compat.py`; on a misfit say its words and stop): it reads `codeloom_board_get` sprint SPRINT itself and
   writes `.elixa/sprints/SPRINT/board.json` exactly as Elixa returned it (never write or edit board.json yourself;
   if Elixa cannot be read the check fails). Fix what you can (configuration, the running memory), ask for the rest.
   **A second increment** (the planner added stories to a build that has finished; Bharath 15 Dec 2026): before it
   reads the board, the start check archives the finished build (`scripts/increment.py`): when every story of
   `.elixa/build/state.json` is merged or parked, the build's end check passed and no conductor runs, and
   `build-waves.json` holds stories the state never had, it moves `.elixa/sprints/BUILD` to `.elixa/sprints/BUILD-<n>`
   (committed on its own) and the conductor's files to `.elixa/build/BUILD-<n>/`, and starts a fresh lead journal
   whose first line points at the archive. The earlier stories' tests and `services.json` stay. It refuses, moving
   nothing, while a new story's board row has no slice (its approval could never be recorded): give it one and start
   again. Stories the planner adds while a build is still going are not taken in: they are built after it ends (the
   journal and Elixa say so). Never move these folders yourself.
   **Every row is built from a written design** (5c item 18): the planner's story design
   (`<planning>/docs/deliverables/feature-designs/index.json` "stories"; board refs `design`), and for a complex
   feature (an outside dependency, AI, money, background work, security) also its feature design (refs `docs`).
   The check fails while a ready row has no design: park it with that question, or have the planner make the
   designs and board refs first. Each done row ends with its as-built note (files and tests per criterion,
   departures from the design), which the Stop hook requires. **Questions up front:** every row not ready (an open blocking question), every row with no refs,
   anything unclear: one **ask** notification with all of them. Those rows are parked
   (`codeloom_board_update` status parked, the question as note); the others go ahead. Nothing waits for an answer.
1. **Sprint zero** (the project's first sprint; no platform layer yet). **The customer's standards first** (when
   `<planning>/inputs/standards/checks/run.py` exists; CRM rerun 5, 14 Dec: sprint zero laid the foundation off the
   HFN pack and 13 rows were built on it). Read `resolved.json`, each layer's `constraints.md`, `architecture.md`
   and `DESIGN.md` and the example screen in its `assets/` before generating anything. Where they conflict, **the
   pack wins over the stack file and over the prototype**: its versions, coverage floor, images, package root,
   folder layout, file and migration naming, configuration and environment names, sign-in library and component
   library are the project's, the stack file's defaults only fill what the pack does not say. Install the pack's
   component library from its `assets/` (a `file:` dependency copied inside the build context, so the Docker build
   finds it) and build every screen from its components and tokens, the example screen as the model. The prototype
   is the reference for layout, content and flow only: **never copy the prototype's files or CSS into the app**.
   A pack dependency that does not work with the chosen versions is a parked question, never swapped for another.
   Env files with secrets (`.env.approved`, `.env.test`) are never committed: write `scripts/make-env` that creates
   them from `.env.example` with random values when missing, list them in `.gitignore`, and have `deploy` and
   `sprintTest.start` run it first. Set builder.json `sprintTest.envFile` to the test stack's env file
   (`.env.test`): it is the only file read to tell whether an outside service's key is set (`.env` is the person's,
   not the test stack's). A key `make-env` fills with a stand-in value writes `standin-key`, or the service entry
   names its own in `"standinValues"`: such a value counts as no key. Sprint zero cannot end until `python3 SKILL_DIR/scripts/standards_gate.py
   --code . --planning <planning folder> --committed` passes on the whole code as committed (an empty folder or an
   uncommitted file passes on disk and fails in every helper's copy: CRM rerun 6) (`process_check end` runs it too, every sprint).
   Then judge each rule the gate lists for a person (REVIEW) against the foundation once: built to it, or why it
   does not apply yet, in `.elixa/sprints/SPRINT/standards-review.md`.
   **The stack smoke** (CRM rerun 6: a broken test stack surfaced only at the final full test and cost two of its
   three rounds): write `scripts/stack-smoke`, run against the test stack `sprintTest.start` brought up with the
   real `.env.test`, and set builder.json `"stackSmoke": "scripts/stack-smoke"`. It proves, each in a line or two:
   the API answers its health check; a web page address without a trailing slash opens (redirects keep the port);
   one file uploads to the file store and reads back; one call goes through the AI gateway to the configured
   provider (or the stand-in, if a setting chooses it); every setting `.env.example` names is present in
   `.env.test`. The conductor runs it before any helper starts (exit 6 when it fails). A story that adds a setting
   adds it to `.env.example` in the same commit (`make-env` copies it into the env files).
   Build the walking skeleton and the platform
   layer before any feature: generate the starter from the chosen versions (e.g. Spring Initializr, `npm create`),
   never from memory; tables from `schema.sql`; API types and stubs generated from the OpenAPI files; the frontend
   shell (with a standards pack: from the pack's kit and example screen; without one: from the prototype's code);
   one screen that calls one API that writes one table, end to end; the stack up
   and staying up. **The stand-in login** (Bharath 2026-12-14: "you cannot develop login first; a dummy login,
   finish everything, then integrate the enterprise login"): when a story of the build connects a gate
   (`build-waves.json` `connects`, `outside: true`: an enterprise sign-in), build a local stand-in now: a
   sign-in with test users and roles (named in the running memory), behind the same interface the real provider
   will fill (the pack's auth module's interface when the standards name one). Roles and grants are the app's own and
   are enforced from the first story against it. The outside story, built last, adds the real provider beside the
   stand-in, never in its place (Bharath 2026-12-14: anyone can test without the enterprise credentials): one setting
   picks the sign-in (`auth.mode` = `enterprise` | `standin`, or the pack's name for it), and the story proves one
   real sign-in end to end. The switch has three guards, each with its own test, because a sign-in shortcut that
   reaches production is the worst finding of CRM rerun 5 (result section 5.3): **enterprise is the default**; **the
   app refuses to start with the stand-in under the production profile** (a startup check, not a comment); **the
   stand-in shows it is on** (a banner "Test sign-in: not the enterprise login") and its test users and roles come
   from a seed file, never from code. The acceptance tests sign in through the stand-in, except the outside story's
   one real sign-in check. **The cross-cutting layers** (sign-in and grants, errors, logging, configuration, cache, HTTP
   client, AI gateway, audit, whatever else the architecture lists): the list is the planner's, `layers` in
   `<planning>/architecture-generated/architecture.json`, each needed or not needed with why. (A supplied
   architecture has no such list: write each layer's id, name and needed into builder.json yourself, from that
   document, name it in `layersSource`, and ask the person about any layer it does not decide.) For every needed
   layer build the code, at least one test that exercises it, and the architecture's rule for it as an architecture
   test (ArchUnit, dependency-cruiser or the stack's equivalent, run by `sprintTest.architecture`), e.g. no
   controller calls an outside HTTP client, only the AI gateway calls a model, no feature reads the environment.
   **The AI gateway, when the layers list one, is built from `SKILL_DIR/reference/ai-gateway/`** (Bharath, 14 Dec:
   the CRM November gateway, proven; CRM rerun 6's story-by-story client could reach no provider and broke N2). Read
   its README and the files, then write the project's own gateway in its stack, package root, configuration names
   and standards, keeping every rule in the README's table with its test; never copy the files as they are. The web
   search port (when the design names a search service) goes in the same gateway, its method taking only the fields
   the design allows. The stack smoke then makes one call through it (through the stand-in until the enabler's first
   story wires the real provider).
   **Every outside service, a seam now and the real thing at its place** (Bharath 14 Dec: "any service that blocks the
   app from being accessed goes to the end; any service that enables functionality is done at the appropriate place";
   Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md section 4). `build-waves.json` `services` lists each service
   with its kind, its first story and its wave; you never re-sort them. For each, write a builder.json `services`
   entry `{name, kind, keyEnv: [env names], home: [globs of the seam's folders], markers: [the provider's host, its
   SDK's import: what a second client would contain], status: "seam"}`, and:
   - **an enabler, when builder.json has `"serviceRule": 1`** (Elixa docs/elixa/CONNECTORS-AND-STUBS-DESIGN-2026-12-25.md): its **connector**
     now, whole, and its **stand-in**, made by another session, so that one guess is never on both sides.
     1. Give the entry `"id"`, the service's id in `<planning>/.elixa/architecture.json` `deployment.services` (every service there gets an
        entry), and write the connector from its page, `<planning>/docs/deliverables/service-integration.md`: every call the page
        names (under "Its calls": exactly those methods, fields and types), its sign-in, a time-out, the plain unavailable answer. Its address, key name and time-out are settings in `.env.example`.
        What the page leaves OPEN you choose, and say so in the running memory. Never an `if` for testing: only the address differs.
     2. `python3 SKILL_DIR/scripts/run_session.py stubs SPRINT`. It cannot read the app's code. Then add one container per service to the
        test stack (`build: ./stubs`, `command: ["<id>.json"]`, a port on this computer), the connector's address set to it and its key to
        `standin-key`, and set the entry's `"stub": {"url": "http://localhost:<port>"}`. Never in the production settings or image.
     3. `"stubCheck"`: the connector's own test, every call it can make, against the stand-in; the service calling us back too
        (`POST <url>/_stub/call`). It must fail when an answer is not what the page says.
     4. builder.json `"productionCheck"`: starts the app in its production profile with one service address set to a stand-in, and exits 0
        only when the app refuses to start **for that reason**. The app asks each configured address for `/_stub/health` at start in that
        profile: an answer with `"stub"` stops it; no answer at all does not (an optional service that is down stops only its own feature).
     5. `python3 SKILL_DIR/scripts/service_check.py stubs` passes before the foundation ends. **When the two sides disagree the page decides.**
        The connector is wrong: fix it. The stand-in is wrong: write what the page says against what it does in `.elixa/stub-questions.md` and
        run step 2 again; `stubs/` is closed to you. The page does not say: that is a question for the service's owner
        (`codeloom_notify`), and until the answer comes the stand-in's guess holds.
     A service not reached over HTTP (a file drop, a queue, another team's database): `"stub": {"none": "<why>"}` and that product's own local
     container. An AI service: the stand-in gives fixed answers; how good the real model is stays with `@needs-real-ai`.
   - **an enabler in an older project** (no `serviceRule`): only the seam now: the interface (in the AI gateway when it is an AI or search service), its
     settings in `.env.example` with empty values, and a stand-in for the tests. The stand-in is test-only: with the
     key empty and the production profile, the feature is **off** with a plain unavailable answer (the FD-05
     `503 WEB_SEARCH_UNAVAILABLE` pattern), never a silent stand-in answer. The app starts and every other feature
     works with the key empty, and `sprintTest.start` lets the process environment win over the env files for the
     keys (docker compose `${AI_API_KEY:-}` substitution), so `scripts/service_check.py degraded` can blank them
     without touching `.env`. The story in `wires` connects the real provider (prompts/build-row.md).
   - **a gate**: the stand-in above, and **an early probe**, `scripts/probe-<name>`, outside the app's path: it
     checks the real provider is reachable and accepts our settings (its discovery document answers; the client id
     and redirect address are accepted) and reports in a line. It never blocks: run it once now and say its line in
     the running memory and in Elixa (`codeloom_notify`), so a wrong redirect address is found in hour one, not at
     the gate story. Set the entry's `"probe"` to the command.
   Never type, print or ask for a key: a person puts keys in `.env` by the wave the plan names.
   Record each in builder.json `layers`: `{id, where: [paths], tests: [paths], rules: [{file, name}]}`; a rule
   that cannot be written is `{none: "<why>", decidedBy: "<person>"}`, only after asking. Name each in the running
   memory. **The approved version's deployment** (local Docker): an env file (`.env.approved`) with a second set of
   ports and its own compose project name, and builder.json `deploy` `{command, health, url, timeoutSec}`, e.g.
   `docker compose -p <app>-approved --env-file .env.approved up -d --build`; prove it once with
   `scripts/deploy_local.py SPRINT` before the sprint ends (scripts/deploy_local.py says what it does). `process_check end`
   fails a sprint whose builder.json has no `deploy`, and `process_check start` fails while the last finished sprint's
   approved version is not running. `layer_check.py` (run by `process_check end`) fails the sprint while any layer is
   missing. The rest of
   the compliance section's rules become architecture tests too. Fill in builder.json's commands. **Code quality**
   (5e items 18 and 19): wire coverage and static analysis into the project's own build, as the stack file's
   `practice.wire` says, so the developers who receive the code run the same checks with the same commands; copy
   `practice.quality` into builder.json `quality` (`coverage: [{part, command, report}]`, `static: [{name,
   command}]`, `images` when the app builds images, `mavenCache` when Maven builds it: the volume or folder its
   `~/.m2` is, so the repository scan reads the libraries instead of asking Maven Central, which answers 429),
   adjusted to the folders you made. **One coverage entry for every part that has its own tests**, the frontend as
   much as the backend (the CRM App reported backend coverage only for 17 sprints, 2026-12-04); prove it once with
   `python3 SKILL_DIR/scripts/quality_check.py slice SPRINT` (coverage measured, static analysis clean). It also runs `code_scan.py` (Opengrep
   with the pinned security rules in `SKILL_DIR/opengrep`) over all of the project's own code; nothing has to be wired for it.
2. **Blind tests, every story in one pass, while nothing is built yet.** `CREW = python3 SKILL_DIR/../functional-test/scripts/crew.py`: `CREW start
   write BUILD`, then `CREW wait` again and again while it exits 3. The testers' lead sets the shared ground, one tester per area
   writes at the same time, the lead checks the whole (12 stories or fewer: one tester); all of them blind. It writes `expected.json` and `tests/acceptance/BUILD/` from the requirements without seeing the code.
   In an increment the start check wrote `.elixa/sprints/BUILD/blind-scope.json` (the new stories, and any story with
   no tests file): the tester writes tests only for those; the earlier rows' tests and the existing key flows are
   denied to it and kept as they are (the test guard reverts a commit that changes one). Its "unspecified" criteria go to the
   person in one ask notification. Testing follows the change (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.4): each
   row runs its unit tests (build-row.md step 4), and the sprint test runs this sprint's blind tests, every unit test
   (seconds; they hold the contracts older stories rely on, which the story designs name under "Touches existing
   code") and the **key-flow smoke test**, `tests/acceptance/regression/`: one test per key flow of the design index
   (`docs/deliverables/feature-designs/index.json` `keyFlows`, 3 to 5 journeys), nothing else. Earlier sprints' blind
   tests are not run again: a story that changes existing code keeps what its users rely on, proven by unit tests.
   **A change row** (kind change, `changes` the story it changes, `supersedes` its criteria AC-n) gets **new** blind
   tests for its own criteria, in its own file, like any row. The tests of the criteria it supersedes are **retired
   by Elixa** when the BA approves the change (codeloom_board_get `retired_tests`, kept in board.json): they are never
   edited, deleted or skipped in their files. `sprint_test.py` skips exactly those (RETIRED_GREP) and reports them
   apart ("2 retired, superseded by RQ-120"); `process_check.py end` fails a sprint in which any other acceptance
   test is skipped, disabled or deleted (check 9r). A test that only a change would make right waits for that change:
   ask the person, never switch it off.
   **No full suite at the end of an increment** (LEAN-BUILD-DESIGN section 2.4): every test runs only when a
   person presses "Run every test" in Elixa (`/builder check tests`).
3. **The stories, by the helpers, at the same time.** `RUN check "building the stories"`, then
   `python3 SKILL_DIR/scripts/build_run.py plan` (the build's state from the saved board and the waves), then
   `python3 SKILL_DIR/scripts/build_run.py start` and `build_run.py wait` again each time it says "still running"
   (a tool call times out; the build does not). What it does, so you can judge what it reports: a story starts as
   soon as every story it needs is merged; up to builder.json `helpers` (default 3) stories build at once, each by
   `run_session.py row <KEY> BUILD` in the helper's own git worktree (`.elixa-worktrees/`), with every row guard;
   each finished story is rebased onto main, checked (builder.json `unitTest` and the standards gate) and merged
   one at a time; a merge that changes a contract file, the blind tester's files, or a file a story merged meanwhile
   also changed is judged by a fresh lead session (`run_session.py lead`, prompts/lead-merge.md), which reads the
   lead journal `.elixa/build/lead-journal.md`; the outside stories go last. The journal and
   `.elixa/build/state.json` are the build's memory: after a stop, `build_run.py start` again resumes. In an
   increment `plan` copies every archived story's status as it was (merged stays merged, parked stays parked) and
   queues only the new ones; on a finished build that was never archived it refuses new stories (exit 2: run the
   start check first). `wait` ends with the conductor's own exit (2: it could not start, read
   its line). Exit 5 ("FOUNDATION FAILS") means the
   foundation, as committed, breaks a standard: fix it yourself in the code folder's main (you built it), to the rule's
   meaning, never a placeholder that passes the script without meeting the rule (a breach of `arch-N2`: rebuild the
   AI gateway from `SKILL_DIR/reference/ai-gateway/` as sprint zero does, and move every model call onto it); commit;
   `build_run.py retry <KEY>` for
   each story a helper parked for that cause; then `build_run.py start` again. Exit 6 ("TEST STACK FAILS") means the
   test stack does not start or the stack smoke fails on main: fix it in main (the foundation is yours), commit,
   `start` again. **A retry needs a reason and has a limit:** `build_run.py retry <KEY> --why "<what changed since
   the last try>"` only after you changed something that answers the story's last failure (read its reason and the
   full output it names: the failing tests, never the last line); a conflict or a repeated failure is never retried
   unchanged; a story that has used builder.json `maxTries` (default 4) tries over the build is refused and goes to
   a person. The helper reads the last failure first (`.elixa/build/previous-try.md` in its worktree). Exit 3 means
   a person asked in Elixa to stop: helpers finished their story, nothing new started; skip the full test, save the
   board, send the report and `RUN finish stopped "<stories merged, left>"`. Lines "NEEDS A PERSON <KEY>: <why>"
   are stories flagged twice or with no outcome: in full auto, park each with its why (`codeloom_board_update`); a
   story that needs a parked one was parked by the script. Never build a story by hand around the conductor.
   **What stories leave for each other** (`scripts/handoff.py`, `.elixa/build/handoff.json`): the conductor records which
   version of each planning document the build uses, hands what one story left to the story that must finish it, and
   after the last wave runs one small fix story, one try, for each story with something open. **It never holds the
   build**: nothing is flagged, parked or asked because of it. Never write the file yourself.
   **A target row gets a time budget** (Bharath 2026-12-05; the CRM App's RQ-113 "reach 90% line coverage" took most
   of SL-16's 4h40 and was carried anyway). A row whose "done" is a measured number rather than a behaviour (line
   coverage at least N%, a response time, a bundle size, a score) gets **45 minutes** of work: measure first, work on
   the largest gaps, measure again. When the budget is spent, record what was reached (the number, how it was
   measured) in the row's evidence: done when it meets the target; otherwise parked with the reached number.
   **A test that looks wrong is never yours to fix.** Nobody in a build (you, a row or fix session, a subagent)
   edits `tests/acceptance/`, `expected.json` or `blind.json`: the harness denies the file tools there, and doing it
   with Bash is the same breach. Only the blind tester (`run_session.py blind`, which records its commits in
   blind.json) or a person changes them. A row that fails on a test it thinks is wrong is marked failed with the
   test, the reason and a recommendation (build-row.md step 8), and names it in its record's `questionedTests`
   (build-row.md step 6): **sprint_test.py runs no round (exit 7) while a questioned test is not reviewed**, and
   `run_session.py review SPRINT` adds every unreviewed one to questioned-tests.md and records them as reviewed in
   blind.json (CRM rerun 6, 14 Dec: ten rows questioned tests in prose only and no review ran in the final rounds).
   **In full auto** (Bharath 2026-12-06: "Tester reviews
   its own"), write every such test of the sprint into `.elixa/sprints/SPRINT/questioned-tests.md` (per test the row,
   `path::name`, what it expects, what the requirement or contract says, the failure, your recommendation) and run
   `python3 SKILL_DIR/scripts/run_session.py review SPRINT`: the blind tester judges each against the requirement,
   never the code, and fixes or keeps it (its commit is recorded in blind.json). Then run the next round. A test it
   keeps is a requirement the build must meet: fix the build, or carry the row. No ask. Otherwise, collect every such
   test of the sprint into **one ask
   notification** to the person: per test the row, `path::name`, what it expects, what the requirement or contract
   says, and your recommendation. A person who changes a test (or adopts a commit that did) records it in Elixa's
   Sprints tab, signed in: commit, sprint, rows, why. `process_check.py end` accepts a commit that changed the tests
   only when blind.json or such a record names it; a commit message such as "(person)" or "(blind)" proves nothing
   and is not read.
4. **One full test**, after the last wave and never at the end of a wave, once every story is merged or parked (sprint_test.py refuses with exit 6 and runs no round
   while one is waiting, building, built or flagged: finish the build first): `python3 SKILL_DIR/scripts/sprint_test.py BUILD` (every story's
   blind tests, every unit test, the key flows, the screens; it sends "sprint test, round N" itself). On failures,
   `CREW start fix BUILD`, then `CREW wait` while it exits 3: the lead reads all failures together and names the causes, one
   worker per cause's story fixes it in its own copy, and the fixes are merged one at a time (17 tests once failed by one
   sign-in button). A cause it calls the test setup is yours, before the next round (`../functional-test/SKILL.md` step 4 says what you may change). What only the screens, accessibility, architecture or unit check found is not in it: fix that with
   `run_session.py fix <KEY> BUILD`, by the row it belongs to. Then run the next round. **The next round reruns only what failed** (with RERUN_FAILED=1) and records the rest "passed-earlier";
   when it passes the script exits 5: run it once more for the **confirming full round**, which may be one over the
   limit. No round after a full pass while the code is the same; when a later fix (the code quality check below)
   changed it, the script runs one full round on the new code, which counts for no cycle. The sprint is green only when a full round passed. **At most 3 fix cycles** (Bharath
   26 Dec 2026): the first test, then up to three times fix and test again; the script refuses more, except that confirming round. What still fails after the last round is parked with the round file as evidence
   (`codeloom_board_update` status parked, the failure as note): there is no next sprint to carry it to. A **blocker** (the stack does not start; a security or money rule broken) means the sprint is not
   approvable: say so first.
   **Tests the test stack cannot give** (a criterion that holds only in production mode, or judges a real AI model's
   answer; the blind tester tags its title `@needs-production` or `@needs-real-ai`) are not run: the tag joins
   `$RETIRED_GREP`, and every round and full run lists them as "not run", never a pass or a failure (Bharath
   2026-12-14; CRM rerun 6: 7 of 36 failures were this kind). `@needs-production` is never run. `@needs-real-ai`
   runs once every AI enabler (builder.json `services` entries with `"realAi": true`, else every enabler) has a real
   key for the test stack (`service_check.py`: the process environment or `sprintTest.envFile`, never `.env`; a
   stand-in value is no key): in full and confirming rounds, and in a failed-only round when it failed (Bharath 15 Dec
   2026: with real keys they were still never run). Each round then runs **services** right after start
   (`service_check.py real`, each enabler's real call where its key is set): it fails the round only on "real call
   failed"; a missing key is "not proven", never a failure.
   **An increment's known failures:** a row the archived build left parked (on the board now, and in
   `.elixa/build/BUILD-<n>/state.json`) is not run either: its key joins `$RETIRED_GREP` and the round says "N parked
   in BUILD-<n>, not run". A change row of this build that changes such a story brings its tests back, and so does a fix
   to one of its tests (fix-list.json, `changed`) and `full_test.py --only <KEY>`.
   **Accessibility** runs in every round after the screens (`a11y_check.py`, on the app side of builder.json
   `screens`): every form control and button has a name, and every `<label for>` points at a control (CRM rerun 6:
   the pack's select took no id, and 10 tests failed late). A failure is fixed in the rows like any other; it is off
   only with builder.json `"accessibility": false`, which sprint zero sets when the customer's standards do not ask
   for accessibility.
   **Then code quality:** `RUN check "code quality"`, `python3 SKILL_DIR/scripts/quality_check.py slice SPRINT`.
   Coverage is reported, never a target: do not write tests to raise the number. A static analysis finding is a
   defect: fix it (in the row it belongs to, or here) and run the slice check again; when the fix changed code, the
   sprint test runs again first (one full round on the new code; it counts for no fix cycle). Turning a rule off needs the person's yes, asked once in the
   ask notification, with the rule and why.
   **A finding in `tests/acceptance/` is the blind tester's, never yours:** run
   `python3 SKILL_DIR/scripts/run_session.py tidy SPRINT` (the tester fixes the static-analysis findings in its own
   tests, changes no assertion, and its commit is recorded in blind.json like the blind session's), then the slice
   check again. Never ask a person for it and never edit the tests yourself (Bharath 2026-12-06: "The tester fixes its
   own", after Study Anchors SL-01 stopped on Ruff findings in its blind tests).
5. **End.** `RUN check "end check"`, then run `process_check.py end SPRINT` (it reads the board from Elixa again and
   rewrites board.json; never write it yourself). When the layer check (item 20) fails
   because the architecture lists a layer that builder.json `layers` does not record, and the code already has it
   (the planner remade the architecture after sprint zero; the CRM App, 2026-12-02: ai-gateway, audit, scheduler,
   idempotency, rate-limit), record it as sprint zero does (`where`, `tests`, `rules`, read from the code and its
   tests; name it in the running memory) and run the end check again. A layer the code does not have yet, and that a
   planned row builds, gets `deferred_to` with that row; one nobody plans is a question for the person.
   The quality gate can be deferred the same way (`quality: {deferred_to}`), when a planned row wires it.
   Then the approval, after `RUN check "waiting for the approval"`
   (or `"PO agent approving"` when it decides):
   - Default: one **action** notification, the build's approval request: `source_ref` "BUILD", `done_when`
     `{check: build_approved}` (only this request carries it: a blocker or a question is an ask, or an action
     without it), and three `choices`: {label "Approve the build", reply "Approve the build", recommended when the
     last full-test round and the process check passed}, {label "Send back for fixes", reply "Send back: "},
     {label "Reject", reply "Reject: "}. The body gives the board counts, the full-test result, the process check,
     the end review, carried rows and the screen images. Elixa's Sprints tab shows these choices as its buttons; the
     person's reply starts `/builder respond` (below).
   - `po-decides` or `auto-approve`: only when the process check passed, the last round has no failure and no
     blocker, and nothing was skipped or assumed; record decisions with by_name "PO agent (scripted results)". In
     every other case it goes to the person as above.
   - `full-auto` (Elixa runs the project in full auto, 5e part D; nobody waits to approve): the sprint is never left
     waiting for a result a person would only confirm. When the last round has failures but **no blocker**, and each
     failing row was parked (step 4): record the rows that passed as accepted, each failing row
     as rejected with the note "parked after the full test: <the failure>", and approve the build with
     by_name "PO agent (full auto)". A requirement with a "Not settled" line in `python3 SKILL_DIR/scripts/handoff.py show`
     is recorded as rejected with that line as its note (Elixa records it so even when accepted is sent); the build is
     still approved. The report notification holds what `handoff.py show` prints, except the settled lines. The builder's own exceptions take the safe side instead of waiting: an amendment
     (a known vulnerability accepted, a stack change, a requirement read differently) is not made, the decided
     version or requirement is kept and the row is parked with the question; a manual item is parked.
     **A reversible open question is decided, not parked** (Bharath 2026-12-13): a label, a default value, a layout
     or ordering choice, a message's wording, an empty state: anything a later row can change without migrating data
     or breaking a contract. The PO agent picks the answer the requirement and the prototype point to, builds it, and
     records it in the row's departures and in the report as "decided by the PO agent (reversible): <question> →
     <answer>, because <evidence>". Never decided this way, always parked: anything about money, security, access
     or personal data, a schema or data change, a public API contract, or a choice the standards lock. Each of these
     goes in the report notification, and Elixa's assumptions document lists the parked rows. When the end check
     fails on item 9t (test commits nobody accounts for), run `python3 SKILL_DIR/scripts/run_session.py adopt SPRINT`
     (Bharath 2026-12-13: the blind tester judges them from the requirements instead of a person recording each; the
     no-loosening guard reverts any kept commit that drops an assertion or a test or adds a skip), then the end check
     again. Only what is still unaccounted (no verdict, or a revert that failed) goes to the person as one **action**
     notification naming each commit; full auto builds the next sprints meanwhile. Never record a change yourself.
     The report notification links `.elixa/test-changes.md`: every test change made without a person, for review. A **blocker** (the
     stack does not start; a security or money rule broken), or a process check that fails for any reason other than
     the carried rows, still goes to the person as above: full auto stops there.
     **Screens that differ from the prototype** (Bharath 2026-12-06: "Builder fixes, then carries"): a failing screen
     comparison is a sprint-test failure like any other: fix it in the rounds (the rows whose screens differ, against
     their prototype screen), at most 2 fix rounds for the screens. What still differs after them is **carried**: the
     row is rejected with the note "parked: screen <name> differs from the prototype
     (<diff>)", and the report notification lists each screen with its images. Never an ask, and never a switch of the
     check mode (layout or pixels to tokens) to make it pass, and never a screen moved to "screensNotBuilt" to make it pass:
     a check mode is the planner's (its prototype) to give. The layout check names each difference (fields stacked
     where the prototype puts them side by side, a missing table, search or tabs, the prototype's heading not on the
     page, one icon for every menu item, menu items with no description, codes shown instead of words) and keeps both
     images; fix the screen against its prototype screen, never the check. In a screen entry, "app", "appSteps"
     and "storageState" are only how to reach the screen and may be corrected in a fix round (a record's page is
     its list page plus appSteps that open the first record; a screen behind a committee code gets the steps that
     enter one); "check", the "prototype…" fields and "screensNotBuilt" may not. **An access guard is never removed
     or loosened to make a screen reachable**: reach it the way a person does.
   - Once every row has a decision and none is "changes": **one approval for the build**, recorded on every slice
     of the delivery plan: `codeloom_board_update` with `approve_sprint` <SL-nn> for each, by_name the approver, and
     a note "approved as part of the whole build, full test round N" (a slice record must never look as if a slice
     test ran that did not). Elixa folds each accepted change row into its requirement (its delta) and records it, so
     the board holds one current version. A refusal names the rows still undecided or sent back: those go back to
     the person; never record a decision to get past it. A refusal `needs_a_person` (Elixa, 15 Dec 2026) means this
     session is not one Elixa launched and no person delegated the decision: stop and tell the person to decide in
     Elixa, start the run from Elixa, or set a delegation on How Elixa runs; never retry under another name.
   - Then start the approved version on this computer: `python3 SKILL_DIR/scripts/deploy_local.py SPRINT` from the
     code folder. It runs builder.json `deploy` (its own compose project and ports, beside the test stack, with data
     no test round resets), waits for it to answer and sends `deploy-N` to Elixa (the Sprints tab shows "Approved
     version running" and its address). A failure is reported to the person with its last lines; it does not undo
     the approval.
   - Do not tell the person a scope check is due: the code is compared with the plan once, in the end review
     (`/builder check final`, below), when the whole plan is built (Elixa docs/elixa/PRODUCT-SHAPE-DESIGN-2026-12-06.md
     section 9.4). A full run of every test by hand is "Run every test" (`/builder check tests`).
   - A planning document the build found out of date (the code's copy of an OpenAPI file, the data model or a design
     says more than the planning folder's) is the planner's work, never a sprint's: `carry_over` {for "planner",
     docs: [its paths], …} (prompts/build-row.md step 7), titled after the project's document ("Bring the CRM App's
     API definition up to date with RQ-003"). It is in no sprint and never ready; Elixa shows it under "For the
     next planner run" and the next planner run closes it. Never put such a row in a sprint.
   - A **report** notification closes the sprint. Then `RUN finish done "<two or three sentences: rows done, carried,
     the approval>"`; `RUN finish failed "<why>"` when the sprint ended on a blocker or an error.

## /builder check scope [code <code project id>]

The scope check (Elixa todo 5a item 8, 5c item 25 fix 11): read the **code**, not the agents' reports, and ask of
every built row: does any code actually do this? First done by hand on the CRM App on 2026-11-28 (Elixa
`docs/planner/SCOPE-CHECK-CRM-APP-2026-11-28.md`: the model for the report). Nothing is built or changed in the code.
`SPRINT` = the latest sprint with rows done (`codeloom_board_get`, no sprint).

0. `RUN start builder "/builder check scope …"` as given.
1. **The code project.** Started from the Sprints tab, Elixa has just read the code folder into the linked code
   project (made and linked when there was none) and started its deep analysis; the command names it
   (`code <id>`): write it to builder.json `codeProjectId`. Started by hand, use builder.json `codeProjectId`.
   `codeloom_get_project_intel` on it gives `last_synced_at` (when the code was last read). When there is no code
   project, or the code folder's last commit (`git log -1 --format=%cI`) is newer than `last_synced_at`, the check
   would read old code: send one **ask** notification ("press Check the code against the plan on the Sprints tab"),
   `RUN finish failed "<why>"` and stop.
2. **Wait for the analysis.** Every 60 s, `codeloom_get_project_intel`: wait while `analysis_job.status` is pending
   or running, at most 90 minutes (then say so and go on with what is there, marking it in the report). A job that
   completed before `last_synced_at` is the old code's.
3. **Compare.** The rows: every row of the sprints built so far with status done or failed, without
   `for_planner` rows. Per acceptance criterion, find the code that does it: `codeloom_get_brd` (the recovered
   business rules; its RED gaps are code no rule explains), `codeloom_search_codebase`, `codeloom_get_source_unit`;
   read the file when in doubt and give file and line. Never trust a row's status, decision, evidence or note.
   Verdict per row: **implemented** (every criterion has code), **partly** (name the criterion that has none),
   **missing**, **not checked** (only a running app, a browser or a load test can tell; say which), and separately
   **unplanned**: behaviour the code has that no row asks for (U-1, U-2 …; data kept that nothing asks to keep
   counts here: read the schema and every write path, the BRD alone misses it). Check the decision records
   (`codeloom_get_decision_log`) the rows rest on: code that breaks one is a gap even when the criterion passes.
   **Read the running memory first** (`codeloom_memory_get`): an override there is the agreed truth over the
   document or decision it names. Code that follows the override is not a gap against that document: list it once
   under "Agreed overrides" with the entry (M-n), never among the gaps. Code that breaks the memory is a gap (Study
   Anchors 2026-12-07: scope check 2 reported the Python stack and no sign-in as broken decisions; both are agreed
   overrides, M-2 and M-3).
4. **Write the report** `.elixa/sprints/SPRINT/scope-check-N.md` (N counts the project's scope checks,
   `.elixa/sprints/*/scope-check-*.json`), SEDFP: the verdict first, the table of counts, the gaps worst harm first
   (what the plan says, what the code does, with file and line, why it matters), then how it was done. Commit it.
5. **Report the gaps, carry none** (Bharath 2026-12-06: a check that feeds rows back into the build never ends).
   Each partly or missing row, and each unplanned behaviour that breaks a rule or keeps data, is listed in the
   report with what fixing it would take; no `carry_over`, no new row. The person decides: fix by hand, or stage the
   findings as the next increment in Elixa. Unplanned behaviour that may be wanted is a question in the report.
6. **Send the record**, then the report. Write `.elixa/sprints/SPRINT/scope-check-N.json`: {kind "scope", sprint,
   at, ok (no partly, missing or harmful unplanned), summary (one sentence), report (its path), counts
   {implemented, partly, missing, not_checked, unplanned}, carried: []}, then
   `python3 SKILL_DIR/scripts/elixa_send.py SPRINT scope-check-N`. It shows in the Sprints tab's Checks list. Then one
   **report** notification with the verdict, the counts and the gaps, and `RUN finish done "<the verdict>"`.

## /builder check quality

Once, after the last slice is approved (5e items 20 to 22; Bharath 2026-12-02: the vulnerability and secret scan
"at the end of all slices built"). `RUN start builder "/builder check quality"`, then from the code folder:

1. `python3 SKILL_DIR/scripts/quality_check.py scan` (Trivy in Docker over the repository and every image the app
   builds; build the images first, the project's way). It writes and sends `scan-N`.
2. **Upgrade** each "upgrade" finding (critical or high with a fixed version): the lowest fixed version on the line
   in use, in the file that states it. When it is a stack component, change `<planning>/.elixa/stack.json` too, with
   `"decidedIn": "security scan scan-N: <vulnerability ids>"`. A fix that needs a new major line is a question for
   the person (ask notification), not an upgrade you make. "No fix" findings are recorded, not worked around.
3. **Secrets**: each secret moves to configuration: the code reads it from the environment (`.env` with the stack's
   loader, `application.yaml` with `${NAME}`, `appsettings.json` overridden by an environment variable), a line
   `NAME=` with no value goes in `.env.example`, and `.env` is in `.gitignore`. Never print or log the value. The
   value is still in the git history: say so in the report notification, so the person rotates it.
4. After any change: the full test run (`/builder check tests` steps) and `quality_check.py slice`, then scan again.
   At most 3 scans; what is left goes to the person.
5. `python3 SKILL_DIR/scripts/quality_check.py report` writes `docs/quality-report.md` (coverage by sprint, static
   analysis, the scan, the critical and high findings with no fix, the secrets moved, what Elixa did not verify).
   Commit, then one **report** notification with its verdict line and path, and `RUN finish done "<verdict>"`.

Coverage and the image scan can run longer than a session can hold one command: run steps 1 and the coverage of
`quality_check.py slice` as `quality_check.py start scan|slice`, then `quality_check.py wait` again and again while
it exits 3.

**`/builder check quality report-only`** (Bharath 2026-12-03: "just report and no fixes"): the person wants the
numbers, not changes. `RUN start builder "/builder check quality report-only"`, then `quality_check.py start slice`
and wait (coverage and static analysis as they are now), `quality_check.py start scan` and wait, then
`quality_check.py report report-only` (the report says nothing was upgraded, moved or re-tested). Steps 2 to 4 above
do not run: no upgrade, no secret moved, no code or test changed, no re-scan. Commit only `docs/quality-report.md`,
then one **report** notification: coverage per part, static analysis, the scan's counts by severity, every
critical and high finding with its package and fixed version (or "no fix"), each secret by file and line (never its
value), and the report's path. `RUN finish done "<verdict>"`; a finding never makes a report-only run fail.

## /builder check tests

Every acceptance and regression test against the running app (5c item 25 fix 11), done by hand on 2026-11-28
before this existed. `RUN start builder "/builder check tests"`, then `python3 SKILL_DIR/scripts/full_test.py start`
from the code folder, then `python3 SKILL_DIR/scripts/full_test.py wait` again and again while it exits 3 (still
running). Never run it as one command, in the foreground or the background: a full run takes hours, and a session
cannot hold one command that long (the CRM App, 2026-12-03: killed twice at the tool's limit, no record). It resets the test data (builder.json `refreshData`), checks the stack is up, runs every
sprint's acceptance tests and the regression, writes `.elixa/sprints/<latest sprint>/full-run-N.json` (a project
built without sprints: `.elixa/sprints/CHECK/`, shown in Elixa as the project's own checks) and sends it
to Elixa (the Sprints tab's Checks list). The stack must be up: when the start check fails, start it the project's
way (the running memory) once and run again; never change a test or the code to make it pass. Then one **report**
notification (passed and failed per suite, the failing tests by name from the logs) and `RUN finish done
"<summary>"`, or `RUN finish failed "<summary>"` when it did not pass. A failure found here is a question for the
person in that report, not a carried row: they decide whether it is a regression.

**`/builder check tests final`** (the end of a build, started by Elixa's chain once every sprint is approved;
Elixa docs/elixa/PRODUCT-SHAPE-DESIGN-2026-12-06.md section 9.4): the same run, then **at most 3 fix cycles**, each one fix and run
again (`python3 SKILL_DIR/../functional-test/scripts/functional.py ready --fix` first, then `… next` after each run: it counts the cycles and names what to fix), by the sprint test's rules (fix the code, by the row the failing test belongs to; change a test only
when it is out of date, with the reason, and a person's record as a sprint requires; **in full auto** a test that
looks wrong goes to the blind tester instead, as in a sprint: write it into the latest sprint's
`questioned-tests.md` and run `run_session.py review <that sprint>`, then the next round; Bharath 2026-12-06:
"Tester reviews its own", applied to the full test after Study Anchors' final run stopped on SL-04's `edit_verse`
helper as "a test change needs a person"). When `next` says stop: what still
fails is recorded, not chased; the end review lists it. Each round is its own `full-run-N`. Then one **report**
notification (passed and failed per round, what is left) and `RUN finish done "<summary>"`.

## /builder check final [code <code project id>]

The end review: the last step of a build, once (Elixa docs/elixa/PRODUCT-SHAPE-DESIGN-2026-12-06.md section 9.4).
It **measures and reports; it changes no code, no test, no row** (Bharath 2026-12-06: "else the process will go on
for ever"). The person decides afterwards: fix by hand, or stage the findings as the next increment in Elixa.
`SPRINT` = the latest sprint with rows done (`codeloom_board_get`, no sprint), or `CHECK` when there is none.
**Always review afresh when launched**: never re-send an earlier final record because no commit came since it. A
launch is a person's request, and Elixa's reading of the code (Sync, the analysis) changes without a commit (Bharath
2026-12-06: a re-run asked for after a Sync was skipped as "the code hasn't changed").

0. `RUN start builder "/builder check final …"` as given.
1. **The code is read.** Elixa has just read the code folder into its Companion project (an ordinary code project
   with this folder as its local source) and started its deep analysis; the command names it (`code <id>`): write
   it to builder.json `codeProjectId`. Wait for the analysis as the scope check does (step 2 there, at most 90
   minutes, then go on and say so).
2. **Full-test bugs still open:** the newest `full-run-N` of this project (`.elixa/sprints/*/full-run-*.json`):
   each failing test by suite and name, with its log line. Run nothing.
3. **Code compare:** the scope check's steps 3 (compare) over every built row: verdicts implemented, partly,
   missing, not checked, and unplanned behaviour. Write no row.
4. **Code against the requirements, and gaps:** every requirement of the project, not only the built rows: every
   board row (`codeloom_board_get`, no sprint: rows in no sprint, parked rows, rows not started), the planning
   folder's requirement register (`docs/requirements/register.json`) and its non-functional requirements, and for a
   rewrite the carried criteria (`inputs/companion/brd.md`, BRD-XX-n/AC-m). Per requirement: implemented, partly,
   missing, not checked, with file and line. Code compare asks "did we build what we said we built?"; this asks "did
   we build what was asked?". List each gap with what it would take. A requirement the running memory overrides is
   judged against the override (name the entry), as in the scope check's step 3.
5. **Vulnerabilities and coverage, report only:** `quality_check.py start slice` and wait, `quality_check.py start
   scan` and wait, then `quality_check.py report report-only` (as `/builder check quality report-only`): no upgrade,
   no secret moved.
5b. **The customer's standards, report only:** `python3 SKILL_DIR/scripts/standards_gate.py --code . --planning
   <planning folder> --report --json .elixa/sprints/<SPRINT>/standards-final.json` (no pack: skip and say so). Every
   breach with its rule, file and line; every check ERROR; the rules judged by a person, listed as REVIEW.
5c. **Open defects, one list by type** (Bharath 15 Dec 2026: the people who finish the work by hand need the open
   defects by kind, not by which check found them). Gather every open problem from steps 2 to 5b, from the board's
   parked and failed rows (their notes), and from the newest round's screen check (`round-N-screens.log`, every FAIL
   with its `screens/` image pair). **Judge each failing test before listing it** (read the test, its criterion and
   the app's answer or screenshot): is the app wrong, or the test? Say which and why, in one line; change nothing.
   Give each defect exactly one type:
   - **UI**: a screen that differs from its prototype screen (name both images);
   - **Requirement**: a criterion the app does not meet, the test being right;
   - **NFR**: a non-functional requirement not met, a vulnerability, or a standards breach;
   - **Test**: a test that is wrong, contradicts another criterion's test, or expects an exact answer from a live
     AI or outside service;
   - **Data**: the data model, seed data, a migration or a stored value;
   - **Environment**: keys, outside services, ports, configuration or deployment.
   **Accepted, not defects** are listed apart: a live AI or outside-service answer that varies while its shape is
   right (Bharath 15 Dec 2026: "AI result will not be deterministic, that is fine"), and anything the running memory
   or a person's decision accepts (name it). One defect found by two checks is listed once.
5d. **The three reports:** `python3 SKILL_DIR/../reports/scripts/reports.py --pdf` writes the functional test report, the
   code coverage report and the vulnerability report into `docs/reports/`, and their counts into
   `docs/reports/reports.json`. **Every number of tests, requirements, coverage or weaknesses in your report and in the
   record is copied from that file**, never counted by you (15 Dec 2026: an end review wrote 34 where the log holds 17).
6. **One report,** `docs/final-report.md`, SEDFP: the verdict first (one line per section), then **Open defects**
   (step 5c: a count per type, then one numbered table: number, type, what, where (file and line, or screen),
   evidence (test and log line, image pair, response), app or test at fault and why, what fixing it would take;
   then the accepted list), then the six sections in this order: Full-test bugs still open, Code compared with the
   plan, Code against the requirements and gaps, Standards, Vulnerabilities, Code coverage. Each finding: what, where
   (file and line), why it matters, what fixing it would take. Then how it was done. Commit only the report,
   `docs/quality-report.md` and `docs/reports/`.
7. **Send the record:** `.elixa/sprints/SPRINT/final-N.json` (N counts the project's end reviews): {kind "final",
   sprint, at, ok (every section ok), summary (one sentence), report "docs/final-report.md", sections: {tests,
   compare, requirements, vulnerabilities, coverage: each {ok, summary (one sentence, in words a customer knows: a story that was built and still
   fails a check is "built, not passing", never "parked" or "failed on the board"), counts (compare: implemented, partly, missing, over every built row)}}, defects: {counts:
   {ui, requirement, nfr, test, data, environment, accepted}, items: [{n, type, what, where, evidence, fault, fix}]},
   report_md (the
   report's full text)}, then `python3 SKILL_DIR/scripts/elixa_send.py SPRINT final-N`. The send refuses a record without the `defects` list, with counts matching its items, or a
   report without its Open defects section ("final-N not sent: …"): add what it names and send again. The Sprints tab shows it whole,
   with "Make the next increment from these findings".
8. One **report** notification: the verdict line per section and the report's path, and `RUN finish done
   "<verdict>"`. A finding never makes the end review fail.

## /builder memory tidy

The running memory past its consolidation mark (more than 120 active entries; Elixa's chain starts this after an
approved sprint, and never under the mark). `RUN start builder "/builder memory tidy"`. Read it whole
(`codeloom_memory_get`, then the entries it names). Then one `codeloom_memory_consolidate` call:

- **merge** entries on one subject that say parts of one fact (`merges: [{replaces: [...], kind, subject, now_true,
  overrides, why}]`, two or more each); an override stays an override and names every document the merged entries
  overrode (Elixa refuses a merge that loses one);
- **retire** entries that no longer matter, with the reason: a pitfall fixed for good, a how-to for a tool no longer
  used, a fact the code no longer has (check the code before retiring one).

Keep what a session needs to build the next sprint; nothing is lost (retired entries stay in the archive). Under 100
lines is the aim, not a rule. `RUN finish done "<n> merged, <n> retired, <lines> lines"`.

## /builder intake <S-n>

The start of an increment (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.5): people enhanced Elixa's last
increment by hand and merged its pull request; before sprint S-n is built on their version, learn what they changed,
from the code itself. Elixa's chain starts this; Elixa has already, before you began: checked out `elixa/<S-n>` from
the merged base, written `.elixa/intake/<S-n>.json` (the people's `commits`, and `diff`: the files they changed,
documents, whitespace and comment-only edits left out, mapped to stories through the as-built records: `stories`
{story: [files]} and `unmapped` [files no story names]), and read the code into its Companion project (no deep
analysis). With no commits in it, nobody edited: `RUN finish done "no human changes"` and stop. Otherwise
`RUN start builder "/builder intake <S-n>"`. Nothing here depends on commit messages, nothing is called a bug, and
their code is never rewritten: it is the base you build on.

1. **Each touched story** (`diff.stories`): read the story (`codeloom_builder_story_pack` story <key>) and the diff of
   its files (`git diff <tip> HEAD -- <files>`, `tip` from the intake file: Elixa's handed-back commit). Write what the story does **now**, as WHEN/THEN criteria: the requirement where
   the code still does it, the code's behaviour where people changed it. Then one **change row** into S-n:
   `codeloom_board_update` {carry_over: {title "Changed by people: <what changed>", story, acceptance: the full new
   criteria, slice_id S-n, found_by "intake", changes_key: the story, supersedes: every criterion of the story
   ("AC-1" ... "AC-n"), delta {op "changed", acceptance: the same full list}, why: "people changed <files> in
   <shas>", evidence: [{kind "commit", ref: <sha>, note: <subject>}]}}. Elixa retires the old criteria's blind tests
   at once; the blind tester writes new ones from the new criteria in S-n, and the row's build writes its as-built
   note (the code is mostly there already). A story whose diff only moved or renamed code, with its behaviour the
   same, needs no row: say so in the report.
2. **Code no story covers** (`diff.unmapped`, code files only): group it by what it does, and for each group one
   **derived story** into S-n: carry_over {title "Derived from code: <what it does>", story, acceptance: WHEN/THEN of
   what the code does, slice_id S-n, found_by "intake", delta {op "added"}, why "added by people in <shas>; no story
   named it", evidence [{kind "commit", ref, note}]}. It gets blind tests and an as-built note like any row.
3. **Memory:** a new fact the next sessions need (a module moved, a new command, a convention they set):
   `codeloom_memory_add` {kind how-to | convention | override, now_true, why: the commit, source: the sha, by
   "builder"}; a convention their code breaks: a `pitfall` entry, never a refactor.
4. **Commit once:** `git add .elixa/intake && git commit -m "<S-n>: intake of people's changes"`.
5. **The key-flow smoke test:** `python3 SKILL_DIR/scripts/smoke.py <S-n>` (the stack up, then the key flows of
   `tests/acceptance/regression/`). Do not fix anything. When it fails, Elixa holds the sprint and asks the people
   (Fixed, or Changed on purpose): say it in the report; never ask them yourself.
6. One **report** notification (commits read, stories changed with their change rows, derived stories, entries
   added, the smoke result) and `RUN finish done "<n> commits, <n> changed stories, <n> derived, smoke <pass|fail>"`.

## /builder status

`codeloom_board_get` (no sprint): rows by status, decisions, carried rows; the latest round and process check of
the current sprint from `.elixa/sprints/`.

## /builder respond <notification id>

Started by Elixa when a person replies. `RUN start builder "/builder respond <id>"` first and `RUN finish …` last;
rows it builds get `RUN check` first, as in a sprint. `codeloom_get_responses` (`project_id`, `notification_id`); do what it asks
(answer → un-park the row and build it; an approval → record the decisions); then `codeloom_mark_responses_applied`
and a short report notification.
**The answer to the whole build's approval request** (`done_when` build_approved; the reply starts with one of the
three choices, then the person's own words):
- **"Approve the build"**: record every finished row: done → accepted, failed or parked → rejected with the note
  "not passing at approval: <its failure or reason>", by_name the person; then the one approval on every slice as in
  the build's approval step ("approved as part of the whole build, full test round N"). Their words, if any, go in
  the approval note. Elixa closes the request when every slice is approved.
- **"Send back: <what>"**: the build is not approved. Their words name what to fix, for the whole build or for named
  rows: record "changes" with their words on each named row (none named: on the rows the words are about, else ask
  which, as one ask), fix them with the full test (at most 3 fix cycles), then send a new approval request.
- **"Reject: <why>"**: the build is not approved and nothing is fixed: record every undecided row as rejected with
  their words, approve nothing, and report. What comes next is the person's (a new increment, a planner run).
**The answer to a failed key-flow smoke at an increment's start** (Elixa asked "A key flow fails on the merged code:
<S-n> waits for you"):
- **Fixed:** `git fetch origin <base>` and `git rebase origin/<base>` (the branch holds only the intake commit), run
  `python3 SKILL_DIR/scripts/smoke.py <S-n>` again and report its result. Still failing: say so; Elixa keeps holding
  and the person can answer again.
- **Changed on purpose** (their words say how the flow goes now): add the failing key-flow tests' names (from the
  smoke file's logs) to `.elixa/smoke-stale.json` (a JSON list; the smoke skips them until rewritten), write
  `"answer": {"kind": "changed", "by": <who replied>, "words": <their reply>, "at": <now>}` into
  `.elixa/intake/<S-n>-smoke.json`, and carry one row into S-n: carry_over {title "Key flow changed by people:
  <flow>", story, acceptance: WHEN/THEN of the flow as their words say it goes now, slice_id S-n, found_by "intake",
  delta {op "added"}, why: their reply}. The blind tester rewrites that flow's smoke test from it; then remove its
  names from smoke-stale.json in the same sprint. Commit `.elixa/` with "<S-n>: key flow changed by people".
