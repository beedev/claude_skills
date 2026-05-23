# Lane Knowledge: webMethods Integration Server → Dell Boomi iPaaS

Framework-specific migration guidance for Software AG webMethods IS packages
to Dell Boomi AtomSphere integration platform.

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

## MAP Step Field-Level Extraction

webMethods MAP steps encode field operations in XML. Extract each individually:

**MAPSET** — assigns literal value: `FIELD` attr → target, `<value name="xml">` → value
**MAPCOPY** — copies field: `FROM` → source, `TO` → target
**MAPDELETE** — removes field: `FIELD` → field to drop (omit from output)
**MAPINVOKE** — calls transformer: `SERVICE` → function, nested DATA → I/O

Field path format: `/fieldName;depth;index` where depth=1 = top-level, index=0 = first.

Extract into mapping table per MAP block:
```
| Operation | Source Field | Target Field | Value/Function | Notes |
|-----------|-------------|-------------|----------------|-------|
| MAPSET    | (literal)   | /persistChange | "true"       | Hardcoded flag |
| MAPCOPY   | /inputId    | /serviceParam  | (direct)     | Pipeline→service |
| MAPDELETE | /tempField  | —              | (drop)       | Cleanup |
```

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

| MVP | Contents | Rationale |
|-----|----------|-----------|
| Foundation | Manifest, config, records, **cross-package stubs** | Shared data contracts + external API stubs |
| Data Access | Adapter services + subprocess wrappers | Database interaction layer → Connector Operations |
| Core Processing | Main process flows, maps, utils, triggers | Business logic orchestration |
| API Integration | HTTP client flows | External API calls |

Dependency order: Foundation → Data Access → Core Processing → API Integration.

## Per-Unit Transform Guidance

### wm_flow_service (flow.xml)
1. Read `metadata.active_calls` → Connector/Sub-Process shapes
2. Read `metadata.step_types` → canvas layout
3. Read `metadata.pipeline_fields` → Process Properties
4. Create Process: one shape per INVOKE, MAP→Map/Groovy, BRANCH→Groovy
5. Wire shapes in flow.xml step order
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

- [ ] Every INVOKE has corresponding Boomi shape
- [ ] All `pub.*` replaced with Groovy (not left as sub-process stubs)
- [ ] JDBC SQL preserved exactly
- [ ] Credentials externalized to Environment Extensions
- [ ] Document types have matching Profiles
- [ ] Pipeline variable flow preserved
- [ ] BRANCH conditions migrated (in Groovy)
- [ ] Error handling preserved (in Groovy try/catch)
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

## Pre-Generation Shared Component Resolution

Before generating process XML, resolve ALL shared component references:
1. Read `migration-output/shared-component-registry.json` (or `## Shared Components` from CHECKPOINT.md)
2. For each cross-package call → look up componentId in registry
3. Generate XML with real componentIds (not empty strings)
4. For handleError: also inject catcherrors structure per Error Handling Parity rule above

## Shared Services Reference Notebook

Reference notebooks provide authoritative I/O contracts for shared components. They are
config-driven via the `reference_notebooks` section in `shared-component-registry.json`:
- `auto_select_when` patterns auto-match against source project name and cross-package deps
- No manual selection needed — init Step 3.11b auto-selects matching notebooks
- run Step 3.5c queries them for DPP wiring, componentIds, and error handling contracts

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

