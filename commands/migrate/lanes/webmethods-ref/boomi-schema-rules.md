# Boomi Process XML — NON-NEGOTIABLE Schema Rules

Read this file BEFORE generating any Boomi XML. Every rule was learned from API rejection (HTTP 400).

## Valid Shape Types and Images

| shapetype | image | Use For |
|-----------|-------|---------|
| `start` | `start` | First shape — `<passthroughaction/>` (subprocess) or `<noaction/>` (scheduled/entry) |
| `stop` | `stop_icon` | Last shape — `<stop continue="true"/>`, `<dragpoints/>` (empty) |
| `dataprocess` | `dataprocess_icon` | Groovy scripts |
| `processcall` | `processcall_icon` | Subprocess calls |
| `connectoraction` | `connectoraction_icon` | DB/REST connectors |
| `map` | `map_icon` | Map component reference |
| `documentproperties` | `documentproperties_icon` | Set Properties (DPP/DDP) |
| `message` | `message_icon` | Clear/set document content |
| `branch` | `branch_icon` | Branching (avoid — use Groovy instead) |
| `trycatch` | `trycatch_icon` | Error handling (avoid — use Groovy instead) |

**INVALID shape types** (API rejects): `connector`, `subprocess`, `data_process`, `script`, `decision`, `route`, `catcherrors`

## Wiring: Dragpoints (NOT bns:Next)

```xml
<dragpoints>
  <dragpoint name="shape1.dragpoint1" toShape="shape2" x="273.0" y="56.0"/>
</dragpoints>
```

- Pattern: `name="shapeN.dragpointM"` where N is the source shape number, M is the dragpoint index (usually 1)
- `toShape` references destination shape by name (`shape2`, `shape3`, etc.)
- X coordinates: start at 48, increment ~225 per shape. Y main row: 46 (shape) / 56 (dragpoint)
- Stop shape has `<dragpoints/>` (empty self-closing)
- NEVER use `<bns:Next>`, `<next>`, or `nextShape` attributes

## Groovy Script Wrapper

```xml
<dataprocess>
  <step index="1" key="1" name="Custom Scripting" processtype="12">
    <dataprocessscript language="groovy2" useCache="true">
      <script>GROOVY CODE HERE (XML-ESCAPED)</script>
    </dataprocessscript>
  </step>
</dataprocess>
```

- MUST use `language="groovy2"` (not `groovy` or `groovy3`)
- MUST use `useCache="true"`
- MUST use `processtype="12"` (Custom Scripting)
- NEVER use bare `<script>` without the `<step>` + `<dataprocessscript>` wrapper
- NEVER use CDATA — XML-escape: `<` → `&lt;`, `>` → `&gt;`, `&` → `&amp;`

## Process Element Attributes

```xml
<process xmlns="" allowSimultaneous="false" enableUserLog="true"
         processLogOnErrorOnly="false" purgeDataImmediately="false"
         stopProcessingIfZeroDocuments="true" updateRunDates="false"
         workload="general">
```

- Subprocess: `updateRunDates="false"`, start shape `<passthroughaction/>`
- Entry point / scheduled: `updateRunDates="true"`, start shape `<noaction/>`
- `stopProcessingIfZeroDocuments="true"` — primary flow control mechanism

## Connector Shape Config

```xml
<connectoraction actionType="GET" allowDynamicCredentials="NONE"
                 connectionId="UUID" connectorType="officialboomi-X3979C-dbv2da-prod"
                 hideSettings="false" operationId="UUID">
  <parameters/>
</connectoraction>
```

- DB connector type: `officialboomi-X3979C-dbv2da-prod` (NOT `dbv2da` alone)
- REST connector type: `officialboomi-X3979C-rest-prod` (NOT `http-prod` — doesn't exist)
- Action type mapping: SELECT → `GET`, INSERT → `CREATE`, UPDATE → `UPDATE`, DELETE → `DELETE`, REST POST → `SEND`
- NEVER use `actionId`, `connectorId` — use `connectionId`, `operationId`

## Process Call Config

```xml
<processcall abort="true" processId="UUID" wait="true">
  <parameters/>
  <returnpaths/>
</processcall>
```

- shapetype is `processcall` (NOT `subprocess`)
- image is `processcall_icon` (NOT `subprocess_icon`)
- Element name is `<processcall>` (NOT `<subprocess>`)
- MUST include `<parameters/>` and `<returnpaths/>` — API rejects "content not complete" without them
- NEVER use `enableProcess` attribute

## Component Wrapper

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="component-name"
               type="process" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:description>Description here</bns:description>
  <bns:object>
    <!-- component-specific content -->
  </bns:object>
  <bns:processOverrides/>
</bns:Component>
```

- Namespace: `xmlns:bns="http://api.platform.boomi.com/"` — exact string, no variation
- `componentId=""` on creation (API assigns it)
- `<bns:encryptedValues/>` MUST be present
- `<bns:object>` wraps all component content
- Type values: `process`, `connector-action`, `connector-settings`, `profile.json`, `transform.map`

## Branching Strategy

Handle ALL conditional logic in Groovy scripts. Avoid `branch`, `decision`, `trycatch` shape types — their XML format is complex and error-prone (wrong `numBranches`, wrong dragpoint wiring causes GUI blank canvas or stack overflow).

**Pattern**: Groovy script evaluates condition → outputs 0 documents to stop flow (uses `stopProcessingIfZeroDocuments="true"`) or outputs data to continue.

## Stop Shape (Critical)

```xml
<shape image="stop_icon" name="shapeN" shapetype="stop" x="COMPUTED_X" y="46.0">
  <configuration>
    <stop continue="true"/>
  </configuration>
  <dragpoints/>
</shape>
```

- `continue="true"` is REQUIRED — without it, GUI throws stack overflow error
- `<dragpoints/>` MUST be self-closing empty (stop has no outgoing wires)

## Shape Naming

- Sequential: `shape1`, `shape2`, `shape3`, ... (never restart numbering)
- Dragpoint naming follows: `shapeN.dragpoint1` (matches source shape number)
- X coordinate: `48 + (shapeIndex - 1) * 225` (prevents overlap)
