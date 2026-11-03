# Stored Procedures → ORM — Entity Framework Core (C# / .NET)

The storedproc lane loads this file at `/migrate run` Step 4 (transform) when the target platform is C# / Entity Framework Core.

## Contents
1. Part B: Entity Framework Core (C# / .NET) — transform table, DbContext service / OUT-param / cursor / LINQ / raw SQL / transaction patterns, ADO.NET removal, batch operations, Context7 map and quality gates for EF Core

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
