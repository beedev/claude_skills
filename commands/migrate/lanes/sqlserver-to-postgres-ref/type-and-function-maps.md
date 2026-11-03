# SQL Server → PostgreSQL — type, function and syntax maps

The sqlserver-to-postgres lane loads this file at `/migrate run` Step 4 (transform), when rewriting DDL, expressions and query syntax.

## Contents
1. Data Type Mapping (Complete) — every SQL Server column type and its PostgreSQL equivalent, identity and sequences
2. Function Mapping (Complete) — date/time, format-string, string, conversion, aggregate/window, system and JSON functions
3. SQL Syntax Transformations (Complete) — query patterns, concatenation and collation, pagination, temp tables

## Data Type Mapping (Complete)

### Numeric Types

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `bit` | `boolean` | 0/1 -> false/true |
| `tinyint` | `smallint` | No unsigned in PG; smallint (2 bytes) is smallest integer |
| `smallint` | `smallint` | |
| `int` | `integer` | |
| `bigint` | `bigint` | |
| `decimal(p,s)` / `numeric(p,s)` | `numeric(p,s)` | Exact match |
| `float` | `double precision` | |
| `real` | `real` | |
| `money` | `numeric(19,4)` | CRITICAL: Never use float for money |
| `smallmoney` | `numeric(10,4)` | |

### String Types

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `char(n)` | `char(n)` | |
| `varchar(n)` | `varchar(n)` | |
| `varchar(max)` | `text` | PG text has no practical length limit |
| `nchar(n)` | `char(n)` | PG is UTF-8 natively; no separate Unicode types |
| `nvarchar(n)` | `varchar(n)` | Drop the `n` prefix -- PG stores Unicode by default |
| `nvarchar(max)` | `text` | |
| `text` (deprecated) | `text` | |
| `ntext` (deprecated) | `text` | |

### Date/Time Types

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `datetime` | `timestamp without time zone` | SQL Server datetime range: 1753-01-01 to 9999-12-31 |
| `datetime2` | `timestamp without time zone` | Higher precision in SS; PG timestamp has microsecond precision |
| `smalldatetime` | `timestamp without time zone` | |
| `date` | `date` | |
| `time` | `time without time zone` | |
| `datetimeoffset` | `timestamp with time zone` | PG stores as UTC internally |

### Binary Types

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `binary(n)` | `bytea` | PG uses hex or escape encoding |
| `varbinary(n)` | `bytea` | |
| `varbinary(max)` | `bytea` | For very large blobs consider `lo` (large object) |
| `image` (deprecated) | `bytea` | |

### Special Types

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `uniqueidentifier` | `uuid` | Use `gen_random_uuid()` (PG 13+) or `uuid-ossp` extension |
| `xml` | `xml` | PG has native XML type with XPath support |
| `sql_variant` | `jsonb` or `text` | No direct equivalent; use jsonb if structured, text if opaque |
| `hierarchyid` | `ltree` | Requires `ltree` extension; alternative: materialized path in `text` |
| `geography` | `geography` | Requires `PostGIS` extension |
| `geometry` | `geometry` | Requires `PostGIS` extension |
| `rowversion` / `timestamp` | `bigint` + trigger | PG has no auto-incrementing binary row version; use a trigger-updated counter |
| `cursor` | `refcursor` | Inside PL/pgSQL functions only |
| `table` (table variable) | `TEMPORARY TABLE` or CTE | No table variables in PG; use temp tables or CTEs |
| `sysname` | `varchar(128)` | SS internal type for object names |

### Identity and Sequences

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `IDENTITY(1,1)` | `GENERATED ALWAYS AS IDENTITY` | PG 10+; preferred over `serial` |
| `IDENTITY(seed, increment)` | `GENERATED ALWAYS AS IDENTITY (START WITH seed INCREMENT BY increment)` | |
| `@@IDENTITY` | `currval('sequence_name')` | AVOID -- use `RETURNING id` instead |
| `SCOPE_IDENTITY()` | `RETURNING id` clause | Add `RETURNING id` to INSERT statements |
| `IDENT_CURRENT('table')` | `currval(pg_get_serial_sequence('table', 'column'))` | Rarely needed |
| `SEQUENCE` | `SEQUENCE` | Direct equivalent |

