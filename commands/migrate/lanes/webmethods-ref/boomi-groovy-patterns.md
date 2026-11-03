# Boomi Groovy Script Templates

Copy-paste-ready Groovy for Boomi DataProcess shapes. All scripts must be XML-escaped when placed inside `<script>` elements (`<` → `&lt;`, `>` → `&gt;`, `&` → `&amp;`).

## Contents
1. Standard Document Loop
2. Error Handling Subprocess
3. Token Refresh / OAuth
4. Date/Time Formatting
5. NLS / Locale Pre-Query
6. Batch Record Splitting
7. Pipeline Debug Logging
8. pub.* Built-in Replacement Table

## Standard Document Loop

Every Groovy script in a DataProcess shape should iterate over all documents:

```groovy
import com.boomi.execution.ExecutionUtil

for (int i = 0; i < dataContext.getDataCount(); i++) {
    InputStream is = dataContext.getStream(i)
    Properties props = dataContext.getProperties(i)
    // Process document here
    dataContext.storeStream(is, props)
}
```

Outputting 0 documents stops downstream processing (when `stopProcessingIfZeroDocuments="true"`).

## Error Handling Subprocess

Replaces webMethods error handling framework. Classifies errors, writes audit trail, sets DPPs for retry decisions.

```groovy
import com.boomi.execution.ExecutionUtil
import java.text.SimpleDateFormat

def errorMessage = ExecutionUtil.getDynamicProcessProperty("dpp_errorMessage") ?: "Unknown error"
def errorService = ExecutionUtil.getDynamicProcessProperty("dpp_errorService") ?: "Unknown"
def errorContext = ExecutionUtil.getDynamicProcessProperty("dpp_errorContext") ?: ""
def timestamp = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSSZ").format(new Date())

def transientPatterns = ["ORA-00060", "ORA-12170", "SocketTimeout", "ConnectionReset",
                         "deadlock", "lock contention", "HTTP 503", "HTTP 429"]
def isTransient = transientPatterns.any { errorMessage.toUpperCase().contains(it.toUpperCase()) }

ExecutionUtil.setDynamicProcessProperty("dpp_errorClassification", isTransient ? "TRANSIENT" : "PERSISTENT", false)
ExecutionUtil.setDynamicProcessProperty("dpp_errorTimestamp", timestamp, false)
ExecutionUtil.setDynamicProcessProperty("dpp_shouldRetry", isTransient ? "true" : "false", false)

def retryCount = (ExecutionUtil.getDynamicProcessProperty("dpp_retryCount") ?: "0").toInteger()
def maxRetries = (ExecutionUtil.getDynamicProcessProperty("dpp_maxRetries") ?: "3").toInteger()
ExecutionUtil.setDynamicProcessProperty("dpp_retryCount", String.valueOf(retryCount + 1), false)
ExecutionUtil.setDynamicProcessProperty("dpp_retriesExhausted", (retryCount + 1 >= maxRetries) ? "true" : "false", false)

def auditRecord = """{"timestamp":"${timestamp}","service":"${errorService}","error":"${errorMessage.replace('"','\\"')}","classification":"${isTransient ? 'TRANSIENT' : 'PERSISTENT'}","retryCount":${retryCount + 1},"context":"${errorContext.replace('"','\\"')}"}"""
ExecutionUtil.setDynamicProcessProperty("dpp_auditPayload", auditRecord, false)

def severity = isTransient && (retryCount + 1 < maxRetries) ? "WARNING" : "ERROR"
ExecutionUtil.setDynamicProcessProperty("dpp_notificationSubject",
    "[${severity}] ${errorService} failed - ${isTransient ? 'Transient (retry ' + (retryCount+1) + '/' + maxRetries + ')' : 'Persistent - manual intervention required'}", false)
```

## Token Refresh / OAuth

Replaces webMethods `getToken` / `refreshAccessToken`. Caches token in DPP, checks expiry.

```groovy
import com.boomi.execution.ExecutionUtil
import groovy.json.JsonSlurper

def cachedToken = ExecutionUtil.getDynamicProcessProperty("dpp_accessToken")
def expiresAt = ExecutionUtil.getDynamicProcessProperty("dpp_tokenExpiresAt")
def now = System.currentTimeMillis()

if (cachedToken && expiresAt && now < Long.parseLong(expiresAt) - 30000) {
    return // Token still valid (30s buffer)
}

// Process token response from upstream HTTP Connector shape
def responseBody = dataContext.getStream(0).getText("UTF-8")
def json = new JsonSlurper().parseText(responseBody)

def accessToken = json.access_token
def expiresIn = json.expires_in ?: 3600

ExecutionUtil.setDynamicProcessProperty("dpp_accessToken", accessToken, false)
ExecutionUtil.setDynamicProcessProperty("dpp_tokenExpiresAt",
    String.valueOf(now + (expiresIn * 1000L)), false)
ExecutionUtil.setDynamicProcessProperty("dpp_tokenType",
    json.token_type ?: "Bearer", false)
```

## Date/Time Formatting

Replaces webMethods `pub.date:*` services.

