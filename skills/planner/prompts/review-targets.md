# What each review checks

For EVERY target: the output starts with an "Inputs used" line matching {{RUNS}}/<date>/inputs.json, and where a supplied input is in effect the output follows it, not the default (spot-check 3 places).

For EVERY target made by a team member (2026-11-17, docs/planner/TEAM-AND-PERSONAS-DESIGN.md in Elixa): the document's first line is "Written by: <role> (team v<n>) · Reviewed by: <roles>"; the work follows its owner's JD in docs/planning/team.md (its approach, what it always checks, what it never does); nothing in it goes beyond docs/planning/scope.md (in, out, the client's way) — content the scope does not support is a **major** issue "beyond the scope", unless it is raised as a question; a mechanism written as a user's requirement, or a user story no user would say in those words, is a **major** issue.

## prototype
Files: prototype/screens/*.js, prototype/app.js, prototype/styles.css, prototype/BUILD-GUIDE.md, prototype/FIGMA-OPEN-QUESTIONS.md, prototype/tools/audit-links.mjs.
Checks:
1. `for f in prototype/app.js prototype/screens/*.js; do node --check "$f"; done`: all pass.
2. `node prototype/tools/audit-links.mjs`: 0 missing. Every OVERRIDE has a reason, and every redirected link carries a data-closure marker.
3. For every screen changed this run (the latest tools/pipeline/snapshots/*/figma-diff.md, if there is one): each listed text, visibility and link change is present on screen. Render the changed routes with headless Chrome (command in BUILD-GUIDE.md) and Read them: no clipped or overlapping text, no empty screen.
4. Money: one consistent story across cart, checkout, simulator, export and reports (see "Prototype decisions" in FIGMA-OPEN-QUESTIONS.md). Recompute every total shown on a money screen.
5. Closure decisions intact: every data-closure from earlier runs is still present, or its removal is explained in FIGMA-OPEN-QUESTIONS.md. Every conflict with a new design is listed under "Conflicts after refresh".
6. No figma.com URLs and no broken asset paths: grep for figma.com, and check that every assets/ path exists.

## analysis:scope-read
Files: docs/planning/scope.md, scope.json.
Checks:
1. The md and the json agree. Every entry quotes a sentence, and the sentence is really in the cited place (sample 10).
2. `out` holds ONLY what a document explicitly excludes (quote checked); nothing the documents merely do not mention.
3. A whole document stated as in scope is listed by its parts; no part of it is missing (compare its headings).
4. Design notes (how to build a part) are kept apart and add or remove no scope. Conflicts between documents are listed,
   not silently resolved.

## analysis:user-personas
Files: docs/planning/user-personas.md, user-personas.json.
Checks:
1. Every role, team and calling system the documents name as a user has a persona; no persona is outside the scope.
2. Every line has a source or is marked assumed (sample 10 sources: they say what the line claims).
3. Each journey is complete end to end; a step no document gives is marked "(missing in the documents)", never filled
   in silently.

