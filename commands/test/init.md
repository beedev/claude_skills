# /test init — Synthesize traced test cases from the BRD

Phase skill for `/test init`. Loaded by the `/test` dispatcher when the subcommand is `init`
(default). Produces a **test plan** — E2E test cases synthesized from the project's BRD
acceptance criteria, each traced (AC → story → capability → rule → code unit), with a data plan
and a human review gate. It stops after the gate; suite generation is `/test gen` (Phase 2).

## Step 1 — Select project

`codeloom_list_projects` → if one, confirm; if many, `AskUserQuestion` to pick.

## Step 2 — Ensure a BRD exists (the test spec)

`codeloom_get_brd(project_id)`.
- If a BRD exists → note `brd_id`, continue.
- If none → **stop and tell the user to run `/brd` first** (the BRD is the test spec — its
  Given/When/Then acceptance criteria are the test cases and the oracle). Offer to run `/brd`
  now if they want.

## Step 3 — App under test (AskUserQuestion)

Collect what tooling can't infer:
- **App URL** (required) — base URL of the running app (e.g. `http://localhost:8080`).
- **Source app URL** (optional) — only for parity mode (`/test compare`); the pre-migration app.
- **Output directory** — default `test-output/<project>/`.

Reminder to the user (do not block): the app needs a **known login + seeded data state** for
deterministic tests. A migrated app's `DataSeeder` covers this; otherwise fixtures come in
`/test data` (Phase 2).

## Step 3.5 — Optional: Jira overlay (corroboration)

If the user has Jira user stories (pasted, exported, or via a Jira MCP), offer to cross-check
them against the BRD: `codeloom_reconcile_jira(project_id, jira_stories=[{key,title,description}])`.
Returns three buckets — **corroborated** (story ↔ capability: high-confidence, prioritize these),
**story_only** (a Jira story matching no capability: a FINDING — missing feature or stale story;
surface it, do NOT auto-generate a test for it), **code_only_capabilities** (behavior no story
mentions). This raises oracle trust where a human story and the code agree. Skip if no Jira.

## Step 4 — Synthesize the test plan

`codeloom_generate_test_cases(project_id, app_url?, capability?)` starts the case writing on the
Elixa server as a job and returns at once with `job_id` and `test_plan_id` (if a job is already
running for the project it returns that one — never start a second). Per criterion it writes a test
case {title, kind (ui|api|mixed|component), steps, expected (the oracle), data_needs
(auto|confirm|required), safety}, each traced, saved chunk by chunk.

Then poll `codeloom_test_cases_status(project_id)` about every 30 seconds and show its
`progress.message` ("entry-point cases: 480 of 1,679 criteria have a case"). When `status` is
`complete`, read the plan with `codeloom_get_test_plan(test_plan_id)`: `case_count`, `by_kind`,
`needs_confirmation`, and the per-case list. If `status` is `failed`, show its `error` and stop.
(`codeloom_generate_test_plan` is a deprecated alias of `codeloom_generate_test_cases`.)

- If it returns an `error` saying there are no acceptance criteria → the BRD has no stories/ACs;
  run `/brd` (or `codeloom_decompose_capability` for a lazy BRD) first, then retry.
- Optional single-capability scope: pass `capability` to synthesize just that area.

To inspect what will be covered before or after: `codeloom_get_test_context(project_id,
capability?)` returns the stories + acceptance criteria + rules (with verbatim invariants) +
source units in scope.

## Step 5 — Present the plan + data plan (RED-first on what needs a human)

Lead with what the human must supply, not the totals:

```
→ Test plan: {case_count} cases · {by_kind}  (from the BRD)
  ⚠ Needs your input before running:
     - {required data fields}  (credentials, real codes)     [required]
     - {confirm fields}         (business values to confirm)  [confirm]
  ⛔ Needs confirmation (destructive/irreversible): {needs_confirmation} cases
     - <title> — <why>
  Coverage: {capabilities covered} · auto-mockable: {auto count}
```

Group the cases by capability. Flag every `needs_confirmation` case explicitly — these will not
auto-run later without the user's go-ahead.

## Step 6 — Human gate (the only gate) — AskUserQuestion

- **Approve** — the plan is the test spec; proceed (next: `/test data` then `/test gen`).
- **Adjust** — drop/add capabilities or scope to one; regenerate (`capability` filter) → Step 4.
- **Cancel** — stop.

## Step 7 — Write artifacts

To `<output_dir>`:
- **TESTPLAN.md** — cases grouped by capability, each with: kind, steps, expected (oracle),
  traced refs (AC/story/rule/unit), data needs, safety flag.
- **CHECKPOINT.md** — `## Identity` (project_id, test_plan_id, app_url, brd_id), `## Status`
  (init complete), `## Next` (`/test data`).

Print: `✅ Test plan ready: {case_count} cases. Next: /test data (domain values + fixtures), then /test gen.`

## Notes

- **Enumerator, not oracle:** the BRD enumerates behaviors; a human reviews the criteria, and
  (for migrations) the source app is the real oracle via `/test compare`.
- **Nothing runs in init** — no browser, no app calls. This phase only reads the BRD and writes
  a traced, reviewed plan. Execution is `/test run` (Phase 3).
