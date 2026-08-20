# /highway review — Stage 7, a check that fails

`codeloom_review_highway(project_id, highways=..., patterns=..., strict=false)`

**Not a report.** Every stage before this is constructive — it finds structure, groups
things, proposes a route — and constructive stages are optimistic by nature. This one
tries to show the architecture does not hold.

The precedent is the three-group Boomi gate, which found seven classes of defect in work
that had already passed review, and four bugs in itself, found by running it rather than
reading it.

## What it tries to prove wrong

| # | Question |
|---|---|
| 1 | does every element map to a stage or a declared deviation? |
| 2 | does every stage trace to at least one real implementation? |
| 3 | is any stage called "common" actually present in a minority? |
| 4 | is anything unanswered — undeclared deviations, unapproved stages? |
| 5 | is the cluster cohesive, or are there more deviations than stages? |
| 6 | does a stage the standard obliges actually call that shared service? |
| 7 | was a reason for a difference invented? |

Default: structural defects fail, unfinished work warns. `strict=true` fails on both —
use it as a release gate.

## Reading the verdict

**GATE**: `@highway/rules.md` § Gate: review — not skippable.

`passed: false` is the output, not an obstacle to route around. A failing gate on a real
package means the highway is not ready, and saying so is the job.

"More deviations than stages" deserves particular attention: a cluster whose members
leave the route more often than they follow it is not one highway. It is a bag of unlike
things wearing one name — usually the same finding Stage 3 recorded as `uncertain`,
arrived at independently.

## Prove it can fail

**H17.** Before trusting a pass, sabotage the input once and confirm the fail: add a
stage no implementation backs, or mark a minority-present element common. A gate that
has never failed is decoration.

## Finish

Record: the verdict, every open question from stages 0, 4 and 6, the shared-component
gaps, and — if the group did not hold a whole family — the caveat, on the face of the
document.

Then write what to ask the customer for, with the evidence for each item.
