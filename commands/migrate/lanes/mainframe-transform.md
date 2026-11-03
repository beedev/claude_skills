# Lane: Mainframe Transform Rules

Loaded during `/migrate run` when mainframe (COBOL/PL1/JCL/CICS) is detected.
Use alongside @lanes/mainframe.md (core transform tables).

## Contents
1. Program Classification
2. COMPUTE Precision (NON-NEGOTIABLE for financial calculations)
3. Complexity Audit (MANDATORY before generating)
4. Paragraph Mapping Table (Complex Programs)
5. Validation Routine Migration
6. CICS State Machine -> REST Mapping
7. Optimistic Concurrency
8. Cycle Counter Semantics
9. Iteration Model Parity

---

## Program Classification

Before transforming any program, classify it:

| Category | Indicators | Transform To |
|----------|-----------|-------------|
| Batch file processor | FILE SECTION, OPEN/READ/WRITE/CLOSE, no EXEC CICS | Service class with streaming I/O |
| CICS online (simple) | EXEC CICS SEND/RECEIVE MAP, < 15 paragraphs | Controller + single service method |
| CICS online (complex) | > 25 paragraphs, EDIT-*/VALIDATE-* routines, state flags, READ UPDATE/REWRITE | Controller + Service + Validator + React page |
| CICS online (CRUD set) | Multiple programs sharing a BMS mapset (list/add/update/delete) | Controller (multi-endpoint) + Service + Validator |
| Utility subprogram | CALLED by others, no CICS, no FILE SECTION | Utility class / static methods |

## COMPUTE Precision (NON-NEGOTIABLE for financial calculations)

For ANY COBOL `COMPUTE` statement with `ROUNDED`:
1. **Copy the EXACT formula** into a comment above the Java line
2. **Preserve the divisor literally** — `/1200` stays `/1200`, NOT `/365` or `/12`
3. Use `BigDecimal` with `RoundingMode.HALF_UP` (matches COBOL `ROUNDED`)
4. Use `.setScale(2, ...)` for PIC V99, `.setScale(4, ...)` for PIC V9999
5. **Never interpret** "daily" vs "monthly" — copy the math as-is from source
6. For intermediate results, preserve the COBOL working-storage precision

**Example**:
```cobol
COMPUTE WS-MONTHLY-INT = (TRAN-CAT-BAL * DIS-INT-RATE) / 1200
```
```java
// COBOL: COMPUTE WS-MONTHLY-INT = (TRAN-CAT-BAL * DIS-INT-RATE) / 1200
BigDecimal monthlyInterest = balance.multiply(rate)
    .divide(BigDecimal.valueOf(1200), 2, RoundingMode.HALF_UP);
```

---

## Complexity Audit (MANDATORY before generating)

For each source file, compute from units pulled via `codeloom_get_source_unit`:
- `paragraph_count` — number of paragraphs/sections
- `total_lines` — source lines (excluding comments)
- `validation_count` — count of EDIT-*, VALIDATE-*, CHECK-* paragraphs
- `cics_commands` — count of EXEC CICS commands
- `state_flags` — count of 88-level conditions or WS-* state-tracking flags

**Complexity bands**:
- **Simple** (< 200 lines, < 10 paragraphs, 0 validators): 1:1 mapping OK
- **Medium** (200-1000 lines, 10-25 paragraphs, 0-3 validators): needs Service + possibly Validator
- **Complex** (> 1000 lines, > 25 paragraphs, > 3 validators or state machine): REQUIRES paragraph mapping table in SPEC.md before generating

**Line ratio check**: `target_lines / source_lines` should be 0.3-1.5.
Below 0.15 = almost certainly incomplete. STOP and re-examine.

## Paragraph Mapping Table (Complex Programs)

For any Complex program, write a paragraph mapping table into SPEC.md BEFORE generating code. Every source paragraph must appear. Format:

```
| Source Paragraph | Target Method | Target Class | Notes |
|-----------------|--------------|-------------|-------|
```

