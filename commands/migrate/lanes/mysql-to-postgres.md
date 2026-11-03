# Lane Knowledge: MySQL/MariaDB → PostgreSQL

Database engine migration guidance — schema, data, and application-SQL conversion.
Activates ALONGSIDE an application lane (e.g., php-to-springboot) when the source
DB is MySQL and the target is PostgreSQL. Distinct from `sqlserver-to-postgres.md`
(T-SQL has different problems: no unsigned, no backticks, different proc dialect).

## Contents
1. Detection Triggers
2. What CodeLoom Gives You
3. Type Map
4. Application SQL — Function Map (drive from `raw_sql` metadata)
5. Data Migration (NOT codegen)
6. Laravel-Specific Notes
7. Quality Gate Checklist
8. Common Pitfalls

## Detection Triggers

- CodeLoom `table` units with `metadata.dialect == "mysql"` (auto-detected from
  backticks / `ENGINE=` / `AUTO_INCREMENT` markers in the SQL dump)
- `ENGINE=InnoDB` table options, utf8mb4 charsets in DDL
- Migration brief / TDD names PostgreSQL as the target database
- Laravel apps: `config/database.php` default `mysql` connection

## What CodeLoom Gives You

| Intel | Use |
|-------|-----|
| `table` units (columns/PK/FK/indexes/engine, `dialect: mysql`) | Schema conversion ground truth — generate Flyway V1 from these, not from guesswork |
| `raw_sql` metadata on PHP units (with `mysql_functions` + `has_backticks` flags) | The application-SQL conversion checklist — every flagged snippet must be rewritten and verified |
| Eloquent `eloquent_relation` edges + FK metadata | Relation/constraint parity between engines |

## Type Map

| MySQL/MariaDB | PostgreSQL | Notes |
|---------------|------------|-------|
| `BIGINT(20) UNSIGNED AUTO_INCREMENT` | `BIGINT GENERATED ALWAYS AS IDENTITY` | PG has NO unsigned — widen or add `CHECK (col >= 0)` if the range matters |
| `INT(11)` / display widths | `INTEGER` | Display width is a MySQL-ism; drop it |
| `TINYINT(1)` | `BOOLEAN` | Laravel `$casts` boolean columns; convert 0/1 data via pgloader cast |
| `TINYINT`/`SMALLINT UNSIGNED` | `SMALLINT`/`INTEGER` | Widen one step when unsigned |
| `ENUM('a','b')` | `TEXT + CHECK (col IN ('a','b'))` or native `CREATE TYPE ... AS ENUM` | CHECK is easier to evolve; native enum is stricter |
| `DATETIME` | `TIMESTAMP` | App pins UTC → plain timestamp OK; prefer `TIMESTAMPTZ` if offsets ever appear |
| `TIMESTAMP ... ON UPDATE CURRENT_TIMESTAMP` | trigger (`BEFORE UPDATE ... SET NEW.updated_at = now()`) | PG has no ON UPDATE — but if JPA `@LastModifiedDate` owns it, skip the trigger entirely |
| `LONGTEXT`/`MEDIUMTEXT`/`TEXT` | `TEXT` | One type in PG |
| `VARCHAR(n)` | `VARCHAR(n)` | Same; PG doesn't silently truncate — overflow ERRORS (good; see pitfalls) |
| `DOUBLE`/`FLOAT` | `DOUBLE PRECISION`/`REAL` | Money columns: prefer `NUMERIC(p,s)` |
| `BLOB`/`LONGBLOB` | `BYTEA` | Files in DB → consider object storage instead (flag in manifest) |
| `JSON` | `JSONB` | JSONB indexes + operators are the PG win |
| Zero dates `'0000-00-00'` | `NULL` | PG REJECTS zero dates — pgloader `--with "zero dates as null"`; audit app code that compares against them |
| `utf8mb4` / collations | UTF8 database encoding | Per-column charsets disappear; case-insensitive compares → `citext` or `ILIKE` |

## Application SQL — Function Map (drive from `raw_sql` metadata)

