# /wm2b-convert — invariants

Context only. Anything checkable belongs in a gate; anything procedural belongs in a stage.

## The account

- **Throttle every write to 5 seconds or more.** Twelve unthrottled calls locked the account for
  twenty minutes.
- **Boomi has no delete.** A "delete" is a rename or a folder move, and both are the user's call.
  Deleting a folder in the UI removes its **components and the folder**, and every id for them.
- **Creating a component and wiring it are two writes.** Without the second the account holds the
  unwired version.
- **Boomi updates by PUT to `/Component/<id>`** and rejects a body whose `componentId` is blank.
- **The account is the only authority on what the account holds.** Twice, local files and every
  gate agreed on something the account did not have.

- **Boomi permits two components to share a name** and appends ` 2` to the second rather than
  refusing. So a duplicate is created silently, cannot be deleted, and a reviewer opening the name
  gets whichever one the picker lists first. Ask the account whether a name is free BEFORE pushing
  (`scripts/boomi-name-check.py`) — 235 components accumulated in a tree that held 158.
- **A component's id comes from the Companion CLI's sync state, keyed by FILENAME.** That record
  decides the URL a push goes to, and Boomi rejects a body naming any other id
  (`URL ID … does not match Component ID …`). Any ledger of our own must defer to it, never
  contradict it — 36 duplicates came from resolving an id by a component's OLD filename after a
  rename.
- **Moving a component breaks nothing.** References are by component id; `folderId` is location
  only. That is what makes `005 - Backups` a safe home for superseded components, and reversible.
- **Scope every account operation by FOLDER, never by name.** A name matches across every tree in
  the account, so a name-scoped move or check reaches into another group's work.
- **The search inventory files accumulate and never expire.** Read only the newest per folder, or
  a component moved out this morning is still reported as being in the folder it left.

## The platform

- A Boomi map joins two profiles **by numeric key**. A key from anywhere other than the profiles
  being joined maps nothing.
- `catcherrors`, never `trycatch`. First dragpoint is the try arm, second the catch.
- A dragpoint sits at the **target's** inbound port, offset `(-16, +10)`.
- A subprocess ending in `stop` returns no documents; its caller cannot continue past it.
- `Standard Get` runs a statement you supply; `Dynamic Get` builds SQL from the input document.
  The names read backwards.
- A Process Call's output port comes from a declared `<returnpaths>` branch. Without one the shape
  has no output and the canvas shows an unattached stub.

- **A literal newline, carriage return or tab inside an XML attribute value is normalised to a
  single SPACE** by every conforming parser — the XML specification, not a Boomi quirk. Write them
  as `&#10;` / `&#13;` / `&#9;` or a notification body carried byte-for-byte from the source
  arrives as one run-on line, with local files, every gate and the account all agreeing on the
  flattened value.
- **`pub.client:http` is not a platform primitive.** It is the interface's send. Treating it as
  native emitted no shape at all, so two interfaces ran their whole flow, took the no-error arm
  because the response property was never set, and marked their source rows PROCESSED without
  sending anything.
- **A shape drawn on top of another loses its arrows**, because a dragpoint sits on its target's
  inbound port. Graph depth and arm-row do not make a unique cell; claim a free one per shape.

## The environment

- zsh's `.` searches PATH: `. ./.env` works, `. .env` does not.
- macOS is case-insensitive — a rename differing only in case is the same file.
- Killing the backend trips `dev.sh`'s exit trap and takes the frontend with it.
- A multi-line XML value cannot be matched with a single-line pattern. Parse before calling
  something missing.

## Reasons

- **A reason that promises another part of the system does the work is not a reason.** "the REST
  connector call — the connection and operation carry it" was recorded against `pub.client:http`
  as INTENTIONAL; nothing carried it and nothing checked. Where a stage says a step is handled
  elsewhere, name the shape that handles it or emit it here.
- **Verify by CONTENT, never by size.** Two maps can both carry nine rows and map different fields.
  Compare keyed names, key pairs and shape sequences — and compare account copy against account
  copy, since a local-versus-account diff shows serialisation noise and hides the real question.

## Verdicts

`unchecked` is a fourth verdict, and it is not a warning. A **warning** means the rule is not yet
authoritative. **`unchecked` means this check could not look.** Collapsing them cost us twice, in
opposite directions:

