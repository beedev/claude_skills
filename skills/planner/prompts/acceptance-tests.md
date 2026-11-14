# Deliverable: acceptance tests and test plan
Read _shared.md. Outputs: docs/deliverables/acceptance-tests.md and test-plan.md (case ids AT-…, stable). Inputs: the requirement stories in effect (inputs.json), docs/analysis/nfr-persona-gaps.md, docs/analysis/req-coverage.md (what the prototype shows), and the data model's calculation rules.
- For every story: Given/When/Then cases that cover each acceptance criterion, at least one negative case (refused, invalid, wrong role), and boundary values. Money cases use real arithmetic with the expected value worked out (e.g. 10% of $259.98 = $26.00, rounded half-up).
- Stories whose criteria are too vague to test: list them, with what is needed.
- test-plan.md: for each case, the level (unit / contract / integration / E2E / performance / security), the environment, the test data needed, and what makes it pass. Plus the non-functional evidence (latency p95, availability, accessibility) and how each is measured.
