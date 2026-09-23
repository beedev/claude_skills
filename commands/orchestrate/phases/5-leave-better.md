# Orchestrate — Phase 5: Leave It Better

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 5 in_progress.**

Get the full diff:
```bash
git diff <base>...HEAD
```

Read active lane's "Quality Standards" section for lane-specific review focus.

Spawn a Review agent — subagent_type: `code-reviewer`:

```
Review this diff with a senior engineer's eye. Task: <task>
Lane: <lane> — apply quality standards from @orchestrate:lanes:<name>

<diff>

Active tool stack: <TOOL_STACK>
- Use seq for deep correctness and security analysis
- Use c7 to verify library usage matches official patterns
- Use chub to verify external API usage matches current provider docs (`chub get <provider>/<api> --lang <lang>`)

Assess:
- Correctness and edge cases
- Security (defer to Phase 4 scan — flag only NEW concerns not in scan scope)
- Error handling completeness
- Convention and style consistency
- Test coverage adequacy
- Tool usage correctness (are MCP tools used appropriately?)
- Lane-specific quality standards (from active lane file)

Return: APPROVED · APPROVED_WITH_NOTES · CHANGES_REQUESTED

For CHANGES_REQUESTED: be specific — file, line, issue, fix.
```

If **CHANGES_REQUESTED**: spawn a targeted fix agent, commit with `orchestrator(review): <issue>`, re-review once.

**Document tool usage:**

After review passes, spawn a documentation agent — subagent_type: `general-purpose`:

```
Generate tool and integration documentation for this change.

Task: <task>
Tool stack used: <TOOL_STACK>
Plan tool inventory: <tool inventory from Phase 1>

Write or update docs/tools.md with:
- MCP tools this feature depends on (and why)
- External APIs/services integrated
- New env vars required (with description and example values)
- New dependencies added (with purpose)

Format: clean markdown table per category. Append to existing file if it exists, create if not.
Commit message: orchestrator(docs): tool usage for <task-slug>
```

**Mark Phase 5 complete.** Update ORCHESTRATOR_CONTEXT.md.

---

