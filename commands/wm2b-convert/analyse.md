# /wm2b-convert analyse — recover the requirement

The stage between transcription and design, and the one that was **missing from this skill family
entirely** until 2026-08-24. The framework has named it stage 3 since it was written; the
dispatcher listed five stages and this was not one of them. It was therefore never run on G1v, and
`compose` could not start — no BRD, no interface spec, no step tree to compose from.

That is what an absent stage costs: not a wrong answer, an impossible one.

## What it is for

`declare` says what the package **declares**. This says what the estate **means** — the business
rules, the capabilities they group into, and one **interface spec** per interface carrying the step
tree, the guards and the field mappings.

`compose` cannot work without it. A `[main]` built from the design alone is built from a dependency
list, and a dependency list has no control flow: measured on G1, **70 components, zero loops, one
decision**. Compose is not short of coverage there — it is being fed the wrong input.

## Prerequisites

| | how |
|---|---|
| the package is ingested | `codeloom_get_project_intel` |
| **deep analysis has run** | the same call — `understanding_analyses`. **Count entry-point CHAINS, not units.** The engine analyses one chain per entry point, so twelve analyses over a 194-unit project can be complete coverage: on G1v those twelve span 73 units, every interface from both its trigger and its process, at 90% coverage and 0.85 confidence. Comparing analyses to total units is comparing two different denominators, and it reads as a 6% sample when it is the whole estate |
| `declare` has run | `declare.load()` returns an inventory |

Deep analysis is the input the BRD is built from. Generating a BRD over a partly-analysed project
produces confident nonsense, because an unanalysed service reads as a service with nothing in it.

## Steps

1. **Deep analysis, to completion.** Check that every interface has an analysed chain — join
   `deep_analyses.entry_unit_id` to the units and confirm each interface appears. A job that
   returns `total: 0` has found no *new* entry points, which means either finished or nothing to
   do; the two look identical from the job and are told apart by that join.
2. **`codeloom_generate_brd(project_id)`** — flattens rules, dedups and triages, synthesises
   capabilities, writes stories with acceptance criteria, and runs the completeness check. Heavy,
   several LLM calls.
3. **Read the RED gaps first, never the percentage.** A RED unit is business logic mapped to no
   requirement. Lead with those; a coverage number quoted without them is a reassurance, not a
   measurement.
4. **`codeloom_list_interface_specs`** → **`codeloom_generate_interface_spec`** per interface.
   Every interface the group carries gets one. An interface with no spec cannot be composed, and
   that is a stop, not a caveat.
5. Record: `codeloom_record_stage(run_id, "analyse", "approved", "<what it recovered>")`.

## Gate — what must be true to leave

- **forward fidelity 100%** — every recovered rule resolves to a unit. A rule that resolves to
  nothing is a rule about nothing.
- **reverse coverage reported by bucket**, never as one number: covered by a rule / a declaration
  with nothing behavioural in it / inside an analysed chain / genuinely uncovered. The four are
  different facts and only the last is a gap.
- **every interface in the group has a spec.** Count them against the group's interface list.
- The RED list is read out. If the gate is BLOCKED, everything composed downstream carries that as
  a stated caveat — it does not become a footnote.

## What this stage will not do

- **Decide anything.** Which components to build is `design`. This recovers what the estate means,
  not what the target should be.
- **Substitute for deep analysis.** If the analysis is a sample, this stage says so and stops.
- **Let `compose` run without a spec.** That is the defect the whole lane exists to prevent, and
  "just this once" is how it comes back.
