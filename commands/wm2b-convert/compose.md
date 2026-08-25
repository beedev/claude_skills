# /wm2b-convert compose — the interface's own process

Every other component is plumbing: a connection is a URL, a profile is a shape, an operation is a
verb. Those are transcription and a script emits them. `[main]` is the interface's **behaviour**,
and behaviour has to be composed from the requirement.

## Why a script cannot do this

The old composer built `[main]` from `component["depends_on"]` — a dependency list. Start,
try/catch, call each dependency in order, stop. A dependency list has no control flow, so no loop
and no decision can come out of one whatever the source does. Measured: **70 components, zero
loops, one decision.** That was never a coverage problem. It was the wrong input.

## The inputs, and what each owns

| input | owns | get it from |
|---|---|---|
| **the inventory** | **field identity** — which field is key N | `declare.load(session, project_id)` |
| **the interface spec** | flow shape: steps, guards, field mappings | `codeloom_generate_interface_spec` |
| **the plan** | build / reuse / link per component | `codeloom_get_highway_plan` + the registry |
| **the lane** | platform idiom | `migrate/lanes/webmethods.md` — read it, it is not optional |
| **the standards profile** | the mandatory frame, naming, placement | `config/standards/<profile>.yaml` |

**Never compose against a sample process.** The first version of this skill said to build against
the client's own hand-built process. That process has no Try/Catch, so the composed `[main]`
inherited the hole and shipped with no error path at all — its 7.14 call sat on the happy path,
able to run only when nothing had failed. The sample turned out to be a test run. **A sample is
evidence of what someone did; the standard is what is correct.**

## Before anything — the spec must exist

`codeloom_list_interface_specs` returns the interfaces that have one. **An interface with no spec
is a stop, not a caveat**, and the stage to run is `/wm2b-convert analyse` — which recovers the
BRD the spec is generated from.

Measured 2026-08-24: G1v had no BRD, no specs, and 12 tier-1 deep analyses on 194 units, because
`analyse` was not in this skill family's stage list at all. The plumbing had already produced six
`[main]` processes with **zero decisions and zero loops**, which is what a dependency list yields
whatever the source does.

## Step 0 — read the decisions the source could not settle

`CHECKPOINT.md` may carry a **Decisions the source could not settle** section. Read it before
anything else and treat each row as binding.

These are client-confirmed facts, not measured ones, and the difference has to survive: a decision
here overrides what measurement could not resolve, and **never** overrides what the package
declares. Where one applies, say so in `COMPOSED.md` — "POST, per the recorded decision of
2026-08-23" — so a reader can tell a human's call from a derivation.

Where an interface has an unresolvable choice and no decision covers it, **stop and ask**. Picking
one and noting it is how a guess becomes a fact nobody can find later.

## Step 1 — bind every reference, not just the obvious ones

For every step, ask the plan and the registry whether something already does this work. Match on
`business_function` + `io_contract` first, the description next, the name only as a tiebreaker — a
name is not unique across trees.

Apply this to **every** reference. It was applied to the database operations and skipped for the
pull, which invented `[sub] basware_pullinvoicetransfer` while the operation it needed sat two
files away. An invented name passes every gate: nothing checks that a reference *could* have been
satisfied by something already built.

**And "no POST" does not mean "cannot send."** Two interfaces had no HTTP operation and were
recorded as impossible to compose; they publish to a broker, and the publish operation existed the
whole time. Before recording a component impossible, look for the other mechanism — HTTP, broker,
file, database. Wiring them correctly removed three entries from the orphan allow-list, which is
the tell that the allow-list was hiding a composition gap rather than recording a decision.

## Step 1b — project each step to its Boomi shape

The engine's table (`codeloom/core/migration/wm_boomi_shapes.py`) is the default. **The client
standard overrides it**, and this skill is the only place that knows which client this is.

