# Lane Knowledge: COBOL → Enterprise PL/I (z/OS)

## Contents
1. Knowledge Base Integration — query the PL/I manual project before relying on general knowledge
2. Lane Detection — triggers and confidence
3. Idiomatic PL/I Optimization Rules (Mandatory) — eight rules every generated program must follow
4. Common Pitfalls — mistakes that recur in this migration
5. Quality Gates — blocking and advisory gates
6. Per-MVP Guidance — MVP order, KB lookup, generate steps, idiom check

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/cobol-to-pli-ref/transform-tables.md` — the Core Transform Table, data type / structure / REDEFINES / 88-level / file I/O mappings, program and include templates, PERFORM, naming, calls, COMP-3, OCCURS and SUBSTR mappings

## Knowledge Base Integration

Query the "PL1 Manual" knowledge project for authoritative PL/I syntax:
- `PL/I DECLARE structure level` — data declarations, attributes
- `PL/I FIXED DECIMAL precision` — numeric precision rules
- `PL/I RECORD file ENVIRONMENT` — file I/O patterns
- `PL/I ON condition ENDFILE` — error/exception handling
- `PL/I UNION DEFINED` — overlay/redefine patterns
- `PL/I built-in functions` — STRING, SUBSTR, INDEX, LENGTH, etc.

**Priority**: Knowledge base content overrides LLM general knowledge.

## Lane Detection

| Trigger | Confidence |
|---------|-----------|
| Source: `cobol` files, Target brief mentions `PL/I` or `PL1` | 1.0 |
| Source: `cobol` files, Target brief mentions `mainframe` + `PL` | 0.8 |
| Source: `.cbl/.cob/.cpy` files only | 0.5 (needs target confirmation) |

## Idiomatic PL/I Optimization Rules (Mandatory)

Mechanical COBOL→PL/I translation produces valid but non-idiomatic code. These rules
transform COBOL patterns into native Enterprise PL/I. Apply ALL of them — they are not optional.

### Rule 1: STRING() replaces BASED(ADDR()) overlays

**Anti-pattern**: Declaring `DCL X_STR CHAR(n) BASED(ADDR(X))` to view a structure as a string.
**Idiomatic PL/I**: Use the `STRING()` built-in function inline.
```pli
/* BAD: */
DCL OUTFILE_STATUS_STR CHAR(2) BASED(ADDR(OUTFILE_STATUS));
IF OUTFILE_STATUS_STR ^= '00' THEN ...

/* GOOD: */
IF STRING(OUTFILE_STATUS) ^= '00' THEN ...
```

### Rule 2: ON UNDEFINEDFILE + multi-file OPEN replaces per-file OPEN procedures

**Anti-pattern**: One internal procedure per file, each checking status after OPEN.
**Idiomatic PL/I**: Single OPEN statement with multiple files + ON UNDEFINEDFILE handler.
```pli
ON UNDEFINEDFILE(*) BEGIN;
   PUT SKIP LIST('CANNOT OPEN FILE: ' || ONFILE());
   CALL ABEND_PROGRAM;
END;
OPEN FILE(ACCTFILE) INPUT,
     FILE(OUTFILE) OUTPUT,
     FILE(ARRYFILE) OUTPUT;
```

### Rule 3: ON KEY/ON ERROR replaces FILE STATUS checking

**Anti-pattern**: COBOL-style status field checking after every I/O operation.
**Idiomatic PL/I**: Establish ON-units once, use ONCODE()/ONFILE() in handlers.
```pli
ON ERROR BEGIN;
   PUT SKIP LIST('I/O ERROR ON ' || ONFILE() || ' ONCODE=' || ONCODE());
   CALL ABEND_PROGRAM;
END;
ON KEY(ACCTFILE) BEGIN;
   PUT SKIP LIST('KEY ERROR ON ACCTFILE, ONCODE=' || ONCODE());
   CALL ABEND_PROGRAM;
END;
```
Eliminates all per-I/O status checking blocks and the DISPLAY-IO-STATUS utility.

### Rule 4: SELECT/WHEN/OTHERWISE replaces IF/ELSE IF chains

**Anti-pattern**: Cascading IF/ELSE IF on the same variable.
**Idiomatic PL/I**: SELECT statement for multi-way branching.
```pli
SELECT(DATE_TYPE);
   WHEN('1') DO; /* YYYYMMDD */ END;
   WHEN('2') DO; /* YYYY-MM-DD */ END;
   OTHERWISE DO; ERROR_MSG = 'INVALID TYPE'; RETURN; END;
