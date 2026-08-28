# /wm2b-convert compare — every source construct, against what the account holds

The stage that has never run. It is the reason defects were found by a person opening components in
a UI rather than by a check.

## Non-negotiable: source-first

**Never score by reading only the target.** Pull the source, count every construct, find each one's
target equivalent, and score only after a full comparison. Scoring without the source produces
hallucinated numbers.

Auditing only what was built can confirm that what is present is correct. It is structurally blind
to what is absent — and absence is the whole question.

## Steps

1. **Build the source inventory** for the interface, from the units and the spec:
   every endpoint (verb + path + statuses), every validation, every view or screen, every public
   operation, every business rule, every table read or written.
2. **Pull the target from the account**, not from the files. Twice, the local files and every gate
   agreed on something the account did not hold.
3. **Mark each source construct exactly one of:**
   - **PRESENT** — name the component and shape that implements it
   - **MISSING** — a gap
   - **INTENTIONAL** — deliberately not carried, with the reason
4. **Conservative scoring.** Unsure between correct and gap, it is a gap. A false gap costs an
   afternoon; a missed one ships.
5. Report the table, then the score. Never the score alone.

## For a group with a profile, two extra checks

A profiled group carries its identity in `optimization/profiles/<group>.yaml` and its
decisions in `design`. The decisions are claims about the source, so they are this stage's
business:

1. **Does the build's response handling still match the source's arms?** Each interface's
   200 / 400 / 405 / default handling came from its own flow. Re-read the flow and compare
   against what the account holds. Handling that has drifted from the source is a MISSING
   dressed as a PRESENT — the build believes something the estate stopped doing.
   (There is deliberately no derived file to check against; see `optimize.md` Step 0.)
2. **Is every deviation still a decision?** Deviations live in `design` — the workbook and
   the decision store — each with a reason and a date. Check the reason is still true. One
   whose reason has expired ("needs a grammar we have since harvested") is a gap that has been
   quietly grandfathered, and this stage is the last place to catch it.

## Gate

**Any MISSING with no reason is a FAIL.** Rework and re-run; do not push and note it.

`codeloom_record_stage(run_id, "compare", "approved", "<verdict>")` — and if this stage has not
run, every report about the estate says so.
