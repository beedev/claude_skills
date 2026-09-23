# Orchestrate — Phase -1: Project Memory Check (Two-Agent Initializer Pattern)

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Runs before anything else, every time, regardless of how `/orchestrate` was invoked.** This is the cross-session memory anchor — `.claude/project/manifest.json` is the ground truth that survives the context window.

See `@orchestrate:manifest` for schema. See `@orchestrate:init` for the initializer role.

**Step 1 — Detect manifest state:**

```bash
if [ -f .claude/project/manifest.json ]; then
  MANIFEST_STATE=present
  # Validate schema
  jq -e '.schema_version == 1 and (.features | type == "array")' .claude/project/manifest.json >/dev/null \
    || MANIFEST_STATE=corrupt
else
  MANIFEST_STATE=missing
fi
```

**Step 2 — Branch on state:**

| State | Action |
|---|---|
| `present` | Read manifest + progress.log. Proceed to Step 3. |
| `missing` | If `--no-manifest` flag → proceed (escape hatch). Else: prompt via `AskUserQuestion` — `[Run /orchestrate init / Proceed without manifest / Cancel]`. If "Run init" → dispatch to `@orchestrate:init` and wait. |
| `corrupt` | Halt. Print exact JSON error. Do not proceed. User fixes manually or runs `/orchestrate init --force`. |

**Step 3 — Resolve task to manifest entry:**

The user's `<task>` argument (or implicit task description) must resolve to a manifest entry:

1. Search manifest for a `passes: false` entry whose `description` or `acceptance[]` semantically matches the task. Use seq tool for matching when stack is loaded.
2. If single high-confidence match → `FEATURE_ID=<id>`, proceed.
3. If multiple candidates → `AskUserQuestion` to pick.
4. If no match → present the task and `AskUserQuestion`: `[Append as new feature #N / Match to existing #X / Cancel]`.
5. On "Append": use the atomic append op from `@orchestrate:manifest`, commit immediately as `chore(manifest): register feature #N — <task slug>`, set `FEATURE_ID`.

**Step 4 — Append to progress log:**

```bash
echo -e "$(date -u +%Y-%m-%dT%H:%M:%SZ)\tsession-start\tfeature=#${FEATURE_ID}\ttask=<slug>" \
  >> .claude/project/progress.log
```

**Step 5 — Pass `FEATURE_ID` forward.** Every subsequent phase receives `FEATURE_ID` and uses it in:
- Phase 1 plan (acceptance criteria from manifest entry → SRC validation input)
- Phase 3 validation (must satisfy `acceptance[]`)
- Phase 6 manifest flip (the bit being flipped is this specific entry)
- Progress log entries

If `--no-manifest` is set, `FEATURE_ID=null` and downstream phases skip the flip step — but everything else runs.

---

