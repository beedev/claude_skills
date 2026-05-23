# Boomi Push Algorithm — Step 5.5 Reference

Detailed push implementation for the webMethods lane.

## Prerequisites

Environment variables (in `.env` or shell):
```bash
BOOMI_API_URL=https://api.boomi.com
BOOMI_USERNAME=user@company.com
BOOMI_API_TOKEN=<api-token>
BOOMI_ACCOUNT_ID=<account-id>
```

If any are missing, skip push: `Warning: Boomi credentials not configured — skipping push. Set BOOMI_* env vars to enable.`

## Pre-Push Inventory Check (Optional)

Before pushing, query Boomi for existing components in the target folder:

```bash
bash ~/.claude/plugins/cache/boomi-companion/bc-integration/1.0.0/skills/boomi-integration/scripts/boomi-component-search.sh \
  --folder "<folderId>" --type "process,connector-settings,connector-action"
```

Cross-reference results with components to push. If a component with the same name
already exists in Boomi: reuse its componentId (use update endpoint instead of create),
add to `shared_components_reused` in manifest. Also cross-reference against
`migration-output/shared-component-registry.json` for known shared components.

## Push Algorithm

1. **Discover pushable artifacts**: `find <output_dir>/src-boomi -name "*.xml" -type f`
2. **Classify by type** (from XML content):
   - `type="connector-settings"` subType `dbv2da` → DB Connection
   - `type="connector-settings"` subType `rest` → REST Connection
   - `type="connector-action"` → Operation
   - `type="profile.json"` → JSON Profile
   - `type="transform.map"` → Map
   - `type="process"` → Process
3. **Load shared component registry**: Read `component-manifest.json` — reuse existing componentIds
4. **Build dependency graph**: Parse each process for `processId=""`, `connectionId`, `operationId` references
5. **Push in 7 tiers**:
   - Tier 1: Profiles
   - Tier 2: Connections (skip shared — reuse componentId)
   - Tier 3: Operations
   - Tier 4: Maps
   - Tier 5: Leaf processes (no processcall shapes)
   - Tier 6: Mid-tier processes (call only leaf)
   - Tier 7: Entry-point processes (call mid-tier)

## API Call Pattern

```bash
BOOMI_AUTH=$(echo -n "BOOMI_TOKEN.${BOOMI_USERNAME}:${BOOMI_API_TOKEN}" | base64)

curl -s -w "\n%{http_code}" \
  -X POST "${BOOMI_API_URL}/api/rest/v1/${BOOMI_ACCOUNT_ID}/Component/" \
  -H "Content-Type: application/xml" \
  -H "Accept: application/xml" \
  -H "Authorization: Basic ${BOOMI_AUTH}" \
  -d @"<component_file.xml>"
```

Response: `<bns:Component componentId="UUID" ...>`. Extract with: `grep -oP 'componentId="[^"]*"' | head -1`.

## Response Handling

| HTTP Code | Meaning | Action |
|-----------|---------|--------|
| 200 | Success | Extract componentId, wire into downstream components |
| 400 | Validation error | Print full error body, fix XML, retry once |
| 401 | Auth failure | STOP — print credential guidance |
| 403 | Permission denied | STOP — check account access |
| 409 | Duplicate name | Fetch existing component, reuse componentId |
| 500 | Server error | Retry once after 5s |

## Common Push Failures

| Error Message | Root Cause | Fix |
|--------------|-----------|-----|
| "Connector officialboomi-X3979C-http-prod does not exist" | Wrong REST subType | `officialboomi-X3979C-rest-prod` |
| "Attribute 'enableProcess' is not allowed" | Wrong processcall format | `abort="true" wait="true"` |
| "content of element 'processcall' is not complete" | Missing `<returnpaths/>` | Add `<returnpaths/>` child element |
| "GenericConnectorOperation is invalid" | Wrong operation wrapper | `<Operation>` → `<Configuration>` → `<GenericOperationConfig>` |
| "Unable to read message body" | Wrong XML namespace | `xmlns:bns="http://api.platform.boomi.com/"` |

## Component Manifest Format

Write to `<output_dir>/src-boomi/component-manifest.json`:

```json
{
  "project": "ProjectName",
  "source": "webMethods package name",
  "account": "boomi-account-id",
  "folderId": "folder-id",
  "pushed_at": "YYYY-MM-DD",
  "status": "COMPLETE",
  "components": {
    "operations": { "name": { "componentId": "uuid", "file": "path", "type": "connector-action", "status": "pushed" } },
    "processes": { "name": { "componentId": "uuid", "file": "path", "type": "process", "status": "pushed" } }
  },
  "shared_components_reused": {
    "name": { "componentId": "uuid", "type": "type", "source_project": "project" }
  },
  "dependency_tree": {},
  "source_stats": {}
}
```
