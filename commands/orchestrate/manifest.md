---
name: orchestrate-manifest
description: Project memory schema and atomic operations — the ground truth that survives the context window
---

# Orchestrate: Project Manifest

The single source of truth for "what is this project, and what's done?" Lives on disk at `.claude/project/manifest.json`. Persists across sessions, across `/clear`, across machines. Agents read it at session start; they only flip booleans on verified completion. Humans edit structure when scope shifts.

This is the cross-session counterpart to `ORCHESTRATOR_CONTEXT.md` (which is per-task).

---

## Why JSON, not Markdown

Empirically, agents treat Markdown as prose — they reformat it, "improve" it, drift. JSON's schema imposes a cost on sloppy edits. The format itself resists corruption. This is intentional and load-bearing — do not rewrite the manifest as Markdown.

---

## Directory layout

```
.claude/project/
  manifest.json     # ground truth — features, status, acceptance
  bootstrap.sh      # one-shot env-up — pinned, committed
  progress.log      # append-only cross-session log
  README.md         # explains the contract for humans
```

All four files are committed to git. Teammates inherit the project memory on clone.

---

## Schema (v1)

```json
{
  "$schema": "https://claude.bharath/project-manifest/v1",
  "schema_version": 1,
  "project": "<short name, kebab-case>",
  "created": "YYYY-MM-DD",
  "updated": "YYYY-MM-DD",
  "stack": ["<lang>", "<framework>", "..."],
  "features": [
    {
      "id": 1,
      "category": "<one of: auth | api | ui | data | infra | bugfix | refactor | perf | security | docs>",
      "lane_hint": "<one of: feature | bugfix | refactor | performance | security | greenfield>",
      "description": "<single declarative sentence>",
      "acceptance": [
        "<criterion 1 — concrete, testable>",
        "<criterion 2>"
      ],
      "passes": false,
      "verified_by": null,
      "verified_at": null,
      "commits": [],
      "notes": ""
    }
  ]
}
```

### Field rules

- `id` — monotonic integer, never reused. Deleted features stay as `{"id": N, "deleted": true}` tombstones.
- `category` / `lane_hint` — guide Phase 0 lane detection. `lane_hint` overrides keyword matching when present.
- `description` — one sentence. If you can't say it in one sentence, it's two features.
- `acceptance` — concrete, observable criteria. "Logs in" is bad; "POST /login with valid creds returns 200 + JWT" is good.
- `passes` — flipped to `true` ONLY by Phase 6 of `/orchestrate`, ONLY after Phase 3 (tests) AND Phase 5 (review) both green.
- `verified_by` — git SHA of the verifying commit.
- `verified_at` — ISO 8601 timestamp.
- `commits` — array of SHAs that touched this feature.
- `notes` — free text. Where humans leave context.

### Schema validation

Phase -1 of `/orchestrate` validates the manifest before any work proceeds:

```bash
# Minimal validation — these must pass
test -f .claude/project/manifest.json
jq -e '.schema_version == 1' .claude/project/manifest.json
jq -e '.features | type == "array"' .claude/project/manifest.json
jq -e '.features | all(has("id") and has("description") and has("passes"))' .claude/project/manifest.json
```

If validation fails: halt with clear error, point at the broken field, do not proceed.

---

## Atomic operations

### Read: select next pending feature

```bash
# Highest-priority unfinished work — first non-deleted, non-passing entry
jq '.features[] | select(.passes == false and (.deleted // false) == false) | .[0]' .claude/project/manifest.json
```

### Read: completion percentage

```bash
TOTAL=$(jq '[.features[] | select((.deleted // false) == false)] | length' .claude/project/manifest.json)
DONE=$(jq '[.features[] | select(.passes == true and (.deleted // false) == false)] | length' .claude/project/manifest.json)
echo "$DONE / $TOTAL"
```

### Write: flip `passes` to true (Phase 6 only)

```bash
FEATURE_ID=<id>
COMMIT_SHA=$(git rev-parse HEAD)
TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)

jq --arg id "$FEATURE_ID" --arg sha "$COMMIT_SHA" --arg ts "$TIMESTAMP" \
   '(.features[] | select(.id == ($id | tonumber))) |= 
    (.passes = true | .verified_by = $sha | .verified_at = $ts | .commits += [$sha])
    | .updated = ($ts | split("T")[0])' \
   .claude/project/manifest.json > .claude/project/manifest.json.tmp

# Atomic replace — never leave a half-written manifest
mv .claude/project/manifest.json.tmp .claude/project/manifest.json
```

The flip and the feature commit go in the **same** git commit. No drift between "code says done" and "manifest says done."

### Write: append a new feature (approval-gated)

When `/orchestrate <task>` is given a task that doesn't match any existing entry, append — but only with explicit user approval via `AskUserQuestion`:

```bash
NEXT_ID=$(jq '[.features[].id] | max + 1' .claude/project/manifest.json)

jq --argjson id "$NEXT_ID" \
   --arg desc "<task description>" \
   --arg cat "<category>" \
   --arg lane "<lane>" \
   '.features += [{
      "id": $id,
      "category": $cat,
      "lane_hint": $lane,
      "description": $desc,
      "acceptance": [],
      "passes": false,
      "verified_by": null,
      "verified_at": null,
      "commits": [],
      "notes": ""
    }]' \
   .claude/project/manifest.json > .claude/project/manifest.json.tmp

mv .claude/project/manifest.json.tmp .claude/project/manifest.json
```

Acceptance criteria are filled during Phase 1 (Plan), not at registration.

---

## Progress log format

`.claude/project/progress.log` — append-only, one line per session-significant event:

```
2026-05-16T14:22:11Z  session-start  feature=#17 lane=feature branch=orchestrator/bharath/email-signup-20260516-1422
2026-05-16T15:38:44Z  feature-shipped  id=17 commit=a3f9c2e duration=76min
2026-05-17T09:12:03Z  session-start  feature=#18 lane=feature branch=orchestrator/bharath/password-reset-20260517-0912
2026-05-17T09:14:55Z  init-validated  bootstrap=ok tests=12pass/0fail
```

Tab-separated, ISO timestamps, machine-greppable. Never edit retroactively; only append.

---

## Manifest edits — who does what

| Action | Agent | Human |
|---|---|---|
| Create initial manifest | Yes (via `/orchestrate init`) | Reviews output |
| Append new feature entry | Yes (approval-gated) | Yes |
| Edit feature description | No | Yes |
| Edit acceptance criteria | No | Yes |
| Add tombstone for removed feature | No | Yes |
| Flip `passes: false → true` | Yes (only Phase 6) | No — never manually |
| Flip `passes: true → false` | No | Yes (regression discovered) |
| Edit schema version | No | Yes (with migration) |

Agents flip booleans. Humans edit structure. This is what keeps the manifest inviolable as ground truth.

---

## Schema evolution

Bump `schema_version` when the structure changes. Each version has a migration block here:

### v1 → v2 (placeholder)

When implemented, document:
- What changed
- Migration `jq` script
- Backward compatibility window

For now: only v1 exists.

---

## Anti-patterns to refuse

- **Markdown manifest**: drift magnet. Refuse to convert.
- **Bullet-list of features in README**: not parseable, not ground truth. README points at `manifest.json`.
- **Multiple manifests**: one project, one manifest. Sub-modules use the same file.
- **Flipping `passes` without verification**: violates the whole point of the pattern. Phase 6 only, only after Phase 3 + Phase 5 green.
- **Editing manifest in the same commit as agent-generated code without showing the diff in the approval gate**: the user must see what's being claimed before the bit flips.
