# Lane Knowledge: SQL Server -> PostgreSQL (Cloud SQL)

Framework-specific migration guidance for Microsoft SQL Server databases
to PostgreSQL (Google Cloud SQL or self-hosted). Covers schema, data types,
functions, stored procedures, and application-layer changes.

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

## Stored Procedure Conversion Strategy

### Tier Classification

**Low Complexity -- 105 CRUD Procedures -> EF Core / Application Layer (LINQ)**

These are simple SELECT/INSERT/UPDATE/DELETE procedures with:
- 0-2 JOINs
- Simple WHERE clauses (equality, range)
- No cursors, no dynamic SQL, no complex transactions
- 1-3 parameters

Conversion pattern:
```sql
-- SQL Server
CREATE PROCEDURE sp_GetCustomerById @CustomerId INT
AS
    SELECT * FROM Customers WHERE CustomerId = @CustomerId
```

Becomes application code (C# EF Core example):
```csharp
// Repository method -- no stored procedure needed
public async Task<Customer?> GetCustomerByIdAsync(int customerId)
{
    return await _context.Customers
        .FirstOrDefaultAsync(c => c.CustomerId == customerId);
}
```

For INSERT/UPDATE/DELETE:
```csharp
// EF Core handles parameterization, SQL generation, and transaction
public async Task<Customer> CreateCustomerAsync(CreateCustomerDto dto)
{
    var customer = new Customer
    {
        Name = dto.Name,
        Email = dto.Email,
        CreatedAt = DateTime.UtcNow
    };
    _context.Customers.Add(customer);
    await _context.SaveChangesAsync();
    return customer;
}
```

**Rationale**: CRUD stored procedures exist because of historical "all data access through SPs" policies. Modern ORMs generate parameterized queries with identical performance. Eliminating these SPs reduces maintenance burden and keeps logic in one language.

**Medium Complexity -- 60 Procedures -> PL/pgSQL Functions**

These have:
- 3+ JOINs or subqueries
- Conditional logic (IF/ELSE in T-SQL)
- Temp table usage
- Multiple result sets
- Transaction control beyond simple commit
- Business logic that benefits from proximity to data (batch operations, aggregations)

Conversion pattern:
```sql
-- SQL Server T-SQL
CREATE PROCEDURE sp_ProcessMonthlyBilling
    @BillingMonth DATE,
    @AccountType VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT * INTO #EligibleAccounts
        FROM Accounts
        WHERE AccountType = @AccountType
          AND Status = 'ACTIVE';

        UPDATE Invoices
        SET Status = 'BILLED', BilledDate = GETDATE()
        WHERE AccountId IN (SELECT AccountId FROM #EligibleAccounts)
          AND BillingMonth = @BillingMonth;

        INSERT INTO BillingLog (AccountId, BillingMonth, ProcessedDate)
        SELECT AccountId, @BillingMonth, GETDATE()
        FROM #EligibleAccounts;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
```

Becomes:
```sql
-- PostgreSQL PL/pgSQL
CREATE OR REPLACE FUNCTION process_monthly_billing(
    p_billing_month DATE,
    p_account_type VARCHAR(20)
)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    -- PG temp tables are session-scoped; drop if exists from prior call
    CREATE TEMP TABLE IF NOT EXISTS eligible_accounts (LIKE accounts INCLUDING ALL)
        ON COMMIT DROP;
    TRUNCATE eligible_accounts;

    INSERT INTO eligible_accounts
    SELECT * FROM accounts
    WHERE account_type = p_account_type
      AND status = 'ACTIVE';

    UPDATE invoices
    SET status = 'BILLED', billed_date = NOW()
    WHERE account_id IN (SELECT account_id FROM eligible_accounts)
      AND billing_month = p_billing_month;

    INSERT INTO billing_log (account_id, billing_month, processed_date)
    SELECT account_id, p_billing_month, NOW()
    FROM eligible_accounts;

    -- PG wraps entire function in implicit transaction if called outside one
    -- Explicit BEGIN/COMMIT not needed inside PL/pgSQL
END;
$$;
```

**Key T-SQL -> PL/pgSQL differences**:
- `BEGIN TRY / END TRY / BEGIN CATCH / END CATCH` -> `BEGIN ... EXCEPTION WHEN OTHERS THEN ... END`
- `SET NOCOUNT ON` -> Remove (not applicable)
- `SELECT INTO #temp` -> `CREATE TEMP TABLE ... ON COMMIT DROP` + `INSERT INTO`
- `GETDATE()` -> `NOW()`
- `@@ROWCOUNT` -> `GET DIAGNOSTICS var = ROW_COUNT`
- `RAISERROR` -> `RAISE EXCEPTION`
- `RETURN` (integer) -> `RETURN` (void or value) from function
- Multiple result sets -> Return `SETOF record` or use `OUT` parameters or `RETURNS TABLE`
- `EXEC sp_name` -> `PERFORM function_name()` (discard result) or `SELECT * FROM function_name()`

**High Complexity -- 46 Procedures -> Redesign / Hybrid**

These have:
- Dynamic SQL (`EXEC(@sql)` / `sp_executesql`)
- Cursors iterating row-by-row
- CLR stored procedures
- Linked server queries
- Complex multi-statement table-valued functions
- Service Broker / notification logic
- Heavy use of `@@TRANCOUNT` for nested transaction management

Conversion approach (case-by-case):

**Dynamic SQL**:
```sql
-- SQL Server
DECLARE @sql NVARCHAR(MAX) = N'SELECT * FROM ' + QUOTENAME(@tableName) + ' WHERE Status = @Status';
EXEC sp_executesql @sql, N'@Status VARCHAR(20)', @Status = 'ACTIVE';
```

Becomes:
```sql
-- PostgreSQL
EXECUTE format('SELECT * FROM %I WHERE status = $1', p_table_name) USING 'ACTIVE';
-- %I = identifier quoting (safe); $1 = parameter binding (safe)
-- NEVER use string concatenation for values -- SQL injection risk
```

**Cursor -> Set-based or application-side iteration**:
```sql
-- SQL Server cursor (anti-pattern in most cases)
DECLARE cur CURSOR FOR SELECT Id, Amount FROM Orders WHERE Status = 'PENDING';
OPEN cur;
FETCH NEXT FROM cur INTO @Id, @Amount;
WHILE @@FETCH_STATUS = 0
BEGIN
    -- process each row
    EXEC sp_ProcessOrder @Id, @Amount;
    FETCH NEXT FROM cur INTO @Id, @Amount;
END
CLOSE cur;
DEALLOCATE cur;
```

Preferred: Rewrite as set-based operation or move iteration to application layer.
If cursor is truly needed in PL/pgSQL:
```sql
-- PostgreSQL (only if set-based rewrite is not possible)
DECLARE cur CURSOR FOR SELECT id, amount FROM orders WHERE status = 'PENDING';
rec RECORD;
BEGIN
    FOR rec IN cur LOOP
        PERFORM process_order(rec.id, rec.amount);
    END LOOP;
END;
```

**CLR Stored Procedures**: Rewrite in PL/pgSQL, PL/Python (`plpython3u`), or move to application layer. No CLR equivalent in PG.

**Linked Server Queries**: Replace with `postgres_fdw` (foreign data wrapper) or `dblink` extension, or move cross-database logic to application layer.

**Service Broker**: Replace with external message queue (Cloud Pub/Sub, RabbitMQ, Kafka) and application-layer event handling.

## Schema Migration Strategy

### Step 1: Schema Extraction

```bash
# Export schema from SQL Server using mssql-scripter or SSMS
mssql-scripter -S server -d database -U user --schema-only > schema.sql
```

### Step 2: Automated Type Conversion

Apply the data type mapping table above systematically. Use `pgloader` or a custom script:

```bash
# pgloader can migrate schema + data in one pass
pgloader mssql://user:pass@sqlserver/db postgresql://user:pass@pghost/db
```

### Step 3: Schema Naming Conventions

| SQL Server Convention | PostgreSQL Convention | Notes |
|----------------------|---------------------|-------|
| `[dbo].[TableName]` | `public.table_name` | Snake_case; lowercase; drop schema prefix for `public` |
| `PascalCase` columns | `snake_case` columns | PG folds unquoted identifiers to lowercase |
| `PK_TableName` | `table_name_pkey` | PG auto-names; or specify explicitly |
| `FK_Child_Parent` | `child_parent_id_fkey` | PG convention: `{table}_{column}_fkey` |
| `IX_Table_Column` | `idx_{table}_{column}` | Or let PG auto-name with `CREATE INDEX` |
| `[ColumnName]` (brackets) | `"ColumnName"` (quotes) | Avoid quoted identifiers; prefer snake_case to eliminate |

### Step 4: Index Migration

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `CLUSTERED INDEX` | `CLUSTER table USING index` | PG CLUSTER is a one-time operation, not maintained on writes |
| `NONCLUSTERED INDEX` | `CREATE INDEX` | Default; B-tree |
| `INCLUDE (col1, col2)` | `CREATE INDEX ... INCLUDE (col1, col2)` | PG 11+ |
| `FILTERED INDEX (WHERE ...)` | `CREATE INDEX ... WHERE ...` | Partial index -- direct equivalent |
| `COLUMNSTORE INDEX` | No direct equivalent | Use `pg_columnar` (Citus) or partitioning + BRIN indexes |
| `FULLTEXT INDEX` | `GIN` index on `tsvector` column | Use `to_tsvector()` and `to_tsquery()` for full-text search |
| `SPATIAL INDEX` | `GIST` index with PostGIS | |

### Step 5: Constraint and Default Migration

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `DEFAULT GETDATE()` | `DEFAULT NOW()` | |
| `DEFAULT NEWID()` | `DEFAULT gen_random_uuid()` | PG 13+ |
| `DEFAULT NEWSEQUENTIALID()` | `DEFAULT gen_random_uuid()` | No sequential UUID; use `uuid_generate_v1()` if ordering matters |
| `CHECK (col IN ('A','B'))` | `CHECK (col IN ('A','B'))` | Direct equivalent; or use ENUM type |
| `UNIQUE NONCLUSTERED` | `UNIQUE` | |
| `WITH (FILLFACTOR = 80)` | `WITH (fillfactor = 80)` | Supported on B-tree indexes |
| Computed columns `AS (expr)` | Generated columns `GENERATED ALWAYS AS (expr) STORED` | PG 12+; only `STORED`, not `VIRTUAL` |

### Step 6: Trigger Migration

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `CREATE TRIGGER ... FOR INSERT` | `CREATE TRIGGER ... BEFORE INSERT ... FOR EACH ROW EXECUTE FUNCTION fn()` | PG triggers call a separate function |
| `INSTEAD OF` trigger on view | `INSTEAD OF` trigger on view | Direct equivalent |
| `INSERTED` pseudo-table | `NEW` record | In trigger function |
| `DELETED` pseudo-table | `OLD` record | In trigger function |
| `UPDATE(column)` function | `NEW.column IS DISTINCT FROM OLD.column` | Compare NEW vs OLD explicitly |
| `ENABLE/DISABLE TRIGGER` | `ALTER TABLE ... ENABLE/DISABLE TRIGGER` | Direct equivalent |

### Step 7: Security Migration

| SQL Server | PostgreSQL | Notes |
|------------|-----------|-------|
| `CREATE LOGIN` | `CREATE ROLE ... WITH LOGIN` | PG uses roles for both logins and groups |
| `CREATE USER ... FOR LOGIN` | `CREATE ROLE ... WITH LOGIN` | No separate login/user distinction |
| `GRANT SELECT ON schema::dbo` | `GRANT SELECT ON ALL TABLES IN SCHEMA public` | |
| `DENY` | No direct equivalent | Revoke the grant; PG has no explicit DENY |
| Row-Level Security | Row-Level Security (`CREATE POLICY`) | PG 9.5+ |
| `EXECUTE AS` | `SET ROLE` or `SECURITY DEFINER` on function | |
| Transparent Data Encryption (TDE) | Cloud SQL encryption at rest (automatic) | Or `pgcrypto` for column-level |

## Cloud SQL Specific Considerations

### Extensions to Enable

```sql
-- Required for most SQL Server migrations
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";      -- UUID generation (if PG < 13)
CREATE EXTENSION IF NOT EXISTS "pgcrypto";        -- gen_random_uuid() (PG 13+), hashing
CREATE EXTENSION IF NOT EXISTS "citext";          -- Case-insensitive text (replaces CI collations)
CREATE EXTENSION IF NOT EXISTS "pg_trgm";         -- Trigram similarity (LIKE optimization)
CREATE EXTENSION IF NOT EXISTS "btree_gist";      -- GiST index on scalar types (exclusion constraints)

-- If using spatial data
CREATE EXTENSION IF NOT EXISTS "postgis";

-- If using hierarchyid
CREATE EXTENSION IF NOT EXISTS "ltree";

-- If using linked servers / cross-database
CREATE EXTENSION IF NOT EXISTS "postgres_fdw";

-- If using full-text search
-- No extension needed; built into PG core
```

### Cloud SQL Limitations

- No superuser access -- use `cloudsqlsuperuser` role
- No custom C extensions -- only Cloud SQL supported extensions
- No `plpython3u` (untrusted) -- use `plpgsql` only
- No file system access from SQL (`COPY FROM '/path'`) -- use `\copy` from client or Cloud Storage import
- Connection limits: configured per instance tier
- `pg_cron` available for scheduled jobs (replaces SQL Server Agent)
- No `dblink` by default -- use `postgres_fdw` for cross-database queries

### Connection String Migration

```
-- SQL Server
Server=myserver.database.windows.net;Database=mydb;User Id=user;Password=pass;Encrypt=True;

-- PostgreSQL (Cloud SQL)
Host=/cloudsql/project:region:instance;Database=mydb;Username=user;Password=pass;SslMode=Require;
-- Or with public IP:
Host=x.x.x.x;Port=5432;Database=mydb;Username=user;Password=pass;SslMode=Require;
```

## Application Layer Changes

### ORM Migration (Entity Framework)

| EF for SQL Server | EF for PostgreSQL (Npgsql) | Notes |
|-------------------|---------------------------|-------|
| `UseSqlServer(conn)` | `UseNpgsql(conn)` | Install `Npgsql.EntityFrameworkCore.PostgreSQL` |
| `[Column(TypeName = "datetime")]` | `[Column(TypeName = "timestamp")]` | Or let EF infer |
| `[Column(TypeName = "nvarchar(max)")]` | `[Column(TypeName = "text")]` | |
| `[Column(TypeName = "uniqueidentifier")]` | `[Column(TypeName = "uuid")]` | |
| `[Column(TypeName = "money")]` | `[Column(TypeName = "numeric(19,4)")]` | |
| `HasDefaultValueSql("GETDATE()")` | `HasDefaultValueSql("NOW()")` | |
| `HasDefaultValueSql("NEWID()")` | `HasDefaultValueSql("gen_random_uuid()")` | |
| `UseIdentityColumn()` | `UseIdentityAlwaysColumn()` | Or `UseSerialColumn()` for older PG |
| `HasComputedColumnSql("expr")` | `HasComputedColumnSql("expr", stored: true)` | PG 12+ only supports STORED |
| `ForSqlServerHasIndex()` | `HasIndex()` | Provider-agnostic in EF Core |

### ADO.NET / Raw Connection Migration

| SQL Server (SqlClient) | PostgreSQL (Npgsql) | Notes |
|------------------------|--------------------|----- |
| `SqlConnection` | `NpgsqlConnection` | |
| `SqlCommand` | `NpgsqlCommand` | |
| `SqlDataReader` | `NpgsqlDataReader` | |
| `SqlParameter("@p", value)` | `NpgsqlParameter("p", value)` | PG uses `$1` or named params without `@` |
| `SqlDbType.NVarChar` | `NpgsqlDbType.Varchar` | |
| `SqlDbType.DateTime` | `NpgsqlDbType.Timestamp` | |
| `SqlDbType.UniqueIdentifier` | `NpgsqlDbType.Uuid` | |
| `SqlDbType.Money` | `NpgsqlDbType.Numeric` | |

## Data Migration Strategy

### Phase 1: Schema Migration (Zero Data)

1. Extract SQL Server schema
2. Apply type/syntax transformations per tables above
3. Create schema in Cloud SQL
4. Validate: all tables, indexes, constraints, sequences created

### Phase 2: Full Data Load

```bash
# Option A: pgloader (recommended -- handles type conversion automatically)
pgloader mssql://sa:pass@sqlserver:1433/sourcedb \
         postgresql://user:pass@cloudsql:5432/targetdb

# Option B: BCP export + COPY import
bcp "SELECT * FROM table" queryout data.csv -S sqlserver -d sourcedb -c -t "|" -r "\
"
\copy table FROM 'data.csv' WITH (FORMAT csv, DELIMITER '|')

# Option C: For Cloud SQL -- use Database Migration Service (DMS)
# Supports continuous replication during cutover window
```

### Phase 3: Validation

- Row counts: `SELECT COUNT(*) FROM table` on both sides
- Checksum: `SELECT MD5(STRING_AGG(col::text, ',' ORDER BY pk))` for critical tables
- Spot checks: random sample of rows compared field-by-field
- Referential integrity: all FK constraints enabled and valid

### Phase 4: Cutover

- Enable Cloud SQL Proxy or private IP connectivity
- Switch application connection strings
- Run smoke tests against PG
- Monitor for errors in application logs (type mismatches, missing functions)

## Context7 Lookup Map

When implementing, use Context7 to look up:
- `PostgreSQL` -- data types, functions, PL/pgSQL syntax
- `Npgsql` -- .NET PostgreSQL provider, EF Core integration
- `pgloader` -- migration tool configuration, type mappings
- `Cloud SQL` -- connection methods, IAM auth, extensions, limits
- `PostGIS` -- spatial data migration from SQL Server geography/geometry
- `EF Core Npgsql` -- provider-specific configuration, value converters

## Quality Gate Checklist

Before approving the migration, verify:

### Schema Gates
- [ ] All `nvarchar` / `nchar` columns converted to `varchar` / `char` (PG is UTF-8 native)
- [ ] All `uniqueidentifier` columns are `uuid` with proper default (`gen_random_uuid()`)
- [ ] All `money` / `smallmoney` columns are `numeric(19,4)` / `numeric(10,4)` -- NEVER float
- [ ] All `datetime` / `datetime2` columns mapped to `timestamp` with correct timezone handling
- [ ] All `bit` columns are `boolean` (not `smallint`)
- [ ] All `IDENTITY` columns use `GENERATED ALWAYS AS IDENTITY` (not `serial` for new schemas)
- [ ] `varchar(max)` / `nvarchar(max)` converted to `text`
- [ ] `varbinary(max)` converted to `bytea`
- [ ] All table and column names are snake_case (no quoted PascalCase identifiers)
- [ ] `rowversion` / `timestamp` columns replaced with trigger-based versioning
- [ ] Computed columns use `GENERATED ALWAYS AS ... STORED` (PG 12+)

### Function Gates
- [ ] All `GETDATE()` calls replaced with `NOW()` or `CURRENT_TIMESTAMP`
- [ ] All `ISNULL()` calls replaced with `COALESCE()`
- [ ] All `CONVERT()` calls replaced with `CAST()` or `TO_CHAR()` / `TO_DATE()`
- [ ] All `DATEADD()` calls replaced with `INTERVAL` arithmetic
- [ ] All `DATEDIFF()` calls replaced with `EXTRACT` or interval subtraction
- [ ] All `LEN()` calls replaced with `LENGTH()`
- [ ] All `CHARINDEX()` calls replaced with `POSITION()`
- [ ] All `TOP n` clauses moved to `LIMIT n` at end of query
- [ ] All `NOLOCK` hints removed (PG MVCC handles this)
- [ ] All `MERGE` statements converted to `INSERT ... ON CONFLICT` or CTE pattern
- [ ] All `CROSS APPLY` / `OUTER APPLY` converted to `LATERAL JOIN`
- [ ] All `+` string concatenation replaced with `||`
- [ ] All `STUFF()` replaced with `OVERLAY()`
- [ ] All `STRING_SPLIT()` replaced with `STRING_TO_TABLE()` (PG 14+) or `regexp_split_to_table()`

### Stored Procedure Gates
- [ ] Low-complexity SPs (105) eliminated -- replaced with ORM/application code
- [ ] Medium-complexity SPs (60) converted to PL/pgSQL functions with correct syntax
- [ ] High-complexity SPs (46) have documented redesign approach per procedure
- [ ] All `BEGIN TRY/CATCH` converted to PL/pgSQL `EXCEPTION` blocks
- [ ] All temp tables use `CREATE TEMP TABLE ... ON COMMIT DROP`
- [ ] All `@@ROWCOUNT` replaced with `GET DIAGNOSTICS` or `FOUND`
- [ ] All `RAISERROR` / `THROW` replaced with `RAISE EXCEPTION`
- [ ] All `EXEC @sql` dynamic SQL uses `EXECUTE format()` with `%I` / `%L` (safe quoting)
- [ ] All cursor-based logic evaluated for set-based rewrite
- [ ] No `RETURN` integer codes -- use `RAISE` for errors, `RETURNS` type for data

### Data Gates
- [ ] Row counts match between source and target (100% for all tables)
- [ ] Primary key sequences set to `MAX(id) + 1` after data load
- [ ] All FK constraints enabled and valid post-migration
- [ ] Spot-check financial columns for precision (money -> numeric)
- [ ] Date values verified -- no timezone shift artifacts
- [ ] NULL handling verified -- `ISNULL` -> `COALESCE` preserves original NULL semantics

### Application Gates
- [ ] Connection strings updated to PostgreSQL format
- [ ] ORM provider switched (`UseSqlServer` -> `UseNpgsql`)
- [ ] All raw SQL in application code updated for PG syntax
- [ ] Parameter prefix changed (`@param` -> named or positional)
- [ ] Error handling updated for PG error codes (not SQL Server error numbers)
- [ ] Pagination queries use `LIMIT/OFFSET` (not `TOP`)

## Common Pitfalls

1. **Case sensitivity**: SQL Server identifiers are case-insensitive by default. PG folds unquoted identifiers to lowercase. If you quote identifiers (`"MyColumn"`), you must ALWAYS quote them. Best practice: convert everything to snake_case and never quote.

2. **Empty string vs NULL**: SQL Server treats empty string (`''`) as distinct from `NULL`. PG does too, but some SQL Server code relies on `ISNULL('', 'default')` returning `''` not `'default'`. Verify ISNULL/COALESCE behavior with empty strings.

3. **Integer division**: Both SQL Server and PG truncate integer division (`5/2 = 2`). But `DATEDIFF` returning integers in SQL Server often feeds into division -- verify precision is maintained after conversion.

4. **Transaction semantics**: SQL Server auto-commits each statement by default (unless in explicit transaction). PG in psql also auto-commits, but PG functions/procedures run in an implicit transaction. A `RAISE EXCEPTION` inside a PG function rolls back the entire function.

5. **NOLOCK removal**: Simply removing `WITH (NOLOCK)` is correct for PG MVCC. But if the application depended on dirty reads for performance (reading uncommitted data), the PG version may behave differently under high write contention. Profile after migration.

6. **Temp table scope**: SQL Server `#temp` tables are connection-scoped. PG temp tables are session-scoped and persist until explicitly dropped or session ends. Always use `ON COMMIT DROP` or explicit `DROP TABLE IF EXISTS` to avoid name collisions on connection pooling.

7. **@@IDENTITY vs RETURNING**: `@@IDENTITY` returns the last identity from ANY table (including triggers). `SCOPE_IDENTITY()` is scoped. PG's `RETURNING` clause is the safest replacement -- always use it instead of `currval()`.

8. **Collation and sorting**: SQL Server's default collation (`SQL_Latin1_General_CP1_CI_AS`) is case-insensitive, accent-sensitive. PG default is case-sensitive. For case-insensitive behavior: use `citext` extension, `ILIKE`, or ICU collations. This WILL change query results if not handled.

9. **Bit vs Boolean**: SQL Server `bit` allows `0`, `1`, and `NULL`. PG `boolean` allows `true`, `false`, and `NULL`. Application code doing `WHERE flag = 1` must change to `WHERE flag = true` (or `WHERE flag IS TRUE`).

10. **MERGE complexity**: Simple upserts map cleanly to `INSERT ... ON CONFLICT`. But SQL Server MERGE with WHEN MATCHED + WHEN NOT MATCHED BY SOURCE (delete) + OUTPUT requires a CTE-based approach in PG with separate INSERT, UPDATE, and DELETE statements. Do not oversimplify.

11. **Linked servers**: `OPENQUERY` and four-part names (`server.db.schema.table`) have no direct PG equivalent. Use `postgres_fdw` for PG-to-PG, or move cross-database logic to the application layer.

12. **SQL Server Agent jobs**: Replace with `pg_cron` (available on Cloud SQL) or external scheduler (Cloud Scheduler + Cloud Functions). Map each job step individually.

13. **Date arithmetic with integers**: SQL Server allows `datetime + 1` (adds one day). PG does NOT allow `timestamp + 1`. Use `timestamp + INTERVAL '1 day'` explicitly.

14. **SCOPE_IDENTITY in multi-row INSERT**: SQL Server `SCOPE_IDENTITY()` returns the LAST identity from a multi-row insert. PG `RETURNING id` returns ALL inserted IDs. Application code expecting a single value from a batch insert must be updated.

15. **Money type precision**: SQL Server `money` has 4 decimal places but can silently truncate in arithmetic. `numeric(19,4)` in PG is exact. Verify financial calculations produce identical results by comparing a sample of computed values.
