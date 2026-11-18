# /test — CodeLoom BRD-driven E2E Test Capability

Claude Code CLI is the orchestrator. CodeLoom is the read-only intelligence source (BRD,
acceptance criteria, code contracts). `/test` turns a project's **recovered BRD** into a
runnable, traceable end-to-end test suite and a results report with proof.

`/test` reads shared assets only (code, ASG, BRD, data model). It **never** touches the
migration engine. It is a peer of `/migrate`, both standing on `ingest → /brd`.

## Prerequisites

**What the work needs**: a specification with acceptance criteria — each Given/When/Then is a
test case and its oracle. A BRD is the ideal shape; a written spec, a requirements document or a
story list with criteria all work.

**What CodeLoom adds**: `codeloom_get_brd` supplies that spec already structured and traced to
code, and `/brd` can recover one from an existing system. Without it, supply the spec as a file
and pass its path — do NOT reconstruct requirements by reading the source, which is the
expensive failure `shared:grounding-discipline` exists to prevent.
- The app under test is **running** and reachable at a URL, with a **known login + seeded data
  state** (deterministic tests need this; a migrated app's `DataSeeder` covers it).

## Usage

```
/test [init]                 — Load BRD → synthesize traced test cases → data plan → human gate
/test data                   — Collect domain data + generate fixtures            [Phase 2]
/test gen                    — Generate the durable Playwright + API suite         [Phase 2]
/test run [--api|--ui]       — Execute the suite → results report with proof       [Phase 3]
/test compare                — Parity: same suite vs source + target (source oracle)[Phase 6]
/test status                 — Show plan / case / run status
/test resume                 — Checkpoint recovery
```

**Argument parsing:** first word (if not a flag) is the subcommand; default `init`.

**Phase dispatch:** each subcommand loads its phase skill from `~/.claude/commands/test/`:
- `init` → @test/init.md  (implemented)
- `data`, `gen`, `run`, `compare`, `status`, `resume` — added in later build phases; until
  then they print "not yet implemented (Phase N)".

## Oracle model (how results are trustworthy)

- **Standalone app:** the BRD acceptance criterion is the oracle, but it is an *enumerator* —
  human-review the criteria; the code trace grounds each case in a real endpoint/flow.
- **Migration (`/test compare`):** the **source app is the oracle** — the same suite runs against
  source and target; source-pass/target-fail = a real regression. The BRD only enumerates *what*
  to compare.

## Safety (non-negotiable)

- Destructive/irreversible flows (payment, delete, external send) are generated as test cases
  **flagged `needs_confirmation`** and are NOT auto-executed without the user's go-ahead.
- Credentials and real domain values come from the user in `/test data`, never invented, never
  entered by the agent into third-party sites.

## Quality standards

- **Traceable:** every test case carries AC → story → capability → rule → code-unit refs.
- **Durable suite:** generate real Playwright/API spec files (re-runnable, CI-able) — never a
  throwaway live-only run. Runs cost ~zero tokens; generation is the only LLM cost.
- **No silent skips:** a flow that can't run is reported **BLOCKED** with a reason, never omitted.
- **Deterministic state:** seed a known data state + login before running.

## Artifacts (written by init, in `<output_dir>` — default `test-output/<project>/`)

- **TESTPLAN.md** — the synthesized cases, grouped by capability, with data needs + safety flags.
- **CHECKPOINT.md** — resume bookmark (project/plan ids, phase, next step).

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
