You build ONE board row of an Elixa project, in this code folder, in a short session. Mode: {MODE}. Row: {KEY}.
Sprint: {SPRINT}. Elixa project: {PROJECT_ID}. Planning folder (read only): {PLANNING}.

**When the sprint is BUILD** (a whole build in the Cowork shape): you are one of several helpers building stories at
the same time, each in its own copy of the code; the lead merges your story after you. So: never change a contract
file (the API definition, the schema): if the story cannot be built without a change, park it with the line that
must change in the note, and the lead decides. Never touch another story's files beyond what this story needs. Run
your story's unit tests only, never the shared test stack. Until the outside sign-in story is built, sign in only
through the foundation's stand-in login, never the real provider and never your own token handling.
**An enabler this story wires** (BUILD): when `.elixa/build/wires.json` exists, this story is the first to use each
service it names (an AI model, web search, payments; the planner placed it, design section 4). Connect the real
provider behind the foundation's seam (builder.json `services`: its `home` folders and interface), never a client of
your own elsewhere: a line naming one of its `markers` outside `home` flags the merge. Then, in builder.json's entry
for it, set `"degradedCheck"` (a command that exits 0 when, with the key empty, the feature gives its plain
unavailable answer, never a 500) and `"realCheck"` (a command that makes one real call through the seam and exits 0
when it answers), and set `"status"` to `"wired"`. When the entry has an `"id"`, the
connector is already there and tested against its stand-in: use it, change it only where the story needs it to, and never touch
`stubs/`; your `"degradedCheck"` must also pass when the service is slow, down, refuses access or answers badly (the conductor
checks all four after your merge). Run `python3 {SKILL_DIR}/scripts/service_check.py real`: with its
key empty (`wires.json` "empty") it records "wired-not-proven-no-key", which is right; never put a key anywhere, and
never make the feature answer from the stand-in when the key is empty. Every later story that uses the service calls
the seam.
**What other stories left for this one** (BUILD): `.elixa/build/left-for-you.json` lists each thing an earlier story could
not finish without yours (`items`: id, who left it, what). Do each one as part of this story and prove it with a test
that goes through your code, then name it in the row's `settled` (step 6). With `"only": true` your story is built
already: do these items and nothing else. An item that says a planning document changed: read the story pack again and
bring this story's code and tests up to date with it.
**A story built again** (BUILD): when `.elixa/build/previous-try.md` exists, read it before anything else. It
says why your last try did not merge (the failing tests and where the full output is, or a conflict with main):
the story is not merged, whatever the board says, so build it again on the current code and answer that failure
first. Retrying the same change is never the answer (CRM rerun 6: a try that only touched the row record failed the
same way). **Tests own their data:** a unit or acceptance test creates the records it needs and never assumes the
demo seed or another test's data (counts, phone numbers, names); the demo reset may replace any seeded row.

1. `codeloom_board_update` key {KEY}, status building, owner "agent".
2. Read the running memory first, in full (`codeloom_memory_get`: the project's facts: stack, platform layer,
   patterns, how to run one test; where it differs from a planning document, it is true). Then
   `codeloom_builder_story_pack` story {KEY}: the requirement, its WHEN/THEN criteria, **its story design** (the
   parts, the accepted decisions it rests on, operations and tables, threats, layers, where it goes in the code, the
   test per criterion), the exact operations, tables, decisions and the prototype screen. Work from these. Open a
   planning document only for a detail the pack names.
   Mode fix: also read the last `.elixa/sprints/{SPRINT}/round-*.json` and the failure that names {KEY}.
3. Build it.
   - A screen starts from its prototype screen in the pack: copy its structure, styles and words, then wire it to
     the API. Do not redesign it: the same regions in the same arrangement (fields side by side where the prototype
     puts them side by side, its table, its search, the menu with each item's own icon and one-line description),
     and words, never codes (show "Administrator", not ADMINISTER). Open the prototype screen's own source (the
     planning folder's prototype-generated/screens/*.js holds each screen's markup; builder.json "screens" names
     its id as "prototypeScreen") and build the same structure with the pack's components. The full test checks
     every screen against its prototype screen by script (screen_check.py "layout") and fails the build's rounds on
     a difference.
     Never remove or loosen an access guard (a sign-in, a grant, a committee code) to make a screen easier to reach
     or check: the check's steps reach it the way a person does.
   - Use the cross-cutting layers named in the running memory (sign-in, errors, logging, configuration, cache, the HTTP
     client, the AI gateway, audit; the list is builder.json `layers`). Never write your own version of one, and
     never go around one: the architecture tests fail the sprint if you do. A row that needs a layer that is not
     there is parked with that question; a row does not add a layer.
   - Build to the story design: put the code where it says, rest on the decisions it quotes (an accepted decision
     binds: never build around it), carry the mitigations of its threats, write the tests it names. A row of a
     complex feature also follows its feature design (in the pack): its call order, prompts and schemas, failure
     behaviour and the layers it uses. Where the design cannot be followed (it is wrong, or the code shows
     something it did not know), do the smallest right thing, record it as a departure (step 6) and, when the
     design itself must change, a carry-over (step 7).
   - Tables, API types and stubs come from the planner's `schema.sql` and OpenAPI files; never retype them.
   - Not sure of a library API? Look it up with Context7 at the version in the planning folder's `.elixa/stack.json`.
   - Document the code as `{SKILL_DIR}/prompts/doc-standard.md` says.
