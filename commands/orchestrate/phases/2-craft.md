# Orchestrate — Phase 2: Craft

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 2 in_progress.** Update ORCHESTRATOR_CONTEXT.md.

**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation` — apply any learned rules.

Read active lane's "Generation Gates" section for lane-specific coding standards.

Spawn an Implementation agent — subagent_type: `general-purpose`, isolation: `worktree`:

```
Implement this approved plan with craftsmanship:

<plan>

Active lane: <lane> — follow generation gates from @orchestrate:lanes:<name>
Active tool stack: <TOOL_STACK>
Tool instructions:
- If c7 in stack: use Context7 (resolve-library-id -> get-library-docs) before implementing any external library usage
- If chub in stack: run `chub get <provider>/<api> --lang <lang>` before implementing any external API call — use the returned doc as the authoritative reference for request/response shapes, auth headers, and error codes. Run `chub search <term>` first if unsure of the exact ID.
- If figma in stack: use Figma MCP (get_design_context -> get_screenshot) to pull design specs and implement with 1:1 fidelity. Adapt output to project stack/components.
- If paper in stack: design in Paper BEFORE writing code — get_basic_info -> get_selection -> write_html iteratively (one visual group per call) -> get_screenshot after every 2-3 changes -> finish_working_on_nodes when done. Then implement from the Paper design.
- If stitch in stack (and paper/figma not in stack): use Stitch to generate UI screens/components before hand-coding them
- If magic in stack (and paper/figma not in stack): use Magic for UI component generation
- If playwright in stack: write Playwright tests alongside implementation
- seq is always active: use Sequential for complex reasoning steps

Standards:
- Read every file before editing it
- Follow existing patterns — code should feel native to this codebase
- No TODOs, no stubs, no shortcuts
- Handle every error path
- Every function name should sing, every abstraction feel inevitable
- Scope: only what the plan specifies — nothing more

The first solution that works is never good enough. Make it elegant.
```

Commit:
```bash
git add -A && git commit -m "orchestrator(craft): <task-slug>"
```

**Mark Phase 2 complete.** Update ORCHESTRATOR_CONTEXT.md with files_modified.

---