- a check that could not tell reported nothing, and two maps with zero mappings reached a client's
  account through five green gates;
- a check that lost its inputs turned its own blindness into findings — run without
  `BOOMI_ACCOUNT_ID` the folder map cannot load, and every placement rule failed at once: **73
  failures on a build with none**.

A check that cannot tell must say so, and must not manufacture failures either.

Every `unchecked` carries one of three classifications, and an unclassified one defaults to the
third:

| | means | bears on a release |
|---|---|---|
| `informational` | the rule itself is not authoritative yet | no |
| `pre-push` | expected before a push, resolved by pushing | no |
| `release-blocking` | nobody looked, and it matters | **yes — exits non-zero** |

The default is deliberate. The safe reading of "nobody looked" is *not cleared*, never *fine*.

To proceed with one open, accept it **by name** — `--accept-unchecked direction` — so the decision
sits in the command that ran rather than behind a blanket switch. `--accept-unchecked all` exists
and is deliberately ugly.


## Learned — the rig, and why execution is a gate (2026-08-26/27, G1 ExchangeRates)

**Execution is a stage, not a demo.** Ten distinct defects shipped through five green static
gates and were found ONLY by running the estate: an undeployed process route, a DataSource
class where a Driver belongs, packages freezing old connection versions, extensions silently
discarded (processes never declared extensibility), a reader profile speaking the source
platform's shape instead of the connector's document, decisions reading a property nothing
writes, process properties not crossing a subprocess call, a carried-in document poisoning the
next connector (405 error document downstream), operations refusing parameters without a
request profile, and an empty transcribed INSERT statement. A static check CANNOT see this
class. Build the rig and run every main before calling an estate done.

**The rig recipe** (repeatable for any estate): local atom in Docker (installer token; JDBC
driver into <atom>/lib); a real database seeded from the DECLARED operations' own SQL —
tables, columns and pending tracking rows all derivable from declare's inventory; WireMock
with response templating for the vendor API, stubs shaped from the swagger. Endpoint values go
in the connection components (or extensions once processes declare them). Cutover to client
infrastructure is environment values only.

**Harvest, never invent — and harvest the RIGHT verb.** The platform API accepts any XML and
fails only at runtime or in the designer. Grammar differs per operation VERB: the GET family
uses named $params; the INSERT family uses ?-placeholders bound by request-profile field
ORDER, field id `InsertionType` (not InsertType), types CREATE/CREATE, and a separate
`schemaName` field. When no designer-authored example exists, a ten-minute UI build by a
person (import wizard against the rig DB) is cheaper than any number of generated guesses —
measured: four failed grammar inferences versus one first-try harvested reuse.

**Debugging levers that pay for themselves:** op-level `<Archiving directory=.. enabled=
"true"/>` writes the actual runtime documents to disk (settled a document dispute in one run);
Test Mode keeps its documents and shows decision compare-values (a one-click check by the user
confirmed a property-boundary hypothesis three probes had circled); dpp writer/reader pairing
that is PROVEN is `process.X` writer + bare-`X` reader, same process only.

## Learned — DBv2 parameter binding (2026-08-27, the update probe)

**The DOCUMENT's key order feeds the statement's `?`s positionally.** Not the profile's field
order, not column-name matching. Measured: an alphabetical document bound WM_STATUS into the
WHERE (0 rows, "Executed Successfully"); the same document reordered to the statement's `?`
sequence flipped the row (Rows Effected: 1). Generator rule: order recording/request message
keys exactly as the statement's placeholders. The response document ("Rows Effected") is the
only truth about writes — a COMPLETE run with 0 rows effected is a silent no-op, not a pass.

**Update op grammar** (harvested from the wizard, then authored): operationType="UPDATE",
field id `Type` = "Standard Update" (INSERT uses `InsertionType` — the field NAME differs per
verb), schemaName field, statement with ?s, request profile (unnamed JSON root). The wizard's
own Standard Update generates SET-all-WHERE-all (full-row match) — useless for mark-processed;
author the statement, keep the wizard's wrapper.

## Learned — parameterized SELECTs and the clone recipe (2026-08-27, fleet closure)

