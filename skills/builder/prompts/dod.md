# Builder step 2: the definition of done (DoD) for one slice

Inputs: planning folder {{PLANNING}} (read only), slice {{SLICE}}, code folder {{CODE}}, and `{{CODE}}/epics/{{SLICE}}/ready.md`
(the decisions and defaults this build assumes; follow it).

**The DoD is made before any code, and it holds the design** (BUILDER-DESIGN.md Part E, agreed 2026-11-16): first HOW
the slice will be built, then the checkable items that say when it is done. One gate approves both.

## 1. The sources: every binding planning document, accounted for
Run `python3 {{SCRIPTS}}/sources.py list {{PLANNING}}`. It lists every BINDING document present (the architecture
decisions, the solution architecture, the data model and the prototype in effect, the NFR baseline, persona and permission rules, design spec,
acceptance tests, API contracts, threat model, the decision log (accepted ADRs; risks whose mitigation the code carries, RK-), delivery plan, the register with the answers), each with its path
and fingerprint. READ each one for what this slice touches. Then in dod.json `design.sources`, one row per listed
document: `{source, path, fingerprint, applies: [the ids that apply to this slice], none_because}`: ids such as table
names (`redemption`), operation ids, the architecture's parts, flows and D- decisions, DS-, NFR-, TM-, ADR-, RK-, AT- ids, architecture answer ids (`C2`, `F2`) and accepted
other constraints (`other:1`, …); or `none_because` in one sentence. Never leave a document out: a row that says
"nothing for this slice, because…" is an answer, a missing row is a defect. Context documents (the reports, reviews,
the source stories) may be read for understanding; they never add a rule.

## 2. The design (dod.md section "How it will be built", and `design` in dod.json)
At the level a reviewer would reject in a pull request if it were done differently, never class names: which module
owns each story; the operations it implements; the tables it reads and writes and the migration; the states and the
moves between them; each validation; the errors and refusals; how it stays right under two requests at once and under
a repeated request; what it reuses from earlier slices (read the code folder: what exists is the starting point). Every
design line cites its sources from section 1. `design` = `{planning: "{{PLANNING}}", planningCommit, madeAt: <ISO time>,
sources: [...], not_checkable: [{id, why}]}`.

## 3. The items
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

**Behaviour and design, together (Part E.3).** A story item keeps its acceptance case **as written** in
`acceptance-tests.md` (never reword it: it is the groomed requirement) as its `statement`, and adds a `design` half
when a design decision serves it: `design: {statement: "the redemption, its codes and the counters are written in ONE
database transaction; a repeated order id is answered from the stored redemption", source: ["C5", "redemption",
"promotion_counter"], check: {...}}`. The item passes only when both halves pass. The behaviour check is a test of
behaviour through the public interface (the tests agent writes it WITHOUT seeing the design). The design check proves
the decision: a script (`grep` for a forbidden call, a migration listing, a schema query), a test that forces the
case (a failure half way leaves no partial rows), or `{"type": "manual", "how": "…"}` with the evidence a person looks
at. **A generative AI feature** (questionnaire section N): its answers differ between runs, so beside the items that must
hold every time (the answer always matches its schema, N9; a guardrail is never broken, N4 and N12; the feature works
with the model down, N7) it gets an `eval` item: a command that runs the sample set of inputs with expected outcomes
and fails below the pass rate of N10, recording each sample's result as evidence. Tests of the AI feature call a
stand-in model through the same OpenAI-compatible client (N2) for the every-time items; the eval item calls the real
configured model. Design decisions that serve no single case (Flyway migrations F2, schema per feature C2, a trace id in every log
line, the base package L1) are items of kind `design`, once per slice, with their own check.
**Every id in section 1's `applies` is cited** by some item (its `source` or `design.source`) or listed in
`design.not_checkable` with why. Run `python3 {{SCRIPTS}}/sources.py check epics/{{SLICE}} {{PLANNING}}` from the code
folder: it must print "ok".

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
and `dod.md`. The two have different readers (Bharath, 2026-11-19): `dod.json` is for the builder and its scripts;
`dod.md` is for a person, a descriptive document in plain English (SEDFP: Simple English with each technical term
explained once; Detailed: the reasoning and the "why", not a summary; First principles: start from what the slice
gives its users). `dod.md` has these sections, in this order, each written as prose a person reads top to bottom,
naming the item ids it describes (no check commands in the text):
  1. **What this slice delivers, and why** (3 to 5 sentences: who gets what, which stories).
  2. **The user's view**: the journeys as they would be shown in a demo, the cases grouped by story.
  3. **API**: each operation added or changed: the call, who may make it, what it answers, its error codes, the
     contract that says so.
  4. **Data**: each table or column added or changed, the migration, what must always hold, what is never stored.
  5. **Frontend**: each screen or panel: what it shows, what the person can do, its states (empty, loading, error,
     not allowed), accessibility.
  6. **Security and limits**: roles and sites, what is refused, caps, what must never leak.
  7. **Quality and engineering**: speed and other targets, documentation, versions, build rules.
  8. **Open questions and assumed answers**: what the slice rests on that nobody has confirmed, with the default used.
  9. **Sources**: the sources table (document, what applies, or why nothing).
  10. **Appendix: the items**: the readable item table (id, name, kind), each story item with its case and design half.
A level with nothing in this slice says so in one sentence ("No data changes in this slice."). Writing `dod.md`
works in both directions: when describing a level brings up something the builder needs (a rule the data must
always hold, an error case, a screen state), put it into `dod.json` too, as an item with a check or a line of a
design half, so it is built and verified and not only written. Every item has a
`name`: what it proves in at most 70 characters, in plain words ("the cart gives the same answer twice"), shown beside
its id wherever a person reads it. Every `check.run`
is the exact command that will decide it, run from the code folder root, and `check.tests` lists the test files it
runs (they do not exist yet: the tests step writes them at those paths). Prefer a few clear commands over many: one
test class may hold several items' cases, each item then runs only its own tests (e.g. `-Dtest=Class#method*`).

Return a summary: item counts per kind, how many items carry a design half, the sources table in one line per
document, the `sources.py check` result, and any acceptance case left out with the reason.
