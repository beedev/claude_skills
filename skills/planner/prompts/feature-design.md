# Deliverable: a design for every story, and a fuller design for each complex feature

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). Output, all in docs/deliverables/feature-designs/:
- **A. Story designs**: one file per epic, `SD-<epic>-<short-name>.md` (e.g. `SD-EP-02-lead-intake.md`), with one
  `## <story id> <title>` section per story of that epic. Every story of the register has one.
- **B. Feature designs**: one file per complex feature, `FD-nn-<short-name>.md` (ids FD-… stable across runs).
- `index.json`, which lists both.

**Why this exists.** The architecture says which parts exist and how they meet; a story says what a person needs.
Between the two, a developer still has to decide which part carries the story, which decisions bind it, which
operations and tables it uses, which threats it must stop, which shared layers it uses and where the code goes. The
earlier builder had a Tech Lead brief per story that "merged arch with the story and provided a complete link"
(Bharath, 2026-11-28); the thin builder dropped it, and the CRM App's SL-01 shipped smart search without vectors
although req.md and ADR-043 say vectors (Elixa tasks/todo.md 5c item 18). For a feature with moving parts (5a item
20: in PromoEngine v3 each row decided its call order alone and the results did not hang together) the fuller
feature design adds the call order, what goes out and comes back, and the failure behaviour.
Each board row carries its story's design (board refs `design`) and the builder's start check fails a ready row
without one, so these documents are what lets a row be built. The builder's row session builds from the design and
writes back, per criterion, the files and tests that implement it: requirement to design to code to test, written.

**Made from the planner's own documents, never invented.** Every part, decision, operation, table, threat and layer
you name exists in its document. What the documents do not settle is an open question (with your recommendation),
never a design you made up. A design that disagrees with an accepted decision is wrong; if you think the decision is
wrong, say so as an open question and still design to the decision.