**A parameterized Standard Get works ONLY as a designer-shaped op**: $NAME in the statement,
a wizard-style request profile, and a SHAPE parametervalue whose elementToSetId is that
profile's element key. Authored ops with identical-looking attributes 405 anyway — some
wizard marker matters. The working recipe is the WHOLESALE CLONE: take one designer-built
working op + profile as byte templates, swap only statement/table/schema/FieldList/entries.
Three clones from one template all worked first try; five attribute-level imitations all
failed. Binding by verb: INSERT/UPDATE take values from the DOCUMENT (key order = ? order);
SELECT takes values from SHAPE PARAMETERS (elementToSetId into the op's request profile).

**One five-minute designer build unlocked four blockers at once** (two mains, all captures,
live update-tracking). When a grammar family is dark, ask for the wizard example FIRST —
measured cost of guessing instead: five failed inference cycles across two days.

## Learned — 2026-08-27, G2v InvoiceTransfer (the inbound direction's laws)

- **executeProcess runs the DEPLOYED snapshot, never the latest components.** Five green
  pushes changed nothing at runtime because the active DeployedPackage predated them. Cut a
  PackagedComponent + DeployedPackage before every test execution (`runmain.py --deploy`);
  an undeployed process cannot execute at all (the atom loads bundles the deployment wrote).
- **JSON array grammar** (harvested from boomilabs/boomiComponent + the platform XSD, and
  proven by execution): entry → `<JSONArray elementType="repeating">` →
  `<JSONArrayElement dataType="character" maxOccurs="-1" minOccurs="0" name="ArrayElement1">`
  → `<JSONObject name="Object">` → children. Emitter: `optimization/lib/jsonarray.py`,
  `[]`-suffix path convention; numbering: array container consumes 4 keys, object 2, leaf 1.
- **A REST reader's source profile comes from the swagger RESPONSE schema** — the
  source-declared (webMethods-record) shape never matches the runtime document. Same law as
  the DB connector-document rule, REST edition.
- **A DB insert needs its own writer map, and profile+statement+document must be ONE column
  set in ONE order.** The canonical doc fed raw binds nothing (ORA-17041 index 1); a
  35-entry profile over a 33-key doc dies at the first gap (index 10); a mapped twin with no
  runtime value drops its key (index 31). Fix: trim the INSERT and the request profile to
  the mapped columns AND give every column an empty-string default (reaches Oracle as NULL).
- **Name-join against the canonical keys the reader map WRITES, not the whole canonical
  tree** — duplicate leaf names across branches picked twins nothing populates (9 of 33
  keys arrived).
- **A branch arm may not dead-end** — an arm ending at a shape with no dragpoint threw
  NoSuchElementException; converge every arm on Return Documents.

## Learned — 2026-08-27, the acknowledge verification (compare-driven)

- **A green run is not a verified interface.** InvoiceAcknowledge ran COMPLETE with OAuth
  and a journaled POST while sending a functionally empty acknowledge (no invoice id
  anywhere) and marking nothing. Only source-vs-target compare + row-level proof caught it.
- **REST dynamic paths**: `{braces}` in the op path are NOT replaced at runtime
  (URISyntaxException, measured). The working grammar: build the whole path into a ddp
  (sourcevalues concatenate: static + property + static), then on the connector step
  `<dynamicProperties><propertyvalue key="path" valueType="track">` — from the companion
  reference, proven with two invoice ids.
- **A DBv2 op's `objectTypeId` is its binding model.** A cloned Standard Update with the
  statement swapped but the old table's objectTypeId silently drops params that aren't
  columns of THAT table (ORA-17041 at the missing index, returned as a response doc under
  COMPLETE). Swap objectTypeId + objectTypeName with the statement.
- **Property-name standards meet name-matched grammars**: the path placeholder is OURS, so
  it can be named `{dpp_invoice_id}` to satisfy the 7.6.1 prefix rule — never weaken the
  property name to satisfy a vendor-looking placeholder.
- **wm http-client plumbing fields (`method`, `headers`, `useJSSE`, `loadAs`) are never
  payload** — spec rows built from them produce a junk body that a vendor may silently
  accept. The swagger requestBody (or its absence) is the body contract.

## Learned — 2026-08-27, the parallel prod estate (G1PR)

- **A parallel estate needs THREE distinct identities, not one**: its own deterministic-id
  namespace (det ids collide across outputs otherwise), its own COMPONENT NAMES (the
  Companion's create adopts by name account-wide — same names would push new content onto the
  frozen estate's live components), and its own account folder tree registered in the folder
  map. Carried plumbing may keep shared names ONLY when its content is byte-identical —
  adoption is then a no-op update.
- **Bare-array vendor bodies**: JSONRootValue's value choice admits JSONArray directly
  (XSD-confirmed, execution-proven): RootValue(1,name="")→JSONArray(2)→ArrayElement1(3)→
  Object(4)→fields(5+). Emitter: jsonarray.json_profile(root_array=True); keep callers' path
  strings ($rootArray/…) and move only the numbering.
- **A per-record method switch (POST vs PATCH) is four proven pieces composed**: capture the
  mode from the gate row (profileelement), capture the path variable from the data row, stamp
  both as ddps, decision + two connector shapes in the deliver sub with the dynamicProperties
  path override on the PATCH leg.

## Learned — 2026-08-28, scale: measure the shape before designing for it

- **Measure send volume before assuming it.** The G1 build was assumed to POST one giant
  payload; a 25-row rig seed proved the opposite — **one POST per row** (25 rows → 26 sends,
  1 entity each). The scale risk was rate limits, not memory. Design after the measurement.
- **Data Process grammar** (harvested from Boomi's own exported components + the Companion
  reference, both agree): Combine Documents = `processtype="9"` with
  `<dataprocesscombine profileType="json"><JSONOptions combineIntoLinkElementKey="null"
  linkElementKey="<ArrayElement key>" linkElementName="…" profileId="…"/>`; Split Documents =
  `processtype="8"` with `<documentsplit profileType="json"><SplitOptions><JSONOptions …/>`.
  **Every step needs its `</step>`** — omitting it produced unparseable XML the gate caught.
- **Flow Control's XML grammar is NOT in any available corpus** (Companion refs, the account
  sample, Boomi's public component exports). Group-by-N therefore stays unbuilt: combine-all
  ships, grouping is a designed slot. Do not guess a shape's grammar — the estate's law.
- **Idempotency without a new shape**: fold the source's check-then-insert into ONE statement —
  `INSERT INTO t (cols) SELECT <exprs> FROM dual WHERE NOT EXISTS (SELECT 1 FROM t WHERE key=?)`
  with the dedup key(s) as trailing binds. Same semantics as the source, no race, no extra
  grammar. The statement parser must then accept BOTH forms (VALUES and SELECT…FROM dual).
- **Per-record isolation from one API response**: Data Process Split on the response array's
  ArrayElement turns one document into N — the platform twin of the source's LOOP.

## Learned — 2026-08-28, idempotent loads on Oracle through the DBv2 connector

Three forms fail before the fourth works; all four are grammar facts, measured:
1. `INSERT … SELECT … WHERE NOT EXISTS` → **ORA-03049**. The Oracle driver rewrites INSERT
   statements for generated keys by appending RETURNING, which is illegal after a subquery form.
2. A trailing `DEDUP_<col>` pseudo-bind → **ORA-17041** at that index: the operation's
   `objectTypeId` table model drops any doc key that is not a real column of that table.
3. A sequence inside `MERGE … USING (SELECT … NEXTVAL …)` → **ORA-02287**.
4. **Working**: `MERGE INTO t t2 USING (SELECT <only bind-bearing exprs> AS <col> … FROM dual) s
   ON (t2.<key> = s.<key>) WHEN NOT MATCHED THEN INSERT (cols) VALUES (s.<col> …, SYSDATE,
   SEQ.NEXTVAL)` — non-bind expressions (SYSDATE, sequences) go in the VALUES clause.
Proof standard: run the same input twice and assert the row counts do not change.

## Learned — 2026-08-28, a gate that finds nothing looks exactly like a broken flow

A tracking-gated main whose batch is already consumed stops immediately after INITIALIZE and
still reports COMPLETE. That is correct — no pending batch means nothing to do — but on the
canvas it is indistinguishable from a flow that died. Before diagnosing anything from a run,
check what is armed (`optimization/rig/status.sh`) and re-arm (`rig/rearm.sh`) if needed.
Any runner should say so out loud: COMPLETE with zero outbound documents is a silent no-op,
never a pass.
