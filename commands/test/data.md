# /test data — Domain values + fixtures (the data plan)

Phase skill for `/test data`. Collects the domain values only a human can supply and prepares
a deterministic data state, so the generated suite has real, valid inputs. Runs after `/test init`.

## Step 1 — Load plan

Read `CHECKPOINT.md` in the output dir → `test_plan_id`, `app_url`. (Fallback:
`codeloom_get_test_plan` after picking the project's latest plan.)

## Step 2 — Get the data plan

`codeloom_get_data_plan(test_plan_id)` → deduped, classified fields:
- **required** — only a human can supply (credentials, real external ids, check-digit-valid codes).
- **confirm** — generated, but a business value to confirm (e.g. an over-limit amount, a threshold).
- **auto** — safe to mock from the schema (types/ranges/enums) — no action needed.

## Step 3 — Ask ONLY for required + confirm (AskUserQuestion)

Present the `required` and `confirm` fields grouped, with each field's note and how many cases use
it. Collect values. For **credentials**: do NOT type them into any third-party site — record them
as fixture values the local suite uses against the app under test. Never ask for anything the
`auto` list already covers.

## Step 4 — Seed / fixtures

- **Migrated app (has a DataSeeder):** the app already seeds a known state — record the seed login
  + key ids as fixtures; note "state via app DataSeeder". Do not re-seed.
- **Otherwise:** write `<output_dir>/fixtures.json` with the collected + auto-generated values,
  and (if the app needs it) a seed script / SQL derived from the data model. Keep values
  schema-valid.

Write `<output_dir>/fixtures.json` = `{login:{...}, values:{field: value}, seeded_ids:{...}}`.
`auto` fields get generated values; `confirm`/`required` get the human's values.

## Step 5 — Update checkpoint

CHECKPOINT.md `## Status`: data complete. `## Next`: `/test gen`.
Print: `✅ Data plan ready — {required} required, {confirm} confirmed, {auto} auto-mocked. Next: /test gen.`

## Notes

- This phase never enters credentials into external services and never performs a destructive
  action. It only gathers values the suite will use locally against the app under test.