```groovy
import com.boomi.execution.ExecutionUtil
import java.text.SimpleDateFormat
import java.util.TimeZone

// wm format patterns map directly to Java SimpleDateFormat
def inputDate = ExecutionUtil.getDynamicProcessProperty("dpp_inputDate")
def inputFormat = ExecutionUtil.getDynamicProcessProperty("dpp_inputFormat") ?: "yyyy-MM-dd'T'HH:mm:ss"
def outputFormat = ExecutionUtil.getDynamicProcessProperty("dpp_outputFormat") ?: "dd-MMM-yyyy"
def timeZone = ExecutionUtil.getDynamicProcessProperty("dpp_timeZone") ?: "America/Denver"

def sdfIn = new SimpleDateFormat(inputFormat)
sdfIn.setTimeZone(TimeZone.getTimeZone(timeZone))
def parsed = sdfIn.parse(inputDate)

def sdfOut = new SimpleDateFormat(outputFormat)
sdfOut.setTimeZone(TimeZone.getTimeZone(timeZone))
ExecutionUtil.setDynamicProcessProperty("dpp_formattedDate", sdfOut.format(parsed), false)
```

## NLS / Locale Pre-Query

Replaces webMethods `setNLS` adapter. Execute BEFORE Database Connector shape.

```groovy
import com.boomi.execution.ExecutionUtil

def nlsStatements = [
    "ALTER SESSION SET NLS_DATE_FORMAT = 'YYYY-MM-DD HH24:MI:SS'",
    "ALTER SESSION SET NLS_NUMERIC_CHARACTERS = '.,'",
    "ALTER SESSION SET NLS_SORT = 'BINARY'"
]

ExecutionUtil.setDynamicProcessProperty("dpp_nlsSetupSQL",
    nlsStatements.join(";\n"), false)
```

Alternative: add NLS statements to Connection component's `initSQL` property.

## Batch Record Splitting

Replaces webMethods `pub.list:splitRecordsIntoBatches` and LOOP patterns.

```groovy
import com.boomi.execution.ExecutionUtil
import groovy.json.JsonSlurper
import groovy.json.JsonOutput

def batchSize = (ExecutionUtil.getDynamicProcessProperty("dpp_batchSize") ?: "100").toInteger()

def input = dataContext.getStream(0).getText("UTF-8")
def records = new JsonSlurper().parseText(input)

if (!(records instanceof List)) {
    dataContext.storeStream(dataContext.getStream(0), new Properties())
    return
}

for (int i = 0; i < records.size(); i += batchSize) {
    def batch = records.subList(i, Math.min(i + batchSize, records.size()))
    def batchJson = JsonOutput.toJson(batch)
    def is = new ByteArrayInputStream(batchJson.getBytes("UTF-8"))
    def props = new Properties()
    props.setProperty("document.dynamic.userdefined.batchIndex", String.valueOf(i / batchSize))
    props.setProperty("document.dynamic.userdefined.batchSize", String.valueOf(batch.size()))
    props.setProperty("document.dynamic.userdefined.totalRecords", String.valueOf(records.size()))
    dataContext.storeStream(is, props)
}
```

## Pipeline Debug Logging

Replaces webMethods `pub.flow:savePipelineToFile`. Development only.

```groovy
import com.boomi.execution.ExecutionUtil
import java.text.SimpleDateFormat
import java.util.logging.Logger

def logger = Logger.getLogger("boomi.pipeline.debug")
def timestamp = new SimpleDateFormat("HH:mm:ss.SSS").format(new Date())
def processName = ExecutionUtil.getDynamicProcessProperty("dpp_processName") ?: "unknown"

def knownDpps = ["dpp_batchId", "dpp_recordCount", "dpp_status", "dpp_errorMessage"]
def dppValues = []
knownDpps.each { key ->
    def val = ExecutionUtil.getDynamicProcessProperty(key)
    if (val) dppValues << "${key}=${val}"
}

logger.info("[${timestamp}] PIPELINE DUMP - ${processName}: ${dppValues.join(', ')}")
ExecutionUtil.setDynamicProcessProperty("dpp_debugDump",
    "[${timestamp}] ${dppValues.join(', ')}", false)
```

## pub.* Built-in Replacement Table

| pub.* Service | Groovy Replacement |
|--------------|-------------------|
| `pub.string:concat` | `inputs.join('')` or `"${a}${b}"` |
| `pub.string:trim` | `value.trim()` |
| `pub.string:toUpper` / `toLower` | `value.toUpperCase()` / `value.toLowerCase()` |
| `pub.string:substring` | `value.substring(start, end)` |
| `pub.string:replace` | `value.replace(old, new)` |
| `pub.string:indexOf` | `value.indexOf(search)` |
| `pub.string:padLeft` / `padRight` | `value.padLeft(len, pad)` / `value.padRight(len, pad)` |
| `pub.math:addInts` / `addFloats` | `a + b` |
| `pub.math:multiplyInts` / `multiplyFloats` | `a * b` |
| `pub.math:divideFloats` | `a / b` (use `BigDecimal` for financial) |
| `pub.list:appendToDocumentList` | `list << newDoc` |
| `pub.list:sizeOfList` | `list.size()` |
| `pub.list:getDocumentFromList` | `list[index]` |
| `pub.io:stringToBytes` | `str.getBytes("UTF-8")` |
| `pub.io:bytesToString` | `new String(bytes, "UTF-8")` |
| `pub.xml:xmlStringToXMLNode` | `new XmlSlurper().parseText(xmlString)` |
| `pub.json:jsonStringToDocument` | `new JsonSlurper().parseText(jsonString)` |
| `pub.json:documentToJsonString` | `JsonOutput.toJson(map)` |
| `pub.date:getCurrentDateString` | `new SimpleDateFormat(pattern).format(new Date())` |
| `pub.date:formatDate` | `new SimpleDateFormat(outFmt).format(new SimpleDateFormat(inFmt).parse(dateStr))` |
| `pub.flow:getLastError` | `ExecutionUtil.getDynamicProcessProperty("document.dynamic.userdefined.error_message")` |
