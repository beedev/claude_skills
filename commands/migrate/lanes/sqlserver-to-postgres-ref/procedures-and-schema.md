# SQL Server → PostgreSQL — stored procedures and schema migration

The sqlserver-to-postgres lane loads this file at `/migrate run` Step 4 (transform), when converting T-SQL procedures to PL/pgSQL and migrating the schema objects.

## Contents
1. Stored Procedure Conversion Strategy — tier classification and T-SQL → PL/pgSQL conversion patterns
2. Schema Migration Strategy — seven steps: extraction, type conversion, naming, indexes, constraints, triggers, security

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

Apply the data type mapping table (in `sqlserver-to-postgres-ref/type-and-function-maps.md`) systematically. Use `pgloader` or a custom script:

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
