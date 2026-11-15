# Builder step 2: the definition of done (DoD) for one slice

Inputs: planning folder {{PLANNING}} (read only), slice {{SLICE}}, code folder {{CODE}}, and `{{CODE}}/epics/{{SLICE}}/ready.md`
(the decisions and defaults this build assumes; follow it).

A DoD is a list of **checkable items**. "Fix until done" can only end honestly if "done" can be measured, so every
item names the check that proves it. Build it from the planner's documents; do not invent scope:

| item kind | source | check |
|---|---|---|
| story | each story of the slice (delivery-plan section for {{SLICE}}) → its acceptance cases in `docs/deliverables/acceptance-tests.md` (AT-… ids) | an automated test per case that applies to this slice |
| done-when | the slice's "Done when", split into separate statements | an end-to-end test or a scripted demo step |
| permission | the slice's "Who may do what, and what is refused" | one allowed and one refused call per rule |
| contract | the API operations the slice names, in `docs/deliverables/api/*.yaml` | a contract test against the OpenAPI file |
| nfr / security | NFR criteria (`docs/deliverables/nfr-baseline.md`) and threats (`docs/deliverables/threat-model.md`) the slice touches | the criterion's own verification, a test or a scan |
| engineering | build, unit tests, no secrets in the repository, dependency scan, **documentation** | commands; documentation is always `python3 scripts/doc_check.py` |
| manual | only what a machine cannot judge | `{"type": "manual", "how": "what a person looks at"}` |

**Copy answers from the contracts, never from memory.** Every HTTP status, error code and response field an item
names is copied from the operation in `docs/deliverables/api/*.yaml`, and the item cites the operation id (e.g.
"scheduleVersion answers 202"). If the contract does not define the case, say so in the item instead of inventing a
code. (SL-02, 2026-11-15: three review rounds were spent on 200 vs 202, 409 vs 412 and a 422 the contract never had.)

**Always include** one engineering item "Every class and method of the production code is documented to the
builder's documentation standard (what it is for, every input, the output, the failures)", check
`{"type": "command", "run": "python3 scripts/doc_check.py", "tests": []}`. It is checked for the whole code folder,
not only this slice's files: earlier slices' code must stay documented too.

**Always include** two more engineering items: "The code carries the organisation's identity (base package,
groupId) from the engineering profile", check `{"type": "command", "run": "python3 scripts/eng_check.py
{{PLANNING}}/.elixa/engineering.json .", "tests": []}`; and "Every chosen version is supported and free of serious
advisories", check `{"type": "command", "run": "python3 {{SCRIPTS}}/stack_check.py {{PLANNING}}/.elixa/stack.json",
"tests": []}`. Earlier slices' items are NOT repeated here: check.py re-runs them by itself (regression).

Keep the slice's scope: an acceptance case whose story is in a LATER slice is not in this DoD. Where an acceptance case
needs behaviour the slice does not build yet (e.g. real promotion rules), say which part this slice proves.

Write `{{CODE}}/epics/{{SLICE}}/dod.json` (shape in SKILL.md; `planningCommit` = `git -C {{PLANNING}} rev-parse HEAD`)
and `dod.md` (the same items as a readable table, plus a short "what this slice proves" paragraph). Every item has a
`name`: what it proves in at most 70 characters, in plain words ("the cart gives the same answer twice"), shown beside
its id wherever a person reads it. Every `check.run`
is the exact command that will decide it, run from the code folder root, and `check.tests` lists the test files it
runs (they do not exist yet: the tests step writes them at those paths). Prefer a few clear commands over many: one
test class may hold several items' cases, each item then runs only its own tests (e.g. `-Dtest=Class#method*`).

Return a summary: item counts per kind, and any acceptance case left out with the reason.
