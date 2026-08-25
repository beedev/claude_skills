# /wm2b-convert declare — transcribe what the package declares

The first stage, and the one nothing may skip. It answers a question with exactly one right
answer: **what does this package say?**

## Why it exists

A webMethods package is a specification, not evidence. A Record declares a Profile's field list.
An adapter service declares an operation's table, columns, verb, and — through its
`template_class` — whether the developer or the platform supplies the SQL. A flow service declares
a Process skeleton's step tree.

Measured on the pilot estate: **121 of 133 units carry a declaration.** They were inferred anyway,
and four defects followed from that one choice:

- a package declaring a canonical record produced a profile with **169** fields built from
  measured mappings — not a subset or a superset, a different object. (The record declares **249**
  leaves once `recref` is followed. The figure this list used to carry, 43, was the parser reading
  the declaration through an inference of its own — which is the rule failing inside the stage
  that exists to enforce it);
- **25 operations shipped with an empty SQL field**, because the statement was read once to find a
  table name and then dropped;
- every SELECT operation had **zero columns**, because the write-column list was used for every
  verb;
- **561 of 956 map key references** named a field that did not exist, because two stages numbered
  the same fields independently.

All four are the same mistake. This stage is the answer to all four.

## Run it

```
python3 -c "
import sys; sys.path.insert(0,'.')
from codeloom.core.db.db import DatabaseManager
from codeloom.core.migration import declare
db = DatabaseManager(os.environ['DATABASE_URL'])
with db.get_session() as s:
    print(declare.store(s, '<project_id>'))
"
```

`store()` transcribes and persists. `load()` returns the stored inventory. A caller that gets
`None` must run this stage — it must **not** fall back to deriving the answer itself.

## What it produces

| artifact | from | carries |
|---|---|---|
| **profile spec** | `wm_record` | the field TREE as declared, and `paths()` to flatten it |
| **operation spec** | `wm_adapter_service` | schema, table, verb, family, statement, read/write/filter columns |
| **process skeleton** | `wm_flow_service` | step count, step types, depth, whether it has a try/catch |
| **trigger spec** | `wm_trigger` | the subscribed document, the service it starts, concurrency, join timeout |
| **connection spec** | `wm_connection` | adapter, endpoint, transaction type, every decoded setting |

### A connection's credentials are transcribed *and* tagged

Two rules meet here and both hold. Declare transcribes what the package says, without exception —
the inventory is what `compare` reads as the authority on the source. And standard 7.3 says host,
port, database, user and password live in an **environment extension**, never in a component.

So the spec carries every setting, and tags the environment-bound ones. `component_settings()`
returns what an emitter may write; a credential is never in it. Dropping them at transcription time
instead would make the inventory disagree with the package, which this stage may never do.

**Declare does not decide what Boomi type a connection becomes.** 94 of the Gates estate's 95
declare `JDBCAdapter` and one declares `OAAdapter`; choosing a target for either is design's call.

A trigger is the one declaration that says how an interface **begins**. Nothing read it, so a build
guide generated from the design wrote *"Connector: TBD — message-triggered per the source, target
connector not recorded"* against every interface in the group. The package had been saying it all
along.

### The family is read, never guessed

`template_class` states it outright:

| template class | family | Boomi |
|---|---|---|
| `CustomSQL`, `DynamicSQL` | `statement` | **Standard Get** — the query field carries the statement, `?` placeholders and all |
| `Select`, `Insert`, `Update`, `Delete` | `template` | **Dynamic Get** — the connector builds the SQL from the input document, bound to the object and its fields |

An earlier version tested whether the `sql` string began with a SQL verb — a heuristic standing in
for a fact the package states. And note the two Get types are the opposite way round from how they
read: it is the connector's own reference that settles it, not intuition.

### A record is a TREE

A field of type `record` carries its own `fields`, and the declared `field_count` counts the whole
tree. Reading only the top level of one canonical record returns **two** entries where the record
declares **forty-three** — and looks like a successful transcription. Use `paths()`.

### Absence is a value

Where the package declares nothing, the inventory records an **absence** with its reason. An empty
list and "the package did not say" are different facts. Conflating them is how a Standard Get
shipped with no fields selected and passed every check.

Read the absences out loud to the user. They are the honest edge of what the source states.

## Gate — what must be true to leave

- **every unit is accounted for exactly once**: `transcribed + excluded + unsupported ==
  units_seen`. `inv.coverage()["complete"]` is that assertion, and it is the gate.

  This is stated as an equation because a bare ratio misleads. "121 of 194 transcribed" was
  reported as a 73-unit gap; decomposed, it is 55 rows of one service ingested under two
  representations, 12 package containers, and **6 triggers** — six units of real work. Publish the
  register, then block on what is left.

  Three buckets, and they mean different things. **Excluded** is a decision with a reason — a
  backup copy, a container, a duplicate representation. **Unsupported** is an admission — this lane
  has no rule for that unit type yet. **Unaccounted** must be zero.

- every declared unit is transcribed, or excluded with a stated reason;
- the transcribed field count matches the record's own `field_count`, or an absence explains the
  difference;
- running twice produces the **same digest** — this stage is deterministic, and a changed digest
  on an unchanged package is a defect in this stage, not a finding about the source.

Record the outcome: `codeloom_record_stage(run_id, "declare", "approved", "<summary>")`.

## What this stage will not do

- **Infer.** No LLM, no measurement, no summarising. If the package does not say it, this stage
  does not know it.
- **Decide.** Which artifacts to build, merge or reuse is `/wm2b-convert design`. This stage says only
  what exists.
- **Skip a backup quietly.** A versioned or backup copy is excluded *and listed*, because two
  records with one name make "the declared shape" ambiguous.
