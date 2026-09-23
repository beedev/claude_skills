# Orchestrate — Phase 6: Ship

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 6 in_progress.**

**GATE CHECK**: Read `@orchestrate:rules § Gate: deploy/commit` — apply any learned rules.

**Manifest bit-flip — runs ONLY if Phase 3 (tests) AND Phase 5 (review) both green AND `FEATURE_ID` is set:**

This is the single signal that says "feature is done." Verification is non-negotiable — no green light, no flip. See `@orchestrate:manifest` for the atomic operation.

```bash
if [ -n "$FEATURE_ID" ] && [ "$TESTS_PASSED" = "yes" ] && [ "$REVIEW_APPROVED" = "yes" ]; then
  COMMIT_SHA=$(git rev-parse HEAD)
  TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)

  jq --arg id "$FEATURE_ID" --arg sha "$COMMIT_SHA" --arg ts "$TIMESTAMP" \
     '(.features[] | select(.id == ($id | tonumber))) |=
      (.passes = true | .verified_by = $sha | .verified_at = $ts | .commits += [$sha])
      | .updated = ($ts | split("T")[0])' \
     .claude/project/manifest.json > .claude/project/manifest.json.tmp
  mv .claude/project/manifest.json.tmp .claude/project/manifest.json

  echo -e "${TIMESTAMP}\tfeature-shipped\tid=${FEATURE_ID}\tcommit=${COMMIT_SHA}\tduration=${DURATION}min" \
    >> .claude/project/progress.log

  git add .claude/project/manifest.json .claude/project/progress.log
  git commit -m "orchestrator(complete): flip feature #${FEATURE_ID} to passing

Verified by: ${COMMIT_SHA}
Tests: green | Review: approved"
fi
```

If `FEATURE_ID` is null (e.g., `--no-manifest` was set): skip the flip. The audit trail still gets written.

**Gather run metrics:**

```bash
END_TIME=$(date +%s)
DURATION=$(( (END_TIME - START_TIME) / 60 ))
COMMIT_COUNT=$(git log <base>...HEAD --oneline | wc -l | tr -d ' ')
FILES_CHANGED=$(git diff <base>...HEAD --stat | tail -1)
```

Pull session summary:
```
mcp__simple-ai-provenance__get_session_summary
```

**Generate lane-specific completion report** (per @orchestrate:report):

Read active lane's report additions:
- **feature**: Acceptance criteria checklist
- **bugfix**: RCA summary (problem, root cause, fix, regression risk)
- **performance**: Before/after metrics table
- **security**: Vulnerability status table
- **refactor**: Behavior preservation proof
- **greenfield**: Architecture conformance check

Write audit trail:
```bash
mkdir -p .claude/runs
cat > .claude/runs/<branch-slug>.md << EOF
# Orchestration Run: <task>

**Branch**: <branch>
**Developer**: <dev>
**Lane**: <lane>
**Started**: <START_LABEL>
**Duration**: ~<DURATION> min

## Tool Stack
<TOOL_STACK>
<TOOL_RATIONALE>

## Phases
- Phase 0 — Foundation: Lane=<lane>, intake=<yes/skipped>
- Phase 1 — Plan: SRC validated, approved
- Phase 2 — Craft: <commit count> commits
- Phase 3 — Test: <pass or: N fix cycles needed>
- Phase 4 — Security: <CLEAN or: N fixed, N acknowledged>
- Phase 5 — Review: <APPROVED / APPROVED_WITH_NOTES>
- Phase 6 — Ship: complete

## Lane Report
<lane-specific report content>

## Security Scan
- Result: CLEAN | <N> findings fixed, <N> acknowledged
- Auto-fixed: <list or "none">
- Acknowledged risks: <list or "none">

## Commits
<git log output>

## Files Changed
<git diff stat>

## Session Activity
<provenance summary>
EOF

git add .claude/runs/ && git commit -m "orchestrator(audit): run trail for <task-slug>"
```

**Final APPROVAL GATE — show the user:**

```
---
  Ready to ship

  Branch:   <branch>
  Base:     <base>
  Lane:     <lane>

  Changes
  <git log <base>...HEAD --oneline>
  <git diff <base>...HEAD --stat>

  Tool Stack
  <TOOL_STACK> — <TOOL_RATIONALE>

  Security
  <CLEAN or: N fixed, N acknowledged>

  Run Summary
  Agents spawned:  5-8
  MCPs used:       <from TOOL_STACK>
  Files modified:  <count>
  Commits:         <COMMIT_COUNT>
  Duration:        ~<DURATION> min
  Prompts sent:    <from provenance>
---
```

**Use AskUserQuestion:**
> Ready to ship? -> Push branch / Create PR / Hold / Abort

On **Push**:
```bash
git push -u origin <branch>
```

On **Create PR** (or `--pr` flag):

Read active lane's deploy expectations for commit format. Generate PR description with lane-specific sections (per @orchestrate:deploy).

```bash
sap-pr --base <base>
# If running from outside the git root, add: --repo <path-to-git-root>
```

Note: `sap-pr` creates the PR via `gh` and automatically pre-fills the body with AI provenance (session prompts, files changed). The audit trail is already committed to `.claude/runs/` and will appear in the diff.

**Mark Phase 6 complete.** Update ORCHESTRATOR_CONTEXT.md: current_phase=complete.

---