| step | shape | note |
|---|---|---|
| MAP | `map` | binds to its profiles at build time |
| LOOP | `dataprocess` (split) or `flowcontrol` (per document) | the gold standard uses `dataprocess` for both the outer and inner split |
| BRANCH | **`decision`** | see below |
| INVOKE → adapter | `connectoraction` | |
| INVOKE → service | `processcall` | |
| RETRY / try-catch | `catcherrors` | never `trycatch`; first dragpoint is the try arm, second the catch |
| EXIT | routes onward, not a `stop` | |

**BRANCH becomes a Decision shape, not Groovy.** The generic webMethods lane says "handle ALL
branching in Groovy, avoid Decision shapes" (`wm_boomi_shapes.py:190`). Gates standard **7.7** bans
Groovy outright (`gates.yaml:393`) and the standards checker fails on it. Measured on the G2 Invoice
Transfer spec: **21 BRANCH steps**, so following the lane rather than the standard would have
produced 21 guaranteed gate failures. **On any conflict the client standard wins.**

## Step 2 — map keys come from the profiles the map joins

**This is the rule the whole stage turns on.** A Boomi map is a join by numeric key. Resolve the
profile the map is wired to, and take its keys. Do not build a parallel key space from the spec's
field list — that is what produced **561 of 956 key references naming a field that did not exist**,
across 21 of 25 maps, with every gate green.

## Step 3 — the routing comes FROM the arms

The planner derives one arm per branch case in the spec. Emit one Decision test per arm and
reference that arm's map from it; a Boomi Decision is binary, so four arms become a chain of three
tests. **Assert the counts match before emitting.**

Written alongside instead of derived, the two disagreed: five maps were built and three referenced,
and the two orphans carried the 400 and 405 handling — so a **405, which the recovered rule says is
accepted, was marked as an error.**

And count structures, not occurrences. An early reading turned 216 conditional *rows* into an
imagined 216 decisions; they were one two-armed branch plus fourteen per-field null guards, which
in a Boomi map are nothing at all.

## Step 4 — the mandatory frame, from the standards profile

```
start
  -> catcherrors      catchAll, DIRECTLY after Start
       try:  INITIALIZE (the profile's required properties) -> VALIDATE -> PROCESS -> RESPONSE -> returndocuments
       catch: carry the failure -> emit run results -> the shared error route (abort=false) -> stop
```

`catcherrors` goes directly after Start so INITIALIZE runs inside it. `returndocuments`, never
`stop` — a Stop returns no documents and the caller cannot continue past it.

## Step 5 — record what became what

Every spec row lands in `COMPOSED.md` as mapped, defaulted, dropped-with-reason, or unsupported.
A row that appears nowhere is the failure this stage exists to prevent.

**Say which component owns each deferred row.** "771 conditional rows deferred" made a backlog out
of decisions already taken: 132 belonged to a subprocess deliberately skipped and 72 to machinery
on the do-not-build list. A number that mixes "not yet" with "decided not to" is not a plan.

## Step 6 — state how many rows each map should carry

The planner is the only thing that knows. Write it down where the audit can read it:

```python
from codeloom.core.migration import spec_mappings as sm
sm.write_manifest(staging_dir, sm.manifest(plan, "<Src>_<dst>_<object>"))
```

This exists because the map gate fails on zero rows and passes on three. Six G1 maps carried 3, 4,
9, 3, 18 and 55 mappings against a design specifying 133, 144, 212, 142, 310 and 371 — non-empty,
correctly keyed, referenced, account-verified, and moving almost nothing.

**Without the manifest the audit reports every map's row count as `unchecked`, never as a pass** —
and a release-blocking one, because nobody stated what belongs there.

## Gate

Every spec row placed. Every arm routed. Every component's contract complete. Then the standards
check, then the source-to-target behaviour gate: every endpoint, validation, loop, decision and
business rule is PRESENT, MISSING, or INTENTIONAL with a reason. **Any MISSING without a reason is
a FAIL.**

A composed process is not byte-stable, so the rebuild check does not cover it. The plumbing must
still report `0 files differ`; the composed processes are gated on **behaviour** instead.

Then: `codeloom_record_stage(run_id, "compose", "approved", "<summary>")`.