## Function Mapping (Complete)

### Date/Time Functions

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `GETDATE()` | `NOW()` or `CURRENT_TIMESTAMP` | Both return `timestamp with time zone` |
| `GETUTCDATE()` | `NOW() AT TIME ZONE 'UTC'` | Or `CURRENT_TIMESTAMP AT TIME ZONE 'UTC'` |
| `SYSDATETIME()` | `clock_timestamp()` | Higher precision; changes within a statement |
| `DATEADD(day, n, date)` | `date + INTERVAL 'n days'` | Use `INTERVAL` arithmetic |
| `DATEADD(month, n, date)` | `date + INTERVAL 'n months'` | |
| `DATEADD(year, n, date)` | `date + INTERVAL 'n years'` | |
| `DATEADD(hour, n, date)` | `date + INTERVAL 'n hours'` | |
| `DATEADD(minute, n, date)` | `date + INTERVAL 'n minutes'` | |
| `DATEADD(second, n, date)` | `date + INTERVAL 'n seconds'` | |
| `DATEDIFF(day, start, end)` | `DATE_PART('day', end::timestamp - start::timestamp)` | Or `EXTRACT(EPOCH FROM end - start) / 86400` |
| `DATEDIFF(month, start, end)` | `(EXTRACT(YEAR FROM end) - EXTRACT(YEAR FROM start)) * 12 + (EXTRACT(MONTH FROM end) - EXTRACT(MONTH FROM start))` | No single-function equivalent |
| `DATEDIFF(year, start, end)` | `EXTRACT(YEAR FROM end) - EXTRACT(YEAR FROM start)` | |
| `DATEPART(year, date)` | `EXTRACT(YEAR FROM date)` | Returns `double precision`; cast to `integer` if needed |
| `DATEPART(month, date)` | `EXTRACT(MONTH FROM date)` | |
| `DATEPART(day, date)` | `EXTRACT(DAY FROM date)` | |
| `DATEPART(weekday, date)` | `EXTRACT(DOW FROM date)` | SS: 1=Sunday; PG: 0=Sunday -- adjust +1 if needed |
| `DATENAME(month, date)` | `TO_CHAR(date, 'Month')` | Returns locale-dependent month name |
| `YEAR(date)` | `EXTRACT(YEAR FROM date)::integer` | |
| `MONTH(date)` | `EXTRACT(MONTH FROM date)::integer` | |
| `DAY(date)` | `EXTRACT(DAY FROM date)::integer` | |
| `EOMONTH(date)` | `(date_trunc('month', date) + INTERVAL '1 month - 1 day')::date` | End of month |
| `ISDATE(expr)` | `expr::date IS NOT NULL` inside a `BEGIN ... EXCEPTION` block | No direct equivalent; handle in PL/pgSQL |
| `FORMAT(date, 'format')` | `TO_CHAR(date, 'format')` | Format string syntax differs (see format table below) |

### Date Format String Mapping

| SQL Server Format | PostgreSQL Format | Meaning |
|-------------------|-------------------|---------|
| `yyyy` | `YYYY` | 4-digit year |
| `MM` | `MM` | 2-digit month |
| `dd` | `DD` | 2-digit day |
| `HH` | `HH24` | 24-hour |
| `hh` | `HH12` | 12-hour |
| `mm` | `MI` | Minutes |
| `ss` | `SS` | Seconds |
| `tt` | `AM` | AM/PM |

