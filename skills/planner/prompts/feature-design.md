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
The stories in effect (docs/requirements/register.json when it exists) and the epics of the delivery plan
(docs/deliverables/delivery-plan.md "Epics"; without a delivery plan, group by the register's `category`), the
architecture in effect (with architecture-generated/: ARCHITECTURE.md, its flows (section 6), its section 13
cross-cutting layers, its structure of modules or packages, and architecture.json), the decisions in
.elixa/decisions.json (accepted ones bind; superseded and rejected ones do not), the API contracts
docs/deliverables/api/*.yaml, the data model in effect (schema.sql), docs/deliverables/threat-model.md (TM-),
docs/deliverables/risks.md (RK-), docs/deliverables/nfr-baseline.md (NFR-), docs/deliverables/acceptance-tests.md,
.elixa/stack.json, the prototype's screens, and any design the customer supplied (docs/inputs/*.md): a supplied
feature design is the feature design; list it in index.json with its own path and write no second one, only the gaps
it leaves, as a short file of their own.

Read each document once and keep notes; do not read the architecture again for each story. To see which accepted
decisions bind a story, run `cd {{ROOT}} && python3 {{SCRIPTS}}/design_check.py --brief <story id>` (it prints the
story's section, when written, and every accepted ADR that names the story or is cited in a flow that carries it,
with the decision's text).

## A. The story design (every story; about 4,000 characters per story section, never over 6,000, because the
builder's pack carries a part up to that size)
A story section is short and exact: lists and quoted lines, not essays. SEDFP still holds: each line says what and
why in plain words. The section has these eight parts, as `###` headings with these names, in this order:
1. **Parts and flows**: a line `- Parts: <part ids of architecture.json, comma-separated>` and a line
   `- Flows: <F- ids>`, then one or two sentences on what each part does for this story.
2. **Rests on**: every accepted decision that binds the story, quoted with its id (`ADR-043: "Only approved contacts
   are embedded ... into contact_embedding vector(1536) ..."`), the constraints of the architecture questionnaire it
   rests on (their ids), and the binding versions from .elixa/stack.json it depends on. Cite every ADR the
   `--brief` lists; one that does not apply is still cited, with one line on why. Never cite a superseded or rejected
   ADR here.
3. **Operations and tables**: a line `- Operations: <operationIds from docs/deliverables/api/, or a part's operation
   from architecture.json>` and a line `- Tables: <tables of schema.sql>`; for each, what this story does with it
   (calls, reads, writes) in a few words. Only names that exist; a missing one is an open question.
4. **Risks and threats**: the RK- and TM- ids this story carries and the mitigation the code must hold for each, one
   line each; the NFR- criteria it must meet. "None" when there is none, with why.
5. **Layers**: a line `- Layers: <section 13 layer ids>` and how the story uses each (for example: ai-gateway
   `embed` for the query; audit `record` in the same transaction). It never writes its own version of one.
6. **Where it goes in the code**: the module, package or folder, by the architecture's structure (its parts and
   package rules, the stack), the prototype screen it starts from, and the new pieces by kind (a handler, a
   repository, a migration, a screen). Do not invent file names the architecture does not give; name the place.
7. **How it is tested**: each acceptance criterion (by its number or its WHEN/THEN text) with the test that proves
   it (the acceptance case id from acceptance-tests.md, and the kind: unit, API, screen, eval with its pass mark),
   and the fake used for any outside service.
8. **Open questions**: what the documents do not settle, each with your recommendation and whether it blocks the
   story. "None" when there is none.
A line with nothing on it says `none` (`- Tables: none`), never left out: the check reads a missing line as a part
not thought about. A story of a complex feature names its feature design (FD- id) in part 1 and keeps the shared
detail there: the story section says what this story takes from it.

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
   checked and where; the threats (TM- ids) this design carries.
8. **How it is tested**: the acceptance criteria it serves, the tests a developer writes first (a fake for the
   outside service; a measured set for AI, with its pass mark), and what is out of scope.
9. **Open questions**: what only a person can answer, each with your recommendation; a row waits on a blocking one.

## index.json
```
{"stories": [{"story": "DR-013", "file": "docs/deliverables/feature-designs/SD-EP-04-discovery.md",
              "epic": "EP-04", "feature": "FD-02"}],
 "designs": [{"id": "FD-02", "title": "...", "kinds": ["ai", "background"], "stories": ["DR-013"],
              "file": "docs/deliverables/feature-designs/FD-02-smart-search.md", "supplied": false}],
 "notComplex": [{"story": "DR-014", "why": "reads the directory with an existing grant; no outside call"}]}
```
Paths are relative to the planning folder. `stories` has one entry for every story of the register (`feature` is the
FD- id, or null). `notComplex` lists every story that looks complex at first sight but is not, with why. When no
feature is complex, `designs` is `[]`: the builder reads an empty list as a decision, and a missing file as no
decision.

**Stable across runs (_stable-ids.md).** When the files exist, update them: a story whose text, criteria, decisions
and documents did not change keeps its section as it is; a changed one is rewritten; a removed story's section stays,
marked "Resolved <date>: <why>", and leaves `stories`.

## Verify before you return
1. `cd {{ROOT}} && python3 {{SCRIPTS}}/design_check.py`: fix every FAIL line (a story with no design or a missing
   part, an id that does not exist, a superseded decision rested on, a binding accepted decision not cited, a part,
   operation, table or layer that does not exist). Read each WARN and fix it or say why it stands.
2. `cd {{ROOT}} && python3 {{SCRIPTS}}/diagram_check.py docs/deliverables/feature-designs/` when a design has a
   diagram.
3. Every story of a complex kind is in a feature design or in `notComplex`; every layer named is in section 13.

Return: the story designs (files, stories per file), the feature designs (id, title, kinds, stories), the stories
judged not complex, the open questions, and the last line of design_check.py.
