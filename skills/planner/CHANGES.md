# planner skill: changes

## 2026-11-14: first version, ported from bp_promo

- Moved from bp_promo (`tools/pipeline/` and `.claude/workflows/promo-refresh.js`) into this skill: catalog, contract,
  34 prompts, the workflow (now `planner.js`) and three scripts. bp_promo becomes the first project it runs on.
- Project-agnostic: the project folder, this skill's folder and the project profile (`.elixa/planner.json`) are inputs;
  prompts use placeholders ({{ROOT}}, {{PROMPTS}}, {{SCRIPTS}}, {{CATALOG}}, {{RUNS}}, {{STATE}}, {{PROJECT_NAME}},
  {{DATA_MODEL}}, {{CUSTOMER_EXCEL}}, {{PROTOTYPE_DIR}}, {{ARCHITECTURE_DOC}}). The scripts work on `PLANNER_ROOT`;
  on bp_promo they give byte-identical register.json and START-HERE.md and the same workbook cells as the originals.
- Elixa is the record and the publishing surface: the session creates the Elixa run and saves the plan; agents report
  progress over MCP and say whether they did, with a small reporter agent covering any miss; `sheets-sync` and
  `publish-pack` became the deterministic `register` and `pack` steps that upload to Elixa.
- Not yet generic: several deliverable prompts call bp_promo's own generators (`docs/analysis/build_*.py`,
  `docs/requirements/build_stories.py`, ...) and a few prompts keep PromoEngine examples. A new project needs those
  generators moved into `scripts/` and made generic.

## 2026-11-14: the audit's fixes (Elixa repo docs/planner/AUDIT-2026-11-14-3.md)

- **Uploads are a script, never a copy** (`scripts/elixa_upload.py`, new): an MCP client of the same Elixa server
  (stdio or HTTP, settings from ELIXA_MCP_CONFIG / .mcp.json / ~/.claude.json) that sends files from disk to
  `save_outputs` / `save_register` and checks every checksum Elixa stored. `--catalog` uploads a deliverable's
  catalog outputs, so a missing promised output fails. Proven on run 2026-11-14-3: the 4 documents that never
  arrived (up to 241 KB) and the 3 damaged ones now match byte for byte.
- `planner.js`: register, pack and every deliverable upload through that script; a deliverable kept on resume keeps
  its review result (`alreadyDoneInfo`) and is uploaded; a summary is rewritten from the files after any fix round;
  upload failures are listed first in the run's README and returned as `notUploaded`.
- One copy of every script: `prompts/fix.md` forbids running a same-named copy in the project folder;
  `build_start_page.py` no longer tells readers to run a project copy.
- No `VAR=value` command prefixes (a run started from Elixa's screen refuses them): commands are
  `cd <project> && python3 …`; the scripts read the project name from `.elixa/planner.json`.
- `/planner status` and `/planner run` find the run with `codeloom_planner_list_runs` (new in Elixa).
- `scripts/build_register.py`: compares against the committed register (git HEAD) and includes prototype_stories
  (made by run 2026-11-14-3's traceability fix, kept).

## 2026-11-28: cross-cutting layers as a list, and feature designs for complex features (Elixa todo 5a item 20)
- `prompts/architecture-generate.md`: a new section 13 "Cross-cutting layers" (id, needed, part, job, and a rule a
  test can check), the six common layers always decided, and the same list as `layers` in
  `architecture-generated/architecture.json`, which the builder's `layer_check.py` reads.
  `prompts/review-targets.md` architecture-generated check 10 reviews it (blockers `layers-<id>`).
- New deliverable `feature-designs` (`prompts/feature-design.md`, catalog phase architecture, stage foundation after
  the threat model): one short design per feature with an outside dependency, AI, money, background work or a
  security change (parts and screens, call order, what goes out and comes back, failure behaviour, layers used,
  tests, open questions), and `docs/deliverables/feature-designs/index.json` (designs and the stories judged not
  complex). Reviewed with the design, zoom-out and implementation-readiness lenses (`planner.js`), and by
  `review-targets.md` deliverable:feature-designs.
- `prompts/board-refs.md`: a row of a story in a design gets refs "design" (and the same path in "docs", so the pack
  carries it); the builder's `process_check start` parks complex rows without it.
- Why: the builder's rule "no design means the row is parked" had nothing to read; the architecture's layers were
  prose only (PromoEngine v3).
