# /test gen — Generate the durable Playwright + API suite

Phase skill for `/test gen`. Generates real, re-runnable spec files to disk from the traced test
cases. This is the ONLY token-costly phase; `/test run` afterwards costs ~zero. The suite is a
lasting asset (CI-able), never a throwaway live run.

## Step 1 — Read the work-list FIRST, then load ONLY what it scopes you to

**Order matters, and getting it wrong is why generation failed on 2026-09-18.** The manifest is
what tells you how little you need; loading before you read it defeats the mechanism that exists
to keep this run small.

### 1a. Read the manifest before ANY load

`<output_dir>/suite/.regen.json` — if it exists, the backend has already decided exactly which
cases need a spec:
- `case_ids` — the ONLY cases to (re)generate this pass (missing + stale). If a case_id already has
  a `[tc:<id>]` spec on disk, OVERWRITE that test in place; otherwise add it to its capability's file.
- `scaffold` — `true` only for a first-time suite (no `node_modules`): do Step 3 (scaffold + install).
  When `false`, the suite already exists — SKIP scaffolding, just add/replace the listed specs.
- `capability` — if set, you were scoped to one capability; touch only its spec file.

If there is no `.regen.json`, you are doing a full rebuild — see 1c.

### 1b. Now load, SCOPED to the manifest

Read `CHECKPOINT.md` → `test_plan_id`, `app_url`, `output_dir`. If it is absent, take
`test_plan_id` and `output_dir` from the `--plan` / `--out` arguments you were invoked with, and
treat a missing `app_url` as "API-only specs, no UI navigation" rather than guessing a URL.

- `codeloom_get_test_plan(test_plan_id)` → the cases (title, kind, safety, counts).
- **`codeloom_get_test_context(project_id, capability=<manifest capability>)`** — the stories,
  acceptance criteria and rules for THAT capability only.

**Never call `codeloom_get_test_context` without the capability filter when the manifest names
one.** Measured on KGI Platform, 2026-09-18: unscoped it returns **491,540 characters (~123K
tokens) in a single tool result** — most of a context window, for 201 stories, when the job asked
for 16 cases in one capability. The capability-scoped call returns ~14 KB. That is a 35× reduction
from a parameter that already exists. The unscoped load is what produced
`The model's tool call could not be parsed (retry also failed)` — the child exhausted its context
in Step 1 and never reached a single spec.

Read `<output_dir>/fixtures.json` for data values; if it is absent, derive values from the
acceptance criteria and say so in your summary rather than inventing silently.

### 1c. Full rebuild (no manifest)

Generate the whole plan, but still load **one capability at a time** and finish its spec file
before loading the next. Do not load the whole project's context in one call for the same reason
as above.

Do NOT delete or rewrite specs for cases not in `case_ids`. The backend stamps content hashes after
you finish (you do not manage staleness) and removes the manifest.

## Step 2 — chub / Context7 GATE (current standards, not model recall)

Before writing ANY spec, fetch current standards:
- Context7: `Playwright test` (`@playwright/test`, `test`, `expect`, `page`, fixtures, config).
- Context7: API testing with Playwright (`request` fixture) OR the app's API test idiom.
Derive project layout + idioms from these, not from memory.

## Step 3 — Scaffold the suite (once)

In `<output_dir>/suite/`:
- `package.json` (+ `@playwright/test`), `playwright.config.ts` (baseURL = app_url; `reporter`
  must honor the env override so cascade steps can redirect JSON per-step:
  `[['json', {outputFile: process.env.PLAYWRIGHT_JSON_OUTPUT_NAME || 'results.json'}], ['html']]`).
  **Proof on PASS, not just failure** — set `use: { screenshot: 'on', trace: 'retain-on-failure' }`:
  a final screenshot for every UI test (light), and full traces only on failure (they are multi-MB).
