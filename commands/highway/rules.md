# /highway — Learned rules and gates

Each gate is a checkable item bound to a tool call. A gate written as prose does not
run: `run.md` Step 4.9b was marked MANDATORY, described exactly the right check, and was
skipped every single time until it became a command. Four defects reached the customer
first.

## Gate: init/scope

- [ ] **H1 — G0 exists before any group.** A group analysed without the frameworks
      having been ingested once produces a Stage 5 vocabulary that is guesswork.
- [ ] **H2 — no framework package inside a group project.** Check the package list.
      Shared code lives in G0, the reference notebook and the registry.
- [ ] **H3 — every outbound call is accounted for.** It resolves to a canonical
      component in the registry, or to a package a reference notebook covers, or it is a
      grouping gap. A call into another *business* package means the group is missing a
      member.
- [ ] **H4 — closure stated.** If the group does not hold a whole family, the caveat is
      on the project name and on every artifact.

## Gate: analyse

- [ ] **H5 — deep analysis is complete** before fingerprinting. `codeloom_get_project_intel`.
- [ ] **H6 — liveness ran before clustering.** Comparing abandoned copies invents
      variations that are really junk.
- [ ] **H7 — no name-flagged backup is treated as live.** Check the liveness counts.
- [ ] **H8 — entry candidates are raised as questions,** never deleted. A service started
      by a server-level scheduled task looks callerless in source.

## Gate: cluster

- [ ] **H9 — the model's answer is validated, not trusted.** Every process assigned
      exactly once, nothing invented, nothing dropped, evidence and confidence on every
      capability. Reject and re-ask otherwise.
- [ ] **H10 — a framework is not a business capability.** Error handling, logging and
      config are cross-cutting and go in `cross_cutting`.

## Gate: patterns / synthesise

- [ ] **H11 — every difference carries evidence.**
- [ ] **H12 — every `reason` is null.** Enforced by `codeloom_review_highway`.
- [ ] **H13 — a majority agreement is reported as such,** naming the outlier, not
      collapsed into "bespoke".
- [ ] **H14 — nothing ships approved.** Stages are `approved: false` and deviations
      `declared: false` until an architect says otherwise.

## Gate: review — not skippable

- [ ] **H15 — `codeloom_review_highway` has been run** and its verdict recorded.
- [ ] **H16 — the run is not complete while `passed` is false.** A failing gate is the
      output, not an obstacle to route around.
- [ ] **H17 — the gate has been shown to fail** at least once on this pipeline. A gate
      that has never failed is decoration.

## Learned

- **The ASG is not the call graph on webMethods.** The generic edge resolver sees about a
  fifth of the real calls — 63 against 282 measured on one Gates project. Every `INVOKE`
  step names its target outright; reachability uses the flow tree.
- **Both manifests get ingested.** Nine of ten Gates `manifest.bak` files say
  `enabled: no` while every `manifest.v3` says `yes`. Read the wrong one and the estate
  looks switched off.
- **Identical code is not necessarily running code.** `createBatchIndexList` is
  byte-identical across three Gates packages and executed in only one — the calling step
  is disabled in the other two.
