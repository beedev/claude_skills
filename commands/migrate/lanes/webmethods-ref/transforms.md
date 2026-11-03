# webMethods → Boomi — transform mappings

The webmethods lane loads this file at `/migrate run` Step 4 (transform), when turning each flow service, adapter, record and trigger into Boomi components.

## Contents
1. Flow Step → Boomi Shape Mapping — each flow step → Boomi shape, BRANCH and try/catch idioms, disabled steps, what not to build
2. Flow Steps — read the parsed tree, not the raw XML — how to read the parsed flow tree
3. Adapter Service → Database Connector — JDBC adapter → connector + operation
4. Source Type → Target Artifact — each webMethods unit type → Boomi artifact, dedup rule
5. Per-Unit Transform Guidance — per unit type: flow service, adapter service, record, trigger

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
