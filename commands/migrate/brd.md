# /migrate brd — alias for `/brd`

`/migrate brd` is a **thin alias** for the first-class `/brd` skill. The BRD is the shared
requirement spine (consumed by both `/migrate` and `/test`), so it lives at the top level now,
not under migration.

**Action:** load and follow `~/.claude/commands/brd.md` (`@brd.md`) exactly. Behavior is
identical to before — generate the recovered BRD from deep analysis, present the RED-first
completeness gate, review/accept, stop (no transform). `/migrate init` continues to reuse the
recorded `brd_id` unchanged.

This alias exists purely for backward compatibility; prefer `/brd` going forward.
