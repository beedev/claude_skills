# /highway synthesise — Stage 6, the Integration Architecture Package

`codeloom_compare_processes(project_id, clusters=..., synthesise=true, caveat="...")`

Returns the highway, its decision record, and the markdown document.

## What the package must contain

The seven contents the design specifies, and who each is for:

| Contents | Who uses it |
|---|---|
| The capability — the business function, its processes, the evidence for the grouping | architect, confirming the cluster is a business area not a code folder |
| The highway — the common route, stage by stage, with evidence | architect and build lead: **this is what gets built once** |
| Switchable stages — present in some, with the condition | build lead: one implementation, several configurations |
| Branch points — where the route diverges and on what condition | architect: each branch is a decision on the record |
| Declared exceptions — processes that do not fit, with justification | programme: the honest count of what the highway does not cover |
| Shared-component gaps — what the highway needs that does not exist | build lead: the build order, and the defence against stubs |
| Open differences — differences whose reason is not in the source | architect: the questions only a human can answer |

## The decision record earns its keep

A highway is a judgement somebody made after reading evidence. Re-ingest the estate and
the evidence shifts underneath it.

A stage is keyed by **cluster + element**, deliberately not by its implementations — so
a stage whose members change is the same decision under new evidence, not a new stage.
On a later run every recorded stage reconciles to:

| | |
|---|---|
| `clean` | still there, unchanged |
| `moved` | still there, implementations changed underneath it |
| `stale` | still there, and no longer common — it does not hold any more |
| `orphaned` | gone |

Pass the previous run's decision record to get this. Without it, an architect's approval
quietly evaporates on the next re-ingest and nobody notices.

## Shared-component gaps

Cross-check the route against `shared-component-registry.<account>.json`. A stage whose
job a canonical component already does is a **reuse**, wired by componentId — never
rebuilt. A stage with no component is a gap, and the gaps in dependency order are the
build order.

The registry refuses to recommend an unbuilt component without a written reason. That is
the existing defence against stubs, and a highway inherits it.

## Nothing ships approved

Every stage is `approved: false`; every deviation `declared: false`. Stage 7 fails on
undeclared deviations — that is how unfinished work stays visible instead of passing as
done.

Then `/highway review`.