### String Functions

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `LEN(str)` | `LENGTH(str)` | PG `LENGTH` does not count trailing spaces; SS `LEN` trims them too |
| `DATALENGTH(str)` | `OCTET_LENGTH(str)` | Byte length, not character length |
| `CHARINDEX(sub, str)` | `POSITION(sub IN str)` | 1-based; returns 0 if not found |
| `CHARINDEX(sub, str, start)` | `POSITION(sub IN SUBSTRING(str FROM start)) + start - 1` | Offset search |
| `PATINDEX('%pattern%', str)` | `POSITION` or regex `substring(str from 'pattern')` | Use PG regex for complex patterns |
| `STUFF(str, start, len, replace)` | `OVERLAY(str PLACING replace FROM start FOR len)` | |
| `REPLACE(str, old, new)` | `REPLACE(str, old, new)` | Direct equivalent |
| `SUBSTRING(str, start, len)` | `SUBSTRING(str FROM start FOR len)` | Both 1-based |
| `LEFT(str, n)` | `LEFT(str, n)` | Direct equivalent |
| `RIGHT(str, n)` | `RIGHT(str, n)` | Direct equivalent |
| `UPPER(str)` | `UPPER(str)` | |
| `LOWER(str)` | `LOWER(str)` | |
| `LTRIM(str)` | `LTRIM(str)` | |
| `RTRIM(str)` | `RTRIM(str)` | |
| `TRIM(str)` | `TRIM(str)` | |
| `REPLICATE(str, n)` | `REPEAT(str, n)` | |
| `SPACE(n)` | `REPEAT(' ', n)` | |
| `REVERSE(str)` | `REVERSE(str)` | |
| `QUOTENAME(str)` | `quote_ident(str)` | Escapes identifier for safe use in SQL |
| `STRING_AGG(col, ',')` | `STRING_AGG(col, ',')` | Direct equivalent (PG 9.0+) |
| `CONCAT(a, b, c)` | `CONCAT(a, b, c)` | Both handle NULLs as empty string |
| `CONCAT_WS(',', a, b)` | `CONCAT_WS(',', a, b)` | PG 9.1+ |
| `ISNULL(expr, default)` | `COALESCE(expr, default)` | COALESCE is ANSI; handles multiple args |
| `NULLIF(a, b)` | `NULLIF(a, b)` | Direct equivalent |

### Type Conversion Functions

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `CAST(expr AS type)` | `CAST(expr AS type)` | Same syntax; different type names |
| `CONVERT(type, expr)` | `CAST(expr AS type)` | No CONVERT in PG; use CAST |
| `CONVERT(type, expr, style)` | `TO_CHAR(expr, 'format')` or `TO_DATE(str, 'format')` | Style codes have no equivalent; map to explicit format strings |
| `TRY_CAST(expr AS type)` | PL/pgSQL `BEGIN ... EXCEPTION` block | No TRY_CAST; use exception handling |
| `TRY_CONVERT(type, expr)` | PL/pgSQL `BEGIN ... EXCEPTION` block | Same -- wrap in function |
| `PARSE(str AS type USING culture)` | `TO_DATE` / `TO_NUMBER` with locale | Set `lc_numeric` / `lc_time` or use explicit format |
| `STR(float, length, decimal)` | `TO_CHAR(float, 'FM999990.00')` | Build format mask to match length/decimal |
| `expr::type` (PG only) | `expr::type` | PG cast shorthand; no SS equivalent |

### Aggregate and Window Functions

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `COUNT_BIG(*)` | `COUNT(*)` | PG `COUNT(*)` returns `bigint` natively |
| `STDEV(col)` | `STDDEV(col)` | |
| `STDEVP(col)` | `STDDEV_POP(col)` | |
| `VAR(col)` | `VARIANCE(col)` | |
| `VARP(col)` | `VAR_POP(col)` | |
| `ROW_NUMBER() OVER(...)` | `ROW_NUMBER() OVER(...)` | Direct equivalent |
| `RANK() OVER(...)` | `RANK() OVER(...)` | |
| `DENSE_RANK() OVER(...)` | `DENSE_RANK() OVER(...)` | |
| `NTILE(n) OVER(...)` | `NTILE(n) OVER(...)` | |
| `LAG(col, n) OVER(...)` | `LAG(col, n) OVER(...)` | |
| `LEAD(col, n) OVER(...)` | `LEAD(col, n) OVER(...)` | |
| `FIRST_VALUE(col) OVER(...)` | `FIRST_VALUE(col) OVER(...)` | |
| `LAST_VALUE(col) OVER(...)` | `LAST_VALUE(col) OVER(...)` | Add `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING` |

