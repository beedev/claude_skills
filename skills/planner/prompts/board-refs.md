You write the exact references of every board row of Elixa project {PROJECT_ID}, from this planning folder. The
builder fetches each row's context by these references instead of searching about 1 MB of documents (Elixa
tasks/todo.md 5a item 14). You change no document; you only call `codeloom_board_update` with `refs`.

1. `codeloom_board_get` (no sprint): every row, with its criteria.
2. Read, once each: the API files `docs/deliverables/api/*.yaml` (operationIds), `data-model-generated/schema.sql`
   (table names), the prototype's map of screens (`prototype*/DESIGN-MAP.md`, its routes or files), and the feature
   designs' list `docs/deliverables/feature-designs/index.json` (which stories each design covers).
3. For each row: `codeloom_board_update` key <row>, refs {
   "operations": [the operationIds the row calls or changes],
   "tables": [the tables it reads or writes],
   "screen": the prototype screen a person sees for this row (route or file, as the prototype map names it), or
             "none" when the row has no screen of its own,
   "docs": ["<path>#<heading>" of a section the row depends on that is not an API, table or screen, e.g. a rule],
   "design": the feature design's `file` from index.json when the row's story is in a design (also put the same
   path in "docs", so the row's pack carries it); left out otherwise
   }, note "board refs from planner run {RUN_KEY}". Use only names that exist in those files; never invent one.
   A row you cannot place gets refs {"docs": []} and is listed at the end.
4. End with one line: rows given refs, rows with a screen, rows with a design, rows you could not place (by key, with why).