- `fixtures.ts` — load `fixtures.json` (login, values, seeded ids). The worker-scoped `session`
  fixture MUST **prefer a threaded token before logging in**: a scenario cascade's run worker logs in
  ONCE and passes the bearer down via `process.env.CODELOOM_TEST_FIXTURES` (`{auth_token, client_id,
  role}`) — so every step reuses that one login instead of re-authenticating (which trips single-session
  guards and 401s earlier steps). Shape: `const s = threadedSession() ?? await login();` where
  `threadedSession()` reads `JSON.parse(process.env.CODELOOM_TEST_FIXTURES||'{}').auth_token` and returns
  a `Session` from it, or `null` (standalone run → each worker logs in itself).
  - **UI login must ALSO reuse the threaded session, not re-login.** For a single-session app (a new
    login revokes the old token), a UI step's form login would revoke the API steps' token → they
    401. So `uiLogin(page)` must, when a token is threaded (`CODELOOM_TEST_FIXTURES.auth_token`),
    INJECT it (+ the threaded user object) into the app's auth storage and let the app restore the
    SAME session — never a second login. Fall back to a real form login only standalone.
  - **API PROOF — the `authed` request context MUST record every call.** Wrap the context (a `Proxy`
    over its verb methods) so each request appends `{method, url, status, request, response}` to a
    per-test log, and after `use()` write it to a FILE and attach it:
    `const p = testInfo.outputPath('api-calls.json'); fs.writeFileSync(p, JSON.stringify(log,null,2));
    await testInfo.attach('api-calls', {path: p, contentType: 'application/json'})`. **Attach by
    `path`, NOT `body`** — the results parser + proof endpoint are path-based and drop body-only
    attachments. Mask secret-looking keys (`/pass|token|secret|authorization|ticket/i` → `***`) so
    tokens/passwords never persist. Playwright buffers the APIResponse body, so reading it in the
    wrapper does not stop the test reading it again.
  - **Every API spec MUST make its calls through this shared `authed` fixture** (or `./support` which
    re-exports it) — NOT a local `pwRequest.newContext()` helper or bare `@playwright/test` import, or
    the call escapes proof capture. One shared instrumented context = universal API proof.
- `cascade.ts` — the **scenario state-bus helper** (see Step 3.5). Every spec that produces or
  consumes cross-step state imports from here. It is a no-op in a plain `/test run` (env unset),
  so the same durable specs work both standalone and inside a cascade.

## Step 3.5 — Cascade state-bus helper (`cascade.ts`)

A scenario cascade runs these specs **in order as one journey**, threading state between steps.
The worker (`run_worker._execute_scenario`) passes state through three env vars — mirror the
contract exactly (names are fixed by `codeloom/core/testing/scenario_ctx.py`):

| Env var | Direction | Contents |
|---|---|---|
| `CODELOOM_CTX` | **read** | JSON object of **non-secret** state produced by earlier steps (ids, symbols, order numbers) |
| `CODELOOM_TEST_FIXTURES` | **read** | JSON object of **transient secrets** (tokens, passwords) — never persisted to disk |
| `CODELOOM_CTX_OUT` | **write** | path to a JSON file; write the values THIS step produces for later steps |