### System and Metadata Functions

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `@@ROWCOUNT` | `GET DIAGNOSTICS row_count = ROW_COUNT` | In PL/pgSQL; or check `FOUND` boolean |
| `@@ERROR` | `SQLSTATE` / `SQLERRM` | In PL/pgSQL EXCEPTION block |
| `@@TRANCOUNT` | No direct equivalent | Use savepoints; PG auto-commits outside explicit BEGIN |
| `NEWID()` | `gen_random_uuid()` | PG 13+; or `uuid_generate_v4()` with `uuid-ossp` extension |
| `NEWSEQUENTIALID()` | `uuid_generate_v1()` | Requires `uuid-ossp` extension; not truly sequential |
| `OBJECT_ID('table')` | `'table'::regclass` | Returns OID; raises error if not found |
| `DB_NAME()` | `current_database()` | |
| `SCHEMA_NAME()` | `current_schema()` | |
| `USER_NAME()` | `current_user` | |
| `HOST_NAME()` | `inet_server_addr()` | Server IP, not hostname |
| `APP_NAME()` | `current_setting('application_name')` | Set in connection string |
| `SERVERPROPERTY(prop)` | `current_setting(prop)` or `version()` | Map individually |

### JSON Functions (SQL Server 2016+ -> PG)

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `JSON_VALUE(json, '$.path')` | `json_col->>'path'` | `->>` returns text |
| `JSON_QUERY(json, '$.path')` | `json_col->'path'` | `->` returns json |
| `JSON_MODIFY(json, '$.path', val)` | `jsonb_set(json_col, '{path}', '"val"')` | Use `jsonb` type |
| `ISJSON(str)` | `str::jsonb IS NOT NULL` in TRY block | No built-in; validate via cast |
| `OPENJSON(json)` | `jsonb_each(json_col)` or `jsonb_array_elements(json_col)` | |
| `FOR JSON PATH` | `json_agg(json_build_object(...))` | Build JSON in query |
| `FOR JSON AUTO` | `row_to_json(t)` | |

## SQL Syntax Transformations (Complete)

