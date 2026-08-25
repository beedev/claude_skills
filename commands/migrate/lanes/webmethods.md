# Lane Knowledge: webMethods Integration Server → Dell Boomi iPaaS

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

## Flow Step → Boomi Shape Mapping

```
INVOKE SERVICE="<qualified.name>"
  → adapter service: Connector shape (connectoraction)
  → another flow service: Process Call shape (processcall)
  → pub.* built-in: Groovy in DataProcess shape
  → cross-package: separate Process, called via processcall

MAP → Groovy DataProcess shape or Map shape
BRANCH → Groovy script (output 0 documents to stop flow)
SEQUENCE EXIT-ON="FAILURE" → Groovy try/catch in DataProcess
LOOP → Groovy loop or DataProcess split
EXIT $fail → throw new Exception("msg")
EXIT $loop → return (stop processing current document)
```

**This table is mirrored in code** at `codeloom/core/migration/wm_boomi_shapes.py`, which fills the
Target columns of the workbook's Process Steps sheet and section 1.4b of the spec doc. Change both
together or they drift.

### BRANCH is a false friend — never map it to a Boomi Branch shape

A webMethods `BRANCH` is a **switch**: exactly ONE case runs.
A Boomi **Branch shape** is a fan-out: EVERY path runs in sequence, each with a copy of the document.

Same word, opposite behaviour. A process built by matching the names runs every case instead of one,
and it does **not** error — it silently produces wrong data. That is why the rule above says Groovy.
A Boomi Decision shape only tests one true/false condition, so it does not cover a multi-case branch
either.

### Try/catch: read the idiom, not the attribute

webMethods writes try/catch as a **wrapper plus two arms**:

```
SEQUENCE EXIT-ON="SUCCESS"          <- the try/catch WRAPPER  -> catcherrors shape
  SEQUENCE EXIT-ON="FAILURE"        <- the TRY arm            -> inlines into dragpoint 1
  SEQUENCE EXIT-ON="DONE" (or "")   <- the CATCH arm          -> inlines into dragpoint 2
```

Reading `EXIT-ON="SUCCESS"` as "the catch" puts the error handling on the happy path. Identify the
wrapper by shape — a SUCCESS sequence whose first SEQUENCE child is FAILURE — then take the arms in
order. Start the catch arm with a Notify carrying `meta.base.catcherrorsmessage`.

### Disabled steps must not be migrated

Any step or map operation with `disabled: true` is switched off in the source and does not run.
Migrating it changes behaviour. Skip it and record it in the completeness gate as
`INTENTIONAL — disabled in source`, so the gate does not read it as a missing behaviour.

Real example: `pullInvoiceTransfer` step 3.4.1.2 overwrites the live HTTP response with a hardcoded
test payload — and is disabled. `processInvoiceTransferData` carries 6 disabled steps and 67 disabled
operations.

### Two different reasons not to build something

A disabled step is one. The other is a thing that **stops existing** because the target platform
provides it — session setup, hand-rolled batching, pipeline handling. These are not disabled in
the source; they run, and they should not be carried over, because rebuilding them in Boomi
recreates a workaround for a problem Boomi does not have.

`do_not_build[]` on the highway plan is that list. Record each one as
`INTENTIONAL — the platform provides this`, distinct from `INTENTIONAL — disabled in source`.

**Both lists must reach the completeness gate.** Without them the gate reads four deliberate
omissions as missing behaviour, and somebody spends an afternoon proving a decision was a
decision.

## Flow Steps — read the parsed tree, not the raw XML

`codeloom_get_source_unit(unit_id)` returns `metadata.flow_steps` for every `wm_flow_service`: the
flow already parsed into an ordered, nested tree. **Use it.** Do not re-parse `flow.xml` by hand —
that was a workaround for when the parsed form was lossy, and it wastes context on 20,000-line files.

```jsonc
{ "seq": "3.4",              // dotted path: order AND nesting ("3.4.1.2" sits inside "3.4.1")
  "type": "BRANCH",          // INVOKE | MAP | BRANCH | LOOP | SEQUENCE | RETRY | EXIT
  "disabled": false,         // true = switched off in source, do not migrate
  "mode": "switch",          // BRANCH only: "switch" (compare to `switch`) | "labelexpr"
  "switch": "/header/status",
  "children": [
    { "seq": "3.4.1", "type": "SEQUENCE", "case": "200", "is_default": false,
      "exit_on": "FAILURE", "children": [ ... ] } ] }
```

Per-step keys: `service` (INVOKE), `in_array`/`out_array` (LOOP), `exit_on` (SEQUENCE),
`signal` (EXIT), `count`/`backoff` (RETRY). A step that is a child of a BRANCH carries `case` — the
**real condition** guarding it — and `is_default` for `$default`.

`maps[]` holds the field operations, already decoded, in order:

```jsonc
{ "op": "SET",  "field": "/url", "value": "%url%/v1/accountingDocuments?...", "mode": "INPUT" }
{ "op": "COPY", "from": "/access_token", "to": "/auth/token", "mode": "INPUT" }
{ "op": "DELETE", "field": "/response", "mode": "OUTPUT" }
{ "op": "TRANSFORM", "service": "pub.string:objectToString", "order": "0" }
```