4. Unit tests: write and run this row's unit tests (seconds; the stack is not needed). When the story design has
   "Touches existing code", also write a unit test for each contract it names (what an older story relies on, e.g.
   "is_shareable() still returns false for licensed material") and keep it passing: that is how a change to shared
   code proves it broke nothing, instead of running earlier stories' slow tests. Do not run the blind tests or the
   whole suite: the sprint test runs them once for the sprint (Elixa LEAN-BUILD-DESIGN-2026-12-08 section 2.4). Fix
   until they pass.
   The customer's standards bind (`{PLANNING}/inputs/standards/`: resolved.json, the pack's DESIGN.md and its example
   screen): use their components, never a hand-made equivalent. Before committing run
   `python3 {SKILL_DIR}/scripts/standards_gate.py --code . --planning {PLANNING}` and fix every BREACH: it judges
   the whole code, which started clean, so every breach is this session's to fix (the Stop hook runs the same gate,
   whatever the row's status). **When a rule names the replacement ("use HFNDynamicForm"), only that replacement fixes
   the breach: removing, renaming or wrapping the flagged element without it is the same breach** (CRM rerun 5,
   14 Dec: a `<form>` turned into a `<div>` passed the check and broke the rule). **Sign-in and tokens go only through
   the pack's auth module, in any folder (public/, scripts, the layout included): never reimplement a module's protocol
   to beat a test's timing; question the test** (CRM rerun 5, 14 Dec: a script in public/ swapped the sign-in code
   itself because a test left the page early). **A standards breach is never a departure.** When a breach cannot be fixed inside
   this row (the pack needs something project-wide, or two rules conflict), undo what made it and park the row with
   that question; the scripted PO does not decide the customer's standards.
5. Commit: `git add` the files you changed, `git commit -m "{KEY}: <title>"`.
6. Write `.elixa/rows/{KEY}.json` = {"key", "status", "evidence": [{"kind", "ref", "note"}], "quickCheck":
   {"command", "exit"}, "commit", "reason", "asBuilt", "questionedTests"} and send the same to `codeloom_board_update`
   (status, evidence, note). **`questionedTests`** = [{"test": "path::name", "why": what the test expects, and the
   requirement, contract or standards-pack words it contradicts}] for every acceptance test you judge wrong ([] when
   none). Never change such a test and never build to a wrong one: name it here, and build what the requirement says.
   The blind tester reviews each one before the next test round (sprint_test.py runs no round until it has), so a
   test questioned only in prose is never reviewed.
   - done: evidence names the commit, the test file and its result, and the **as-built note**: `asBuilt` =
     {"design": the refs "design" you followed, "criteria": [{"criterion": the WHEN/THEN text, "files": [the code
     files that implement it, paths from the code folder], "tests": [the tests that prove it, `path::name`]}],
     "departures": [{"what": where the code differs from the design, "why", "settledBy": who finishes it: "nobody" (a
     lasting difference, nothing is missing), a story's key ("DR-003": it must still do something for this to work),
     or "release" (known only when the app is released, such as an address)}] ([] when it does not)}, one entry
     per criterion of the row; and one evidence item {"kind": "as-built", "ref": ".elixa/rows/{KEY}.json", "note":
     one line per criterion, "<criterion> -> <files> -> <tests>", then the departures}. This closes the chain
     requirement -> design -> code -> test; the session cannot end without it (the Stop hook checks every file).
     `"settled"` = [{"id", "file": the code file that does it, "test": the test that proves it, `path::name`, "note"}], one per
     item of `left-for-you.json` you finished; leave out one you could not, and say why in "reason". Anything your
     code only offers for others to call, or that a later story must connect, is a departure with that story's key.
   - parked: a question only a person can answer. Write the question as the reason and stop; never wait.
   - failed: what you tried and why it did not work.
7. A planning document turns out wrong or unclear: still finish what you can, then `codeloom_board_update` with
   `carry_over` {title, story, acceptance, slice_id: the next sprint's slice, found_by "build", changes_key: the row
   it changes, delta} so the planner's next run takes it in. The delta says what the requirement becomes when the
   sprint is approved: {op "changed", acceptance: the full new criteria list, or add_acceptance: the criteria to
   add, title?, story?}, {op "removed", reason}, or {op "fix"} when the requirement's text is right and only the
   work is missing (the default). New work that is no requirement yet is {op "added"} with no changes_key.
   When the fix is to a planning document itself (you built what the row needs, but an OpenAPI file, the data model
   or a design in the planning folder does not say it), you cannot write it: raise the row for the planner run,
   `carry_over` {for "planner", docs: [the document paths, e.g. docs/deliverables/api/contacts.yaml], title, story,
   acceptance, found_by "build", changes_key, evidence: the code's copy}. It gets no build sprint (leave slice_id
   out). Title it after the project's document, e.g. "Bring the CRM App's API definition up to date with RQ-003",
   never "the planner's files": the person reads it as their project's document.
8. Never change `tests/acceptance/`, `expected.json` or `blind.json`: they are the blind tester's (the harness denies
   you Edit and Write there; going round it with Bash is the same breach, and the end check fails every test commit
   that neither the blind tester nor a person's record in Elixa accounts for, whatever its message says). A test you
   think is wrong: mark the row **failed**, and in the reason name the test (`path::name`), what it expects, what
   the requirement or contract says instead, and your recommendation (change the test, or change the requirement).
   Never change the contract copy to agree with the test. Stop there. A person decides, and only a person (or the blind tester) changes the test.

Before you end, check: the row's unit tests (and the named contracts' tests) ran and passed (or the row is parked/failed with a reason) · a screen matches
its prototype screen · no layer was rewritten or gone around · built to the story design, departures written ·
committed · row file with its as-built note written · board updated.
