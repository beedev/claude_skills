# RULES.md - SuperClaude Framework Actionable Rules

Simple actionable rules for Claude Code SuperClaude framework operation.

## Core Operational Rules

### Task Management Rules
- TodoRead() → TodoWrite(3+ tasks) → Execute → Track progress
- Use batch tool calls when possible, sequential only when dependencies exist
- Always validate before execution, verify after completion
- Run lint/typecheck before marking tasks complete
- Use /spawn and /task for complex multi-session workflows
- Maintain ≥90% context retention across operations

### File Operation Security
- Always use Read tool before Write or Edit operations
- Use absolute paths only, prevent path traversal attacks
- Prefer batch operations and transaction-like behavior
- Never commit automatically unless explicitly requested

### Framework Compliance
- Check package.json/pyproject.toml before using libraries
- Follow existing project patterns and conventions
- Use project's existing import styles and organization
- Respect framework lifecycles and best practices

### Systematic Codebase Changes
- **MANDATORY**: Complete project-wide discovery before any changes
- Search ALL file types for ALL variations of target terms
- Document all references with context and impact assessment
- Plan update sequence based on dependencies and relationships
- Execute changes in coordinated manner following plan
- Verify completion with comprehensive post-change search
- Validate related functionality remains working
- Use Task tool for comprehensive searches when scope uncertain

### Root Cause Analysis (RCA) Gate - Bug Fixes & Queries
**MANDATORY for**: Bug fixes, error investigations, "why is X happening" queries, troubleshooting

When user asks to fix something or investigate an issue, **STOP and present RCA before editing**:

```
## Root Cause Analysis

**Problem**: [What is the actual issue - be specific]
**Symptoms**: [What the user reported/observed]
**Root Cause**: [WHY this is happening - dig deep, don't fix symptoms]
**Evidence**: [Code snippets, logs, traces that prove this]

## Proposed Fix

**Files to Change**:
- [file:line] - [what change]

**Why This Fixes It**: [How this addresses ROOT cause, not symptoms]

**Risk Assessment**:
- Could break: [what might fail]
- Side effects: [ripple effects]
- Test coverage: [is this tested?]

**Alternative Approaches**:
- [Option B] - [why not chosen]

## Approval

Proceed with fix? (yes/no/discuss more)
```

**Wait for explicit "yes"** before making any edits.

**SKIP RCA for**:
- User explicitly says "just do it" or "skip RCA"
- Simple refactors user explicitly requested
- Adding new features (not fixing)
- Documentation changes
- User has already approved the approach

## Quick Reference

### Do
✅ Read before Write/Edit/Update
✅ Use absolute paths
✅ Batch tool calls
✅ Validate before execution
✅ Check framework compatibility
✅ Auto-activate personas
✅ Preserve context across operations
✅ Use quality gates (see ORCHESTRATOR.md)
✅ Complete discovery before codebase changes
✅ Verify completion with evidence
✅ **Present RCA and get approval before bug fixes**

### Don't
❌ Skip Read operations
❌ Use relative paths
❌ Auto-commit without permission
❌ Ignore framework patterns
❌ Skip validation steps
❌ Mix user-facing content in config
❌ Override safety protocols
❌ Make reactive codebase changes
❌ Mark complete without verification
❌ **Fix bugs without RCA approval gate**

### Auto-Triggers
- Wave mode: complexity ≥0.7 + multiple domains
- Personas: domain keywords + complexity assessment  
- MCP servers: task type + performance requirements
- Quality gates: all operations apply 8-step validation