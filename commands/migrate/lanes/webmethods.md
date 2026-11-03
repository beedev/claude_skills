# Lane Knowledge: webMethods Integration Server → Dell Boomi iPaaS

## Contents
1. Reference Files (Read On Demand) — Groovy patterns, the validated process XML, the init steps
2. Core Transform Table — webMethods concept → Boomi concept, at a glance
3. Boomi Companion Plugin Integration (NON-NEGOTIABLE) — the plugin is the authority for Boomi XML; required reading, push workflow
4. MVP Clustering Guidance — MVP order when there is and is not a highway plan
5. Cross-Package Resolution — resolving references across packages
6. Integration Patterns — common integration shapes
7. Quality Gate Checklist — checks every component must pass, including the lane's learned rules (R13–R15)
8. Error Handling Parity (NON-NEGOTIABLE) — catcherrors and the shared handler
9. The registry is scoped by Boomi account — which registry entries apply to this account
10. Read the highway plan first — it outranks your own judgement — what the highway plan returns and how to act on it
11. Pre-Generation Shared Component Resolution — reuse shared components before generating
12. Shared Services Reference Notebook — prescribed standards and canonical templates
13. Common Pitfalls — mistakes that recur in this migration

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/webmethods-ref/transforms.md` — flow step → shape mapping (BRANCH, try/catch, disabled steps), parsed-tree reading, adapter → connector, source type → artifact, per-unit transform guidance

## Reference Files (Read On Demand)

For all Boomi XML structure, component schemas, and push workflows, see **§ Boomi Companion Plugin Integration** below — the plugin is the primary authority.

When writing Groovy scripts for DataProcess shapes, Read the patterns file:
```
Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-groovy-patterns.md
```

For structural reference of a validated process, Read:
```
Read: ~/.claude/commands/migrate/lanes/webmethods-ref/boomi-validated-process.xml
```

At `/migrate init` Step 3.10 and 3.11e (registry, reuse plan, Boomi standards), Read:
```
Read: ~/.claude/commands/migrate/lanes/webmethods-ref/init-steps.md
```

---

## Core Transform Table

> **A client standards profile outranks this table.** The Groovy-first mappings below are the
> general answer for webMethods → Boomi. Where `config/standards/<profile>.yaml` sets
> `no_groovy.enabled` — Gates does, section 7.7 — the native shape wins and Groovy needs a
> stated justification. Branching in particular: prefer a map function or a Decision, and see
> *Decision points become field rules* below for what the highway hands you.

| webMethods Concept | Boomi Equivalent | Notes |
|-------------------|-----------------|-------|
| Flow Service (flow.xml) | Boomi Process | Each flow → one process canvas |
| INVOKE step | Connector shape / Sub-Process Call | adapter → connector, flow → sub-process |
| MAP step | Map shape / Groovy | Drag-and-drop field mapping + Groovy functions |
| BRANCH step | Groovy script | Handle ALL branching in Groovy (avoid Decision shapes) |
| SEQUENCE step | Groovy try/catch | SEQUENCE with exit-on=FAILURE → Groovy try/catch |
| LOOP step | Groovy loop / Flow Control | Split action or Groovy iteration |
| EXIT step | Stop shape / throw Exception | EXIT $fail → throw; EXIT $loop → return |
| Adapter Service (JDBC) | Database Connector + Operation | Connection + SQL profile |
| Document Type (wm_record) | JSON/XML Profile | Profile defines data shape |
| Trigger (broker) | Scheduler Start / Listen connector | Scheduled → Scheduler; event → Listen |
| Pipeline variable | Process Property / DPP | Static → Process Property; dynamic → DPP |
| pub.* services | Groovy scripts | See pub.* table in boomi-groovy-patterns.md |
| Config service | Environment Extensions | Per-environment config |

## Boomi Companion Plugin Integration (NON-NEGOTIABLE)

The Boomi Companion plugin is the PRIMARY authority for all Boomi XML structure.
This lane provides ONLY migration-specific knowledge:
- Source→target mapping decisions (what webMethods concept becomes what Boomi concept)
- Cross-package resolution and shared component wiring
- Migration-specific Groovy patterns (pub.* replacements)
- Error handling parity enforcement

### Resolve Plugin Path
At session start, resolve `<skill-path>`:
```
<skill-path> = ~/.claude/plugins/cache/boomi-companion/bc-integration/1.0.0/skills/boomi-integration
```
Verify: `ls <skill-path>/SKILL.md` must exist.

### Required Reading Before Generating ANY Boomi XML
1. `<skill-path>/references/BOOMI_THINKING.md` — development philosophy (ALWAYS read)
2. `<skill-path>/references/components/process_component.md` — process XML structure (ALWAYS read)
3. Component-specific reference for EACH artifact type being generated:
   - JSON Profile: `<skill-path>/references/components/json_profile_component.md`
   - MAP: `<skill-path>/references/components/map_component.md` + `map_component_functions.md`
   - DB Connection: `<skill-path>/references/components/databasev2_connection_component.md`
   - DB Operation: `<skill-path>/references/components/databasev2_connector_operation_component.md`
   - REST Connection: `<skill-path>/references/components/rest_connection_component.md`
   - REST Operation: `<skill-path>/references/components/rest_connector_operation_component.md`
4. Step-specific reference for EACH step type used in processes:
   - Try/Catch: `<skill-path>/references/steps/try_catch_step.md`
   - Map Step: `<skill-path>/references/steps/map_step.md`
   - Set Properties: `<skill-path>/references/steps/set_properties_step.md`
   - Data Process: `<skill-path>/references/steps/data_process_step.md` + `data_process_groovy_step.md`
   - Process Call: `<skill-path>/references/steps/process_call_step.md`
   - Decision: `<skill-path>/references/steps/decision_step.md`
   - DB Connector: `<skill-path>/references/steps/databasev2_connector_step.md`
   - REST Connector: `<skill-path>/references/steps/rest_connector_step.md`

### Profile-First Development (plugin philosophy)
- Create JSON/XML profiles BEFORE creating MAP components
- MAP components require `fromProfileId` and `toProfileId` as real pushed componentIds
- Push profiles first, extract componentIds, then generate MAPs referencing them
- Every Document Type in source (wm_record) → JSON Profile in Boomi

### Push-as-you-go Workflow (replaces hand-rolled curl)
Use plugin CLI tools:
1. `bash <skill-path>/scripts/boomi-component-create.sh <file>` — blanks componentId, pushes, extracts ID, updates local XML
2. `bash <skill-path>/scripts/boomi-component-push.sh <file>` — hash-based change detection for updates
3. Push order: Profiles → Connections → Operations → Maps → Leaf Processes → Entry Processes
4. After each push: componentId is written back into local XML by the CLI tool
5. Wire downstream references using the returned componentId before pushing dependents

### Workspace Organization (plugin convention)
Output directory structure uses plugin's component-type identifiers:
```
src-boomi/
├── profile.json/         ← JSON profiles
├── connector-settings/   ← Connections
├── connector-action/     ← Operations
├── transform.map/        ← Maps
└── process/              ← Processes
```

## MVP Clustering Guidance

**If the group has been through the highway, the order is already computed** — take it from
`build_order` on each component of `codeloom_get_highway_plan`. It ranks by how many interfaces
are blocked on each piece, which is the only ordering that matters: interface two cannot `LINK`
to something interface one has not built yet, and nothing enforces that but you.

Build every `BUILD` row in ascending `build_order`, and do not start a `LINK` row until the
interface named in `built_by` has been pushed.

Where there is no highway plan, fall back to the shape below.

| MVP | Contents | Rationale |
|-----|----------|-----------|
| Foundation | Manifest, config, records, **cross-package stubs** | Shared data contracts + external API stubs |
| Data Access | Adapter services + subprocess wrappers | Database interaction layer → Connector Operations |
| Core Processing | Main process flows, maps, utils, triggers | Business logic orchestration |
| API Integration | HTTP client flows | External API calls |

Dependency order: Foundation → Data Access → Core Processing → API Integration.

## Cross-Package Resolution

- Same Boomi environment → Sub-Process Call (processcall shape)
- Different environment → HTTP Client Connector
- Unresolved (single-package migration) → stub Sub-Process
- `pub.*` / `wm.*` / `tundra.*` → Groovy replacement (NEVER sub-process)

All cross-package stubs go in **Foundation MVP** (MVP 0) with:
- Compilable structure (3 shapes: Start → Groovy TODO → Stop)
- Original service name and I/O contract documented
- Naming: `stub-<package>-<serviceName>`

## Integration Patterns

| wm Pattern | Boomi Pattern |
|-----------|---------------|
| Pub/Sub | Listen Connector → Process → Sub-Process chain |
| DB Adapter | Database Connector (Connection + Operation + Profiles) |
| HTTP Outbound | REST Connector (Connection + Operation + dynamic auth) |
| Batch Processing | Groovy batch splitting + Flow Control |
| Error Tracking | Process Reporting + DB Connector audit trail |
| Retry | Connection-level retry or Groovy retry loop |

## Quality Gate Checklist

**Groovy is not a free choice.** This checklist used to say "replace with Groovy" three times.
Where a standards profile bans it — Gates section 7.7: *"Groovy scripts often create maintenance
challenges and can become significant points of failure. Any Groovy usage must be justified
during code review"* — reach for the native shape first: a Map function, a Business Rules shape,
a Decision. Use Groovy only where nothing native does the job, and say why in the run notes so
the review has something to review.

Run `/boomi-standards-check` against the generated XML before pushing. The rules are in
`config/standards/<profile>.yaml`; the check is not a formality, and it is cheaper than a push.

- [ ] Every INVOKE has corresponding Boomi shape
- [ ] All `pub.*` resolved — a native shape where one exists, Groovy only with a stated reason
- [ ] JDBC SQL preserved exactly
- [ ] Credentials externalized to Environment Extensions
- [ ] Document types have matching Profiles
- [ ] Pipeline variable flow preserved
- [ ] BRANCH conditions migrated — as map functions or a Decision, not a Branch shape
- [ ] **Every component carries the `folder_id` the highway plan gave it**
- [ ] **Nothing wired to a component outside `target_root` without it being raised**
- [ ] **R13 — error handler parity**: source calls handleError → target has a catcherrors shape + processcall(handleError), per Error Handling Parity below
  - *Source*: processInvoiceAcknowledgeData generated without handleError (gates-invoice-acknowledge 2026-05-23) · *Hit count*: 2 · *Misses*: 0
- [ ] **R14 — registry loop closed**: shared component IDs resolved from the registry (no empty processId/operationId/connectionId); REUSE before BUILD by `business_function`; the run is not complete until run.md Step 5.5's write-back has updated the registry, even after a partial push
  - *Source*: postInvoiceAcknowledge had empty operationIds for 3 shared operations (gates-invoice-acknowledge 2026-05-23); registry frozen because write-back was the skippable last step (2026-08-12) · *Hit count*: 2 · *Misses*: 0
- [ ] Batch size/chunking preserved
- [ ] Config services → Environment Extensions
- [ ] Cross-package calls resolved or stubbed
- [ ] No orphan shapes on canvas
- [ ] NLS/locale settings preserved
- [ ] Audit trail writes in error AND success paths
- [ ] Backup/test services excluded
- [ ] XML compliant (verify against plugin component references)
- [ ] **R15 — MAP components for field-heavy transforms** (>5 field mappings): a MAP component with real fromProfile/toProfile references (profiles pushed first), not a Groovy DataProcess — flattening loses field traceability and Boomi GUI visibility
  - *Source*: 62 MAP-COPY operations flattened to Groovy, 400 field mappings invisible in Boomi (gates-invoice-transfer 2026-05-23) · *Hit count*: 2 · *Misses*: 0
- [ ] JSON Profiles created for all source document types (wm_record)
- [ ] Profile-first: all MAP components have real fromProfileId/toProfileId (not empty)
- [ ] Push uses plugin CLI tools (boomi-component-create.sh / boomi-component-push.sh)

## Error Handling Parity (NON-NEGOTIABLE)

If source flow service uses a cross-package error handler (handleError or equivalent):
1. Generated process MUST wrap business logic in a Try/Catch shape (`shapetype="catcherrors"`)
2. Catch path MUST: (a) Groovy DataProcess sets `dpp_errorMessage` + `dpp_sourceService`,
   (b) processcall to handleError by componentId from registry/CHECKPOINT, (c) Stop(continue=false)
3. Verify: grep XML for `shapetype="catcherrors"` — zero matches when source uses
   error handler = BLOCKING defect
4. See plugin reference `<skill-path>/references/steps/try_catch_step.md` for correct `catcherrors` XML structure (empty config, two dragpoints)

## The registry is scoped by Boomi account

A `componentId` only means something inside the account it came from. So there is **one registry per
account**, selected by the account in the root `.env`:

```
migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json
```

- **Resolve the account at run time**, from the root `.env` (`BOOMI_ACCOUNT_ID`) — never from a value
  stored in a file. The Boomi environment may be switched at any moment; what is under test is the
  process, not the environment.
- **Read and write the file matching that account.** Switching accounts selects a different registry;
  it never invalidates the current one, and the previous file survives as history.
- **No registry for a fresh account is normal** — create it. An empty registry means "nothing shared
  here yet", not an error.
- **Never carry ids across accounts.** They cannot be translated, only re-resolved: match by
  `business_function` + `io_contract` against the new account's inventory and confirm.

Code path: `codeloom/core/migration/registry.py` (`load_registry()` / `save_registry()`) does this
resolution — use it rather than opening a path by hand.

## Read the highway plan first — it outranks your own judgement

Before resolving anything yourself, ask for the plan:

```
codeloom_get_highway_plan(project_id=<source project>, interface=<package name>)
```

Omit `interface` and it lists the ones this group holds a plan for.

**Its decisions are the plan.** They were made having seen every interface in the group, which
is information no per-interface view has: that five siblings need the same reader, that these two
tables are one contract, that this component must be built before that one can link to it.
Re-deciding is not a second opinion — it discards what you cannot see from inside one interface.

### What it returns, and what to do with each part

| Field | What to do |
|---|---|
| `components[]` | one row per thing this interface needs — see the decision table below |
| `decision_points[]` | the branches that change behaviour: the field, the values, and the constants each case sets. **These become `field_rules`, not shapes.** |
| `logic_mappings[]` | mappings that calculate rather than copy — map functions |
| `do_not_build[]` | what deliberately does not come across. Record each as `INTENTIONAL`. |
| `main_process` | the name of the `[main]` process to generate |
| `target_root` | every component belongs under this folder tree |
| `counts` | a sanity check — read `reuse_outside_target_root` before wiring anything |

Per component, `decision` is one of:

| Decision | What to do |
|---|---|
| `REUSE`  | wire `component_id`. Generate **nothing**. |
| `LINK`   | `built_by` names the sibling interface that builds it — wire the id it gets once that is pushed. **Do not build it here.** |
| `NATIVE` | emit the Boomi-native shape; nothing custom to build |
| `BUILD`  | generate it, to `BOOMI_STANDARDS.md` and into the folder below |
| `SKIP`   | build nothing, and record it as INTENTIONAL in the completeness gate |

### Two flags that change what you do

- **`is_placeholder: true` on a REUSE.** The component exists and its body does not — it returns
  a fixed value. Wire to it, because the contract is real, and record it as still to be built.
  Treating it as finished ships a process that reports nothing.
- **`reuse_outside_target_root: true`.** The component exists, and it sits outside
  `target_root` — in a folder the client's standards do not recognise. Wiring to it ties the new
  build to somebody's earlier scratch work. **Raise it; do not quietly wire it.**

### The destination folder is not optional

Every `BUILD` row carries `folder` and `folder_id`. Boomi takes the destination from the
`folderId` inside the component XML — a component pushed without one does not land where the
standard says, it lands wherever the API defaults to.

```xml
<bns:Component ... folderId="Rjo4Nzc3MTkx" folderFullPath="HTC India/Gates/000 - Reusable Components/Common Read Processes">
```

Use `folder_id` from the plan verbatim. Do not invent one, and do not fall back to a folder name:
names are not unique across an account and the search that resolves them is flat.

### Decision points become field rules

A decision point names the field, the values it is tested against, and the constants each case
sets. That is a conditional mapping rule, and it belongs in a Boomi **map function** — not in a
Branch shape on the canvas. Read the BRANCH-is-a-false-friend section (in `webmethods-ref/transforms.md`).

```
decision_points[0] = {
  "where": "…WebServices:callBaswareAPIForPOLines",
  "asks":  "/TARGET",
  "cases": [{"when": "UPDATE",  "sets": [{"field": "/method", "value": "patch"}], …},
            {"when": "REPLACE", "sets": [{"field": "/method", "value": "post"}],  …}]
}
```

→ *when `/TARGET` is `UPDATE` the operation is PATCH; when `REPLACE`, POST.* Two connector
operations, chosen by a map function on `/TARGET`.

Only points with `differs: true` are returned. A branch whose cases do the same thing is a shape
in the source, not a decision in the design, and building one is transcription.

### Profiles come from the canonical fields, not from guesswork

**This lane has had no source for a profile's fields.** The highway's canonical work is that
source: the shared envelope is separated from each object's own fields, so a profile is the
envelope plus its object's additions rather than a re-derivation per interface. Take the field
list from the *Canonical fields* tab of the highway workbook, or the `canonical` section of the
highway result. A map is bound to its profiles at build time, so both are per object — never
propose a shared one.

### If there is no plan

If `codeloom_get_highway_plan` returns an error for this interface, the group has not been
through the highway. Say so in the run summary and resolve reuse as described below — the reuse
decisions are then the generator's rather than a human's, and that difference should be visible
to whoever reviews the result.

## Pre-Generation Shared Component Resolution

Before generating process XML, resolve ALL shared component references — **reuse before build**:
1. Read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json` (or `## Shared Components` from CHECKPOINT.md,
   which carries the init Decision column: `REUSE <id>` | `BUILD`)