If a paragraph maps to "intentional deviation" (e.g., BMS screen setup not needed in REST), document WHY. No paragraph may be silently dropped.

## Validation Routine Migration

COBOL EDIT-* paragraphs are **critical business logic**, not optional UI chrome.

**Rules**:
1. Count validation paragraphs. If count > 3, create a dedicated Validator class.
2. Each EDIT-* paragraph = one validation method (or annotation) in target.
3. NEVER collapse N validators into "a few null checks."
4. Preserve error messages — COBOL sets specific WS-ERROR-MSG per failure. Target returns field-level errors.

**Pattern mappings**:

| COBOL Pattern | Target Equivalent |
|--------------|-------------------|
| `IF field = SPACES OR LOW-VALUES` | `@NotBlank` or `.isBlank()` |
| `IF NOT field IS NUMERIC` | `@Pattern("\\d+")` or try-parse |
| `FUNCTION TEST-NUMVAL-C(field)` | BigDecimal parse with try-catch |
| `IF field NOT = 'Y' AND NOT = 'N'` | `@Pattern("[YN]")` |
| `INSPECT CONVERTING alpha TO SPACES` then all-spaces | `@Pattern("[a-zA-Z ]+")` |
| 88-level lookup table | Enum or Set.contains() |
| Cross-field validation | Custom `@Constraint` or service method |
| `CALL 'CSUTLDTC'` (date validation) | `LocalDate.parse()` with try-catch |
| FICO range 88-level (300-850) | `@Min(300) @Max(850)` |
| SSN part-1 not in {000, 666, 900-999} | Custom validator method |
| US phone (area + prefix + line) | Custom validator with per-part checks |

## CICS State Machine -> REST Mapping

CICS pseudo-conversational programs maintain state via COMMAREA flags between SEND MAP / RETURN TRANSID cycles.

| CICS State Pattern | REST Equivalent |
|-------------------|----------------|
| First entry (EIBCALEN = 0) | GET endpoint — empty form / initial data |
| Re-entry with data (RECEIVE MAP) | POST/PUT — receive + validate + process |
| DETAILS-NOT-FETCHED | GET /resource/{id} — fetch and display |
| CHANGES-OK-NOT-CONFIRMED | Document as deviation, or `?confirm=true` |
| CHANGES-OKAYED-AND-DONE | 200 OK after successful PUT |
| XCTL to another program | React Router navigation |
| PF3 = exit | navigate back / logout |
| PF5 = confirm | Fold into PUT, or two-step with preview |
| PF7/PF8 = page | `?page=N` query parameter |
| PF12 = cancel | Re-fetch original |
| EIBAID EVALUATE branches | React event handlers |

Document EVERY EIBAID branch from the source. Each maps to a target action or explicit deviation.

## Optimistic Concurrency

Programs with READ UPDATE -> check for concurrent changes -> REWRITE MUST preserve this:
- **Java/JPA**: `@Version` column on entity
- **Python/SQLAlchemy**: `version_id_col` or explicit `WHERE version = ?`
- CHECK-CHANGE-IN-REC paragraph = optimistic concurrency -> map to `@Version`
- SYNCPOINT ROLLBACK on failure -> `@Transactional` with rollback

## Cycle Counter Semantics

- End-of-cycle (interest/fee calc): counters RESET TO ZERO. Source: `MOVE 0 TO cycle-counter`.
- During cycle (transaction posting): `ADD amount TO cycle-counter`. No abs() — negative amounts added directly.
- NEVER use `.abs()` unless the source explicitly computes `ABS(amount)`.

## Iteration Model Parity

Some programs iterate a different file than expected:
- Interest calculators may iterate TCATBAL (per-category per-account), not the account file directly.
- Migrating as "iterate accounts, compute single value" LOSES per-category granularity.
- **Rule**: Read source OPEN/READ/CLOSE sequence. The file being iterated defines the loop structure.
