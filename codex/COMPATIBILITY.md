# Codex execution conventions

Read this with a migrated workflow. It governs host-specific mechanics; domain rules remain in
the workflow. User instructions and authorization take precedence over skill defaults.

- Commands shown as `$migrate run` or `$orchestrate status` mean invoke that skill with the
  remaining words as arguments. They are prompts, not executable shell commands or environment
  variables. `USER_ARGUMENTS` means the text supplied after the skill mention.
- Read referenced Markdown files explicitly. `@path.md` in source documents was an import hint,
  not an installed tool. Local links are relative to the document that contains them. Do not
  load every phase or lane at once. Templates containing placeholders are resolved from the
  selected project or lane, never treated as literal paths.
- `Read`, `Glob`, `Grep`, `Bash`, `Write`, and `Edit` in procedure prose describe operations:
  use available read/search/shell/patch tools. Read before editing. Use native tool arguments,
  not Claude tool schemas. Keep shell arguments safely quoted.
- “Ask the user” is an actual question only when input or authorization is missing. Use an
  available user-input tool for clarification or plain text for required approvals. Never
  fabricate an answer or require a particular Claude question tool. Honor prior authorization.
- “Plan agent”, “Explore”, “general-purpose”, “testing-suite:test-engineer”, and similar role
  labels describe responsibilities, not registered Codex agent types. Use available subagent
  tools with an explicit role prompt. Read the matching role under `~/.codex/bharath/agents/`
  when present. Never assume a worktree isolation option exists: create an isolated worktree
  explicitly when useful and permitted. Do not delegate when the host disallows it; disclose
  sequential execution if independent review was requested.
- Use the available plan tool or the workflow's task files for progress, replacing TodoRead,
  TodoWrite, /spawn, and /task. Plan mode is a user/host state; do not simulate a mode transition.
- CodeLoom names such as `codeloom_list_projects` describe MCP capabilities. Discover their
  real prefixed names and schemas. CodeLoom's source intelligence is read-only, but plan, MVP,
  gate, and completion tools mutate workflow state and must stay within the user's task scope.
- If CodeLoom is unavailable, report the dependency immediately; do useful local preparation
  but never manufacture ingestion, parity scores, database state, or a successful transform.
- Use the native OpenAI Docs skill for OpenAI/Codex guidance. For other APIs, use chub when
  available or current official documentation; check the actual installed interface.
- Existing `.claude/project/` manifests and workflow state paths intentionally stay where they
  are so both hosts can resume the same project. They are data contracts, not Claude tool wiring.
- Use existing approval where it covers the exact action. Auto-run transform/fix phases only
  within the selected workflow and authorized scope. No instruction here authorizes messaging,
  committing, pushing, or deploying by itself.

The old global portrait and framework disagreed on automatic commits. The Codex port retains
the repeated explicit no-auto-commit rule. It also retires obsolete persona/flags/tool syntax.
Historical scored examples in domain references remain examples, not evidence about a new run.