2. For **each component to generate** → look it up in `shared_components` by **`business_function` +
   `io_contract`** (name is only a tiebreaker; fall back to `io_contract.description` on older entries).
   - Match on a `canonical` component → **REUSE**: wire its `componentId`, do **not** regenerate it.
     Never build a new component whose business function already exists as canonical — that is a duplicate.
   - No match → **BUILD** the component to `BOOMI_STANDARDS.md`.
3. Generate XML with real componentIds (not empty strings)
4. For handleError: also inject catcherrors structure per Error Handling Parity rule above

After the push, the loop closes at run Step 7: every standalone business function built here is
**auto-promoted to `canonical`** in the registry, so the next project reuses it instead of rebuilding.

## Shared Services Reference Notebook

Reference notebooks provide authoritative I/O contracts for shared components — and the
**prescribed Boomi standards + canonical process templates** (the `reference_notebooks` entry tagged
`"role": "standards"`). They are config-driven via the `reference_notebooks` section in
`shared-component-registry.<BOOMI_ACCOUNT_ID>.json`:
- `auto_select_when` patterns auto-match against source project name and cross-package deps
- No manual selection needed — init Step 3.11b auto-selects matching notebooks
- run Step 3.5c queries them for DPP wiring, componentIds, and error handling contracts
- init Step 3.11e queries the `role: standards` notebook for naming/error-parity/canonical patterns →
  `BOOMI_STANDARDS.md`, which run Step 3.5d enforces on every BUILD component

When a new shared services package is reverse-engineered, upload the docs to a CodeLoom
knowledge project and add it to the registry's `reference_notebooks` section.

## Common Pitfalls

1. **Pipeline state is implicit** — webMethods carries implicit IData pipeline. Boomi is stateless — explicitly map all variables via DPPs.
2. **MAP flattening** — Don't flatten complex MAP steps into one Groovy. Preserve field-level mapping.
3. **pub.* left as stubs** — `savePipelineToFile`, `stringToBytes` must be Groovy, never sub-process references.
4. **Connection pool vs Connection** — wm pool NAME has no meaning in Boomi — migrate the CONNECTION STRING.
5. **SEQUENCE semantics** — `EXIT-ON=FAILURE` = stop on failure (try/catch). `EXIT-ON=SUCCESS` = stop on success (fallback chain).
6. **Duplicate versions** — Check which version is actually called. `_bkp`, `_old`, dated copies may or may not be active.
7. **Trigger dispatch** — Triggers dispatch via broker, not direct call. Becomes Start → Sub-Process pattern.
8. **Try/Catch shapetype** — Boomi API uses `catcherrors` (NOT `trycatch`). Config `<catcherrors/>` must be EMPTY. Routing via shape dragpoints: first = try path, second = catch path.
