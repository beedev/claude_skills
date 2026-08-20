# /highway analyse — stages 1, 0 and 2

## Step 1 — Stage 1 is already done

CodeLoom's deep analysis runs on ingest and produces exactly what the design's Stage 1
describes: a narrative, business rules with file-and-line evidence, typed integrations,
side effects, entities, confidence and coverage.

**Do not rebuild it.** Verify it with `codeloom_get_project_intel` and record coverage
per package. Name every entry point that has no analysis rather than averaging it away —
an average hides exactly the processes a highway would then be built without.

## Step 2 — Stage 0, liveness

`codeloom_process_liveness(project_id)`

**GATE**: `@highway/rules.md` § Gate: analyse.

Read the counts. Expect `backup` and `orphan` to be non-zero on any long-lived estate;
13 of 55 flow services on the Gates pilot were abandoned copies.

`entry_candidate` is a **question, not a corpse**. A package declares its triggers and
startup services, but a server-level scheduled task is configured on the Integration
Server and does not ship inside the package. Those processes look callerless in source
and run every night. Carry every one into the final questions list.

## Step 3 — Stage 2, fingerprints

`codeloom_process_fingerprints(project_id, profile="gates")`

By default only live, probable_live and entry_candidate processes are fingerprinted —
the abandoned copies are excluded, which is the whole point of running Stage 0 first.

Read `means.it_uses`: this is the estate's real usage of the standard's shared services,
counted rather than assumed. It answers directly which of the common services matter
most, and each entry cites the standards section obliging it.

Check `without_meaning`. Where deep analysis is missing, the meaning is **unknown, not
empty** — never let a later stage read silence as "this process touches nothing".

Then `/highway cluster`.
