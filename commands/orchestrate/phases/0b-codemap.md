# Orchestrate — Phase 0b: Code Map

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence. Runs after Phase 0, before Phase 1.

## Why this phase exists

`.claude/project/` already holds **product** memory — what we are building (`manifest.json`),
how to bring the environment up (`bootstrap.sh`), what happened before (`progress.log`). It has
never held anything about the **code**. So every phase re-derived "where does X live" the only
way it could without a store: by reading files into the context window.

On 2026-09-23 that fallback cost 200,000,000 cached tokens on a 373-file repository. Nothing
malfunctioned. The store existed; the shelf for code facts was empty.

This phase fills it. One command, one file, read once.

## Do this

```bash
~/.claude/commands/orchestrate/bin/codemap.sh
```

It is a no-op when the map is already current — freshness is a comparison against `HEAD`, not a
rebuild. Add `--refresh` to force one, `--budget-kb 128` when you want the function index on a
large repository.

Then **read `.claude/project/codemap.md` once**, and do not read it again this run.

Print one line: `Code map: <N> symbols, ~<K>K tokens, detail=<level>`.

## What it costs, and why that is the point

The scan emits tens of thousands of lines. All of them go to disk; none enter a context window.
You run one command and read one finished file. Measured on a 2,909-file repository: 3 seconds,
3,596 symbols, ~6,000 tokens at the default budget.

The comparison that matters: one full read pass of a repository half that size is ~698,000
tokens, and an agentic loop re-sends it every turn.

## How to use it for the rest of the run

The map is now the **top rung** of `shared:grounding-discipline`. Locate in it first. Open a file
only at a line the map names, or only after `grep -rl` names it.

Two honest limits, both stated in the map's own header:

- **It cannot see keyword-less declarations** — Java and C# methods, most class members. Their
  enclosing type is listed, which is enough to locate them.
- **Test files and `_private` names are excluded** — 3,714 of 10,608 symbols on this repository,
  for close to no locating value. Tests are findable by path; a private helper is in the file you
  are already reading.

Absence from the map means *unknown*, never *does not exist*. If the map is silent, fall to
`grep -rl` — not to reading the tree.

## If a subagent reads widely, it writes back

Some questions need forty files read to answer three. When you dispatch a bounded read-only
subagent for that, its finding is **appended to the map**, not merely returned. A handoff that
returns a string is lossy exactly as the literature warns; a handoff that leaves a section behind
in `codemap.md` is free for every later phase and every later session.

Append under a `## Findings` heading, with the date and what question it answered.

**Mark Phase 0b complete.** Update ORCHESTRATOR_CONTEXT.md progress.

---
