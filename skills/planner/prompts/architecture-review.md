# Stage A5: Prototype + requirements + data model → architecture

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
Architecture: the architecture document in effect (inputs.json's `architecture` ref: a supplied document, or architecture-generated/ once a person approved it; a new project may have none yet): its parts, components, flows, qualities and decisions (with architecture-generated/, read ARCHITECTURE.md, TRACE.md and architecture.json). You are the reviewer, never the author: do not design what the document lacks, report it. If no architecture document is in effect, say so at the top, review the questionnaire answers alone, and name the missing document as the first gap. Inputs to check it against:
- docs/requirements/stories.json (RS), plus docs/analysis/nfr-persona-gaps.md (non-functional and permission gaps);
- docs/analysis/req-coverage.md (what the prototype shows for each story);
- docs/analysis/data-model-vs-prototype.md (what the model holds, and its conflicts).
Baseline (if present): docs/analysis/architecture-review.md / .json.
For each item, say whether the architecture supports it: **Supported** (name the component, flow or decision), **Partly** (what's missing), **Missing** or **Conflict**.
1. Every RS story that needs something of the architecture: a new flow, API, event, data store, integration, a scale or latency target, availability, a security or permission enforcement point, audit, observability.
2. Every data-model change or conflict the model review recommends (approval and versions, limits per version, roles, audit fields, the trace scope): which component and flow changes.
3. Every prototype capability with no home in the architecture: e.g. AI offer review, Ask PromoEngine, calendar, reports, simulator test export.
4. The document's decisions (D-…): does any requirement, answer or model fact change or settle one?
5. The non-functional evidence plan: for each NFR story, the proof the architecture must produce (a test, a dashboard, a document) and whether it exists.
Write it through docs/analysis/build_architecture_review.py, which writes docs/analysis/architecture-review.md and .json (ids AR-…, stable). Do NOT edit the architecture document itself; list the proposed changes. Where a finding needs a DECISION (not a fix: a gap the architecture leaves open, a conflict between documents, an accepted ADR in .elixa/decisions.json that no longer holds), propose it to Elixa's decision log: load `select:mcp__{{MCP}}__codeloom_propose_decision` with ToolSearch and call it (project id from .elixa/planner.json `elixaProjectId`; `proposed_by` = "run {{RUN_ID}}, architecture review"; `supersedes` when it replaces an accepted ADR; `against` when it goes against an accepted decision or a standing decision in request.notes without replacing it, named with its id: the approval policy never accepts that by itself); cite the ADR id Elixa returns in the AR item. A person accepts or rejects it; never write an ADR file. Return: counts by status, the top 5 architecture gaps, and the decisions affected.

**The architecture questionnaire.** If `.elixa/architecture.json` exists (written from Elixa's questionnaire at
the start of the run), it holds the decisions people made about how the application is built: pattern, isolation
between features and layers, shared parts, data rules, integration, stack, targets, security, operations and
conventions, each `answered`, `default` or `assumed`, and `locked` or not, read by the rule in _shared.md
("Architecture answers"). Design WITHIN the binding ones: never against a locked answer, never silently changing one.
An optional default (`binding: false`) is never a finding. When the architecture in effect is a SUPPLIED document,
add a section **Architecture compliance** to docs/analysis/architecture-review.md: one row per binding constraint
(as architecture-generate.md section 11 describes), Compliant or Not compliant with where and how; every Not
compliant row is also an AR item of severity blocker saying what in the document must change. Report every
contradiction, between two answers or between an answer and a requirement (e.g. 99.99% availability with one
database; a database per feature with a story that reports across three features), as a question for a person.

**Architecture constraints.** If inputs.json lists architecture constraints (e.g. "no Istio, use certificates", "single PostgreSQL database instead of one per service", "use the transactional outbox", "Azure Central US only"), number each as AC-01… (stable across runs) with its source. They are the givens the architecture must respect. This stage is the ANALYSIS the architect report turns into one comprehensive document:
- for each constraint: the design decisions, components and flows it determines (e.g. "no Istio, use certificates" means mTLS by Key Vault-issued certificates loaded by each service, retries by Resilience4j, canary releases by the platform's traffic splitting; "single PostgreSQL database" means one schema and one DB role per service, one failure domain to protect with zone-redundant HA, a read replica and per-service connection limits);
- where a constraint costs a quality: which one, why, and how the design recovers it;
- check everything else in this review (stories, data model, prototype) against the design AS CONSTRAINED.
If a supplied data model is in effect, use it (see inputs.json) instead of the default model.

**Library notes at the pinned versions (Context7).** When `.elixa/stack.json` exists in the planning folder, write
`.elixa/library-notes.md` beside it; the builder's agents read it and call no documentation service themselves.
Rewrite it only when it is missing or a version in stack.json differs from the version it records.
- For each library or framework in stack.json that code is written against (not the database server, the JDK or
  the build tool), resolve its Context7 library id, then query the VERSIONED id `/org/project/vX.Y.Z` matching
  stack.json, else the nearest lower version of the same minor line (4.1.0 for 4.1.2), else of the same major line;
  never the plain id, which serves Context7's default version.
- Per library, in plain words: the version, the Context7 id used, and what code at this version must get right
  for this architecture: configuration properties and their names, APIs removed, renamed or deprecated since the
  previous major version, and the idioms the architecture relies on (security, persistence, migrations, tests).
  Short code shapes, not tutorials. Ask about these topics only.
- Send Context7 only library names and questions, never this project's code, data or requirements.
- If Context7 is not available, write that at the top of the file and leave the sections empty; do not fill them
  from memory.
Name the file in architecture-review.md.
