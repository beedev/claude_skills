# /spec — Generate the Boomi Integration Flow Technical Spec from the BRD

Claude Code CLI is the orchestrator. CodeLoom is the read-only intelligence source. `/spec` turns a
webMethods→Boomi project's recovered BRD into a **build-ready Integration Flow Technical Specification
(.docx) — one per interface**, generated live from the ingested project (BRD + field mappings +
connections). It is a peer of `/migrate` and `/test`; it only reads shared assets, never the engine.

The same document is also downloadable from the UI (Understanding → BRD → "Integration Flow Technical
Specs"); this skill is the CLI/batch path for generating one or all interfaces to disk.

## Prerequisites

**What the work needs**: a webMethods→Boomi interface, and its recovered requirements. Interface
specs are webMethods→Boomi only — the field mappings come from the source MAP flow services.

**What CodeLoom adds**: `codeloom_get_brd` supplies the requirements already recovered and traced.
Without it, pass the BRD as a file path; if you have no BRD at all, run `/brd` first rather than
deriving mappings by reading every flow service — see `shared:grounding-discipline`.

## Usage

```
/spec                 — list the interfaces, then generate the one(s) the user picks
/spec all             — generate a spec for every interface in the project
/spec "<interface>"   — generate the spec for one interface (BRD capability name)
```

## Steps

### 1 — Select the project
`codeloom_list_projects` → if one, confirm; if many, `AskUserQuestion` to pick. Prefer a `code`
project with a webMethods lane.

### 2 — List the interfaces
`codeloom_list_interface_specs(project_id)` →
- `webmethods: false` → **stop**: "Interface specs are for webMethods→Boomi projects only." (For other
  lanes, there is no interface-mapping template.)
- else → the `interfaces` list: each `{capability, cap_root, mapping_count}`. Show them (name + how many
  field mappings each carries) so the user sees the coverage.

### 3 — Choose scope
- `/spec all` → every interface.
- `/spec "<name>"` → that one (fuzzy-match against the capability names).
- bare `/spec` → `AskUserQuestion` to pick one or all.

### 4 — Generate
For each chosen interface:
`codeloom_generate_interface_spec(project_id, capability, output_dir?)` — writes
`Integration_Flow_Technical_Spec_<root>.docx` to `output_dir` (default `migration-output/<project_id>/`)
and returns `{path, filename, bytes}`. The document is filled from the BRD (interface identity, source/
target systems, the full **field-mapping table**, business rules, connections, sample payload); fields
the BRD cannot know (requester, dates, volumes, SLAs, security masking, ops retention) are marked
**`[NEEDS INPUT]`** — never faked.

### 5 — Report (honest, gap-first)
Print, per generated spec:
```
✅ <capability> → <path>   (<mapping_count> field mappings)
   ⚠ [NEEDS INPUT] before hand-off: requester/date, volumes & SLA, security masking, ops retention,
     environments, folder placement — the fields no code-recovered BRD can supply.
```
Remind the user: the technical core (identity, source/target, field mapping, rules, connections) is
generated; the `[NEEDS INPUT]` fields are the human/SME half of the spec, filled before build.

## Notes

- **Never faked oracles for the gaps** — a value the BRD cannot know is surfaced as `[NEEDS INPUT]`,
  not invented.
- **webMethods→Boomi only** — the tool returns `webmethods: false` for other lanes; do not attempt to
  generate.
- The spec is a *rendering* of the recovered BRD for one interface — it stays in sync with the ingested
  project (no persisted mapping tables; derived on demand).

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
