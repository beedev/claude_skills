# skills/

Claude skills, loaded from `~/.claude/skills/` by symlink into this repo — the same
arrangement `commands/` already uses. One file, one history, no copies to keep in step.

```bash
ln -s ~/claude_skills/skills/<name> ~/.claude/skills/<name>
```

| Skill | What it does |
|---|---|
| [`boomi-standards-check`](boomi-standards-check/) | Checks Boomi component XML three ways: against a customer's written standards, against what the platform will actually run, and against the source system it was migrated from. Standalone — stdlib and PyYAML only, no CodeLoom import — so it runs wherever Boomi components are built. |
