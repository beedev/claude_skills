# Deliverable: the solution architecture, generated from the requirements

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). Output folder: architecture-generated/ (never touch a supplied
architecture document). This runs only when the project has no architecture document. A person approves the result in
Elixa (the Architecture input card, "Approve it as the architecture") before the API contracts, the feature designs and
the decisions use it, and the builder designs every story within it. Write it for that person: an architect who was
not in the room must be able to approve or reject it from this document alone. Never copy another project's
architecture; build this one from this project's sources.

**Patterns only, written once** (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3). This is the
foundation: it holds what every feature follows, so that a new feature never reopens it. The test: **if a new feature
means adding a line here, it does not belong here.** So: the stack, the parts, the layers, the technical patterns
(how ANY request, job, outside call or error moves), the security pattern, deployment, the non-functional baseline,
the test strategy and the main risks. Never a feature's flow: a feature's call order is in its feature design, and the
journeys across features are the key-flow list of the design index.

## Inputs (paths in inputs.json)
- The stories in effect: docs/requirements/register.json when it exists (with people's answers to the client questions;
  an accepted default is an assumption), else the run's stories file.
- The architecture decisions: .elixa/architecture.json (answers, notes, accepted other constraints), read by the rule
  in _shared.md ("Architecture answers"). Design within every binding answer; a mandatory answer on its default goes
  in the assumptions list once; optional defaults are used silently and listed once, in an appendix "Defaults in
  use" (id, question, value), nowhere else. A `contradictions` entry, or a contradiction you find, is a question,
  never a silent pick.
  - **Derive what the requirements show** when nobody answered: A3 (business areas: the vocabularies the stories
    use) and A4 (a part released or scaled on its own: who calls what, and how often). Write the derived value with
    its reasoning and the stories it rests on, in the forces (section 2); the person confirms it by approving this
    architecture.
  - **N2, how the code reaches the models** (when N1 is not "no"): with the LLM gateway answer, the gateway is one
    module of the application that every model call goes through. It speaks the OpenAI-compatible API, picks the
    model per purpose from configuration, falls back to a second model, holds the time-out and its own thread pool
    (N7), the token caps (N8) and stamps the prompt and model versions on every result (N11). No feature calls a
    model or holds a key except through it.
  - `engineering` and `nfr` are not architecture: cite them only where a part depends on one.
- The data model in effect (supplied, or data-model-generated/ when a person approved it, or generated this run), the
  prototype in effect (its screens and personas), docs/deliverables/nfr-baseline.json, the requirements' "who may do
  what" (docs/analysis/requirements-documents.md), the customer's documents converted in docs/inputs/*.md (their own architecture statements, flows
  and integrations), and request.notes (standing decisions).

## Write architecture-generated/ARCHITECTURE.md (SEDFP: plain English, every term explained once)
1. **Purpose, readers, scope**: what this system is for, who reads this, what is in and out (and the POC versus the
   production target where the documents distinguish them).
2. **First principles: the forces.** The few facts about this problem that shape the design (for example: which path is
   latency-critical, which writes must be strictly consistent, what volumes arrive in bulk, what must be explainable
   after the fact, which parts change at different rates). Each force cites its source (a story, a document section, an
   answer). Then what the forces rule out.
3. **The parts.** As the pattern answer (B1) decides: the modules of one application, or the services. For each: its
   job, the tables it owns (from the data model), the operations it offers, what it calls, how it scales, and how it
   fails and what the user sees then. Then **why this split**: why not fewer, why not more.
4. **Every other component** (database, cache, identity, files, messaging, observability, delivery): its purpose, the
   alternative rejected and why, and its behaviour when it is down. Only components the answers or the stories need.
5. **The whole picture**: one component diagram.
6. **The technical patterns**, each as a sequence diagram plus the steps in words, in terms of the parts and layers,
   never of a feature: how a request moves (screen → API → the access check → the part → the database → the answer),
   how an error moves (where it is caught, its one format, what is logged, what the person sees), how background
   work moves (scheduled or queued: start, lock, retry, failure), how an outside call moves (time-out, retry, what
   happens while it is down), and any other the answers need (events, file uploads, imports). A feature follows these;
   it never adds one. Ids P-1, P-2, ...
7. **Generative AI, when N1 says the system uses it**: the module that calls the model and the only modules that may
   reach it (N4; the deciding path never can); the model client through the OpenAI-compatible API with base URL, key
   and model name from configuration (N2), so the provider (N3) changes by configuration; what is sent and what never
   is (N5), the region and retention (N6); time-out, its own small pool of threads and the behaviour without AI (N7);
   cost limits (N8); structured output validated by the server and the repair limit (N9); prompt and model versions in
   the audit (N11); the human control (N12); and its pattern as a sequence diagram. The quality bar (N10) goes to section 8.
