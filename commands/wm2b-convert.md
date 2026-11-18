# /wm2b-convert — webMethods to Boomi, as an architect performs it

The conversion lane. Claude Code is the architect; CodeLoom is the brain; MCP is retrieval; the
standards profile is the constraint; the webMethods lane is the platform knowledge.

Read `@wm2b-convert/rules.md` before any gate. Read
`~/.claude/commands/migrate/lanes/webmethods.md` before generating **anything** — it is the
platform knowledge and it is not optional. Its Quality Gate Checklist already named five defects
that shipped to a client's account because nothing read it.

## Why this exists rather than `/migrate`

`/migrate` is a code-migration spine: a compile gate, `SYMBOLS.md` for renamed exports, a unified
`src/` tree, MVP clustering by import fan-in. None of that applies. A Boomi conversion produces
components pushed to an account and verified by pulling them back, and its unit of grouping is an
interface family, not a file.

`/migrate` keeps the generic lanes — COBOL, Struts, PHP, VB. This lane owns webMethods.

## The stages

```
/wm2b-convert declare    transcribe what the package declares          (transcription)
/wm2b-convert analyse    recover the requirement — BRD + interface specs (design, LLM)
/wm2b-convert design     what the target should be, for a group        (design, reviewed)
/wm2b-convert compose    the interface's own process                   (design, bounded)
/wm2b-convert build      gate, push, verify                            (transcription)
/wm2b-convert optimize   build a group with its measured laws          (replaces compose+build
                                                                        for a profiled group)
/wm2b-convert compare    every source construct, against the account   (transcription)
/wm2b-convert status     which stages have run, and what each said
```

Two natures, kept apart. **Transcription** has one answer, is byte-reproducible, and a wrong
answer is a bug. **Design** has several answers, is argued, is reviewed, and a wrong answer is a
decision to revisit. A stage is never both.

## The three rules that decide every question here

**1 — Never infer what the package declares.** 121 of 133 units on the pilot estate carry a
declaration. Measurement is the fallback for what the package does not say, and an inference is
always marked as one. A package that declares a record with 43 fields produced a profile with 169
because this rule did not exist.

**2 — A stage may read another stage's output; it may never re-derive it.** Where one fact is
produced twice it drifts, and nothing notices: two stages numbered the same fields independently
and 561 of 956 map key references named a field that did not exist. If a stage needs something the
previous one did not emit, make that stage emit it.

**3 — A check that cannot tell must say `unchecked`.** Silence is indistinguishable from a pass.
Two maps with zero mappings reached a client's account through five green gates.

## Who owns which fact

Read it from its owner. Do not compute your own.

| fact | owner |
|---|---|
| field identity — which field is key N | the **inventory** (`/wm2b-convert declare`) |
| flow shape — steps, order, guards | the **interface spec** (`/spec`) |
| component decisions — build / reuse / link | the **plan** (`/wm2b-convert design`) |
| platform idiom — what a BRANCH becomes | the **lane** (`webmethods.md`) |
| naming, placement, mandatory structure | the **standards profile** |
| component and folder identity | the **account** |
| what has already been built | the **registry** |

## The stage ledger — non-negotiable

**Every stage records that it ran, and what its gate said.** Use
`codeloom_record_stage(run_id, gate_id, status, output)` against the run started by
`/wm2b-convert design`.

This exists because of one measurable failure: a whole estate was designed, built, pushed and
verified while three stages were never run, and nothing anywhere said so. The defects those stages
exist to catch were found instead by a person opening components in the Boomi UI, one at a time,
over two days.

`/wm2b-convert status` reads the ledger. A stage that has not run is reported as **not run** — never as
passing, and never omitted.

## Order, and what may be skipped

`declare` → `analyse` → `design` → `compose` → `build` → `compare`.

A group that declares a profile (`optimization/profiles/<group>.yaml`) substitutes
**`optimize`** for `compose` + `build` — one group is built by one path, because two entry
points into the same work drift. Everything else is unchanged, and `compare` still has the
last word.

- **`declare` may never be skipped.** Everything downstream reads its inventory.
- **`analyse` may never be skipped either.** It was absent from this list until 2026-08-24 and was
  therefore never run on G1v — so `compose` could not start at all: no BRD, no interface spec, no
  step tree to compose from. An absent stage does not produce a wrong answer, it produces an
  impossible one.
- **`design` may not be skipped** for a group of more than one interface.
- **`compare` may be deferred, never dropped.** If it has not run, say so in every report about
  that estate.

## Prerequisites

**What the work needs**: the webMethods estate on disk, a standards profile, and a target
account registry.

**What CodeLoom adds**: the estate ingested with deep analysis complete
(`codeloom_get_project_intel`) — package structure, flow services and their relationships,
recovered once instead of re-derived per interface. Without it, read the estate one package at a
time under `shared:grounding-discipline`; an estate is far too large to hold at once.
- A standards profile for the client — `config/standards/<profile>.yaml`.
- A registry for the target account — `migration-output/shared-component-registry.<account>.json`.
- A checkpoint carrying `project_id`, `output_dir` and `target_root`.

Missing any of them, stop and say which.

## Sub-skills

`@wm2b-convert/declare.md` · `@wm2b-convert/analyse.md` · `@wm2b-convert/design.md` · `@wm2b-convert/compose.md` · `@wm2b-convert/build.md` ·
`@wm2b-convert/optimize.md` · `@wm2b-convert/compare.md` · `@wm2b-convert/rules.md`

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