Write `cascade.ts` with exactly this shape (adapt imports to the project's idiom):

```ts
import * as fs from 'fs';

const _json = (s?: string) => { try { return s ? JSON.parse(s) : {}; } catch { return {}; } };

/** Non-secret state produced by earlier cascade steps ({} in a standalone run). */
export const ctx: Record<string, any> = _json(process.env.CODELOOM_CTX);

/** Transient secrets for this cascade ({} in a standalone run) — never write these to CODELOOM_CTX_OUT. */
export const secrets: Record<string, any> = _json(process.env.CODELOOM_TEST_FIXTURES);

/** Publish values THIS step produces for later steps. Merge-append (never overwrite the file). */
export function produce(values: Record<string, any>): void {
  const out = process.env.CODELOOM_CTX_OUT;
  if (!out) return;                       // standalone run — nothing to thread
  const prev = fs.existsSync(out) ? _json(fs.readFileSync(out, 'utf8')) : {};
  fs.writeFileSync(out, JSON.stringify({ ...prev, ...values }));
}
```

Rules the specs must follow:
- **Consume** cross-step state with `ctx.<key>` (e.g. `ctx.client_id`). If a value the step needs is
  absent (standalone run), fall back to `fixtures.json` / a seeded default so the spec still runs green
  on its own.
- **Produce** only what the step's decomposed `produces` list declares, via `produce({...})`. The bus
  allowlists declared keys and drops anything secret-looking, so never rely on leaking extra keys.
- **Never** `produce()` a token/password/secret — those live only in `secrets` and stay transient.

## Step 3.6 — Step-up / passkey-gated writes — clear the gate, don't fake it

Some WRITE endpoints require a fresh **step-up** (WebAuthn/passkey re-auth) even for a logged-in user
(e.g. "add a bank account", "disable a kill-switch"). To test the real validators behind such a gate
(NON-destructive writes like account opening — country/format/name checks), you must get past step-up.

**PREFER the test-environment bypass (simplest + reliable).** If the app under test exposes a
dev/test step-up bypass — a **DevOpen** auth mode, or a dev flag like `Auth__StepUpBypass=true` — the
test env runs with it on, and the gated write **executes directly**: submit invalid input → assert the
real validation error (400/422 with the field message), submit valid input → assert the created record.
This is the functional test. Probe the live endpoint first: if a bad-body POST returns **400** (a
validator) rather than **403 `stepup_required`**, the bypass is active — generate the validation
assertions. Do NOT enrol a passkey or attach an authenticator in this case; it's unnecessary.
(Destructive writes — withdrawals, deletes — stay `test.skip`'d regardless; the bypass is only so
non-destructive validators can run.)

**Fallback — real FIDO2 with a virtual authenticator** (only if no bypass is available and the write
must be exercised): a passkey is **not** necessarily a fingerprint —
it's a WebAuthn credential, and a **virtual/software authenticator** produces valid assertions in
automation with **no biometric**. So a step-up-gated write is fully testable: attach a virtual
authenticator, enrol a passkey through the app's real flow, clear step-up, and the write executes.
Do NOT settle for asserting the 403 when the AC is about the write succeeding — that only proves the
gate exists, not that the feature works.

Detect the need: the case's source/oracle mentions step-up / `RequireStepUp` / passkey / a 403
`stepup_required`, OR the endpoint is a sensitive write. For those, scaffold `stepup.ts`:

```ts
// Clear a WebAuthn step-up gate in automation with a VIRTUAL authenticator (Chrome DevTools
// Protocol) — no hardware, no biometric. Attach it BEFORE login; the app's own
// navigator.credentials.create()/get() calls then resolve against it.
import type { Page } from '@playwright/test';

export async function attachVirtualAuthenticator(page: Page) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('WebAuthn.enable');
  const { authenticatorId } = await cdp.send('WebAuthn.addVirtualAuthenticator', {
    options: { protocol: 'ctap2', transport: 'internal', hasResidentKey: true,
               hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true },
  });
  return { cdp, authenticatorId };
}
```

The step-up spec pattern (UI-driven, so the app's own ceremony runs against the virtual authenticator):
1. `attachVirtualAuthenticator(page)` **before** logging in (login itself may now require the passkey).
2. Log in via the UI.
3. **Enrol a passkey once** through the app's real Security/passkey flow (drive the register ceremony
   — `navigator.credentials.create()` resolves via the virtual authenticator). Discover the exact
   endpoints/flow from the app (Context7 / the app's own JS), don't guess.
4. Perform the gated write through the UI; when the step-up modal/assertion fires, the virtual
   authenticator signs it automatically (`isUserVerified: true`). The write completes.
5. Assert the real post-condition (the record was created / the action took effect) — the oracle.

Notes:
- **Enforced mode:** real FIDO2 — the virtual authenticator is required (steps above).
- **DevOpen mode:** step-up auto-passes (the ceremony returns a dev bypass) — no authenticator needed;
  just complete the flow. Detect from the `stepup/options` response shape.
- **API-only tests** (no browser) can't run WebAuthn — for a pure-API step-up write, either drive the
  ceremony in a browser context first and reuse the resulting session, or keep the API test asserting
  the **gate** (403 `stepup_required`) and cover the *successful write* with the UI spec above. Never
  green-wash a gated write you didn't actually clear.

## Step 4 — One spec per test case (TRACEABILITY IS MANDATORY)

For each case **in scope** (the `.regen.json` `case_ids` when present, else every case), generate a
test. **Embed the case id in the test title as `[tc:<test_case_id>]`** — this is how run results map
back to the traced cases. Do NOT omit it. When incremental, replace an existing `[tc:<id>]` test in
place and leave the file's other tests untouched.

- **api** cases → use Playwright's `request` fixture (or the app's API idiom): call the endpoint
  from the case `steps`, assert the `expected` (the oracle). Preserve invariants EXACTLY.
- **ui** cases → a browser test: drive the `steps` (navigate, fill, click) against real selectors,
  assert the on-screen `expected`.
- **mixed** → both, in one test or a UI test that also checks the API.
- **safety == needs_confirmation** (destructive/irreversible): generate the test but mark it
  `test.skip` / `test.fixme` with a comment "needs human confirmation — destructive"; NEVER let it
  auto-run. List these in the summary.

**HOLISTIC (mixed) specs from the UI↔API map — prefer these when a UI path exists.** CodeLoom can map
which frontend screen + control drives each backend endpoint (`codeloom/core/ui_api`: static extract +
dynamic crawl → `ui_calls_api` edges, surfaced as a per-behaviour RECIPE
`{screen, entry_selectors, method, path, backend_action}`). When a behaviour's endpoint has a recipe
(`holistic_recipe(...).found`), generate ONE **holistic** test instead of a separate api-only + ui-only
pair — it drives the screen AND verifies the API in a single flow, so a PASS shows the app *and* proves
the server:
1. `page.goto(recipe.screen)` (the real route the component renders on).
2. Click `recipe.entry_selectors[0]` (the real, crawler-verified control — e.g. `button:has-text("Manage
   watchlist")`), then drive the sub-flow (the panel/dropdown/fields) with real selectors.
3. Assert the on-screen result (the thing the AC says the user should see).
4. Assert the underlying API fired: `recipe.method recipe.path` returned the expected status/body (the
   `authed`/page recorder already captures it).
5. Screenshot (automatic with `screenshot:'on'`).
Honour the app's real constraints from the recipe/DOM (e.g. a watchlist only accepts basis-set symbols —
never a made-up value). When a behaviour has **no** recipe (pure backend), keep it api-only — honest.
The `mixed` case kind IS the holistic test; the recipe is how you know the screen + what to click.