END;
```

### Rule 5: CEE3ABD for z/OS abend (not PLIRETC+STOP)

**Anti-pattern**: `CALL PLIRETC(999); STOP;` — sets return code but no abend dump.
**Idiomatic z/OS PL/I**: Call CEE3ABD directly — produces real U-code abend with dump.
```pli
DCL CEE3ABD ENTRY(FIXED BIN(31), FIXED BIN(31)) OPTIONS(ASM);
CALL CEE3ABD(999, 0);  /* abend code, timing (0=immediate) */
```

### Rule 6: PL/I date/time built-ins replace manual string parsing

**Anti-pattern**: Manual SUBSTR extraction of YYYY/MM/DD components for date reformatting.
**Idiomatic PL/I**: Use Enterprise PL/I date built-ins when applicable:
- `DATETIME(pattern)` — current date/time in given format
- `DAYS(date, pattern)` — date string → Lilian day number
- `DAYSTODATE(days, pattern)` — Lilian day number → date string
- `VALIDDATE(date, pattern)` — validate date string

For simple YYYYMMDD ↔ YYYY-MM-DD format-only conversion (no arithmetic), SUBSTR is acceptable
but keep the procedure minimal — operate directly on global structures rather than redeclaring them
as parameters.

### Rule 7: Eliminate redundant status structures

**Anti-pattern**: Declaring `xx_STATUS` structures for every file + BASED overlays + IO_STATUS + IO_STATUS_04 + TWO_BYTES — all for formatting COBOL file status.
**Idiomatic PL/I**: With ON-unit error handling (Rule 3), none of these are needed. ONCODE() provides the numeric error code directly.

### Rule 8: Consolidate duplicate write-check patterns

**Anti-pattern**: N identical procedures that write a record and check status.
**Idiomatic PL/I**: With ON ERROR established (Rule 3), write procedures become one-liners.
If status checking is still desired, use a single parameterized helper or inline the writes.

## Common Pitfalls

1. **Semicolons**: Every PL/I statement ends with `;`. COBOL uses `.` (period). Most common syntax error in migration.

2. **Assignment direction**: COBOL `MOVE src TO tgt` → PL/I `tgt = src;` (reversed order).

3. **String comparison**: COBOL compares with trailing blank padding. PL/I CHAR comparisons also pad shorter operand with blanks — behavior is equivalent.

4. **Numeric precision**: COBOL `PIC S9(10)V99` is 12 digits. PL/I `FIXED DEC(12,2)` — must include both integer and decimal positions in precision.

5. **No FILLER keyword**: PL/I requires every field to have a name. Generate unique names: `FILLER_01`, `FILLER_02`, etc.

6. **88-levels don't exist**: Must be converted to named constants + IF expressions. Never drop them silently.

7. **PERFORM THRU**: PL/I has no equivalent of executing a range of paragraphs. Must merge all paragraphs in the THRU range into a single internal procedure.

8. **ON ENDFILE fires once**: The ON ENDFILE condition is raised on the READ that hits EOF. The ON-unit sets a flag; the next iteration of the loop checks it. This matches COBOL AT END behavior.

9. **File ENVIRONMENT is required**: PL/I needs explicit ENVIRONMENT clause (VSAM, CONSECUTIVE, V RECSIZE). COBOL infers from JCL/SELECT.

10. **COMP-3 is default**: PL/I FIXED DEC is already packed. Don't add extra PACKED attributes.

11. **No SECTION concept**: COBOL sections (INPUT-OUTPUT, FILE, WORKING-STORAGE) don't exist in PL/I. All declarations are in the procedure scope.

12. **Condition prefix**: PL/I conditions like SIZE, CONVERSION can be enabled/disabled with `(SIZE): x = a * b;`. May need `(SIZE)` prefix for arithmetic that could overflow.

## Quality Gates

| Gate | Criterion | Blocking |
|------|-----------|----------|
| COMPILE | PL/I compiles clean with Enterprise PL/I compiler options | Yes |
| DATA_PARITY | All COBOL data items have PL/I equivalents with matching precision | Yes |
| FILE_PARITY | All COBOL files have PL/I DCL with correct ENVIRONMENT | Yes |
| LOGIC_PARITY | All COBOL paragraphs converted to PL/I procedures | Yes |
| COPYBOOK_PARITY | All COPY statements → %INCLUDE with converted member | Yes |
| NAME_CONVENTION | All hyphens converted to underscores, FILLERs named | Advisory |
| 88_LEVEL_COVERAGE | All 88-levels converted to named constants | Advisory |
| EXTERNAL_CALLS | All CALL targets have ENTRY DCL or are reimplemented | Yes |

## Per-MVP Guidance

**MVP 0 (Foundation)**: Convert copybooks → %INCLUDE members. These are shared across programs. Validate structure sizes match COBOL record lengths.

**MVP 1+ (Programs)**: Convert one program at a time. For each:

### Step 0 — Dynamic KB Lookup (before generating code)

If a PL/I knowledge notebook is available (`codeloom_search_knowledge`), query it for
constructs detected in the COBOL source. Match constructs → queries:

| COBOL construct detected | KB query |
|--------------------------|----------|
| File I/O (READ/WRITE/OPEN/CLOSE) | `ON UNDEFINEDFILE ON KEY ON ERROR ONCODE ONFILE` |
| Date manipulation (CODATECN, date fields) | `DATETIME DAYS DAYSTODATE VALIDDATE date pattern` |
| REDEFINES | `UNION DEFINED overlay structure` |
| CALL 'CEE3ABD' / abend | `CEE3ABD PLIDUMP abend PLIRETC LE callable` |
| EVALUATE / complex branching | `SELECT WHEN OTHERWISE statement` |
| String manipulation | `SUBSTR VERIFY INDEX TRANSLATE STRING built-in` |
| INSPECT / TALLY | `VERIFY TRANSLATE TALLY string scanning` |
| OCCURS DEPENDING ON | `REFER adjustable extent array` |
| COMP / BINARY fields | `FIXED BIN precision binary` |
| Reference modification | `SUBSTR pseudovariable assignment` |

Use KB results to inform idiomatic PL/I generation. KB content overrides LLM general knowledge.

### Steps 1–6 — Generate

1. Read COBOL source + resolve all COPY references
2. Convert data structures (FILE SECTION, WORKING-STORAGE)
3. Convert PROCEDURE DIVISION (paragraphs → internal procs)
4. Replace file I/O patterns — apply **Idiomatic Optimization Rules 1–8**
5. Handle external calls
6. Validate: compile check, record length parity, logic trace

### Step 7 — Idiom Check (after generation, before completion)

Review generated PL/I against all 8 Idiomatic Optimization Rules. If any anti-pattern
is present, fix it before marking the MVP complete. This is a blocking quality gate.
