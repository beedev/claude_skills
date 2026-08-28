# /wm2b-convert optimize — build a group with its measured laws

The stage that builds an estate for a group that has a **profile**. It sits where `compose`
and `build` sit, and replaces them for that group:

```
declare → analyse → design → optimize → compare
                               ▲
                    build steps aside for a group
                    that declares a profile
```

**One group is built by one path.** A group with a profile is built here; `build` documents
that and does not push it. Two entry points into the same work is what this lane already
deleted a bash orchestrator for.

**This stage does not run anything.** It prepares, checks, tells you the commands, reads the
results back, and records the verdict. You decide when to push and when to run.

## Why the stage exists

The framework's own rule is that *every stage records that it ran and what its gate said*.
Before this stage existed, the estate build ran as a script mentioned in a footnote, so the
ledger showed nothing — the exact hole that once let a whole estate be designed, built and
verified while three stages had never run, with nothing anywhere saying so.

It also gives a group somewhere to put its own decisions without forking the generator. A new
group should be a **file**, not a copy of the build.

## Inputs, and who owns each

| Fact | Owner | Never re-derive it here |
|---|---|---|
| Field identity — which field is key N | `declare`'s inventory | Counting fields by eye produced 561 wrong key references |
| Flow shape — steps, guards, mappings | the interface spec (`analyse`) | A dependency list has no control flow |
| What to build, reuse, drop | `design` | |
| Platform grammar | `codeloom.core.migration.boomi_grammar` | Guessing a shape's grammar is how six pushes died |
| Decisions — what we chose to do, or deliberately not | `design` (the workbook's "Should it do this?" column and the decision store) | Deviations vary per interface and change as work lands; a YAML nobody remembers to edit is worse than no record |
| Identity and placement | `optimization/profiles/<group>.yaml` | |
| Everything else about the estate | the build computes it from the owners above | Do not copy it into a file by hand — see Step 0 |

## Step 0 — the profile

`optimization/profiles/<group>.yaml`, about fifteen lines: identity and placement only. Which
estate and project, the output directory, the target tree, the name suffix and the id
namespace. Nothing that varies per interface, and nothing a person would have to keep in step
with the work.

**The test: if a person could not have written it from memory, it does not belong there.**
If a fact changes because the *source* changed, the build derives it from the inventory, the
interface specs and the swagger — it is not copied into a file. If it changes because someone
*decided* something, it belongs in `design`, where decisions are reviewed and dated.

Three attempts got this wrong before it settled, and they are recorded so nobody rebuilds them:

1. **A hundred lines of endpoints, verdict tables and status literals.** A human cannot author
   that, so it becomes something the agent writes and the human rubber-stamps — authoritative
   in appearance, unowned in fact.
2. **A shorter file still carrying per-interface deviations.** Deviations vary by interface and
   go stale the moment work lands; nobody keeps them true.
3. **A `<group>.derived.yaml` written by the stage.** Tempting, because its diff would signal a
   changed source — but only if the derivation is deterministic. Two thirds of it the build
   already computes internally, and the remaining third (the verdict tables read off each
   source flow's branch arms) has no extractor yet, so producing it would mean an agent reading
   flows and typing YAML. That is judgment, not derivation: two runs could differ, and the diff
   would report on the agent rather than the source.

**So there is no derived file today.** The build holds those facts internally and `compare`
re-reads the source directly, which is the honest arrangement until `analyse` can extract
verdict tables mechanically from the flow metadata it already stores. When it can, the derived
file becomes free and trustworthy, and is worth adding then — for the readable snapshot and the
diff signal, not before.

## Step 1 — check the ground before building

```bash
bash optimization/rig/verify.sh          # the rig is what we think it is
bash optimization/rig/status.sh          # what is armed, both directions
```

`verify.sh` checks shape (containers, schema objects, seeds, stubs, account variables);
`status.sh` checks readiness. Both exist because a run that fails four shapes deep on a
missing column costs more than the check does.

## Step 2 — generate and gate

```bash
NEWMODE_OUT=<output> python3 optimization/lib/flow.py --stop-after gate
```

Five things stop the run, and each means something specific:

| Gate | What a failure means |
|---|---|
| standards | a component breaks the client's own standard — naming, placement, banned constructs |
| structure | malformed XML, a dangling reference, an unresolved id |
| parity | fewer mappings wired than the plan placed; the ledger must cover the difference |
| scale contract | a source-batched interface with no dispatch call. Grouping-to-N prints as a named `unchecked` every run — visible debt, never silence |
| core boundary | the run modified tracked files outside `optimization/`. A build reads core; it never rewrites it |

An `unchecked` is not a pass. Either supply what it needs or accept it by name, in the command.

## Step 3 — push, when you decide to

```bash
NEWMODE_OUT=<output> python3 optimization/lib/flow.py --apply
```

Push is tiered — a called subprocess before its callers, or the caller is pushed against a
component that does not exist yet (HTTP 400, measured twice). It holds a single API lane
because the account locks the user out otherwise, and it skips components whose content is
unchanged. Then it verifies against the account, which is the only authority on what the
account holds: twice the local files and every gate agreed on something the account did not
have.

## Step 4 — prove it on the rig

A green gate is not a proof. A proof is rows in a database and calls in a journal.

```bash
bash optimization/rig/rearm-all.sh [--ack-ready] [--polines-patch]
python3 optimization/lib/runmain.py <componentId> 420 --deploy
```

`--deploy` is not optional: `executeProcess` runs the **deployed snapshot**, not the latest
components — five green pushes once changed nothing at runtime. And a COMPLETE that produced
no documents is a silent no-op, not a pass; the runner says so, and `status.sh` explains why.

## Step 5 — record it

```
codeloom_record_stage(run_id, "optimize", "approved" | "revised", "<gate verdicts + what was proven>")
```

Plus the day's change-log entry: what changed, why, and the evidence. A stage that has not
recorded has not run.

## What this stage refuses to do

- **Guess a shape's grammar.** Harvest it from a designer-built component, the platform XSD or
  a vendor export, then prove it by running it. Six generated guesses failed where one
  wholesale clone worked.
- **Edit core.** Promoting a law to core is its own reviewed change, proven by regenerating
  every estate and requiring zero file differences.
- **Push or run on its own.** You orchestrate; this stage prepares and records.
- **Call anything proven without rig evidence.** "It ran" and "it did the right thing" are
  different claims, and this estate has produced the first while failing the second more than
  once.
- **Hide a gap.** A deviation from the source is recorded as a design decision with its
  reason, and `compare` scores it against the source. Silence is the failure mode this whole
  lane exists to prevent.