| MySQL | PostgreSQL |
|-------|------------|
| `DATE_FORMAT(d, '%Y-%m')` | `TO_CHAR(d, 'YYYY-MM')` (format tokens differ!) |
| `GROUP_CONCAT(x)` / `GROUP_CONCAT(x SEPARATOR ';')` | `STRING_AGG(x::text, ',')` / `STRING_AGG(x::text, ';')` |
| `IFNULL(a, b)` | `COALESCE(a, b)` |
| `IF(cond, a, b)` | `CASE WHEN cond THEN a ELSE b END` |
| `NOW()` / `CURDATE()` | `now()` / `CURRENT_DATE` |
| `DATEDIFF(a, b)` | `(a::date - b::date)` |
| `STR_TO_DATE(s, fmt)` | `TO_DATE(s, fmt)` (token differences again) |
| `CONCAT_WS(',', a, b)` | same in PG ✓ (verify NULL semantics) |
| `LAST_INSERT_ID()` | `RETURNING id` on the INSERT |
| `RAND()` | `random()` |
| `UNIX_TIMESTAMP()` / `FROM_UNIXTIME(x)` | `EXTRACT(EPOCH FROM now())` / `TO_TIMESTAMP(x)` |
| `LIMIT 10, 20` (offset, count) | `LIMIT 20 OFFSET 10` — argument ORDER FLIPS |
| `` `backtick` `` identifiers | `"double quote"` or (better) lowercase unquoted |
| Implicit `GROUP BY` (non-aggregated columns) | PG REQUIRES every selected column grouped or aggregated — queries that "worked" in MySQL fail; fix the query, don't `ANY_VALUE` around it |

## Data Migration (NOT codegen)

INSERT data never enters CodeLoom units by design — move data with **pgloader**:

```
pgloader mysql://user:pass@host/essay_events \
         postgresql://user:pass@host/essay_events \
  --with "quote identifiers" --with "zero dates as null"
```

- pgloader handles type casts (tinyint(1)→boolean), encoding, and identity values
- **Sequence reset** after load: `SELECT setval(pg_get_serial_sequence('users','id'), (SELECT MAX(id) FROM users));` per table
- Verification: row counts per table source vs target; checksum spot-checks on text columns (encoding drift)
- Order: Flyway V1 (converted DDL) → pgloader data-only → constraint validation → app `ddl-auto=validate` boot gate

## Laravel-Specific Notes

- `database/migrations/*.php` describe schema history in MySQL terms — do NOT port
  them; the CodeLoom `table` units (actual schema) are the source of truth for
  Flyway V1. Keep Laravel migrations only as documentation.
- Year-partitioned table clones (`institute_2020..2025` pattern): decide ONE target
  shape in ARCHITECTURE.md — PG native partitioning by year column, or a single
  table + year column + index. Cloned-table-per-year is a MySQL-era workaround;
  flag as ⚠️ User choice in the Migration Manifest.
- Laravel `boolean` casts on `tinyint(1)` → entity `boolean` + pgloader cast — verify
  both sides agree.

## Quality Gate Checklist

- [ ] Every `table` unit converted: column-count parity + type mapping documented per table
- [ ] No `unsigned`, display widths, backticks, or `ENGINE=` in generated DDL
- [ ] Every `raw_sql` entry with `mysql_functions` or `has_backticks` flags rewritten + listed in the conversion log
- [ ] `LIMIT x,y` two-argument forms found and flipped
- [ ] Zero-date columns audited (DDL default + data + app comparisons)
- [ ] Sequences reset post-load; `ddl-auto=validate` boot gate green against migrated PG
- [ ] Row-count parity report per table

## Common Pitfalls

1. **Silent truncation → hard errors**: MySQL truncates over-length VARCHAR (non-strict mode); PG errors. Data that "fit" may not load — pgloader surfaces these; widen or trim deliberately.
2. **Case sensitivity**: MySQL `LIKE` is case-insensitive on default collations; PG is case-sensitive — audit every LIKE (→ `ILIKE` or `citext`).
3. **GROUP BY strictness**: MySQL's implicit any-value grouping hides bugs; PG forces correctness — expect query rewrites in ranking/aggregate reports.
4. **Identifier case folding**: unquoted identifiers fold to lowercase in PG (vs MySQL's OS-dependent table case) — generate lowercase snake_case everywhere and never quote.
5. **NULL ordering**: `ORDER BY col DESC` puts NULLs FIRST in PG (last in MySQL) — add `NULLS LAST` where ranking queries depend on it.
6. **Boolean coercion in queries**: `WHERE active = 1` fails against PG boolean — becomes `WHERE active` / `= true` (raw SQL checklist catches these).
7. **`ON DUPLICATE KEY UPDATE`** → `INSERT ... ON CONFLICT (col) DO UPDATE`.
