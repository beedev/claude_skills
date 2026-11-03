# Lane Knowledge: Stored Procedures → ORM

## Contents
1. Detection Triggers — signals that activate this lane and when to co-activate an engine lane
2. CodeLoom Knowledge Base Integration — the metadata and ASG signals to treat as ground truth, migration ordering, completeness and blast-radius gates
3. Common Pitfalls (Both Platforms) — mistakes that recur on either target

**Load at run (transform step), by target platform:**
- Java / Spring Data JPA → `~/.claude/commands/migrate/lanes/storedproc-ref/jpa.md` — Part A: transform table, patterns, Context7 map and quality gate checklist for JPA
- C# / Entity Framework Core → `~/.claude/commands/migrate/lanes/storedproc-ref/efcore.md` — Part B: transform table, patterns, Context7 map and quality gate checklist for EF Core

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
| `parameters[].direction` (`IN`/`OUTPUT`) | unit metadata | method signature; every `OUTPUT` param → return type / result DTO field (see OUT-param patterns (in `storedproc-ref/efcore.md`)) |
| `reads_tables` / `writes_tables` / `deletes_tables` | sql_intel (+ proc→table ASG `type_dep {via: reads\|writes\|deletes}`) | the entity set each SP needs; pure-reader SPs → `@Transactional(readOnly=true)` (JPA) / no-tracking query (EF); writers → mutating service method |
| `sp_calls` + **SP→SP ASG `calls {via: sp_call}`** | unit metadata + ASG | the SP call graph → **migration ordering** (leaf SPs first, orchestrators last) |
| `foreign_keys` + **table→table ASG `type_dep {via: foreign_key}`** | `table` unit metadata + ASG | JPA `@ManyToOne`/`@OneToMany` / EF Core navigation properties |
| `columns` / `primary_key` | `table` unit metadata | `@Entity` field set + `@Id` strategy |
| `trigger_table` + **trigger→table ASG `type_dep {via: trigger_on}`** | unit metadata + ASG | triggers are NOT procedures — map to JPA `@EntityListeners` lifecycle callbacks / EF Core `SaveChanges` interceptors / domain events (separate work item) |
| `dynamic_sql` (`sp_executesql`/`EXEC()`/`EXECUTE IMMEDIATE`) | sql_intel | **cannot be statically transpiled** — flag for human review; map to Criteria API / conditional LINQ, never string concatenation |
| `cursors` | sql_intel | cursor → set-based rewrite (`Page<T>` / `IAsyncEnumerable<T>`); see cursor patterns (in `storedproc-ref/jpa.md` and `storedproc-ref/efcore.md`) |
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

## Common Pitfalls (Both Platforms)

1. **SP output parameters with multiple return sets**: JDBC cursors / ADO.NET readers can return multiple result sets; JPA / EF Core cannot natively. Use separate repository/DbContext methods or a projection DTO.
2. **Dynamic SQL in SPs**: Replace with Criteria API (JPA) or conditional LINQ `.Where()` chains (EF Core) — never build JPQL/SQL via string concatenation (SQL injection risk).
3. **SP-level caching**: Some SPs cache results in temp tables. Replace with Spring Cache (`@Cacheable`) or `IMemoryCache` / `IDistributedCache` in .NET.
4. **Cross-schema SP calls**: If SP accesses multiple schemas, map each to a separate `@DataSource` (JPA) or separate `DbContext` (EF Core) configuration.
5. **SP error codes**: SP `RETURN` codes and `RAISERROR` / `THROW` → Java exceptions + `@ExceptionHandler` (Spring) or C# exceptions + `IExceptionHandler` middleware (.NET).