Use fixtures for data; use the case `expected` as the assertion oracle; keep selectors real (from
the app, not guessed). One capability → one spec file (`<capability>.spec.ts`) grouping its cases.

**NL-INJECTABLE PARAMETERIZATION (mandatory when the case has a concrete subject value).** So a
natural-language prompt ("add **YMU6** … remove it") can drive the case with the user's own value,
declare the case's PRIMARY SUBJECT — the one concrete data value the user would name — as a single
named `TC_<TYPE>` env override, defaulting to the fixture/seeded value:
```ts
const SYMBOL = (process.env.TC_SYMBOL ?? fixtures.watchlist.symbol).trim().toUpperCase();
```
- The default keeps the spec runnable standalone; the override lets the NL run pass the user's value.
- Use ONLY this controlled type vocabulary (the injector binds by type): `TC_SYMBOL`, `TC_BANK_CODE`,
  `TC_COUNTRY_CODE`, `TC_ACCOUNT_NUMBER`, `TC_AMOUNT`, `TC_EMAIL`, `TC_CLIENT_ID`, `TC_ORDER_ID`.
- Parameterize the **subject only** — the entity the case is *about* — never every literal.
- **Do NOT parameterize when the oracle depends on an EXACT value, ordering, or invariant** (e.g. a
  normalization case that must send a specific messy string, a "returned in insertion order" case, a
  fixed threshold/constant). Substituting there would falsely fail — keep those hardcoded and skip
  the `TC_*` input. Honesty over uniformity.
- The injected value must still satisfy the app's real constraints (a watchlist only accepts a valid
  basis-set symbol) — the run layer validates before injecting; your spec just reads `TC_<TYPE>`.

**Robust setup/teardown (avoid false reds on a shared seeded account).** A capability's specs run
against ONE live account, so a mutating test must leave state as it found it — but do it without
brittle assertions:
- **Restore is a CONTENTS invariant, not an ORDER one.** When a teardown restores a collection
  (watchlist, cart, list) by remove+re-add, the server usually *appends* re-added items, so the
  restored order legitimately differs from the captured baseline. Compare **sorted** (or as sets):
  `expect([...restored].sort()).toEqual([...baseline].sort())` — never a raw order-sensitive
  `.toEqual(baseline)` on a list the server reorders.
- **Data preconditions belong in the run, not the assertion.** If a UI case needs ≥N seeded rows,
  seed them in `beforeAll` (via the API) rather than asserting the account happens to have them —
  a fresh test account otherwise fails setup and cascades "did not run" onto every dependent test.
- **Never run a capability's specs multi-worker against the shared account**: single-session guards
  revoke each other's token and concurrent writes race. Per-file, `--workers=1` is the safe mode.

**Cascade wiring (per case):** if the case is used in a scenario cascade, import `ctx`, `secrets`,
`produce` from `./cascade` (Step 3.5). Read any upstream value the steps flow through it with
`ctx.<key>` (fall back to a fixture/seed when absent so the spec still passes standalone), and after
the assertions call `produce({ <key>: <value> })` for each value a **later** step consumes — but only
keys the case's decomposed `produces` declares, and never a secret. A spec with no cross-step
dependency ignores `cascade.ts` entirely; it stays a valid standalone `/test run` spec.

## Step 5 — Compile gate (hard)

`cd <output_dir>/suite && npm install && npx playwright test --list`.
- Exit 0 + the expected test count listed → pass.
- Errors → fix (missing import, bad selector syntax, config) up to 3 rounds. If still failing,
  STOP, record blockers in CHECKPOINT.md, do not proceed.

## Step 6 — Checkpoint

CHECKPOINT.md `## Status`: gen complete (N specs, M tests, K skipped-destructive).
`## Next`: `/test run`.
Print: `✅ Suite generated: {tests} tests across {specs} specs ({skipped} destructive skipped). Next: /test run.`

## Notes

- The suite is durable and re-runnable — regenerate only when the app or BRD changes.
- Every test carries `[tc:<id>]`; without it, results can't be traced back and the run is wasted.
