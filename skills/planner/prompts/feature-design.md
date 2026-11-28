# Deliverable: a feature design for each complex feature

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). Output: docs/deliverables/feature-designs/ (one file per
design, `FD-nn-<short-name>.md`, ids FD-… stable across runs) and `docs/deliverables/feature-designs/index.json`.

**Why this exists** (Bharath, 2026-11-24, Elixa tasks/todo.md 5a item 20: the copilot's design "was not solid"). The
architecture says which parts exist and how they meet; a story says what a person needs. Between the two, for a
feature with moving parts, a developer still has to decide the call order, what is sent to an outside service, what
happens when it fails, and which shared layers it uses. In PromoEngine v3 each row's builder decided that alone, and
the results did not hang together. The builder now parks every row of a complex feature until its design exists
(its process check reads index.json), so this document is what lets those rows be built.

## Inputs (paths in inputs.json)
The stories in effect (docs/requirements/register.json when it exists), the architecture in effect (with
architecture-generated/: ARCHITECTURE.md, its section 13 cross-cutting layers, and architecture.json), the API
contracts docs/deliverables/api/*.yaml, the data model in effect, docs/deliverables/threat-model.md, the prototype's
screens, the decisions in .elixa/decisions.json, and any feature design the customer supplied (docs/inputs/*.md):
a supplied design is the design; you list it in index.json with its own path and write no second one, only the gaps
it leaves, as a short file of their own.

## Which features are complex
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

## Each design (SEDFP: plain English, every term explained once; at most about 6,000 characters, because the
builder's pack carries a document up to that size; split a bigger feature into two designs)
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
6. **The layers it uses**: which cross-cutting layers of section 13 (by id) and how (for example: ai-gateway
   `complete` with schema X; audit `record` inside the same transaction; scheduler lock for the nightly job). It
   never writes its own version of one.
7. **Money and security points** (when those kinds apply): the rounding rule and where it is applied; the grant
   checked and where; the threats (TM- ids) this design carries.
8. **How it is tested**: the acceptance criteria it serves, the tests a developer writes first (a fake for the
   outside service; a measured set for AI, with its pass mark), and what is out of scope.
9. **Open questions**: what only a person can answer, each with your recommendation; a row waits on a blocking one.

## index.json
`{"designs": [{"id": "FD-01", "title", "kinds": [..], "stories": ["DR-005", ..], "file":
"docs/deliverables/feature-designs/FD-01-card-capture.md", "supplied": false}], "notComplex": [{"story", "why"}]}`.
Paths are relative to the planning folder. `notComplex` lists every story that looks complex at first sight but is
not, with why (for example "reads the directory with an existing grant; no outside call"). When no feature is
complex, `designs` is `[]`: the builder reads an empty list as a decision, and a missing file as no decision.

## Verify before you return
Every story of a complex kind is in a design or in `notComplex`; index.json parses and every file exists; every
operation and table a design names exists; every layer named is in section 13; each file is under about 6,000
characters.

Return: the designs (id, title, kinds, stories), the stories judged not complex, and the open questions.
