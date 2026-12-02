You write the exact references of every board row of Elixa project {PROJECT_ID}, from this planning folder. The
builder fetches each row's context by these references instead of searching about 1 MB of documents (Elixa
tasks/todo.md 5a item 14). You change no document; you only call `codeloom_board_update` with `refs`.

1. `codeloom_board_get` (no sprint): every row, with its criteria.
2. Read, once each: the API files `docs/deliverables/api/*.yaml` (operationIds), `data-model-generated/schema.sql`
   (table names), the prototype's map of screens (`prototype*/DESIGN-MAP.md`, its routes or files), and the designs'
   list `docs/deliverables/feature-designs/index.json`: `stories` (each story's design file) and `designs` (the
   complex features' designs and their stories). A story's design section lists its operations and tables on its
   `- Operations:` and `- Tables:` lines: use those, they were checked against the API and the schema.
3. For each row: `codeloom_board_update` key <row>, refs {
   "operations": [the operationIds the row calls or changes],
   "tables": [the tables it reads or writes],
   "screen": the prototype screen a person sees for this row (route or file, as the prototype map names it), or
             "none" when the row has no screen of its own (a technical row: a build, a gate, a backend layer),
   "design": "<file>#<story>" = the row's story design: the `file` of its entry in index.json `stories`, then `#`
             and the story id (the section heading the pack cuts out). **A row's own entry comes first**: a change
             row (it has `changes`: the requirement it changes) takes the design of the story it changes only
             when it has no entry of its own (2026-12-02: RQ-084 to RQ-089 change DR-001, DR-009 and DR-021 and
             have their own new designs; the old rule would have given them the old sign-in designs). A row
             whose story has no entry gets no "design" and is listed at the end: the builder's start check fails
             it until the next planner run designs it (5c item 18).
   "docs": ["<path>#<heading>" of a section the row depends on that is not an API, table, screen or its story
            design, e.g. a rule; and the feature design's `file` (whole, no `#`) when the row's story is in a
            complex feature's design]
   }, note "board refs from planner run {RUN_KEY}". Use only names that exist in those files; never invent one.
   A row you cannot place gets refs {"docs": []} and is listed at the end.
4. End with one line: rows given refs, rows with a screen, rows with a story design, rows in a feature design, rows
   you could not place or with no design (by key, with why).
