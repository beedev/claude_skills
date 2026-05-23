# Boomi XML Templates — All Component Types

Copy-paste-ready templates for every Boomi component type. Replace placeholders (UPPER_CASE or descriptive) with actual values.

## Process Component (Subprocess — Data Passthrough)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="subprocess-serviceName"
               type="process" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:description>Migrated from wm: Package.Folder:serviceName</bns:description>
  <bns:object>
    <process xmlns="" allowSimultaneous="false" enableUserLog="true"
             processLogOnErrorOnly="false" purgeDataImmediately="false"
             stopProcessingIfZeroDocuments="true" updateRunDates="false"
             workload="general">
      <shapes>
        <shape image="start" name="shape1" shapetype="start" userlabel="" x="48.0" y="46.0">
          <configuration>
            <passthroughaction/>
          </configuration>
          <dragpoints>
            <dragpoint name="shape1.dragpoint1" toShape="shape2" x="273.0" y="56.0"/>
          </dragpoints>
        </shape>
        <!-- Insert shapes here per flow steps -->
        <shape image="stop_icon" name="shapeN" shapetype="stop" x="COMPUTED_X" y="46.0">
          <configuration>
            <stop continue="true"/>
          </configuration>
          <dragpoints/>
        </shape>
      </shapes>
    </process>
  </bns:object>
  <bns:processOverrides/>
</bns:Component>
```

Subprocess: `updateRunDates="false"`, start: `<passthroughaction/>`.

## Process Component (Scheduled — No Data)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="scheduled-triggerName"
               type="process" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:description>Migrated from wm trigger: Package:triggerName</bns:description>
  <bns:object>
    <process xmlns="" allowSimultaneous="false" enableUserLog="true"
             processLogOnErrorOnly="false" purgeDataImmediately="false"
             stopProcessingIfZeroDocuments="true" updateRunDates="true"
             workload="general">
      <shapes>
        <shape image="start" name="shape1" shapetype="start" userlabel="" x="48.0" y="46.0">
          <configuration>
            <noaction/>
          </configuration>
          <dragpoints>
            <dragpoint name="shape1.dragpoint1" toShape="shape2" x="273.0" y="56.0"/>
          </dragpoints>
        </shape>
        <shape image="processcall_icon" name="shape2" shapetype="processcall"
               userlabel="Call main process" x="273.0" y="46.0">
          <configuration>
            <processcall abort="true" processId="TARGET_PROCESS_ID" wait="true">
              <parameters/>
              <returnpaths/>
            </processcall>
          </configuration>
          <dragpoints>
            <dragpoint name="shape2.dragpoint1" toShape="shape3" x="498.0" y="56.0"/>
          </dragpoints>
        </shape>
        <shape image="stop_icon" name="shape3" shapetype="stop" x="498.0" y="46.0">
          <configuration>
            <stop continue="true"/>
          </configuration>
          <dragpoints/>
        </shape>
      </shapes>
    </process>
  </bns:object>
  <bns:processOverrides/>
</bns:Component>
```

Entry point: `updateRunDates="true"`, start: `<noaction/>`.

## Shape Catalog

### Connector Shape (Database)

```xml
<shape image="connectoraction_icon" name="shapeN" shapetype="connectoraction"
       userlabel="Query tableName" x="COMPUTED_X" y="46.0">
  <configuration>
    <connectoraction actionType="GET" allowDynamicCredentials="NONE"
                     connectionId="CONNECTION_COMPONENT_ID"
                     connectorType="officialboomi-X3979C-dbv2da-prod"
                     hideSettings="false" operationId="OPERATION_COMPONENT_ID">
      <parameters/>
    </connectoraction>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

Action types: `GET` (SELECT), `CREATE` (INSERT), `UPDATE` (UPDATE), `DELETE` (DELETE).

### Connector Shape (REST with Dynamic Auth)

```xml
<shape image="connectoraction_icon" name="shapeN" shapetype="connectoraction"
       userlabel="POST to API" x="COMPUTED_X" y="46.0">
  <configuration>
    <connectoraction actionType="SEND" allowDynamicCredentials="NONE"
                     connectionId="REST_CONNECTION_ID"
                     connectorType="officialboomi-X3979C-rest-prod"
                     hideSettings="false" operationId="REST_OPERATION_ID">
      <parameters/>
      <dynamicProperties>
        <propertyvalue childKey="Authorization" key="requestHeaders" valueType="track">
          <trackparameter propertyId="dynamicdocument.authHeader"/>
        </propertyvalue>
      </dynamicProperties>
    </connectoraction>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

