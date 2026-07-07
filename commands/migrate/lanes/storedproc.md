# Lane Knowledge: Stored Procedures → ORM

Framework-specific migration guidance for stored procedure / JDBC-heavy code to modern ORM patterns. CodeLoom is the knowledge source (SQL parser + sql_intel + ASG via MCP); all transforms happen in Claude's context against the parsed `.sql` units.

---

## Detection Triggers

- `codeloom_get_project_intel` → `file_breakdown` contains `sql`, or `source_type_inventory` reports `stored_procedure` / `sql_function` / `trigger` / `view` / `table` / `sequence` units
- `.sql` files with `CREATE PROCEDURE/FUNCTION/TRIGGER/VIEW` or application code carrying ASG `calls_sp` edges
- **Oracle PL/SQL**: `CREATE [OR REPLACE] PACKAGE [BODY]` is parsed into one `stored_procedure`/`sql_function` unit per member (qualified `PKG.PROC`); standalone `CREATE OR REPLACE PROCEDURE/FUNCTION` too. The full **schema layer** is parsed alongside procs: `CREATE TABLE` (columns/PK/FK), `CREATE OR REPLACE VIEW` (with reads-lineage), `CREATE OR REPLACE TRIGGER` (attachment + write-lineage), `CREATE SEQUENCE` (→ a `sequence` unit carrying `start_with`/`increment_by`/`cache` = `@SequenceGenerator` ground-truth), and standalone `CREATE [UNIQUE] INDEX` (folded into the owning table's `indexes`/`index_defs` = JPA `@Table(indexes=…)`). `DBMS_METADATA` / SQL-Developer **export dumps** are unwrapped automatically before parsing — all three encodings that such dumps mix in one file are decoded: `q'[...]'` CLOBs, CSV-spooled `"…"` rows (doubled `""` quotes), and `'…'` string literals (doubled `''`). Feed the raw export file as-is.
- Branch on `unit_metadata.dialect` (`tsql` | `mysql` | `postgres`/`plpgsql` | `oracle`/`plsql`): when the **engine** also changes, co-activate `mysql-to-postgres.md` or `sqlserver-to-postgres.md` alongside this lane — their function map rewrites each `raw_sql`/body literal
- Migration brief mentions "spring", "JPA", "EF Core", ".NET", "Django", "ORM"

If stored procedures are migrated as part of a PHP/Java/.NET app migration, this lane activates **alongside** the app lane (which owns app-side `calls_sp` work items).

## CodeLoom Knowledge Base Integration

CodeLoom is read-only intelligence. The SQL parser + `sql_intel` enrich every SQL unit; the ASG turns that metadata into edges. Use these as **ground truth** — do not re-derive by reading raw SQL by hand:

| Signal (metadata / ASG) | Where | What it drives |
|-------------------------|-------|----------------|
| `dialect` | unit metadata | T-SQL/MySQL/PL-SQL/PL-pgSQL type map + whether to co-activate an engine lane |
| `parameters[].direction` (`IN`/`OUTPUT`) | unit metadata | method signature; every `OUTPUT` param → return type / result DTO field (see OUT-param patterns below) |
| `reads_tables` / `writes_tables` / `deletes_tables` | sql_intel (+ proc→table ASG `type_dep {via: reads\|writes\|deletes}`) | the entity set each SP needs; pure-reader SPs → `@Transactional(readOnly=true)` (JPA) / no-tracking query (EF); writers → mutating service method |
| `sp_calls` + **SP→SP ASG `calls {via: sp_call}`** | unit metadata + ASG | the SP call graph → **migration ordering** (leaf SPs first, orchestrators last) |
| `foreign_keys` + **table→table ASG `type_dep {via: foreign_key}`** | `table` unit metadata + ASG | JPA `@ManyToOne`/`@OneToMany` / EF Core navigation properties |
| `columns` / `primary_key` | `table` unit metadata | `@Entity` field set + `@Id` strategy |
| `trigger_table` + **trigger→table ASG `type_dep {via: trigger_on}`** | unit metadata + ASG | triggers are NOT procedures — map to JPA `@EntityListeners` lifecycle callbacks / EF Core `SaveChanges` interceptors / domain events (separate work item) |
| `dynamic_sql` (`sp_executesql`/`EXEC()`/`EXECUTE IMMEDIATE`) | sql_intel | **cannot be statically transpiled** — flag for human review; map to Criteria API / conditional LINQ, never string concatenation |
| `cursors` | sql_intel | cursor → set-based rewrite (`Page<T>` / `IAsyncEnumerable<T>`); see cursor patterns below |
| `transaction` / `error_handling` | sql_intel | `@Transactional` boundary + rollback rules; `RAISERROR`/`THROW` → exception mapping |
| `cyclomatic_complexity` | sql_intel | migration risk / review-effort ranking; high-complexity SPs get extra test coverage |
| `is_deprecated` | unit metadata | drop candidates — confirm with user, do not migrate dead procedures |
| `fn_calls` + **ASG `calls {via: fn_call}`** | unit metadata + ASG | scalar/TVF invocation graph — functions become target-language helpers/services; missing-function detection depends on this |
| `commented_sp_calls` / `commented_fn_calls` | unit metadata | call sites that exist only in commented code — completeness signal (the object belongs to the codebase) but NEVER an edge or a work item by itself |
| `dynamic_sql_refs` | unit metadata | objects referenced only inside string literals (execute via `EXEC(@s)`/`sp_executesql`) — runtime-assembled calls; verify at migration time |
| `doc_comment` (`description`/`documented_tables`/`doc_date`) | unit metadata | the author's documented intent — use as ground truth for service naming/javadoc; diff `documented_tables` vs detected lineage to catch drift |
| `lock_hints` (NOLOCK counts etc.) | sql_intel | dirty-read tolerance per proc → isolation-level / `@Transactional(isolation=…)` decisions in the target |
| `error_handling.error_var_checks`/`rowcount_checks`/`return_codes` | sql_intel | legacy (pre-TRY/CATCH) error style — map @@ERROR/@@ROWCOUNT checks + RETURN codes to exceptions/result types |
| `xml_processing` (OPENXML/sp_xml_preparedocument) | sql_intel | XML-shredding input parsing → DTO/JSON binding rewrite in the target |
| **Oracle** (dialect=`oracle`): `oracle_functions` (NVL/DECODE/TO_DATE/…), `dbms_packages` (DBMS_OUTPUT/DBMS_SQL/…), `sequences` (`.NEXTVAL`), `bulk_collect`, `forall`, `rowtype_refs`, `ref_cursor`, `autonomous_transaction` | sql_intel | PL/SQL-specific rewrite targets: `NVL`→`coalesce`/Optional, `DBMS_OUTPUT`→logger, sequences→`@SequenceGenerator`/IDENTITY, `BULK COLLECT`/`FORALL`→batch fetch/`saveAll`, `%ROWTYPE`→projection DTO, `SYS_REFCURSOR`→`Stream`/`ResultSet`, autonomous txn→`REQUIRES_NEW`. Table lineage (reads/writes) is AST-accurate via the Oracle dialect and feeds the cross-layer data-access graph (`/graph/table-consumers`). |
| `codeloom_get_source_unit` | run | full SP body + all metadata above |
| `codeloom_search_codebase` | any | RAG search when an SP's call context is unclear |

### Migration Ordering from the SP Call Graph

The SP→SP edges (`calls {via: sp_call}`) are a dependency DAG. Migrate **leaf** procedures (no outgoing `sp_call`) first, then their callers, finishing with top-level orchestrators. Generate the `sp_callgraph` diagram (`codeloom` diagrams) to visualize it. A cycle in the call graph is a smell — surface it as a risk before transforming.

### Delivery Completeness (missing objects)

Before planning, run `GET /projects/{id}/graph/unresolved-references` (or ask chat: *"Are any stored procedures missing from this catalog?"* — project-wide `missing_refs` analysis). It lists procedures/functions that are **called but not defined** in the delivery (with `commented_only` and `in_dynamic_sql` flags) plus tables referenced without DDL (`has_table_ddl` gates the noise). Use it to request missing files from the code owner BEFORE migration starts — an undefined callee discovered mid-transform invalidates the MVP plan. The chat `construct_scan` analysis ("which procs use cursors / NOLOCK / dynamic SQL / OPENXML") gives per-construct inventories for effort estimation.

### Data-Lineage / Blast-Radius Gate

Before transforming a table or an SP, run the table's **blast-radius** (`/graph/blast-radius/{table_unit_id}` — incoming `type_dep` edges) to answer "if this table changes, which SPs / FKs break". The `data_lineage` diagram (proc→table reads/writes) and the `er` diagram (tables + FKs) make the data surface explicit. Parity gate at `compare`: every `reads_tables`/`writes_tables` entry must have a mapped entity, and every SP→SP edge must have a corresponding service-to-service or method call in the target.

---

## Part A: Spring Data JPA (Java)

### Core Transform Table

| Stored Proc Concept | JPA/Spring Data Equivalent | Notes |
|--------------------|---------------------------|-------|
| `CREATE PROCEDURE sp_name(IN p1, IN p2, OUT result)` | `@Repository` method + `@Transactional` service | Replace SP invocation with repository method call |
| `IN` parameter | Method parameter | Type-safe — map SQL types to Java types |
| `OUT` parameter | Return type of method | Use `Optional<T>` for nullable returns |
| `INOUT` parameter | Method parameter + return value | Model as a wrapper DTO if multiple out params |
| Cursor / ResultSet | `Page<T>` + `Pageable` parameter | Spring Data pagination; cursor semantics via `Slice<T>` |
| `BEGIN ... END` transaction block | `@Transactional` service method | Propagation defaults (`REQUIRED`) match most SP semantics |
| `CALL sp_get_orders(userId)` via JDBC | `orderRepository.findByUserId(userId)` | Named query or derived query method |
| Complex business logic in SP | `@Service` method | Move logic out of data layer; SP = data access only |
| `EXEC` / `CALL` via `JdbcTemplate.call(...)` | Direct repository method call | Remove `JdbcTemplate` wiring |
| Batch operations in SP | `saveAll()` / bulk JPQL update | Or Spring Batch for very large sets |
| Dynamic SQL in SP | `@Query` with JPQL / Criteria API | `@Query(nativeQuery=true)` for complex cases |

### SP Signature → Repository Method Pattern

```sql
-- Original stored procedure
CREATE PROCEDURE sp_get_customer_orders(
    IN p_customer_id INT,
    IN p_status VARCHAR(20),
    OUT p_total_count INT
)
```

Becomes two concerns:

```java
// Repository interface (Spring Data)
public interface OrderRepository extends JpaRepository<Order, Long> {
    // Derived query: Spring generates implementation automatically
    List<Order> findByCustomerIdAndStatus(Long customerId, String status);

    // For count: separate method
    long countByCustomerIdAndStatus(Long customerId, String status);

    // For pagination variant
    Page<Order> findByCustomerIdAndStatus(Long customerId, String status, Pageable pageable);
}

// Service class wraps repository calls
@Service
@Transactional
public class OrderService {
    private final OrderRepository orderRepository;

    public OrderService(OrderRepository orderRepository) {
        this.orderRepository = orderRepository;
    }

    public CustomerOrdersResult getCustomerOrders(Long customerId, String status) {
        List<Order> orders = orderRepository.findByCustomerIdAndStatus(customerId, status);
        long totalCount = orderRepository.countByCustomerIdAndStatus(customerId, status);
        return new CustomerOrdersResult(orders, totalCount);
    }
}
```

### Cursor → Page<T> Pattern

```sql
-- SP with cursor for large result sets
DECLARE order_cursor CURSOR FOR
    SELECT * FROM orders WHERE status = p_status;
OPEN order_cursor;
FETCH NEXT FROM order_cursor INTO ...;
```

Becomes:

```java
// Repository
Page<Order> findByStatus(String status, Pageable pageable);

// Call site
Page<Order> page = orderRepository.findByStatus("PENDING",
    PageRequest.of(0, 100, Sort.by("createdAt").descending()));
```

### Transaction Script → @Transactional Service

- Long SP with multiple UPDATE/INSERT/DELETE statements → single `@Transactional` service method
- Rollback on error: `@Transactional(rollbackFor = Exception.class)` for checked exceptions
- Read-only queries: `@Transactional(readOnly = true)` for performance

### JDBC Template Removal

```java
// Old JDBC call pattern
Map<String, Object> result = jdbcTemplate.call(
    new CallableStatementCreator() { ... },
    Collections.singletonList(SqlParameter("p_id", Types.INTEGER))
);
```

Becomes:
```java
// Direct repository call
Order order = orderRepository.findById(id).orElseThrow(() -> new EntityNotFoundException(id));
```

### Context7 Lookup Map (JPA)

When implementing, use Context7 to look up:
- `Spring Data JPA` — repository interfaces, derived query methods, `@Query`
- `JPA repositories` — `JpaRepository`, `CrudRepository`, `PagingAndSortingRepository`
- `Hibernate` — `@Entity`, `@Table`, `@Column`, `@OneToMany`, `@ManyToOne`, fetch strategies
- `Spring @Transactional` — propagation, isolation, rollback rules
- `Spring Data JPA pagination` — `Pageable`, `PageRequest`, `Page`, `Slice`

### Quality Gate Checklist (JPA)

Before approving the transform phase, verify:
- [ ] All `CALL sp_*` invocations replaced with repository/service method calls
- [ ] All `OUT` parameters captured as return types or result DTOs
- [ ] `@Transactional` applied to service methods that previously had SP transaction blocks
- [ ] Cursor result sets replaced with `Page<T>` or `List<T>` — no raw `ResultSet` usage remaining
- [ ] `JdbcTemplate.call()` and `SimpleJdbcCall` removed from business logic layer
- [ ] Entity classes defined with `@Entity`, `@Table`, and proper ID strategy
- [ ] Repository interfaces extend the appropriate Spring Data base interface
- [ ] N+1 query risk assessed — add `@EntityGraph` or `JOIN FETCH` where needed
- [ ] Batch operations use `saveAll()` or JPQL bulk update instead of row-by-row loops

---

## Part B: Entity Framework Core (C# / .NET)

### Core Transform Table

| Stored Proc Concept | EF Core Equivalent | Notes |
|--------------------|-------------------|-------|
| `CREATE PROCEDURE sp_name(@p1 INT, @p2 VARCHAR, @result INT OUTPUT)` | `DbContext` service method + LINQ query | Replace SP invocation with DbContext LINQ |
| `IN` parameter | Method parameter | Type-safe — map SQL types to C# types (`INT` → `int`, `VARCHAR` → `string`) |
| `OUT` parameter | Return tuple or DTO | `(List<Order> Orders, int TotalCount)` or dedicated result class |
| `INOUT` parameter | DTO with input + output fields | Model as a request/response record |
| Cursor / ResultSet | `IAsyncEnumerable<T>` or `IQueryable<T>` | Stream results for large sets; materialize with `ToListAsync()` |
| `BEGIN TRAN ... COMMIT` | `using var tx = await _context.Database.BeginTransactionAsync()` | Or rely on `SaveChangesAsync()` implicit transaction |
| `EXEC sp_get_orders @userId` | `await _context.Orders.Where(o => o.UserId == userId).ToListAsync()` | LINQ replaces SP data access |
| Complex business logic in SP | Service class method | Move logic out of data layer into domain services |
| `EXEC sp_name` via `SqlCommand` | Direct DbContext LINQ | Remove ADO.NET wiring |
| Complex SP (multi-join, dynamic SQL) | `_context.Database.SqlQueryRaw<T>()` or `ExecuteSqlRawAsync()` | Last resort — prefer LINQ |
| Batch operations in SP | `AddRange()` + `SaveChangesAsync()` | Or EF Core `ExecuteUpdateAsync()` / `ExecuteDeleteAsync()` (EF 7+) |
| Dynamic SQL in SP | LINQ with conditional `.Where()` chaining | Build queries dynamically with `IQueryable<T>` |
| Temp tables in SP | In-memory collections + LINQ joins | Or `FromSqlRaw()` for complex multi-step queries |

### SP Signature → DbContext Service Pattern

```sql
-- Original stored procedure
CREATE PROCEDURE sp_get_customer_orders
    @customer_id INT,
    @status VARCHAR(20),
    @total_count INT OUTPUT
AS
BEGIN
    SELECT @total_count = COUNT(*) FROM orders
        WHERE customer_id = @customer_id AND status = @status;

    SELECT * FROM orders
        WHERE customer_id = @customer_id AND status = @status
        ORDER BY created_at DESC;
END
```

Becomes two concerns:

```csharp
// Result DTO (replaces OUT parameters)
public record CustomerOrdersResult(List<Order> Orders, int TotalCount);

// Service class wraps DbContext queries
public class OrderService
{
    private readonly AppDbContext _context;

    public OrderService(AppDbContext context)
    {
        _context = context;
    }

    public async Task<CustomerOrdersResult> GetCustomerOrdersAsync(
        int customerId, string status)
    {
        var query = _context.Orders
            .Where(o => o.CustomerId == customerId && o.Status == status);

        var totalCount = await query.CountAsync();
        var orders = await query
            .OrderByDescending(o => o.CreatedAt)
            .ToListAsync();

        return new CustomerOrdersResult(orders, totalCount);
    }
}
```

### OUT Parameters → Return Tuple / DTO

```sql
-- SP with multiple OUT params
CREATE PROCEDURE sp_order_summary
    @customer_id INT,
    @order_count INT OUTPUT,
    @total_amount DECIMAL(18,2) OUTPUT,
    @last_order_date DATETIME OUTPUT
```

Becomes:

```csharp
// Option A: return tuple (for simple cases)
public async Task<(int OrderCount, decimal TotalAmount, DateTime? LastOrderDate)>
    GetOrderSummaryAsync(int customerId)
{
    var orders = _context.Orders.Where(o => o.CustomerId == customerId);

    return (
        OrderCount: await orders.CountAsync(),
        TotalAmount: await orders.SumAsync(o => o.Amount),
        LastOrderDate: await orders.MaxAsync(o => (DateTime?)o.OrderDate)
    );
}

// Option B: dedicated DTO (for complex results)
public record OrderSummary(int OrderCount, decimal TotalAmount, DateTime? LastOrderDate);

public async Task<OrderSummary> GetOrderSummaryAsync(int customerId)
{
    var query = _context.Orders.Where(o => o.CustomerId == customerId);

    return new OrderSummary(
        await query.CountAsync(),
        await query.SumAsync(o => o.Amount),
        await query.MaxAsync(o => (DateTime?)o.OrderDate)
    );
}
```

### Cursor → IAsyncEnumerable<T> Pattern

```sql
-- SP with cursor for large result sets
DECLARE order_cursor CURSOR FOR
    SELECT * FROM orders WHERE status = @status;
OPEN order_cursor;
FETCH NEXT FROM order_cursor INTO ...;
```

Becomes:

```csharp
// Streaming for large result sets (no full materialization)
public async IAsyncEnumerable<Order> StreamOrdersByStatusAsync(string status)
{
    await foreach (var order in _context.Orders
        .Where(o => o.Status == status)
        .OrderByDescending(o => o.CreatedAt)
        .AsAsyncEnumerable())
    {
        yield return order;
    }
}

// Paginated for API endpoints
public async Task<(List<Order> Items, int TotalCount)> GetOrdersPagedAsync(
    string status, int page, int pageSize)
{
    var query = _context.Orders.Where(o => o.Status == status);

    var totalCount = await query.CountAsync();
    var items = await query
        .OrderByDescending(o => o.CreatedAt)
        .Skip(page * pageSize)
        .Take(pageSize)
        .ToListAsync();

    return (items, totalCount);
}
```

### EXEC sp → LINQ Query

```sql
-- Old: call via ADO.NET
EXEC sp_get_active_users @department = 'Engineering', @min_level = 3
```

Old C# call site:
```csharp
// ADO.NET call pattern (to be removed)
using var cmd = new SqlCommand("sp_get_active_users", connection);
cmd.CommandType = CommandType.StoredProcedure;
cmd.Parameters.AddWithValue("@department", department);
cmd.Parameters.AddWithValue("@min_level", minLevel);
using var reader = await cmd.ExecuteReaderAsync();
```

Becomes:
```csharp
// Direct EF Core LINQ
var users = await _context.Users
    .Where(u => u.Department == department && u.Level >= minLevel && u.IsActive)
    .OrderBy(u => u.LastName)
    .ToListAsync();
```

### Complex SP → Raw SQL (Last Resort)

For SPs with complex multi-step logic that cannot be cleanly expressed in LINQ:

```csharp
// Option A: SqlQueryRaw for queries returning entities (EF 8+)
var results = await _context.Database
    .SqlQueryRaw<OrderReportDto>(
        "SELECT o.OrderId, c.Name, SUM(li.Amount) AS Total " +
        "FROM Orders o JOIN Customers c ON o.CustomerId = c.Id " +
        "JOIN LineItems li ON li.OrderId = o.OrderId " +
        "WHERE o.Status = {0} GROUP BY o.OrderId, c.Name",
        status)
    .ToListAsync();

// Option B: ExecuteSqlRawAsync for non-query operations
var affected = await _context.Database.ExecuteSqlRawAsync(
    "UPDATE Orders SET Status = {0} WHERE CustomerId = {1} AND Status = {2}",
    newStatus, customerId, oldStatus);

// Option C: FromSqlRaw for entity-mapped queries
var orders = await _context.Orders
    .FromSqlRaw(
        "SELECT * FROM Orders WHERE CustomerId = {0} AND Status = {1}",
        customerId, status)
    .Include(o => o.LineItems)  // Can chain LINQ after FromSqlRaw
    .OrderByDescending(o => o.CreatedAt)
    .ToListAsync();
```

### Transaction Script → EF Core Transaction

```csharp
// Implicit transaction (SaveChangesAsync wraps in a transaction)
public async Task TransferOrderAsync(int orderId, int newCustomerId)
{
    var order = await _context.Orders.FindAsync(orderId)
        ?? throw new EntityNotFoundException(orderId);

    order.CustomerId = newCustomerId;
    order.TransferredAt = DateTime.UtcNow;

    _context.AuditLogs.Add(new AuditLog
    {
        Action = "OrderTransfer",
        EntityId = orderId,
        Timestamp = DateTime.UtcNow,
    });

    await _context.SaveChangesAsync(); // Single transaction
}

// Explicit transaction (for multi-SaveChanges or mixed operations)
public async Task ComplexOperationAsync(int orderId)
{
    await using var transaction = await _context.Database.BeginTransactionAsync();
    try
    {
        // Step 1
        var order = await _context.Orders.FindAsync(orderId);
        order!.Status = "Processing";
        await _context.SaveChangesAsync();

        // Step 2 (might fail independently)
        await _context.Database.ExecuteSqlRawAsync(
            "INSERT INTO order_history SELECT * FROM orders WHERE order_id = {0}",
            orderId);

        await transaction.CommitAsync();
    }
    catch
    {
        await transaction.RollbackAsync();
        throw;
    }
}
```

### ADO.NET / SqlCommand Removal

```csharp
// Old ADO.NET call pattern
using var connection = new SqlConnection(connectionString);
await connection.OpenAsync();
using var cmd = new SqlCommand("sp_update_inventory", connection);
cmd.CommandType = CommandType.StoredProcedure;
cmd.Parameters.AddWithValue("@productId", productId);
cmd.Parameters.AddWithValue("@quantity", quantity);
await cmd.ExecuteNonQueryAsync();
```

Becomes:
```csharp
// EF Core — tracked entity update
var product = await _context.Products.FindAsync(productId)
    ?? throw new EntityNotFoundException(productId);

product.Quantity = quantity;
product.LastUpdated = DateTime.UtcNow;
await _context.SaveChangesAsync();
```

### Batch Operations

```csharp
// Bulk insert (replaces SP with INSERT loop)
var newOrders = items.Select(i => new Order
{
    CustomerId = customerId,
    ProductId = i.ProductId,
    Quantity = i.Quantity,
    CreatedAt = DateTime.UtcNow,
});
await _context.Orders.AddRangeAsync(newOrders);
await _context.SaveChangesAsync();

// Bulk update without loading entities (EF 7+)
await _context.Orders
    .Where(o => o.Status == "Pending" && o.CreatedAt < cutoffDate)
    .ExecuteUpdateAsync(s => s
        .SetProperty(o => o.Status, "Expired")
        .SetProperty(o => o.UpdatedAt, DateTime.UtcNow));

// Bulk delete without loading entities (EF 7+)
await _context.Orders
    .Where(o => o.Status == "Cancelled" && o.CreatedAt < archiveDate)
    .ExecuteDeleteAsync();
```

### Context7 Lookup Map (EF Core)

When implementing, use Context7 to look up:
- `Entity Framework Core` — DbContext, DbSet, LINQ queries, migrations
- `EF Core querying` — `Where`, `Include`, `ThenInclude`, `Select`, projections
- `EF Core raw SQL` — `FromSqlRaw`, `SqlQueryRaw`, `ExecuteSqlRawAsync`
- `EF Core transactions` — `BeginTransactionAsync`, `SaveChangesAsync` behavior
- `EF Core bulk operations` — `ExecuteUpdateAsync`, `ExecuteDeleteAsync` (EF 7+)
- `EF Core configuration` — `OnModelCreating`, Fluent API, data annotations
- `IAsyncEnumerable` — streaming query results without full materialization

### Quality Gate Checklist (EF Core)

Before approving the transform phase, verify:
- [ ] All `EXEC sp_*` / `SqlCommand` invocations replaced with DbContext LINQ or service methods
- [ ] All `OUT` parameters captured as return tuples, records, or result DTOs
- [ ] Transaction scope matches original SP — `SaveChangesAsync()` or explicit `BeginTransactionAsync()`
- [ ] Cursor result sets replaced with `IAsyncEnumerable<T>`, `ToListAsync()`, or paginated queries
- [ ] `SqlCommand` / `SqlDataReader` / `SqlDataAdapter` removed from business logic
- [ ] Entity classes defined with proper navigation properties and key configuration
- [ ] DbContext registered in DI with correct lifetime (`AddDbContext<T>` → scoped)
- [ ] N+1 query risk assessed — add `.Include()` / `.ThenInclude()` where needed
- [ ] Batch operations use `AddRange` / `ExecuteUpdateAsync` / `ExecuteDeleteAsync` instead of loops
- [ ] `FromSqlRaw` / `ExecuteSqlRawAsync` use parameterized queries (no string interpolation with `$""`)

---

## Common Pitfalls (Both Platforms)

1. **SP output parameters with multiple return sets**: JDBC cursors / ADO.NET readers can return multiple result sets; JPA / EF Core cannot natively. Use separate repository/DbContext methods or a projection DTO.
2. **Dynamic SQL in SPs**: Replace with Criteria API (JPA) or conditional LINQ `.Where()` chains (EF Core) — never build JPQL/SQL via string concatenation (SQL injection risk).
3. **SP-level caching**: Some SPs cache results in temp tables. Replace with Spring Cache (`@Cacheable`) or `IMemoryCache` / `IDistributedCache` in .NET.
4. **Cross-schema SP calls**: If SP accesses multiple schemas, map each to a separate `@DataSource` (JPA) or separate `DbContext` (EF Core) configuration.
5. **SP error codes**: SP `RETURN` codes and `RAISERROR` / `THROW` → Java exceptions + `@ExceptionHandler` (Spring) or C# exceptions + `IExceptionHandler` middleware (.NET).