### Query Patterns

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `SELECT TOP n` | `SELECT ... LIMIT n` | Move to end of query |
| `SELECT TOP n PERCENT` | `SELECT ... LIMIT (SELECT COUNT(*) * n / 100 FROM ...)` | No native PERCENT; use subquery |
| `SELECT TOP n WITH TIES` | `SELECT ... FETCH FIRST n ROWS WITH TIES` | PG 13+ |
| `WITH (NOLOCK)` | Remove entirely | PG MVCC handles this; use `SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED` if truly needed (rare) |
| `WITH (ROWLOCK)` | Remove entirely | PG manages row locks automatically |
| `WITH (TABLOCKX)` | `LOCK TABLE t IN ACCESS EXCLUSIVE MODE` | Explicit table lock |
| `WITH (HOLDLOCK)` | `SET TRANSACTION ISOLATION LEVEL SERIALIZABLE` | Or use `FOR SHARE` |
| `CROSS APPLY` | `LATERAL JOIN` | `CROSS APPLY f(t.col)` -> `JOIN LATERAL f(t.col) ON true` |
| `OUTER APPLY` | `LEFT JOIN LATERAL ... ON true` | |
| `PIVOT` | `crosstab()` from `tablefunc` extension | Or manual `CASE WHEN` aggregation |
| `UNPIVOT` | `UNNEST` or `VALUES` with `LATERAL` | |
| `MERGE ... WHEN MATCHED ... WHEN NOT MATCHED` | `INSERT ... ON CONFLICT ... DO UPDATE` | PG 9.5+ upsert; for complex MERGE, use CTE with separate INSERT/UPDATE/DELETE |
| `OUTPUT INSERTED.*` | `RETURNING *` | On INSERT/UPDATE/DELETE |
| `OUTPUT DELETED.*` | `RETURNING *` (on DELETE) | For UPDATE: use `OLD` in trigger, or CTE pattern |
| `SELECT INTO #temp` | `CREATE TEMP TABLE temp AS SELECT ...` | Or `SELECT INTO TEMPORARY TABLE temp ...` |
| `INSERT INTO ... EXEC sp_name` | `INSERT INTO ... SELECT ... FROM function_name()` | SP must become a function returning `SETOF` |
| `WAITFOR DELAY '00:00:05'` | `SELECT pg_sleep(5)` | |
| `SET NOCOUNT ON` | Remove entirely | PG does not send row count messages by default |
| `SET ANSI_NULLS ON` | Remove entirely | PG always uses ANSI NULL behavior |
| `SET QUOTED_IDENTIFIER ON` | Remove entirely | PG always uses standard identifier quoting |
| `BEGIN TRY ... END TRY BEGIN CATCH ... END CATCH` | `BEGIN ... EXCEPTION WHEN ... THEN ... END` | PL/pgSQL exception handling |
| `RAISERROR(msg, sev, state)` | `RAISE EXCEPTION '%', msg` | Severity/state have no PG equivalent |
| `THROW` | `RAISE` | PG `RAISE` supports EXCEPTION, WARNING, NOTICE, INFO, DEBUG |
| `@@IDENTITY` / `SCOPE_IDENTITY()` | `RETURNING id` | Always prefer `RETURNING` clause |
| `IF EXISTS (SELECT ...)` | `IF EXISTS (SELECT ...)` | Same in PL/pgSQL |
| `IF OBJECT_ID('t') IS NOT NULL DROP TABLE t` | `DROP TABLE IF EXISTS t` | |
| `GO` | Remove entirely | Not SQL; it is an SSMS batch separator |
| `USE database` | `\c database` (psql) or set in connection string | Not valid SQL in PG |
| `EXEC sp_name @p1=val` | `SELECT * FROM function_name(val)` | Named params: `function_name(p1 => val)` in PG 14+ |
| `sp_rename 'old', 'new'` | `ALTER TABLE old RENAME TO new` | Or `ALTER INDEX`, `ALTER COLUMN` |
| `sp_help 'table'` | `\d table` (psql) or query `information_schema` | |
| `sp_columns 'table'` | `SELECT * FROM information_schema.columns WHERE table_name = 'table'` | |

### String Concatenation and Collation

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `'a' + 'b'` | `'a' \|\| 'b'` | PG uses `\|\|` for string concat |
| `'a' + NULL` -> `NULL` | `'a' \|\| NULL` -> `NULL` | Same behavior; use `CONCAT` for NULL-safe |
| `COLLATE Latin1_General_CI_AS` | `COLLATE "en-x-icu"` or `citext` extension | For case-insensitive: use `citext` type or `ILIKE` |

### Pagination

| SQL Server | PostgreSQL |
|------------|-----------|
| `SELECT TOP n ... WHERE id > @last_id ORDER BY id` | `SELECT ... WHERE id > last_id ORDER BY id LIMIT n` |
| `OFFSET n ROWS FETCH NEXT m ROWS ONLY` | `LIMIT m OFFSET n` |

### Temp Tables and Table Variables

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `#temp_table` | `CREATE TEMP TABLE temp_table (...)` | Dropped at end of session |
| `##global_temp` | No equivalent | Use regular table with cleanup, or `unlogged` table |
| `@table_variable` | `CREATE TEMP TABLE` or CTE | No table variables in PG |
| `DECLARE @t TABLE (col type)` | `CREATE TEMP TABLE t (col type)` | |
