# Deliverable: acceptance tests and test plan
Read _shared.md. Outputs: docs/deliverables/acceptance-tests.md and test-plan.md (case ids AT-…, stable). Inputs: the requirement stories in effect (inputs.json), docs/analysis/nfr-persona-gaps.md, docs/analysis/req-coverage.md (what the prototype shows), and the data model's calculation rules.
- For every story: Given/When/Then cases that cover each acceptance criterion, at least one negative case (refused, invalid, wrong role), and boundary values. Money cases use real arithmetic with the expected value worked out (e.g. 10% of $259.98 = $26.00, rounded half-up).
- Layout of acceptance-tests.md (Elixa reads it; scripts/acceptance_check.py fails any other layout). Under `## Cases by story`, one heading per story starting with its id (`### DR-001 Sign in and open lead intake`), then one table:

  | Id | Kind | Given | When | Then | Test data | Source |
  |---|---|---|---|---|---|---|
  | AT-DR-001-01 | Criterion | a submitter M1 holds the submit grant | M1 signs in | the lead form opens | M1 in the test realm with the submit grant | DR-001 AC1 |

  One case per row; no line breaks or `|` inside a cell. Id is AT-<story id>-<nn>, under its own story, never reused. Kind is Criterion, Negative, Boundary or Assumed criterion; a case taken back stays as a row with kind `Withdrawn` (Elixa skips it), so its id is never reused. Source names the criterion (DR-001 AC1), the NFR id or the ADR. Any other table (a summary, a list of withdrawn ids) uses other column names, and cross-cutting matrices go under their own `## ` heading, outside the story sections. Stories too vague to test go under `## Stories too vague to test`, which names each one.
- Requirements added on Elixa's Board (docs/requirements/board-requirements.json, when it exists: the ones this run reviewed, keys RQ-nnn) get cases exactly like stories: a `### RQ-001 Title` section under `## Cases by story` with the same table, covering each criterion, plus at least one Negative and one Boundary case, with ids AT-RQ-001-nn. A change (`changes` names a story) is tested as the story behaves after the change. Elixa holds one proposed "Criterion" case per criterion for these until your cases arrive; yours replace them.
- Stories whose criteria are too vague to test: list them, with what is needed.
- test-plan.md: for each case, the level (unit / contract / integration / E2E / performance / security), the environment, the test data needed, and what makes it pass. Plus the non-functional evidence (latency p95, availability, accessibility) and how each is measured.
