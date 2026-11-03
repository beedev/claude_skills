# Lane Knowledge: SQL Server -> PostgreSQL (Cloud SQL)

Framework-specific migration guidance for Microsoft SQL Server databases
to PostgreSQL (Google Cloud SQL or self-hosted). Covers schema, data types,
functions, stored procedures, and application-layer changes.

## Contents
1. Cloud SQL Specific Considerations — extensions to enable, Cloud SQL limits, connection strings
2. Application Layer Changes — Entity Framework and ADO.NET changes in the calling application
3. Data Migration Strategy — four phases: empty schema, full load, validation, cutover
4. Context7 Lookup Map — which library docs to look up for which topic
5. Quality Gate Checklist — schema, function, procedure, data and application gates
6. Common Pitfalls — mistakes that recur in this migration

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/sqlserver-to-postgres-ref/type-and-function-maps.md` — data type, function and SQL syntax mapping tables

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/sqlserver-to-postgres-ref/procedures-and-schema.md` — stored procedure conversion strategy and the step-by-step schema migration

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
2. Apply type/syntax transformations per tables (in `sqlserver-to-postgres-ref/type-and-function-maps.md`)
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
