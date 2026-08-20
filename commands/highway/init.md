# /highway init — ingest G0, then a group, and prove the scope holds

## Step 1 — G0 first, once

**GATE**: read `@highway/rules.md` § Gate: init/scope.

Frameworks are ingested once for the whole estate, not per group. If a G0 project does
not exist, create it before anything else — `codeloom_list_projects`, look for a project
whose name marks it as the shared-framework group.

G0 is **analyse only**. It is never migrated: the frameworks are replaced by the
customer's common services, not ported. Say so in the project description so a later
reader cannot mistake it for migration scope.

## Step 2 — the group

A group is a **business unit a person chose** — purchase orders, invoice processing,
finance master data. The machine does not invent it; its job is to prove whether the
grouping holds.

The project name carries any caveat. If the group holds 6 of a 24-interface family,
the name says so, because a project name survives every later hand-off.

Business packages only. No framework package goes in a group project.

## Step 3 — prove the scope

`codeloom_process_liveness(project_id)` — the `call_graph` tally reports how many calls
resolved inside the group and how many left it.

For every package the group calls but does not contain, decide which it is:

| It lands in | Verdict |
|---|---|
| a canonical component in `shared-component-registry.<account>.json` | **reuse** — wire the componentId |
| a package a reference notebook's `auto_select_when` covers | **covered** — knowledge comes from the notebook |
| another *business* package | **the grouping is missing a member** — fix the group |
| nothing at all | **unaccounted** — ask, or add a registry entry |

The first two are normal and expected. The last two stop the run.

## Step 4 — record

Write the group, its members, the caveat, and the outbound decision per package. Print
which reference notebooks were selected and why.

Then `/highway analyse`.