8. **How each quality is met.** First the **security pattern**, decided now because retrofitting it costs every
   feature: sign-in and sessions, how authorisation is checked and where the permission rules (the requirements'
   "who may do what") are enforced, the trust boundaries (what comes from outside and is checked where), secrets
   (where they live, who reads them), and customer separation (when there is more than one customer or tenant). Then
   the **non-functional baseline**: each NFR- criterion of docs/deliverables/nfr-baseline.md with the part or pattern
   that meets it and how it is measured: performance, availability (with the recovery answer, even when it is
   "none": say what that means), traceability, observability, resilience, accessibility.
9. **Environments and deployment**, as the answers say.
9a. **Test strategy**: the levels and who writes each (a unit test per story, including the contracts its design
   names under "Touches existing code"; the blind tester's integration tests per sprint, through the API or the
   screen; one smoke test per key flow, at each sprint end and each increment's start; the full suite only on a
   person's request), the tools for this stack, the fakes for each outside service, and the test data (where it
   comes from, how it is reset).
9b. **Main risks**: at most five, the ones that would change the design or the plan (an outside system, a volume, a
   rule nobody has confirmed), each with what lowers it and the sign that it is happening. No risk register.
10. **Decisions and open questions**: the design choices made here (D-01…, stable), each with its reason and the answer or
   story it rests on; the open questions with what would change.
11. **Architecture compliance** (Bharath, 2026-11-17: "anything non-compliant, re-architect or redesign till
   compliant"). One row per binding constraint: every answer with `binding: true` in .elixa/architecture.json, every
   accepted other constraint, and every accepted decision in .elixa/decisions.json the design rests on. Columns: id,
   the constraint (the question and its answer, or the rule), **Compliant** or **Not compliant**, where the design
   meets it (the section and part, pattern or component), and how, in one plain sentence. The design is written so that
   every row is Compliant: when a row would not be, change the DESIGN until it is, never the row and never the
   constraint. A constraint that cannot be met without breaking a requirement or another constraint is a
   contradiction: the row says "Conflict" with the question you raise (section 10), never a quiet deviation.
   Optional defaults are not rows; they stay in the appendix "Defaults in use".
12. **Glossary.**
13. **Cross-cutting layers** (Bharath, 2026-11-24: the layers "like caching auth" must be taken care of; Elixa
   tasks/todo.md 5a item 20). The shared plumbing every feature uses and no feature writes again. In PromoEngine v3
   the architecture described these in prose and the code did not follow, so this section ends in a list the
   builder's scripts read. One row per layer: id, name, needed (yes or no), the part that holds it, its job in one
   sentence, and **its rule**: the one sentence a test can check that stops a feature going around it (for
   example "only the ai-gateway module calls a model or holds its key", "no controller calls an outside HTTP client
   directly", "no feature reads the environment; settings come from the configuration class", "no controller builds
   an error body", "only the access module reads the session"). Always decide these six, needed or not, with why
   when not needed: `auth` (sign-in and authorisation), `errors` (one error format), `logging` (logs and traces),
   `config` (configuration and secrets), `cache`, `http-client` (outside calls with time-outs and retries). Add
   `ai-gateway` when N1 is not "no", `audit` when the answers or stories ask for an audit trail, and any other the
   design has (scheduled jobs and their lock, file storage, idempotency, rate limits). Use these ids; a new layer gets
   a short lowercase id. A layer says where a section of this document already describes it, never a second design.

**Diagrams** are Mermaid code blocks (```mermaid): `flowchart` for components, `sequenceDiagram` for patterns. Elixa draws
them in Documents. Keep each one readable: at most about 15 boxes; split a bigger one.

## Also write
- architecture-generated/TRACE.md: every Must story → the parts and patterns that serve it (one that needs nothing special
  points at the part that holds its rules); every answered architecture question → where it shaped the design; every
  stored-data record and every persona or permission rule → the part that enforces it.
- architecture-generated/architecture.json: `{parts: [{id, name, job, owns: [tables], operations, calls}], components:
  [{name, purpose, rejected}], patterns: [{id, name, steps}], decisions: [{id, decision, because, sources}],
  assumed: [...], open: [...], compliance: [{id, constraint, status: "compliant" | "not_compliant" | "conflict",
  where, how}], layers: [{id, name, needed: true | false, part, job, rule, why, sources}]}` for the stages that
  read it by program. `layers` is section 13 exactly (same ids, same rules); the builder's `layer_check.py` reads it
  and fails a sprint while a needed layer has no code, no test or no rule test.

## Verify before you return
Every Must story is in TRACE.md; every part owns tables that exist in the data model (or says it owns none); every
answer marked answered is respected (list any you could not respect, as questions); every row of section 11 is
Compliant or a Conflict with its question, and its "where" really says it; each Mermaid block is syntactically
valid (balanced, one diagram type per block); section 13 and `layers` in architecture.json agree, the six common
layers are each decided (a "no" has its why), and every needed layer has a rule a test can check (not "follow the
pattern", but who may call or import what).

Return: the parts and why that split, the cross-cutting layers (needed and not), the patterns drawn, the security
pattern, the main risks, the decisions with their sources, the ASSUMED items, the
questions, and the compliance count (compliant, conflicts).
