# webMethods → Boomi — init steps

Loaded by `/migrate init` Step 3 when the webMethods lane is active: the shared-component registry and reuse plan (Step 3.10), and Boomi standards grounding (Step 3.11e). Moved here verbatim from init.md on 2026-11-03 so other lanes do not read it.

## Contents
1. Step 3.10 — Shared Component Registry + Boomi Inventory (bootstrap, reuse-or-build, inventory, reuse plan)
2. Step 3.11e — Boomi Standards grounding

## Step 3.10
10. **Shared Component Registry + Boomi Inventory** (webMethods lane only):

    a. **Local registry**: Read `migration-output/shared-component-registry.<BOOMI_ACCOUNT_ID>.json`. If not found,
       **bootstrap a fresh one** — do NOT leave it a bare manifest scan:
       - `account_id`: from `BOOMI_ACCOUNT_ID` env (the account the push targets).
       - `folder_id`: the root Boomi folder id from `ARCHITECTURE.md`/CHECKPOINT.md (the same `folderId`
         run.md push Step 1 creates project folders under). If not yet known, leave `""` and fill it on
         the first push.
       - `reference_notebooks`: seed with the selected notebooks from Step 3.11b (tag the standards one
         `"role": "standards"`).
       - Skeleton: `shared_components: {connections:{}, processes:{}}`, `project_components: {}`,
         `source_manifests: []`, `total_shared: 0`, `total_project_specific: 0`, `last_updated: <now>`.
       - Then scan `migration-output/*/component-manifest.json` and `migration-output/*/src-boomi/component-manifest.json`
         to seed any already-pushed components.
       Write the bootstrapped file back before continuing.

    b. **Reuse-or-Build cross-reference** (match by function, not just name — prevents duplicates):
       For **every** component the plan will build (not only cross-package calls from Step 3.9),
       look it up in `shared_components` — match by **`business_function` + `io_contract`** first,
       falling back to `io_contract.description`, with the component name only as a tiebreaker.
       - Match found (a `canonical` process satisfies this contract) → decision = **REUSE `<componentId>`**.
         Do NOT plan to regenerate it — the existing canonical component will be wired by its ID.
       - No match → decision = **BUILD** (a genuinely new component; will be built to `BOOMI_STANDARDS.md`).
       Record a **Decision** per component (`REUSE <componentId>` | `BUILD`).
       (Backward-compat: entries lacking `business_function` are matched on `io_contract.description`.)

    c. **Boomi inventory** (optional, requires BOOMI_* env vars — skip if missing):
       Run: `bash ~/.claude/plugins/cache/boomi-companion/bc-integration/1.0.0/skills/boomi-integration/scripts/boomi-component-search.sh --folder <folderId>`
       Parse output → match unresolved components against Boomi inventory names.
       Components found in Boomi but not in local registry → add with source="boomi-inventory".

    d. Write the reuse plan to CHECKPOINT.md `## Shared Components` — one row per component with a
       **Decision** column: `| Component | business_function | Decision (REUSE <id> \| BUILD) | Source |`.
       run.md obeys this table: REUSE rows are wired by componentId and never regenerated; BUILD rows
       are generated to `BOOMI_STANDARDS.md`.

    e. Print: `→ Reuse plan: R reuse (canonical), B build (new) · registry N, Boomi inventory M, unresolved K`


## Step 3.11e

    e. **Boomi Standards grounding** (webMethods lane — the "prescribed standards" source):
       - Resolve the standards notebook: the `reference_notebooks` entry tagged `"role": "standards"` in
         `shared-component-registry.<BOOMI_ACCOUNT_ID>.json` (fallback: the selected reference notebook whose description
         mentions standards / error framework — e.g. Gates Common Services). Use its `project_id`.
       - If found: `codeloom_search_knowledge(<standards_project_id>, "Boomi naming standards error handling parity canonical process patterns")`.
       - Write the returned rules to `<output_dir>/BOOMI_STANDARDS.md` and to CHECKPOINT.md `## Boomi Standards`
         (naming rules, error-handling parity, canonical process templates). These are the standards every
         BUILD component must conform to in run.md Step 3.5d.
       - Print: `→ Boomi standards loaded from notebook: <name>` (or `→ No standards notebook — builds use plugin defaults only`).
