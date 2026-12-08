# Deliverable: the data model, generated from the requirements

Read _shared.md and _stable-ids.md. Output folder: data-model-generated/ (never touch a supplied data model).
This runs only when the project has no data model. A person approves the result in Elixa (the Data model card,
"Approve it as the data model") before the review, the API contracts and the data modeller's report use it, so write
it for that person: a data modeller or an architect must be able to judge it without having been in the room.

## Inputs (paths in inputs.json)
- The requirement stories in effect: docs/requirements/register.json when it exists (it carries people's answers to
  the client questions, an accepted default marked as an assumption), else the stories file of the run.
- The customer's documents (`requirement-documents`), converted in docs/inputs/*.md: their tables of stored data,
  records, fields, states, identifiers and worked examples are the first source of every entity.
- The architecture answers: .elixa/architecture.json (answers, their notes, accepted other constraints). They decide
  the database engine, one database or one per service, how services own data, tenancy, retention. Read them by the
  rule in _shared.md ("Architecture answers"): a mandatory answer on its default is marked ASSUMED once; an optional
  default is used silently. `engineering` holds the migration tool (F2), audit columns (F5) and time (F6).
- docs/deliverables/nfr-baseline.json (volumes, retention, audit) and, when it exists, the approved prototype (its
  screens show which fields people see and enter).
- request.notes: standing decisions (for example which document wins a conflict).

## Rules
1. **Nothing without a source.** Every entity, field, state and rule cites where it comes from: a story id, a document
   and heading, a question id with its answer, or an architecture answer id. A field the model needs that no source
   names (a primary key, a version number, a created_at) is allowed when it follows from a rule, and says which.
   Anything else is marked ASSUMED with the reason.
2. **People's answers win.** An answered question (or an accepted default) shapes the model as answered: where the
   answer drops something a document describes (for example a hold with an expiry, a deny list, separate Test and Live
   copies), the model leaves it out and says so in "Left out on purpose", naming the question. Never bring a dropped
   concept back under another name.
3. **Open questions stay open.** Where an open question changes the model, model the default, mark the place with the
   question id, and say in one sentence what changes if the client answers otherwise.
4. **Money and counting are exact.** Amounts as integer cents or NUMERIC with a stated scale; the rounding rule from the
   documents; counters that enforce limits are safe under concurrent orders (say how: a row lock, a conditional update,
   a unique key) and idempotent where the documents require it (the same order id gives the same result).
5. **History is kept.** Where the documents require immutable versions, approvals or an audit trail, the model makes it
   impossible to change a saved version (a new row, never an update) and records who and when.
6. Plain names (snake_case, singular table names), one meaning per name; the documents' own words where they have one.

## Write
- **data-model-generated/DATA-MODEL.md**, in plain English (SEDFP):
  1. What this model is for, what it was generated from (with the run id), and what a person approving it should check.
  2. First principles: what the system stores and why (a short paragraph per area: configuration, codes and limits,
     orders and redemptions, catalog copy, testing, audit).
  3. Ownership: which service owns which tables, as the architecture answers say (or ASSUMED).
  4. Entities: for each, its purpose, its fields (name, type, null or not, meaning, source), keys, indexes that the
     stories' searches need, its states and the allowed moves between them, and its rules.
  5. The stored JSON documents, when a rule is kept as JSON (the promotion version, for example): their shape with one
     filled example taken from a document's worked example.
  6. Left out on purpose (with the question or document that decided it) and Assumptions (ASSUMED items, one line each).
  7. Open questions that touch the model, with what would change.
- **data-model-generated/schema.sql**: PostgreSQL definitions for every table (CREATE TABLE with keys, checks and
  indexes), in dependency order, runnable on an empty database. No data.
- **data-model-generated/TRACE.md**: story id → the entities and fields it needs (every Must story appears; a story that
  needs no stored data says so); every stored-data record a document lists → its entity, or why it has none; every
  answered question that shaped the model → where.
- **data-model-generated/model.json**: `{entities: [{name, service, purpose, fields: [{name, type, nullable, source}],
  states, rules, sources}], left_out: [...], assumed: [...]}` for the stages that read the model by program.

## Verify before you return
- When `psql` is on this machine and a local PostgreSQL answers, create a throwaway database
  `elixa_dm_check_<run id with - replaced by _>`, load schema.sql into it, then drop the database (each command on its
  own, not chained with `&&` after a removal). Report the result; when PostgreSQL is not available, say so: never claim
  the schema loads without having loaded it.
- Every Must story is in TRACE.md; every entity has a source; every ASSUMED item is listed once in section 6.
- **Its own check** (the separate data-model review is retired since 2026-12-08, Elixa
  docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3): every field, status and calculation a Must story needs is
  in the model (supported, or a question); when a prototype exists, every value a screen shows or enters has its
  column, and a screen state (draft, approved, refused) its status value. Write the misses into section 6 as
  questions, never leave them to a later review.

Return: the entity count by service, the Must stories traced, what was left out on purpose and why, the ASSUMED items,
the open questions that touch the model, and whether schema.sql loaded.
