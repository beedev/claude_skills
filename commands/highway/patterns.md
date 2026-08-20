# /highway patterns — Stages 4 and 5

## Step 1 — Stage 5's technical half is already configuration

`config/standards/gates.yaml` maps source idioms onto shared services — 11 services, 45
patterns, each citing the section that obliges it. `handleError`, `throwError`,
`sendNotificationEmail` and `pub.client:smtp` all mean *report an error*.

Already applied by `codeloom_process_fingerprints`. A new normalisation rule is a YAML
entry with a citation, not a code change.

**The business-entity half does not exist** — recognising Customer, Client, Account and
Sold-To Party as one concept. Its evidence lives in the customer's canonical framework.
If that package is not held, say so rather than guessing a vocabulary.

## Step 2 — Stage 4

`codeloom_compare_processes(project_id, clusters=<from stage 3>)`

Omit `clusters` to fall back to structural grouping — enough to compare, since Stage 3
supplies business meaning rather than comparability.

Four categories:

| | |
|---|---|
| `common` | in every member. **This is the highway.** |
| `optional` | in more than one member, not all |
| `exception` | in exactly one member |
| `variation` | in several but built differently: identical / parameterised / drifted / bespoke |

`drifted` is the verdict worth reading: something meant to be shared that no longer is.
That is exactly what a highway fixes.

## Step 3 — the acceptance test

`codeloom_compare_processes(project_id, pair=["<live>", "<its backup>"])`

A live process against its known backup must read as near-identity **with the
differences listed**. If it reports a legitimate variation, liveness upstream failed.

## Step 4 — check what you were handed

**GATE**: `@highway/rules.md` § Gate: patterns / synthesise.

Every difference has evidence. Every `reason` is null. A 3-of-4 agreement is reported as
3-of-4 with the outlier named, never collapsed into "bespoke" — collapsing it discards
the finding that three implementations are the same program.

Then `/highway synthesise`.