DPP `authHeader` must be set in earlier Groovy: `ExecutionUtil.setDynamicProcessProperty("authHeader", "Bearer ${token}", false)`.

### Data Process Shape (Groovy Script)

```xml
<shape image="dataprocess_icon" name="shapeN" shapetype="dataprocess"
       userlabel="Transform data" x="COMPUTED_X" y="46.0">
  <configuration>
    <dataprocess>
      <step index="1" key="1" name="Custom Scripting" processtype="12">
        <dataprocessscript language="groovy2" useCache="true">
          <script>import com.boomi.execution.ExecutionUtil
for (int i = 0; i &lt; dataContext.getDataCount(); i++) {
    InputStream is = dataContext.getStream(i)
    Properties props = dataContext.getProperties(i)
    // Transform here
    dataContext.storeStream(is, props)
}</script>
        </dataprocessscript>
      </step>
    </dataprocess>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

### Process Call Shape

```xml
<shape image="processcall_icon" name="shapeN" shapetype="processcall"
       userlabel="Call processName" x="COMPUTED_X" y="46.0">
  <configuration>
    <processcall abort="true" processId="TARGET_PROCESS_COMPONENT_ID" wait="true">
      <parameters/>
      <returnpaths/>
    </processcall>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

### Set Properties Shape (DPP/DDP)

```xml
<shape image="documentproperties_icon" name="shapeN" shapetype="documentproperties"
       userlabel="Set pipeline variables" x="COMPUTED_X" y="46.0">
  <configuration>
    <documentproperties>
      <documentproperty defaultValue="" isDynamicCredential="false"
                        isTradingPartner="false"
                        name="Dynamic Process Property - DPP_VARIABLE_NAME"
                        persist="false" propertyId="process.DPP_VARIABLE_NAME"
                        shouldEncrypt="false">
        <sourcevalues>
          <parametervalue key="0" valueType="static">
            <staticparameter staticproperty="literal_value"/>
          </parametervalue>
        </sourcevalues>
      </documentproperty>
    </documentproperties>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

DPP: `propertyId="process.DPP_NAME"`. DDP: `propertyId="dynamicdocument.DDP_NAME"`.

### Map Shape

```xml
<shape image="map_icon" name="shapeN" shapetype="map"
       userlabel="Transform response" x="COMPUTED_X" y="46.0">
  <configuration>
    <map mapId="MAP_COMPONENT_ID"/>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

### Branch Shape

```xml
<shape image="branch_icon" name="shapeN" shapetype="branch" x="COMPUTED_X" y="46.0">
  <configuration>
    <branch numBranches="2"/>
  </configuration>
  <dragpoints>
    <dragpoint identifier="1" name="shapeN.dragpoint1" text="1"
               toShape="shapeTruePath" x="NEXT_X" y="56.0"/>
    <dragpoint identifier="2" name="shapeN.dragpoint2" text="2"
               toShape="shapeFalsePath" x="NEXT_X" y="366.0"/>
  </dragpoints>
</shape>
```

`numBranches` MUST match dragpoint count. Prefer Groovy over branch shapes.

### Try/Catch Shape

Boomi API shapetype is `catcherrors` (NOT `trycatch`). Config element `<catcherrors/>` must be empty.
Try/catch routing is done via the shape's own dragpoints: first dragpoint = try (success) path,
second dragpoint = catch (error) path. No nested `<try>`/`<catch>` elements.

```xml
<shape image="catcherrors_icon" name="shapeN" shapetype="catcherrors" x="COMPUTED_X" y="46.0">
  <configuration>
    <catcherrors/>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeTryFirst" x="NEXT_X" y="56.0"/>
    <dragpoint name="shapeN.dragpoint2" toShape="shapeCatchFirst" x="NEXT_X" y="366.0"/>
  </dragpoints>
</shape>
```

The try path's last shape routes to a Stop(continue=true). The catch path's last shape
routes to a Stop(continue=false). There is no separate "after try/catch" dragpoint on
the catcherrors shape itself.

### Message Shape

```xml
<shape image="message_icon" name="shapeN" shapetype="message"
       userlabel="Clear document" x="COMPUTED_X" y="46.0">
  <configuration>
    <message combined="false">
      <msgTxt/>
      <msgParameters/>
    </message>
  </configuration>
  <dragpoints>
    <dragpoint name="shapeN.dragpoint1" toShape="shapeN+1" x="NEXT_X" y="56.0"/>
  </dragpoints>
</shape>
```