## analysis:<name>
<name> is one of: prototype-stories, nfr-persona-check, heuristic-review, data-model-review, excel-stories, req-coverage, architecture-review, process-flows. Files: the matching docs/analysis/*.md and .json, plus its build script if there is one.
Checks:
1. The md and the json agree: the same ids and the same counts. For the story documents this is a script, not your judgement: run `python3 {{SCRIPTS}}/md_json_agree.py --stories {{ROOT}}` and report each pair it says disagrees (`only_in_md`, `only_in_json`, `duplicates`) as an issue; fix it in the build script or the json, never by hand in one file only (a story added to the md alone never reaches the register or the board). For the other documents compare the ids yourself. Re-run the build script if there is one, and check that the outputs don't change (compare the files' sha256 before and after the run).
2. Stable ids: compare with the previous version: the copy in {{RUNS}}/{{DATE}}/before/ (made by the Prepare stage; if the repo uses git, `git show HEAD:<file>` works too). If no previous copy exists, say so and skip this check. No id was renumbered or deleted; resolved items are marked resolved; new ids continue the series. There is a "Changes since the last run" list.
3. Evidence: sample at least 10 items (more if the file has over 50), and check that each cited source says what the item claims: open the route, cell, section or id.
4. Coverage: excel-stories covers every Excel row; req-coverage judges every RS story and checks a negative criterion for each permission story; architecture-review covers every RS story with an architecture need, every data-model conflict and every prototype capability; nfr-persona-check covers every non-functional area and every persona × capability the stories touch, and each gap has evidence, a proposed story and a question; prototype-stories covers every route; process-flows has one flow (or "No process described" with its question) per Feature of requirements-documents.json, every drawn step has a source_ref whose section says it (sample 10: a step the cited text does not describe is a **blocker** "invented-step:<flow>"), every decision has every branch the text gives, no flow has more than about 15 boxes without a split question, every step maps to stories or is listed as a missing story, and every story of the Feature sits at a step or is listed; heuristic-review covers every changed screen and re-checks every open finding; data-model-review covers every changed screen and changed model section.
5. Non-functional and persona areas are present where the document type requires them (_shared.md).
6. SEDFP writing: plain words, terms explained once, reasoning shown, no padding.

## trace
Files: docs/analysis/traceability-and-gaps.md, docs/analysis/traceability-matrix.xlsx, docs/analysis/build_traceability.py, docs/requirements/register.json, docs/requirements/{{PROJECT_NAME}}_Requirements_Register.xlsx, {{SCRIPTS}}/build_register.py.
Checks:
1. Re-run `python3 docs/analysis/build_traceability.py` and `cd {{ROOT}} && python3 {{SCRIPTS}}/build_register.py <date>`: both succeed, and the self-checks pass.
2. `python3 {{SCRIPTS}}/md_json_agree.py --stories {{ROOT}}` says ok (the register is built from the json, so a story only in the md is missing from the board). Every XR/NR/PS id is in the register exactly once; every PR id is mapped or listed as prototype-only, never both.
3. The counts agree everywhere: the md section 2 tables, the xlsx Summary sheet, register.json counts and the register "Read me" sheet.
4. Sample 10 mappings (XR/NR/PS → PR + coverage): does the prototype really show it at that level? Sample 5 model-support values against the data model.
5. Every conflict (K-) and client question (CQ-/NQ-) cites story ids that exist.
6. The coverage of a story changed this run is explained in its gap note.

## report:<persona>
<persona> is one of: architect, ba, designer, data-modeler. Files: docs/reports/<persona>/ (one stable folder per role; a report is made on demand and replaces the last one).
Checks:
1. Every number in the report matches its source (register.json, traceability-and-gaps.md, heuristic-review.md, data-model-vs-prototype.md, figma-diff.md). Recompute each one.
2. Every claim cites an id or a route that exists, and says what the source says.
3. The sections required by the persona's prompt ({{PROMPTS}}/report-<persona>.md) are all present. "Changes since the last run" is correct.
4. The designer report: the HTML opens, every screenshot file exists and shows the screen it's captioned with, and there are no external scripts. The data-modeler report: the xlsx opens and its sheets match the md sections. The architect report: the .drawio is well-formed XML and every edge's source and target exist.
5. SEDFP writing, for this persona as reader: could they act on it without having been in the room?

## requirements
Files: docs/requirements/stories.json, stories.md, build_stories.py.
Checks:
1. Re-run build_stories.py: same output. The story count equals the source's issue or row count (open the source and count it yourself).
2. Sample 10 stories against the source: same title, text, acceptance criteria and priority. Nothing invented: missing acceptance criteria stay missing, with the note.
3. Ids stable against the baseline copy; stories removed from the source are marked, not deleted.
4. The "Quality of the stories" section lists every story with no acceptance criteria, persona or priority (recount them).

## validation
Files: docs/analysis/requirements-validation.md, .json, build_requirements_validation.py.
Checks:
1. Every XR/NR item appears exactly once with Covered/Partly/Missing; every RS story is either traced to an XR/NR or classified.
2. Sample 10 "Covered" verdicts: does the story really carry every case and value of the Excel cell? Sample every "Missing" Must: is it really missing (search the stories)?
3. Conflicts quote both texts with their sources. Priority drift is complete (recompute it).

## Extra checks when supplied inputs are in effect
- analysis:data-model-review: findings cite the SUPPLIED model's entities, not the default's; the "Supplied model vs our default model" section exists; every constraint that touches the model (e.g. a single database) has a "Constraint change" finding with its cost and mitigation, and no finding still assumes what the constraint rules out.
- analysis:architecture-review and report:architect: every constraint AC-… appears in the Constraints table of architecture.md with how it is honoured; for a SUPPLIED architecture, the "Architecture compliance" section judges every binding constraint against the document itself (check 9 of architecture-generated, applied to the supplied document), and a wrong Compliant is a blocker `compliance-<id>`; nothing in architecture.md or its .drawio contradicts a constraint (e.g. with "no Istio", grep both for Istio); every quality a constraint costs has a recovery; architecture.md has every section of the default structure; the .drawio is well-formed and its edges point to existing cells.

## deliverable:<id>
<id> is one of: nfr-baseline, api-contracts, architecture-deck, feature-designs, the generated ones a person can still review on request with /planner review (delivery-plan, demo-script: no review loop in a run since 2026-12-08), and the retired ones an older plan may still name (design-spec, acceptance-tests, test-strategy, threat-model, risks, architecture-overview). Files: those named in the deliverable's prompt ({{PROMPTS}}/<prompt>.md).
Checks:
1. Every section the prompt requires is present, with stable ids (compare with the baseline copy in {{RUNS}}/<runId>/before/).
2. Sample 10 items: each cites a story, finding, model section, route or constraint that exists, and says what that source says.
3. Type-specific: architecture-deck: the JSON parses, 5 to 10 slides, every slide but the title names sources that exist and says only what they say (sample 3 claims), the diagram's nodes are parts or components of architecture.json; a slide that designs something new is a **blocker**. api-contracts: every YAML parses and every $ref resolves; the examples use real values, except a token, secret, password or key field, whose example must say it is not real (it contains `example`): a realistic one is a **major** "example-secret:<operation>". acceptance-tests: every story has at least one case and one negative case, and the money expectations are recomputed; the cases follow the levels and priorities of docs/deliverables/test-strategy.md when it exists. test-strategy: every chapter of the prompt is present; every activity has exactly one owner (Elixa delivers, Elixa assists, Customer team); every "Elixa delivers" line names an artifact that Elixa really makes (a file, a suite or a report the planner, the builder or /test produces) and one that names none is a **blocker** "strategy-claim:<activity>"; any claim that Elixa does load, stress, endurance or penetration testing is a **blocker** "strategy-claim:performance"; every NFR baseline area appears under non-functional testing with its owner. threat-model: every flow and trust boundary is covered. demo-script: every route exists. risks: no RK id from the previous register is missing or changed in meaning (a closed one is kept, with why); every decision the register says is needed is proposed to Elixa (an ADR id is listed), never written as a file. delivery-plan: every register story is in exactly one sprint, read from the sprint's `- **Stories:**` line (scripts/plan_check.py proves it; see prompts/delivery-plan.md); the `## Sprints` section is the output of `python3 {{SCRIPTS}}/pack_sprints.py` on docs/deliverables/story-order.json (run it into a scratch copy and compare: a hand-edited or stale section is a **blocker** "sprints-by-hand", the fix is to run the script); a `needs` entry in the order that is no real dependency (the story neither reads, calls nor shows what the other makes) is a **major**. A story that connects an outside service the team does not run (an enterprise sign-in such as HFNAuth, Keycloak or Okta, a payment provider, a customer system) not marked `"outside": true` in story-order.json, or a story whose `needs` or `why` puts such a sign-in first, is a **major** "outside-not-marked:<story>": the app is built against a stand-in login from the foundation and the real one is connected last (Bharath, 14 Dec); the fix is to mark it outside, drop the needs on it, and run `pack_sprints.py` again (it then also writes the `## Build waves` section and docs/deliverables/build-waves.json). nfr-baseline: every NFR area has a measurable criterion, its source (supplied or assumed, with the rationale), verification and options. feature-designs: run `python3 {{SCRIPTS}}/design_check.py` from the project root: every FAIL line is a **blocker** (key "design-check:<story or design id>"): a story with no design or a missing part of its tier, no key-flow list, a cited ADR, NFR (or RK, TM) id that does not exist, a part, operation, table or layer that does not exist, a design resting on a superseded or rejected ADR, or an accepted ADR that binds the story and is not cited; a WARN is a **major** unless the document's author explained it. Then, for 5 stories (every story of a complex feature among them first), run `python3 {{SCRIPTS}}/design_check.py --brief <story>` and read its design against the decision text it prints: a design that does what an accepted decision rules out, or leaves out what it requires (for example search without the vectors an ADR decides), is a **blocker** "design-contradicts:<story>:<ADR>"; a design that invents a part, an operation or a rule no document holds is a blocker. Feature designs: every story of a complex kind (an outside dependency, AI, money, background work, security; prompts/feature-design.md) is in a design or named in index.json "notComplex" with why; index.json parses and every file exists; each design has every section the prompt requires, and its call order uses only operations in docs/deliverables/api/ and layers in the architecture's section 13; a design a developer could not build from without asking is a blocker (the implementation-readiness lens). A story that changes existing code whose "Touches existing code" says none, or names a user without what it relies on, is a **major** "touches:<story>" (search the code for its names to check). The key flows (index.json `keyFlows`) are journeys a person walks across features, 3 to 5, each with its stories and steps; a key flow that is one feature's flow is a **major**. architecture-overview: run `python3 {{SCRIPTS}}/overview_check.py` from the project root: every FAIL line is a **blocker** (key "overview-check:<the id or slide>"): a requirement group (an epic, an NFR area) without its slide or one of its five parts, a requirement cited nowhere, or a cited ADR, RK, TM, NFR, EP, SL, B, story or flow id that does not exist; a WARN is a **major** unless the document's author explained it. Then run `python3 {{SCRIPTS}}/overview_deck.py --out <your scratch folder>/deck.html` and compare it with docs/deliverables/architecture-overview.html (`cmp`): a difference means the deck was edited by hand or not made again after a change (blocker; the fix is to run the script). Sample 5 group slides: each claim (a number, a mitigation, a build step) says what its cited document says; nothing on a slide is new design.
4. Follows the inputs in effect (inputs.json), and nothing contradicts a constraint.
5. SEDFP: could the reader act on it without having been in the room?

## planner
Files: {{RUNS}}/<runId>/inputs.json, plan.json, plan.md.
Checks: every catalog input type and deliverable is decided; every "blocked" names real missing inputs (check they really are missing); every "reuse" really has outputs and unchanged dependencies; `after` only references deliverables in the plan; there is no cycle; plan.md matches plan.json.

## prototype-generated
Files: prototype-generated/ (PERSONAS.md, SCENARIOS.md, DESIGN-BRIEF.md, TRACE.md, directions/, index.html, app.js,
styles.css, screens/*.js). A prototype made before 2026-12-09 has JOURNEYS.md and no DESIGN-BRIEF.md: run checks 1 to 6
only and report "made before the design-first method" as a major issue.
Checks, the experience first (Elixa docs/elixa/PROTOTYPE-DESIGN-2026-12-09.md):
A. **Blind walk: not yours.** A separate walker does it with only the personas, the scenarios and the prototype's own
   files (prompts/blind-walk.md, run by the review loop). Do not walk the scenarios and do not re-run the
   generator's walk; its issues arrive beside yours, keyed "blind-walk:".
B. **Personas and scenarios are people, not roles.** Each person persona has situation, how often, skill, a good
   session, what makes them give up and a primary screen; each scenario starts from a reason and ends at "done
   when", without the stories' wording. A persona that is only a role and its permissions, or a "scenario" that is
   an error case, is major.
C. **The design brief holds.** The core activity is one sentence and every kind of content goes through it the same
   way (open two different kinds side by side: a kind treated more thinly with no written reason is major); each
   primary screen names its pattern from docs/patterns/ui-patterns.md (in this skill's folder, beside prompts/), and the rendered screen follows that
   pattern's conventions or the brief says why not (a primary screen that is a form or a list of rows with buttons
   where its pattern says otherwise is major); the person's model is followed on screen, not the data model's (two
   sources shown where the person sees one thing is major).
D. **Real content.** When the brief points at real data, screens/content.js is made by tools/build_content.* from it
   and includes the worst cases (run the script; picture the longest item on the primary screen at 1440 and at 390
   pixels with `python3 scripts/proto_walk.py shot` from this skill's folder: text cut off, overlapping or unreadable
   is major; a FAIL line or a blank picture is a blocker). One-line placeholders for long content are major.
E. **Directions.** directions/ holds two or three real alternatives of the main primary screen (not colour changes),
   and the brief says which was chosen and why.
F. **Stories translated, not transcribed.** Pick five stories at random: none of their wording appears as a layout
   (a "pick X then Y" story as two dropdowns and a button), unless the brief gives a reason.
Then the coverage checks:
1. node --check every script; every route is reachable from the start screen; no link to a missing route.
2. TRACE.md: every Must story maps to at least one route that shows its acceptance criteria (a scenario route or a state). Open 10 at random and check on the rendered screen (headless Chrome).
3. Permissions: the View-as switch exists; for each persona, at least one refused or read-only state is shown where the stories or the persona check say they must not act.
4. The NFR criteria screen exists, is reachable from every page, lists every NFR in docs/deliverables/nfr-baseline.json with a supplied/assumed badge and options, and opens with the "None were supplied" note when there were none.
5. Money and data: recompute every figure; it all agrees across screens.
6. Accessibility basics: text contrast at least 4.5:1, visible focus, labelled inputs.

## architecture-generated
Files: architecture-generated/ (ARCHITECTURE.md, TRACE.md, architecture.json).
Checks:
1. The answers: every answered question in .elixa/architecture.json is respected (the pattern B1 above all: modules of
   one application, or services, as answered). A design against a binding answer is a blocker; a mandatory answer on
   its default, or assumed, not named in the assumptions list is a major. A platform or cloud product chosen where the
   answer is `open` (nobody has said) is a blocker; "not decided yet" there is right, never a finding. An optional default is never a finding: it is listed
   once, in the "Defaults in use" appendix (_shared.md "Architecture answers"). Nothing is copied from another project's architecture.
2. Sources: pick 10 statements at random (a force, a part's job, a component, a decision); each cites a story, a
   document section, an answer or the data model, and that source really says it.
3. TRACE.md: every Must story appears; open 8 at random and check the named parts and patterns can deliver its
   criteria.
4. The parts: each owns tables that exist in the data model in effect (or none, said); no table owned twice; the
   split is argued (why not fewer, why not more).
5. Patterns only (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3): each technical pattern's sequence
   diagram matches its steps in words and names parts and layers, never a feature; a section that describes one
   feature's flow (a line a new feature would have to add) is a **major** "feature-in-architecture" (the fix: move
   it to the feature designs). The security pattern says where the permission rules are enforced, the trust
   boundaries, the secrets and customer separation; the NFR baseline has its part and measure per criterion; the
   test strategy and at most five main risks are present.
6. Every component has its purpose, the alternative rejected and its behaviour when down; none the answers or
   stories do not need.
7. Mermaid blocks are valid (one diagram type per block, balanced, at most about 15 boxes).
8. SEDFP: an architect who was not in the room can approve or reject it from ARCHITECTURE.md alone.
9. **Architecture compliance, checked independently** (never trust the table). Build your own list of binding
   constraints (answers with `binding: true`, accepted other constraints, accepted decisions the design rests on) and,
   for EACH, read the design itself (parts, patterns, components, deployment, the Generative AI section) and judge whether
   it complies. Each of these is a **blocker** with the key `compliance-<id>` (for example `compliance-C3`): the design
   does not comply; the row is missing; the row says Compliant and the design says otherwise; the "where" does not
   say it. The fix is to REDESIGN the architecture until it complies (the parts, patterns or components), then correct
   the row; never weaken the constraint or the row. A row marked Conflict with a real question raised is not a
   finding. The loop goes on until no compliance blocker is left.
10. **Cross-cutting layers** (section 13 and `layers` in architecture.json; the builder's scripts read the JSON).
   Blockers, key `layers-<id>`: one of the six common layers (auth, errors, logging, config, cache, http-client) is
   not decided; a "not needed" has no why, or the design uses it anyway (a part keeps a cache, calls an outside
   service, holds a key); the design has a layer section 13 does not list (an AI gateway, an audit record, a
   scheduler lock, file storage); a needed layer has no rule, or a rule a test cannot check ("use the shared
   client" instead of "no class outside http calls an outside HTTP client"); section 13 and the JSON disagree.

## data-model-generated
Files: data-model-generated/ (DATA-MODEL.md, schema.sql, TRACE.md, model.json).
Checks:
1. Sources: pick 15 entities or fields at random; each cites a story, a document heading, a question with its answer, or
   an architecture answer, and that source really says it. A field with no source and no ASSUMED mark is a major.
2. People's answers: for every answered question in docs/requirements/register.json (and accepted defaults), the model
   follows it; a concept an answer dropped (for example a hold, a deny list, Test and Live copies) does not reappear
   under any name. One that does is a blocker.
3. TRACE.md: every Must story appears; open 10 at random and check that the named fields can hold and compute what its
   acceptance criteria need (amounts, limits, dates, states).
4. The documents' stored-data tables: every record they list has an entity, or a reason it has none.
5. Money and limits: amounts are exact (integer cents or NUMERIC with a scale); every limit counter says how it stays
   right under two orders at once, and where the documents require it, the same order id gives the same result.
6. schema.sql loads on an empty PostgreSQL (load it into a throwaway database and drop it, when one is available) and
   matches DATA-MODEL.md and model.json table for table.
7. SEDFP: a data modeller who was not in the room can approve or reject it from DATA-MODEL.md alone.