- `value` is the real literal (`MAPSET`). It used to arrive empty — endpoint URLs, HTTP methods and
  content types were all blank, so anything relying on them was guesswork.
- Paths are cleaned of webMethods' internal `;type;dim` and `;recordRef` encoding. `raw_field`,
  `raw_from`, `raw_to` keep the original when you need an exact match.
- `mode` says **when** an operation applies: `INPUT` builds the call's input before it runs,
  `OUTPUT` consumes the result after. Ordering the two wrongly breaks the mapping.
- Every op carries `disabled`; an op inside a disabled step inherits it.

Service-level metadata worth reading: `step_count`, `max_depth`, `active_calls`,
`transformer_calls` (MAPINVOKE targets — they are real calls), `disabled_calls`,
`pipeline_fields` (business field names only), `has_try_catch`.

**Size warning:** `flow_steps` for a large service is ~10k tokens of JSON. Pull it per service when
you are generating that service, not for a whole MVP at once.

## Adapter Service → Database Connector

Extract from source: `metadata.sql`, `metadata.connection_name`, `metadata.sig_in`/`sig_out`.
Create: Connection component (per unique pool) + Operation (with SQL) + Profiles (from sig).
setNLS → Groovy pre-query or Connection `initSQL`. FOR UPDATE → transaction boundary.

## Source Type → Target Artifact

| Source Type | Description | Boomi Target |
|------------|-------------|--------------|
| `wm_flow_service` | Flow service with steps | Boomi Process |
| `wm_service` | Service signature (node.ndf) | Merged into parent flow's Process |
| `wm_adapter_service` | JDBC adapter with SQL | Database Connector Operation |
| `wm_record` | Document type | JSON/XML Profile |
| `wm_trigger` | Event/scheduled trigger | Scheduler or Listen Connector |
| `wm_package` | Package manifest | Boomi Component Folder |
| `wm_config` | Key-value configuration | Environment Extensions |

**Dedup rule**: Every `wm_flow_service` (flow.xml) has a paired `wm_service` (node.ndf). Use flow.xml as primary — node.ndf's sig_in/sig_out enriches it but does NOT produce a separate component.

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

## Per-Unit Transform Guidance

### wm_flow_service (flow.xml)
1. Read `metadata.flow_steps` → the ordered, nested tree. This is the canvas: step order is shape
   order, and `children` is containment (what sits inside a loop, a branch case, a try/catch).
   `metadata.step_types` is a histogram — a count, not a layout. Never build a canvas from it.
2. Walk the tree once per step, skipping anything `disabled`:
   - `INVOKE` → Connector / Process Call (see the shape table above)
   - `MAP` → Map component when it has >5 field ops (R15), else Groovy
   - `BRANCH` → Groovy, using each child's `case` as the condition — **never** a Boomi Branch shape
   - `LOOP` → Flow Control over `in_array`, collecting `out_array`
   - `SEQUENCE` → try/catch per the idiom above
   - `EXIT` → Exception (`signal=FAILURE`) or Stop
3. Take connector config from the `maps[]` literals, not from guesswork: `/url`, `/method`,
   `/headers/Content-Type` and friends are real values in `op: SET`.
4. Read `metadata.pipeline_fields` → Process Properties. Choose DDP vs DPP by scope: a value written
   inside one branch arm and read only there is a DDP; a value that must survive across arms is a DPP.
5. Signatures live on the paired `wm_service` unit (node.ndf), not on the flow-service unit — see the
   dedup rule above. Use `sig_in`/`sig_out` for the process's own input/output profiles.
6. Name: `<folder>_<serviceName>`

### wm_adapter_service (node.ndf)
1. `metadata.sql` → Operation SQL
2. `metadata.connection_name` → Connection component
3. `metadata.sig_in`/`sig_out` → Request/Response Profiles
4. One Connection per unique `connection_name`

### wm_record (node.ndf)
1. `metadata.fields` → JSON Profile fields
2. High field_count + used across services → shared Profile Component

### wm_trigger (node.ndf)
1. Has subscriptions → Listen Connector Start
2. No subscriptions → Scheduler Start
3. `metadata.target_services` → Sub-Process calls after Start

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
- [ ] Error handling preserved (catcherrors + the shared handler, per the parity rule below)
- [ ] **Every component carries the `folder_id` the highway plan gave it**
- [ ] **Nothing wired to a component outside `target_root` without it being raised**
- [ ] Error handler parity: source calls handleError → target has catcherrors shape + processcall(handleError)
- [ ] Shared component IDs resolved from registry (no empty processId/operationId/connectionId)
- [ ] Batch size/chunking preserved
- [ ] Config services → Environment Extensions
- [ ] Cross-package calls resolved or stubbed
- [ ] No orphan shapes on canvas
- [ ] NLS/locale settings preserved
- [ ] Audit trail writes in error AND success paths
- [ ] Backup/test services excluded
- [ ] XML compliant (verify against plugin component references)
- [ ] MAP components generated for field-heavy transforms (>5 mappings) — NOT flattened to Groovy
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
Branch shape on the canvas. Read the BRANCH-is-a-false-friend section above.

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

