# Grounding Discipline — how a skill learns about a codebase without reading it

Applies to every flow that works against existing code: `/enhance`, `/migrate`, `/build`,
`/orchestrate`, `/test`. Read this once at the start of a run; it is short on purpose.

## Why this exists

On 2026-09-23 a `/enhance` run against a 373-file, 67,165-line repository consumed
**200,000,000 cached context tokens**. Nothing malfunctioned. The skill said "ground every
stage in the existing code", the runner had no retrieval tool, and so it did the only thing
left: it read the repository. One full pass is ~698,000 tokens; an agentic flow re-sends its
context every turn, so roughly 287 turns reached 200M.

The skill described **what** to do and **in what order**, and gated the human at each stage.
It said nothing about **what it may cost to find something out**. That is the gap this closes.

It is not a CodeLoom rule. CodeLoom makes locating cheaper and more semantic; it does not make
it optional, and its absence must not change the shape of the work.

## The rule

**Locate before you read.** A file may be read only after a search has named it.

Three consequences, all enforceable by the runner on itself:

1. **Never read a directory, a tree, or "the codebase".** There is no task for which the answer
   is every file.
2. **Search returns a LIST; the list is not the content.** Get paths first, judge them, then
   read the few that matter. A search that returns file contents has already lost.
3. **State the budget before the stage, and the actual before the next.** "This stage read 9
   files / ~40K tokens." A number no one writes down is a number no one notices.

If a stage genuinely needs more than ~20 files, say why in one line before proceeding. That
sentence is the guardrail — not a limit to obey silently, but a claim someone can dispute.

## The tool ladder

Use the highest rung available. Every rung returns a **slice**; none returns the corpus.

**Rung 0 — the code map, when the flow has built one.** `/orchestrate` Phase 0b writes
`.claude/project/codemap.md`: every type and function with its file and line, the import hubs,
the entry points, the stack. Measured on a 2,909-file repository: 3 seconds to build, ~6,000
tokens to read, read once. Build or refresh it with
`~/.claude/commands/orchestrate/bin/codemap.sh`. It works on any repository and needs nothing
but `git`, `grep` and `awk`.

There is a matching index for documents: `docmap.sh --notebook <dir>` writes `.claude/project/docmap.md` — every heading and requirement id with its line. Measured on a 70-document set: 309,105 tokens of source indexed to 12,078. It names the files it could not read (`.docx`, `.pdf`) rather than skipping them, because an unindexed document must not look like a document with no requirements in it.

Absence from either map means **unknown**, never "does not exist" — it cannot see keyword-less
declarations (Java and C# methods), and it deliberately excludes test files and `_private` names.
When the map is silent, drop to rung 1; do not read the tree.

| you need | with CodeLoom | without it |
|---|---|---|
| where does X live | `codeloom_search_codebase` | the code map, then `grep -rl "<term>" .` — paths only, then read the top few |
| the stack + conventions | `codeloom_get_project_intel` | the code map's Stack and Shape sections; else manifests ONLY |
| context to edit against | `codeloom_get_compiled_context` | read only the files a search named, at the lines it named |
| who breaks if I change X | `codeloom_blast_radius` | `grep -rn "\b<symbol>\b" .` — the reference list IS the blast radius |
| the dependency graph | `codeloom_get_import_graph` | the code map's Import hubs section |
| recovered requirements | `codeloom_get_brd` | none. Proceed without it and SAY so — do not reconstruct it by reading the source |
| repo conventions | `codeloom_get_reverse_doc` | `README` + `docs/` index if present |
| intent / SOW / requirements | `codeloom_search_knowledge` | the **document map** (`orchestrate/bin/docmap.sh --notebook <dir>`), then read the cited `path:line` — never a document whole |

The bottom rung is never "read everything". If a row has no local equivalent, the honest move
is to proceed without that input and record the gap — not to substitute brute force for it.

**Which tool, when: is the code on disk?** The rungs above assume a working tree. That
assumption fails in exactly the engagements that matter most. An estate delivered as a zip is
ingested into CodeLoom and its full source lives in `code_units.source` — measured: CEFA
3,944/3,944 units, Athena 2,360/2,360, Gates G3 1,153/1,153. There is no `grep` fallback for a
repository that was never checked out.

So test the condition rather than preferring a tool:

| the code is | locate with | read with |
|---|---|---|
| checked out (a path you can `ls`) | the code map, then `grep -rl` | open the file at the line |
| ingested only (no working tree) | `codeloom_search_codebase` | `codeloom_get_source_unit` |

Reaching for the MCP when `grep` would do wastes nothing but adds a dependency. Reaching for
`grep` when there is no tree produces an empty result that reads exactly like "no matches" — a
silent wrong answer, which is worse. Check first.

**On `rg`.** Prefer it when it is genuinely there, but verify rather than assume: on this
developer's machine `rg` is a **shell function injected by the agent harness**, with no binary
anywhere on `PATH`. It works when you type it and vanishes inside a script or a headless child.
`command -v ctags` has the same trap — macOS ships BSD ctags, which has no `-R` and indexes
almost nothing, yet the check passes. A grounding rule that depends on a tool which is silently
absent is precisely how the expensive fallback gets taken. `grep` is always present; write the
instruction against `grep` and treat `rg` as an optimisation.

## Subagents: for fan-out, never for carrying the task

A subagent and a skill solve different problems, and conflating them is how runs go wrong.

- A **skill** is instructions in the one loop. It changes how you behave. Costs its text once.
- A **subagent** is a second context. It changes what you have to carry. Costs a handoff.
- An **artifact on disk** changes what has to be re-derived. Costs one write, then a cheap read
  forever.

Dispatch a subagent only for **bounded, read-only fan-out** — "read these forty candidates, tell
me which three define the transaction boundary." The state it discards is state you never wanted
back. Never hand a subagent the task itself: that handoff is lossy in exactly the way the
literature warns about, and the thing it drops is the conversation you needed.

**When a subagent reads widely, its finding is written to the map, not merely returned.** A
handoff that returns a string dies at the boundary. A handoff that appends a `## Findings`
section to `.claude/project/codemap.md` is free for every later phase and every later session.
A subagent is otherwise just a cache with no persistence.

## The failure this prevents

An unbounded fallback does not announce itself. It produces plausible work, at plausible pace,
and the only visible symptom is the bill. That is why the rule is "locate before you read"
rather than "be careful": a rule you can check after the fact is worth more than an intention.
