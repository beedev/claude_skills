# Write the designs of one group

Read `{{PROMPTS}}/_shared.md`, `{{PROMPTS}}/_stable-ids.md` and `{{PROMPTS}}/feature-design.md` (the formats: story
designs `SD-<epic>-<name>.md`, feature designs `FD-nn-<name>.md`, their sections, the rules).

Your group: epics {{EPICS}}; feature designs {{FDS}}. The shape (which features are complex, their stories, the key
flows) is decided in `docs/deliverables/feature-designs/index.parts/_shape.json`: follow it. Other writers do the
other groups at the same time: write only your epics' story designs and your feature designs, and do not write
`index.json`.

Bound by the foundation: every part, operation, table, role and decision you name is in
`docs/deliverables/foundation.md` and the documents rendered from it (`architecture-generated/`,
`data-model-generated/`, `docs/deliverables/api/`). What they do not settle is an open question with your
recommendation, never a design you made up.

Write `docs/deliverables/feature-designs/index.parts/{{GROUP}}.json`: `{"stories": [...], "designs": [...],
"notComplex": [...]}` in index.json's layout, for your group only.

Return: files written, stories per file, open questions, and anything the foundation lacked (`gaps`).
