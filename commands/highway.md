# /highway — Integration Highway discovery

Claude Code CLI is the orchestrator. CodeLoom holds the intelligence — the deterministic
stages are MCP tools, and this skill decides what to run, in what order, and what to do
with the answer.

Moving 202 interfaces one at a time costs 202 migrations. The bet worth testing is that
they are not 202 different things: they are a few repeated shapes with small differences.
If it holds, you build the shapes and reuse them.

## Prerequisites

CodeLoom MCP server running. Verify: `codeloom_list_projects`.
The four highway tools must be present: `codeloom_process_liveness`,
`codeloom_process_fingerprints`, `codeloom_compare_processes`, `codeloom_review_highway`.
If they are missing, restart Claude Code — MCP tools added during a session are not
callable in that session.

## Usage

```
/highway init      — ingest G0 then a group; check the scope holds
/highway analyse   — stages 0-2: liveness, then fingerprints
/highway cluster   — stage 3: group processes by business meaning
/highway patterns  — stages 4-5: common / optional / variation / exception
/highway synthesise— stage 6: the Integration Architecture Package
/highway review    — stage 7: the adversarial gate
/highway run       — all of the above, stopping at the first gate that fails
```

## The seven stages, and who does what

| Stage | Who | Notes |
|---|---|---|
| 1 Artifact understanding | CodeLoom deep analysis | already exists — verify coverage, never rebuild |
| 0 Liveness | `codeloom_process_liveness` | runs before clustering |
| 2 Fingerprinting | `codeloom_process_fingerprints` | meaning + structure + the standard's vocabulary |
| 3 Capability clustering | this skill + an LLM call | the only stage needing a model |
| 4 Pattern mining | `codeloom_compare_processes` | deterministic |
| 5 Normalization | `config/standards/gates.yaml` | technical half already configuration |
| 6 Highway synthesis | `codeloom_compare_processes --synthesise` | plus the decision record |
| 7 Recommendation | `codeloom_review_highway` | a gate, not a report |

## Three rules that are not negotiable

**Common code is ingested once.** Frameworks go in a G0 project, their knowledge in the
`Gates Common Services` reference notebook, their components in
`shared-component-registry.<account>.json`. A call from a group into a framework is a
**reuse**, not a missing dependency. Never copy a framework into a group project.

**Never split a family across groups.** Stage 4 reads a missing sibling as an absent
stage, so half a cluster produces a confidently wrong highway. Where closure is waived,
say so on every artifact.

**Never say why two processes differ.** That reason is almost never in the source. The
machine finds every difference and shows its evidence; the reason is an architect's
question. `codeloom_review_highway` fails if anything fills one in.

## Sub-skills

`@highway/init.md` · `@highway/analyse.md` · `@highway/cluster.md` · `@highway/patterns.md`
· `@highway/synthesise.md` · `@highway/review.md` · `@highway/rules.md`

Read `@highway/rules.md` before any gate.
