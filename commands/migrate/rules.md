# /migrate — Learned Rules (every lane)
<!-- Auto-maintained by the learning capture step (run.md Step 8). Max 30 rules. -->
<!-- A rule lives here only if it applies to EVERY lane. A rule about one lane goes in that lane's Quality Gate Checklist. -->
<!-- Each gate is checked by the exit checklist of exactly one workflow step (listed in Contents). -->
<!-- Misses = migrations since the rule last triggered. Learning capture increments it; at 5 the rule is demoted (deleted, with a line in LESSONS.md). -->

## Contents
- init/architecture — checked by init Step 4 · R1, R2
- init/clustering — checked by init Step 5 · R12
- run/generation — checked by run Step 4 · R3
- run/compile — checked by run Step 4.5 · R5
- run/seed-data — checked by run Step 4.5 (Foundation MVP only) · R9
- run/completeness — checked by run Step 4.9 · R16
- compare/scoring — checked by compare Step 4 · R8
- compare/report — checked by compare Step 4 · R7

Moved to lanes on 2026-11-03: R10, R11 → `lanes/mainframe.md`; R13, R14, R15 → `lanes/webmethods.md`. Merged: R4 into R1, R6 into R3.

## Gate: init/architecture

- [ ] **R1: One primary-key strategy, from the source data model, shared by every prompt** — Check the original data model (ER diagrams, VSAM key definitions) before generating entities. Use business keys as PKs where the source does; surrogate IDs only for encrypted fields or composites. Write the strategy in ARCHITECTURE.md and pass the SAME text to the entity prompt and the SQL/Flyway prompt — two agents choosing independently will disagree.
  - *Source*: entity-schema mismatch, surrogate `id` vs business key; parallel agents chose different strategies (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0

- [ ] **R2: Trace batch pipeline data flow** — For batch programs, trace the full chain: which program writes → which intermediate file → which program reads. Every inter-program data store (TCATBAL, reject files, daily input) becomes an entity in Foundation. A missing intermediate store breaks the downstream pipeline.
  - *Source*: TCATBAL ledger missing broke the interest calculation pipeline (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0

## Gate: init/clustering

- [ ] **R12: Cross-package dependencies become stubs in Foundation** — When the lane detects calls to code outside this migration (another package, another system), generate interface stubs with documented I/O contracts in MVP 0. Each stub matches the caller's inputs/outputs, names the original qualified service in a comment, and compiles so downstream MVPs can reference it. Never silently drop a cross-package call — stub it or document why it is excluded.
  - *Source*: Invoice Transfer had 4 cross-package deps whose call trees ended at the package boundary with no stubs (gates-invoice-transfer 2026-05-19)
  - *Hit count*: 1 | *Last triggered*: 2026-05-19 | *Misses*: 0

## Gate: run/generation

- [ ] **R3: Generated files land where you expect — prove it** — When delegating generation to subagents, give 2-3 full example paths (e.g. `<output_dir>/src/main/java/com/example/service/FooService.java`). After each subagent finishes, count the files in the expected tree (`find <output_dir>/src -name "*.java" | wc -l` or equivalent) and compare with the expected number. A build that says "UP-TO-DATE" after a large generation means the files went somewhere else.
  - *Source*: MVP 4 wrote 49 files to `backend/src/` instead of `src/`, invisible 0% accuracy; Gradle "UP-TO-DATE" masked it (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0

## Gate: run/compile

- [ ] **R5: Foundation must start, not just compile** — For the Foundation MVP only: after compile passes, run the application (`bootRun` / `npm run dev`) and confirm migrations execute, schema validation passes, the context loads and seed data is readable. Then stop it. Compile cannot see entity-schema mismatches.
  - *Source*: `compileJava` passed but `bootRun` failed with "missing column [id]" (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0

## Gate: run/seed-data

- [ ] **R9: Seed data works end to end** — After Foundation: generate password hashes programmatically (never paste one), call the login endpoint with the seeded user, and check that enum values match the ORM's mapping (e.g. JPA `@Enumerated` STRING vs ORDINAL).
  - *Source*: bcrypt hash did not match "admin123"; UserType 'A' vs 'ADMIN' (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0

## Gate: run/completeness

- [ ] **R16: Every source file accounted for** — After generating an MVP, every file in `functional_mvps.file_ids` maps to (a) an output artifact, (b) dead code in CHECKPOINT.md, or (c) a documented no-artifact exclusion with its reason (empty stub, config-only, cross-package, no target equivalent). "Evaluate" is not a final state — unaccounted files silently inflate the accuracy score.
  - *Source*: 4 active webMethods units assigned to an MVP but never generated, left as "Evaluate" (gates-invoice-transfer 2026-05-23)
  - *Hit count*: 2 | *Last triggered*: 2026-05-23 | *Misses*: 0

## Gate: compare/scoring

- [ ] **R8: No score until every comparison is in** — Wait for ALL comparison agents to finish before writing the report. A program whose source was not read is scored UNKNOWN, never estimated. (The method itself is compare.md's Source-First Methodology.)
  - *Source*: a hallucinated 89% when the real figure was 62% (carddemo 2026-03-15, 2026-03-16)
  - *Hit count*: 2 | *Last triggered*: 2026-03-16 | *Misses*: 0

## Gate: compare/report

- [ ] **R7: The report is parsed by the UI** — MIGRATION_ACCURACY.md follows compare.md Step 4's FORMAT RULES exactly; in particular no `---` rule inside a program block (the parser reads a `-` line as a bug item).
  - *Source*: the AccuracyPanel parser could not render the report; `---` parsed as an empty bug (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16 | *Misses*: 0
