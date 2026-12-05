# Deliverable: test strategy (Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 6)

Read _shared.md. Output: docs/deliverables/test-strategy.md. **Written by: QA, with the BA** (put the line
"Written by: QA (team v<version>) · Reviewed by: BA, Architect" at the top).
Inputs: the stories in effect (inputs.json), docs/deliverables/nfr-baseline.md, docs/deliverables/risks.md and
docs/deliverables/threat-model.md when they exist, the architecture (its environments and integrations),
docs/planning/scope.md and docs/planning/user-personas.md.

## Who reads it, and what it is
The customer's QA team and the project's stakeholders. A test strategy answers "how will this project be tested at
all": decided once, before any test case, and every case then follows it. It is not the test plan (test-plan.md,
made with the acceptance tests, says how each case is tested). The customer's team owns testing; Elixa is one
contributor, and this document says exactly what it contributes.

## The owner rule (the one rule the review enforces)
Every test activity carries one owner:
- **Elixa delivers**: Elixa makes it and hands it over. The line **names the artifact**: the acceptance cases
  (docs/deliverables/acceptance-tests.md), the builder's unit tests and their results per sprint, the sprint test
  reports (blind acceptance tester), the end-to-end suite (`/test`, Playwright), the security scan and the coverage
  report (`/builder check quality`), the behavioural non-functional tests the build runs (permissions, audit,
  validation, error handling, accessibility checks on the screens it builds).
- **Elixa assists**: the customer's team does it, with material Elixa makes: UAT (Elixa writes the UAT script in
  business language from the acceptance cases; business users run it and sign off).
- **Customer team**: Elixa has no part: load, stress and endurance testing on their infrastructure, penetration
  testing, tests against production integrations and production data volumes, operational acceptance.

A line marked "Elixa delivers" that cannot name its artifact is wrong: mark it "Elixa assists" or "Customer team".
**Never claim performance or load testing for Elixa**: a single timed request on a development machine is a smoke
check, not performance evidence, and Elixa's own quality report says it did not do load testing. A non-functional
target from the NFR baseline that needs load to prove (p95 latency under N users, availability) is "Customer team",
and the strategy says which environment and data volume make the number meaningful.

## The chapters
1. **Scope**: what is tested and what deliberately is not (with why, e.g. "the payment provider only through its
   sandbox"). Cite scope.md.
2. **Risk-based priority**: the areas that get the deepest testing and why (money, permissions, data migration, an
   outside dependency, a regulatory rule rank above a screen that only shows data). Cite RK, TM and story ids.
3. **Test levels and owners**: one table, `| Level | What it proves | Owner | Artifact or who runs it | When |` for
   unit, component, contract/integration, end-to-end, non-functional (one row per kind), security, UAT, regression.
4. **Entry and exit criteria**: when a sprint is ready to test and when it counts as tested; when the release may go.
5. **Environments**: where each level runs (the build's own test stack for Elixa's levels; the customer's
   environments for theirs), and what differs from production.
6. **Test data**: where it comes from, how personal data is avoided or masked, how it is reset.
7. **Defects**: severity levels in plain words, which severities block a sprint and a release, who decides.
8. **Regression**: what is re-run after each change and each sprint (state the build's real rule: every sprint's
   own tests each sprint, the whole suite every N approved sprints and at the end; take N from the project's
   approval policy when it is known, else write "every few sprints, set in Elixa").
9. **UAT**: who the business testers are (personas), when, what they get (the UAT script), how sign-off is recorded.
10. **Non-functional testing**: per area of the NFR baseline, the criterion, how it is verified and by whom.
11. **Tools**.
12. **What is not tested, and the risk accepted**.
13. **Elixa's part, in one list**: every "Elixa delivers" line with its artifact, then every "Elixa assists" line.

SEDFP: Simple English, every term explained once; a tester at the customer who was not in the planning must be able
to act on it. Return: the chapters written, the counts of activities per owner, and anything you could not settle.