## Database V2 Connector Operation

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Op_getTableData"
               type="connector-action"
               subType="officialboomi-X3979C-dbv2da-prod" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:object>
    <Operation returnApplicationErrors="true" trackResponse="false">
      <Archiving directory="" enabled="false"/>
      <Configuration>
        <GenericOperationConfig
          customOperationType="GET"
          objectTypeId="tablename"
          operationType="EXECUTE"
          requestProfile=""
          requestProfileType="json"
          responseProfile=""
          responseProfileType="json">
          <field id="GetType" type="string" value="Standard Get"/>
          <field id="INClause" type="boolean" value="false"/>
          <field id="query" type="string"
                 value="SELECT col1, col2 FROM table_name WHERE key_col = ?"/>
          <field id="linkElement" type="string" value=""/>
          <field id="maxRows" type="integer"/>
          <field id="maxFieldSize" type="integer"/>
          <field id="batchCount" type="integer"/>
          <field id="fetchSize" type="integer"/>
          <Options>
            <QueryOptions>
              <Fields>
                <ConnectorObject name="tablename">
                  <FieldList>
                    <ConnectorField filterable="true" name="col1"
                                    selectable="true" selected="true" sortable="true"/>
                  </FieldList>
                </ConnectorObject>
              </Fields>
              <Inputs/>
            </QueryOptions>
          </Options>
        </GenericOperationConfig>
      </Configuration>
      <Tracking><TrackedFields/></Tracking>
      <Caching/>
    </Operation>
  </bns:object>
</bns:Component>
```

Action mapping: SELECT → `customOperationType="GET"`, INSERT → `"CREATE"`, UPDATE → `"UPDATE"`.

## Database V2 Connection

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Conn_poolAlias"
               type="connector-settings"
               subType="officialboomi-X3979C-dbv2da-prod" folderId="FOLDER_ID">
  <bns:encryptedValues>
    <bns:encryptedValue isSet="true"
      path="//GenericConnectionConfig/field[@type='password']"/>
  </bns:encryptedValues>
  <bns:object>
    <GenericConnectionConfig>
      <field id="url" type="string" value="jdbc:oracle:thin:@{host}:{port}:{sid}"/>
      <field id="className" type="string" value="oracle.jdbc.driver.OracleDriver"/>
      <field id="username" type="string" value="{db_username}"/>
      <field id="password" type="password" value="{db_password}"/>
      <field id="CustomProperties" type="customproperties">
        <customProperties/>
      </field>
      <field id="schemaName" type="string" value=""/>
      <field id="connectTimeOut" type="integer"/>
      <field id="readTimeOut" type="integer"/>
      <field id="enablePooling" type="boolean" value="false"/>
      <field id="maximumConnections" type="integer" value=""/>
      <field id="minimumConnections" type="integer" value=""/>
      <field id="maximumIdleTime" type="integer" value=""/>
      <field id="whenExhaustedAction" type="string" value=""/>
      <field id="maximumWaitTime" type="integer" value=""/>
      <field id="testOnBorrow" type="boolean" value=""/>
      <field id="testOnReturn" type="boolean" value=""/>
      <field id="testWhileIdle" type="boolean" value=""/>
      <field id="validationQuery" type="string" value=""/>
    </GenericConnectionConfig>
  </bns:object>
</bns:Component>
```

JDBC drivers: Oracle=`oracle.jdbc.driver.OracleDriver`, PostgreSQL=`org.postgresql.Driver`, SQL Server=`com.microsoft.sqlserver.jdbc.SQLServerDriver`.

## JSON Profile (from wm_record)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Profile_recordName"
               type="profile.json" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:object>
    <JSONProfile strict="false">
      <DataElements>
        <JSONRootValue dataType="character" isMappable="true" isNode="true"
                       key="1" name="Root">
          <DataFormat><ProfileCharacterFormat/></DataFormat>
          <JSONObject isMappable="false" isNode="true" key="2" name="Object">
            <JSONObjectEntry dataType="character" isMappable="true" isNode="true"
                             key="3" name="fieldName1">
              <DataFormat><ProfileCharacterFormat/></DataFormat>
            </JSONObjectEntry>
            <JSONObjectEntry dataType="number" isMappable="true" isNode="true"
                             key="4" name="fieldName2">
              <DataFormat><ProfileNumberFormat numberFormat=""/></DataFormat>
            </JSONObjectEntry>
          </JSONObject>
          <Qualifiers><QualifierList/></Qualifiers>
        </JSONRootValue>
      </DataElements>
      <tagLists/>
    </JSONProfile>
  </bns:object>