## Inputs (paths in inputs.json)
The stories in effect (docs/requirements/register.json when it exists) and their epics (the register's `category`,
or the delivery plan's "Epics" when it exists), the requirements' "who may do what" (docs/analysis/
requirements-documents.md), the architecture in effect (with architecture-generated/: ARCHITECTURE.md, its technical
patterns, its security pattern, its section 13 cross-cutting layers, its structure of modules or packages, and
architecture.json), the decisions in .elixa/decisions.json (accepted ones bind; superseded and rejected ones do not),
the API contracts docs/deliverables/api/*.yaml, the data model in effect (schema.sql), docs/deliverables/
nfr-baseline.md (NFR-), .elixa/stack.json, the prototype's screens and their states, and any design the customer
supplied (docs/inputs/*.md): a supplied feature design is the feature design; list it in index.json with its own path
and write no second one, only the gaps it leaves, as a short file of their own.
**When the code exists** (an increment, or a rewrite: the code folder in .elixa/planner.json `codeFolder`, read into
Elixa as a Code Companion project): read who uses the code a story changes through Elixa (`codeloom_blast_radius`,
`codeloom_search_codebase`), then a plain search of the code (`grep -rn`) for what the graph cannot see: names, URLs,
column names, settings keys, event names.

Read each document once and keep notes; do not read the architecture again for each story. To see which accepted
decisions bind a story, run `cd {{ROOT}} && python3 {{SCRIPTS}}/design_check.py --brief <story id>` (it prints the
story's section, when written, and every accepted ADR that names the story, with the decision's text).

**Flows live here, not in the architecture** (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3). The
architecture holds only patterns (how any request, job or error moves); a feature's own flow is its call order in
its feature design (part B), and a plain story's is one line. The journeys across features are the key-flow list in
index.json (below), which the smoke tests also use.

## A. The story design (every story, in one of two tiers)
A story section is short and exact: lists and quoted lines, not essays. SEDFP still holds: each line says what and
why in plain words. Parts are `###` headings with these names, in this order.

**A plain story** (no complex kind, below): about 1,000 characters, never over 2,500. Four parts:
1. **Where it goes**: the lines `- Parts: <part ids of architecture.json>`, `- Operations: <operationIds from
   docs/deliverables/api/, or a part's operation>`, `- Tables: <tables of schema.sql>`, `- Layers: <section 13 layer
   ids>`, `- Rests on: <only the accepted ADRs that bind it, by id>`, `- Services: <the outside services it calls, by
   their id in .elixa/architecture.json's services>`, `- Facts: <the architecture answers that would change this story if
   they changed, by id: G2, K1@env:test, G6@service:payments>`, then one line on the call order (screen →
   operation → table) and the place in the code (module or folder by the architecture's structure; never invented
   file names). Only names that exist; a missing one is an open question.
   Facts is what makes a later change cheap: Elixa plans again only the stories that name the changed answer. Name an answer
   when the story would be built differently on another one, never the ones the whole code stands on (B1, H1, H2, F1: Elixa
   counts every story there) and never G7, G9, K17 or K18 (an address, a secret's name and access are settings). An answer that is still open is named too.
2. **Touches existing code**: `none (new code only)`, or for each existing function, endpoint, table, event or
   setting the story changes: who uses it (each caller, by file and name), what each relies on (a field, a status
   code, an order, a value), and the unit test that keeps that promise. A use you found by searching, not through
   the graph, says so. The builder keeps these contracts and a unit test asserts each one; this is what lets the
   sprint run without a full regression.
3. **How it is tested**: each acceptance criterion (by number) with its level: `unit` (logic, a rule, a contract of
   part 2) or `integration` (through the API or the screen, written by the blind tester at the sprint end), and the
   fake for any outside service.
4. **Open questions**: what the documents do not settle, each with your recommendation and whether it blocks the
   story. `none` when there is none.

**A story of a complex feature** (up to about 4,000 characters, never over 6,000): the four parts above, plus
5. **Rests on**: every accepted decision that binds the story, quoted with its id (`ADR-043: "Only approved contacts
   are embedded ... into contact_embedding vector(1536) ..."`), the questionnaire constraints it rests on, and the
   binding versions from .elixa/stack.json. Cite every ADR the `--brief` lists; one that does not apply is cited with
   one line on why. Never a superseded or rejected ADR.
6. **Flow**: this story's steps of its feature's call order (FD- id and the step numbers), and what it takes from the
   feature design.
7. **Threats** (only when the feature is of kind `security`): each threat this story must stop (a trust boundary, a
   permission, personal data, a secret), and the check in the code that stops it. Other stories have no threat part:
   the end review's scan finds what remains.
A line with nothing on it says `none` (`- Tables: none`), never left out: the check reads a missing line as a part
not thought about.

## B. The feature design (complex features only; at most about 6,000 characters; split a bigger feature in two)

### Which features are complex
A feature (the stories that together deliver one thing a person does) is complex when it has any of these kinds:
- `outside-dependency`: it calls a system we do not own (a payment provider, a search service, an email sender, a
  sign-in provider beyond the usual sign-in);
- `ai`: it calls a model (through the AI gateway);
- `money`: it computes, moves or records money, prices or balances;
- `background`: work that runs outside the request (a scheduled job, a queue, a long import or export, an indexer);
- `security`: it changes who may do what, handles secrets or personal data beyond a plain read, or is a trust
  boundary in the threat model.
Go through every Must and Should story and decide. A story that is in no design and is of one of these kinds is a
gap the review will raise.

### Each feature design
1. **What and for whom**: the feature in two sentences, its stories (ids), its kinds.
2. **Parts and screens**: the modules or services (architecture section 3) and the prototype screens it touches.
3. **Call order**: the steps from the person's action to the stored result, as a Mermaid `sequenceDiagram` and in
   words, naming the API operations (operationIds from docs/deliverables/api/) and tables. Only operations and tables
   that exist; one that is missing is an open question, never invented.
4. **What goes out and comes back** (outside dependency or AI): the request and response fields, or the prompt and
   the JSON schema of the answer (where the schema file lives), what is never sent (personal data rules), time-out,
   retries, and how an answer is checked before it is used.
5. **Failure behaviour**: for each step that can fail (outside service down or slow, bad answer, a duplicate, a
   conflicting edit, the job dying half way): what the system does and what the person sees. "Show an error" is not
   an answer; say which error, and whether the work is kept, retried or undone.
6. **The layers it uses**: which cross-cutting layers of section 13 (by id) and how. It never writes its own version
   of one.
7. **Money and security points** (when those kinds apply): the rounding rule and where it is applied; the grant
   checked and where; the threats it must stop (a trust boundary, a permission, personal data, a secret) and the
   check that stops each, within the architecture's security pattern.
8. **How it is tested**: the acceptance criteria it serves, the unit tests a developer writes first (a fake for the
   outside service; a measured set for AI, with its pass mark), what the sprint's integration tests cover, and what
   is out of scope.
9. **Open questions**: what only a person can answer, each with your recommendation; a row waits on a blocking one.

## index.json
```
{"factsContract": 1,
 "stories": [{"story": "DR-013", "file": "docs/deliverables/feature-designs/SD-EP-04-discovery.md",
              "epic": "EP-04", "feature": "FD-02"}],
 "designs": [{"id": "FD-02", "title": "...", "kinds": ["ai", "background"], "stories": ["DR-013"],
              "file": "docs/deliverables/feature-designs/FD-02-smart-search.md", "supplied": false}],
 "notComplex": [{"story": "DR-014", "why": "reads the directory with an existing grant; no outside call"}],
 "keyFlows": [{"id": "KF-1", "name": "A new member signs up and makes a first entry",
               "stories": ["DR-001", "DR-004", "DR-008"],
               "steps": ["sign up", "sign in", "open the journal", "save an entry", "see it in the list"]}]}
```
`keyFlows` is the key-flow list: the 3 to 5 journeys across features that the app exists for, each in the words of
the person who walks it, with the stories it passes through and its steps (a person's actions and what they see).
It is the one definition of "the app works": the blind tester writes one smoke test per key flow in
`tests/acceptance/regression/`, run at every sprint end and at each increment's start. Keep the ids stable; change a
flow only when the requirements change it.
`factsContract` says that every story design has its Services and Facts lines, so Elixa may plan from them. An older index
without it: add both lines to every story's design in this pass, then add it.
Paths are relative to the planning folder. `stories` has one entry for every story of the register (`feature` is the
FD- id, or null). `notComplex` lists every story that looks complex at first sight but is not, with why. When no
feature is complex, `designs` is `[]`: the builder reads an empty list as a decision, and a missing file as no
decision.

**Stable across runs (_stable-ids.md).** When the files exist, update them: a story whose text, criteria, decisions
and documents did not change keeps its section as it is; a changed one is rewritten; a removed story's section stays,
marked "Resolved <date>: <why>", and leaves `stories`.

## Verify before you return
1. `cd {{ROOT}} && python3 {{SCRIPTS}}/design_check.py`: fix every FAIL line (a story with no design or a missing
   part, an id that does not exist, an architecture answer or service that does not exist, a superseded decision rested on, a binding accepted decision not cited, a part,
   operation, table or layer that does not exist). Read each WARN and fix it or say why it stands.
2. `cd {{ROOT}} && python3 {{SCRIPTS}}/diagram_check.py docs/deliverables/feature-designs/` when a design has a
   diagram.
3. Every story of a complex kind is in a feature design or in `notComplex`; every layer named is in section 13;
   every story that changes existing code has its users and contracts in "Touches existing code"; `keyFlows` holds
   3 to 5 journeys.

Return: the story designs (files, stories per file, plain and complex), the feature designs (id, title, kinds,
stories), the stories judged not complex, the key flows, the existing code touched (stories and contracts), the open
questions, and the last line of design_check.py.
