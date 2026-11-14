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