</bns:Component>
```

Key numbering: sequential from 1. Type: string→`character`, number→`number`, boolean→`boolean`. Leaf fields: `isMappable="true"`. Containers: `isMappable="false"`. MUST include `<tagLists/>` and `<Qualifiers><QualifierList/></Qualifiers>`.

## Map Component

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Map_sourceToTarget"
               type="transform.map" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:object>
    <Map fromProfile="SOURCE_PROFILE_ID" toProfile="TARGET_PROFILE_ID">
      <Mappings>
        <Mapping fromKey="3" fromType="profile" toKey="3" toType="profile"/>
      </Mappings>
      <Functions optimizeExecutionOrder="true"/>
      <Defaults>
        <Default toKey="5" value="literal_value"/>
      </Defaults>
      <DocumentCacheJoins/>
    </Map>
  </bns:object>
</bns:Component>
```

MAPCOPY → `<Mapping>` (both `fromType` and `toType` REQUIRED). MAPSET → `<Default>`. All four child elements MUST be present even if empty.

## REST Connection

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Conn_restApiName"
               type="connector-settings"
               subType="officialboomi-X3979C-rest-prod" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:object>
    <GenericConnectionConfig>
      <field id="url" type="string" value="https://api.example.com"/>
      <field id="auth" type="string" value="NONE"/>
      <field id="connectTimeout" type="integer" value="30000"/>
      <field id="readTimeout" type="integer" value="60000"/>
      <field id="cookieScope" type="string" value="GLOBAL"/>
      <field id="enableConnectionPooling" type="boolean" value="false"/>
    </GenericConnectionConfig>
  </bns:object>
  <bns:processOverrides/>
</bns:Component>
```

subType: `officialboomi-X3979C-rest-prod` (NOT `http-prod`). Auth `NONE` = Bearer token injected via dynamic properties at process level.

## REST Operation

```xml
<?xml version="1.0" encoding="UTF-8"?>
<bns:Component xmlns:bns="http://api.platform.boomi.com/"
               componentId="" name="Op_methodResourceName"
               type="connector-action"
               subType="officialboomi-X3979C-rest-prod" folderId="FOLDER_ID">
  <bns:encryptedValues/>
  <bns:object>
    <Operation xmlns="" returnApplicationErrors="true" trackResponse="false">
      <Archiving directory="" enabled="false"/>
      <Configuration>
        <GenericOperationConfig customOperationType="POST" operationType="EXECUTE">
          <field id="followRedirects" type="string" value="NONE"/>
          <field id="path" type="string" value="/v1/resourcePath"/>
          <field id="queryParameters" type="customproperties">
            <customProperties/>
          </field>
          <field id="requestHeaders" type="customproperties">
            <customProperties>
              <properties key="Content-Type" value="application/json"/>
              <properties key="Authorization" value=""/>
            </customProperties>
          </field>
          <Options/>
        </GenericOperationConfig>
      </Configuration>
      <Tracking><TrackedFields/></Tracking>
      <Caching/>
    </Operation>
  </bns:object>
  <bns:processOverrides/>
</bns:Component>
```

HTTP methods: `customOperationType="GET"`, `"POST"`, `"PUT"`, `"DELETE"`, `"PATCH"`. `operationType` is always `"EXECUTE"`. Empty Authorization value = injected at runtime via dynamic properties on connector shape.

## Dependency-Aware Creation Order

1. **JSON Profiles** (no dependencies) → get componentIds
2. **Connections** — DB V2 and REST → get componentIds
3. **Operations** — reference connections → get componentIds
4. **Map Components** — reference profiles → get componentIds
5. **Leaf Processes** — stubs, utilities, no processcall → get componentIds
6. **Mid-tier Processes** — call leaf processes → get componentIds
7. **Entry Point Processes** — call mid-tier → get componentIds

Each POST returns `componentId`. Wire it into downstream XML before pushing.

## Shared Component Reuse

Components pushed by prior projects can be reused by componentId:
- Connections (DB, REST) — shared across all processes in account
- Utility processes (getOAuthToken, handleError, createDefaultHeader) — called by componentId

Check `component-manifest.json` before creating new components.
