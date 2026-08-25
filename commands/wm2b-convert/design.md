# /wm2b-convert design — what the target should be, for a whole group

Design has several answers and is argued. That is why it is reviewed, and why it is **persisted**:
an unrepeatable judgement that is not written down has to be made again, differently, every time.

Absorbs what `/highway init` and `/highway review` did. The seven phases are unchanged and they
work. Three things are added, each answering a measured failure.

## What is added

### 1. It reads the requirement

The design used to read deep analysis and not the BRD. The consequence was not subtle: one
interface's direction could not be settled from measurement — it pulled from a system, acknowledged
back to it, and both read and wrote the other — so the design could not name it, and an interface
with no name gets **no canonical object, no profile, no map and no process**. It built two
operations and nothing else.

The recovered rules settle it, because triage has already removed the incidental touches. Read the
BRD's capabilities and rules alongside the measurement, and use the requirement where the
measurement cannot decide. Where the measurement *can* decide, it wins — a requirement is a
description, the code is the fact.

### 2. It reads the inventory

Canonical objects come from declared Records, not from measured field mappings. A group's canonical
object is the Record its interfaces already share — on the pilot estate three interfaces carried
the same envelope identically and three more referenced it, which is what a canonical model looks
like when an estate has converged on one without being asked.

### 3. It clusters on two axes

**What each interface touches** — tables, endpoints, error handling. This is the existing axis.

**What each interface does** — the shape of its flow, names stripped. This axis is missing, and it
is the one that matters most for cost. Measured on the pilot: three interfaces were **96-99%
identical in structure**, 79/80/80 steps, and the design treated them as three separate builds. All
six reader subprocesses came out **100% identical**. Six components doing one job, and a family of
three built three times.

Report both. Neither replaces the other. A family is not an instruction to merge — it is a finding
a reviewer decides on.

## Steps

1. `codeloom_get_project_intel` — deep analysis must be complete. The design reads analysis; it
   does not perform it.
2. `codeloom_start_build(project_id, skill="highway")` → keep the `run_id`.
3. Record the scope as phase 1 — including **what is not in it**. A half family produces a
   confidently wrong design, because a missing sibling reads as an absent stage.
4. `python -m codeloom.core.highway.report <project_id> <out_dir> --run <run_id>` — computes once,
   writes one document per phase, posts phases 2-7 for review.
5. Read the two summaries that matter: the **coverage verdict** on what repeats, and the
   **unaccounted-for requirements** on conformance. `partial` with its reasons listed is honest;
   `partial` with no reasons is a bug.
6. Review 2 -> 3 -> 4 -> 5 -> 6 -> 7, in order. Each answer is built on the one before.
7. **Persist the accepted design.** A plan recomputed on every call cannot carry a decision anyone
   made about it, and `highway_groupings` — a table shaped for exactly this — sat empty while the
   design lived as markdown on disk.

## What to check, per phase

| phase | the question that matters |
|---|---|
| interface sheets | is what was *measured* kept apart from what is *described*? |
| what repeats | what is the coverage verdict, and what could not be checked? |
| canonical objects | does each object's field list come from a declared Record? |
| the highway | does every component carry why, the standard, and the alternative rejected? |
| build order | can interface two link to what interface one builds? |
| conformance | are the unaccounted-for requirements genuinely zero, or merely unreported? |

## Two answers only a person can give

- **Agreed?** — does the design match what should be built?
- **Should it do this?** — the source does X. Is X *right*? An interface that reads a whole view
  unfiltered on every run is behaviour the code has and probably a defect to carry forward
  knowingly or not at all.

Nothing derived from code answers the second, and a generator that never reads it will faithfully
rebuild the mistake.

## Gate

Every interface named. Every requirement lands on a component or is dropped with a reason. Every
component carries its why, its standard, and its rejected alternative. Then:
`codeloom_record_stage(run_id, "<phase>", "approved", "<what was checked>")`.
