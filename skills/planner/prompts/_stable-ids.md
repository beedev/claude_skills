# Stable ids across runs (applies to every analysis stage)

The outputs of the last run are the baseline. Update them; don't rewrite from scratch.
- An item that still holds keeps its id and text (refresh evidence, routes and numbers if they changed).
- An item that no longer holds is NOT deleted: set `"status": "resolved"` (JSON) and mark it "Resolved {{DATE}}: <why>" (md).
- A new item takes the next free number in its series.
- Every item carries `"last_seen": "{{DATE}}"`; resolved items carry `"resolved": "{{DATE}}"`.
- At the top of the md, add a "Changes since the last run" list: new, changed, resolved (ids only, one line each).
