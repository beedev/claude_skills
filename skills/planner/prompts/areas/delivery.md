# Area: delivery

Read and follow `{{PROMPTS}}/areas/_author.md` first.

Make: {{IDS}} (their prompts: traceability-register → `traceability.md`, delivery-plan → `delivery-plan.md`). Then,
when feature-designs is to be made, decide its shape (other agents write the designs from it, in parallel):

Write `docs/deliverables/feature-designs/index.parts/_shape.json`:
`{"designs": [{"id": "FD-01", "title": "...", "kinds": [...], "stories": [...]}], "notComplex": [{"story", "why"}],
"keyFlows": [3 to 5 journeys, the layout in feature-design.md], "groups": [{"name": "g1", "epics": ["EP-01", ...],
"fds": ["FD-01"]}]}`. Which features are complex and why is in `feature-design.md` (read its kinds); keep FD ids that
exist. `groups` split the epics into 2 to 6 groups of about equal size, each feature design in the group holding most
of its stories. You do not write the story designs or the feature designs themselves.

The delivery plan's slices come from the foundation (`docs/deliverables/foundation.md`): a slice's stories share its
parts and operations; the order follows the data's dependencies.
{{EXTRA}}
