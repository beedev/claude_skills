# /migrate — Learned Rules
<!-- Auto-maintained by the learning capture step. Max 30 rules. -->
<!-- Rules promoted after 2+ occurrences. Demoted after 5 migrations without trigger. -->
<!-- Each rule is tied to a gate (the skill step where it must be checked). -->

## Gate: init/architecture

- [ ] **R1: PK strategy from source data model** — Check original data model diagrams (ER, VSAM key definitions) before generating entities. Use business keys as PKs where source uses them. Only surrogate IDs for encrypted fields or composites. Document PK strategy in architecture doc. Share SAME strategy in entity + SQL generation prompts.
  - *Source*: Entity-schema mismatch — surrogate `id` vs business key PK (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

- [ ] **R2: Trace batch pipeline data flow** — For batch programs, trace full chain: which program writes → which intermediate file → which program reads. Every inter-program data store (TCATBAL, reject files, daily input) MUST become an entity in Foundation. Missing intermediate stores break downstream pipelines.
  - *Source*: TCATBAL ledger missing broke interest calculation pipeline (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

## Gate: run/generation

- [ ] **R3: Explicit subagent file paths** — When delegating code generation to subagents, ALWAYS include 2-3 full file path examples (e.g., `<output_dir>/src/main/java/com/example/service/FooService.java`). After subagent completes, verify files exist in expected location. If build says "UP-TO-DATE" after big generation, files may be in wrong directory.
  - *Source*: MVP 4 wrote 49 files to `backend/src/` instead of `src/` — invisible 0% accuracy (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

- [ ] **R4: PK strategy shared across prompts** — Entity generation prompt and Flyway SQL prompt MUST both receive the same PK strategy (from R1). Never let two agents independently choose surrogate vs business key.
  - *Source*: Parallel agents chose different PK strategies (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

- [ ] **R15: MAP component for field-heavy transformations** — When source has MAP steps with >5 field mappings (MAPCOPY/MAPSET operations), generate a Boomi MAP component with proper fromProfile/toProfile references — NOT a Groovy DataProcess. MAP components require: (1) source and target JSON Profiles pushed first with real componentIds, (2) field-level mappings using isMappable keys from profiles. Flattening MAPs to Groovy loses field traceability and Boomi GUI visibility.
  - *Source*: Invoice transfer 62 MAP-COPY operations flattened to Groovy, 400 field mappings invisible in Boomi (gates-invoice-transfer 2026-05-23)
  - *Hit count*: 2 | *Last triggered*: 2026-05-23

## Gate: init/clustering

- [ ] **R12: Cross-package stubs in Foundation MVP** — When lane detects external/cross-package dependencies (e.g., webMethods `active_calls` to other packages), generate interface stubs with documented I/O contracts and place them in MVP 0 (Foundation). Each stub MUST: (a) have input/output DPPs matching the caller's pipeline, (b) include the original qualified service name in comments, (c) compile so downstream MVPs can reference it. Never silently omit a cross-package call — stub it or document why it's excluded.
  - *Source*: Invoice Transfer had 4 cross-package deps (getToken, createDefaultHeader, handleError, processInvoiceAcknowledgeData) — call trees terminated at package boundary without stubs (gates-invoice-transfer 2026-05-19)
  - *Hit count*: 1 | *Last triggered*: 2026-05-19

- [ ] **R13: Error handling parity for shared error handlers** — If source calls a cross-package error handler, generated Boomi process MUST include catcherrors shape. Catch path: Groovy(set dpp_errorMessage, dpp_sourceService) → processcall(handleError) → Stop(continue=false). A flat linear process omitting catcherrors when source has error handling is a BLOCKING defect.
  - *Source*: processInvoiceAcknowledgeData generated without handleError (gates-invoice-acknowledge 2026-05-23)
  - *Hit count*: 2 | *Last triggered*: 2026-05-23

- [ ] **R14: Registry feedback loop — reuse before build, IDs resolved, mandatory write-back** — Before generating Boomi XML, read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json` or CHECKPOINT.md `## Shared Components`. Three obligations: (1) **Resolved IDs** — every processId, connectionId, operationId for shared components must be real UUIDs; empty strings cause broken runtime references. (2) **Reuse before build** — never generate a component whose `business_function` already exists as a `canonical` entry; wire its `componentId` instead of rebuilding (that would be a duplicate). (3) **Mandatory write-back** — the run is not complete until the registry is updated: standalone business functions auto-promoted to `canonical`, `reused_by` appended for reused ones, `last_updated` stamped. A push that stops early still writes back what was pushed (the registry must never go stale).
  - *Source*: postInvoiceAcknowledge had empty operationIds for 3 shared operations (gates-invoice-acknowledge 2026-05-23); registry frozen at 2026-05-23 because Step 7 write-back was the skippable last step (2026-08-12)
  - *Hit count*: 2 | *Last triggered*: 2026-05-23

## Gate: run/completeness

- [ ] **R16: Transform completeness — every source file accounted for** — After generating output for an MVP, reconcile: every source file in `functional_mvps.file_ids` must map to either (a) an output artifact in output_files, (b) dead code in CHECKPOINT.md, or (c) a documented no-artifact exclusion with reason (empty stub, config-only, cross-package, no target equivalent). "Evaluate" is NOT a valid final state. Unaccounted source files silently deflate accuracy scores.
  - *Source*: 4 active webMethods units (mapInvoiceLines, SchedulerService, 2 triggers) assigned to MVP but no output generated, left as "Evaluate" — discovered during post-push accuracy review (gates-invoice-transfer 2026-05-23)
  - *Hit count*: 2 | *Last triggered*: 2026-05-23

## Gate: run/compile

- [ ] **R5: Foundation bootRun test** — For Foundation MVP (MVP 0) ONLY: after compile passes, also run the application (`bootRun` / `npm run dev`) to verify: Flyway migrations execute, Hibernate schema validation passes, application context loads, seed data accessible. Kill after successful startup. Compile cannot detect entity-schema mismatches.
  - *Source*: `compileJava` passed but `bootRun` failed with "missing column [id]" (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

- [ ] **R6: Verify generated files exist** — After each subagent completes generation, run `find <output_dir>/src -name "*.java" | wc -l` (or equivalent) and compare to expected count. If count doesn't increase, files landed in wrong location.
  - *Source*: Gradle "UP-TO-DATE" masked missing MVP 4 files (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

## Gate: compare/report

- [ ] **R7: Report format matches UI parser** — MIGRATION_ACCURACY.md MUST use exact format: `### MVP N: Name` sections, `#### PROGRAM → \`target/path\`` headers, `| Paragraph | Status | Note |` tables with status tokens (✅ ⚠️ ❌ 📝), `**Bugs:**` sections with `- [SEVERITY] description`. Fixed bugs: `- ~~[SEV] desc~~ ✅ **FIXED**`. No `---` horizontal rules inside program blocks (parser treats `-` prefix as bug item).
  - *Source*: AccuracyPanel parser couldn't render report, `---` parsed as empty bug (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16

## Gate: run/test-data

- [ ] **R10: COBOL PIC width in test data** — Before writing test data for any COBOL program, extract the exact PIC X(nn) width from the FD section (not WORKING-STORAGE). The same logical field (e.g., `product_id`) can have different widths across programs (PIC X(04) in sequential files, PIC X(05) in VSAM). Truncated IDs cause lookup misses that look like "product not found" bugs.
  - *Source*: `"T01"` (3 chars) truncated to `"T0"` by PIC X(02); `"P0001"` truncated to `"P000"` by PIC X(04) vs VSAM PIC X(05) (lema01 2026-03-27)
  - *Hit count*: 1 | *Last triggered*: 2026-03-27

- [ ] **R11: Per-program comparison operator verification** — For every COBOL program involving QOH/inventory/quantity comparisons, verify the exact operator (`>` vs `>=`) by reading the source IF statement. Programs with identical names (ORDERMGMT vs CALCBILL, VSS vs VSAMORD) deliberately differ. Wrong operator is a business logic bug not caught by structural tests.
  - *Source*: 5 programs with 3 different operators: ORDERMGMT/VSS/ORDCOMP use `>`, CALCBILL/VSAMORD/SUBPGM use `>=` (lema01 2026-03-27)
  - *Hit count*: 1 | *Last triggered*: 2026-03-27

## Gate: compare/scoring

- [ ] **R8: Source-first scoring** — NEVER score accuracy without pulling actual source via `codeloom_get_source_unit` for EVERY program. Wait for ALL comparison agents to complete before writing reports. Score = matched_constructs / total_constructs. If source not read, score is UNKNOWN.
  - *Source*: Hallucinated 89% accuracy when actual was 62% (carddemo 2026-03-15, 2026-03-16)
  - *Hit count*: 2 | *Last triggered*: 2026-03-16

## Gate: run/seed-data

- [ ] **R9: Seed data E2E verification** — After Foundation MVP, verify seed data works: generate bcrypt hashes programmatically (don't copy-paste), test login endpoint, verify enum values match JPA `@Enumerated` strategy (STRING vs ORDINAL).
  - *Source*: Bcrypt hash didn't match "admin123", UserType 'A' vs 'ADMIN' (carddemo 2026-03-16)
  - *Hit count*: 1 | *Last triggered*: 2026-03-16
