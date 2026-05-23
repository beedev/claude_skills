# Lane Knowledge: COBOL → Enterprise PL/I (z/OS)

Mainframe-to-mainframe migration guidance for COBOL programs and copybooks
to Enterprise PL/I for z/OS. Target: z/OS, LE runtime, VSAM/QSAM files.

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

## Core Transform Table

| COBOL Concept | PL/I Equivalent | Notes |
|---------------|----------------|-------|
| IDENTIFICATION DIVISION | `PROC OPTIONS(MAIN)` header comment | Program metadata → comment block |
| PROGRAM-ID. NAME | `NAME: PROC OPTIONS(MAIN);` | Becomes procedure name |
| ENVIRONMENT DIVISION | `DCL` file declarations + `ENVIRONMENT` | File attributes on DCL |
| DATA DIVISION | `DCL` statements | All in one scope, no division separation |
| FILE SECTION / FD | `DCL filename FILE ...` | File + record declarations |
| WORKING-STORAGE SECTION | `DCL` variables (AUTOMATIC/STATIC) | Default is AUTOMATIC |
| LINKAGE SECTION | Procedure parameters | `PROC(parm1, parm2)` |
| COPY copybook | `%INCLUDE member;` | Resolved via SYSLIB DD |
| PROCEDURE DIVISION | Executable statements after DCLs | No division marker needed |
| PERFORM paragraph | `CALL paragraph_name;` (internal proc) | Or inline as `BEGIN; ... END;` |
| PERFORM THRU | Single internal procedure | Merge paragraph range into one proc |
| PERFORM VARYING | `DO var = start TO end BY step;` | PL/I DO loop |
| PERFORM UNTIL | `DO WHILE(condition);` | Negate the UNTIL condition |
| IF / ELSE | `IF ... THEN ... ELSE ...` | Nearly identical syntax |
| EVALUATE / WHEN | `SELECT (expr); WHEN(...) ...; END;` | SELECT statement |
| GO TO | `GO TO label;` | PL/I supports GO TO (but minimize use) |
| MOVE src TO tgt | `tgt = src;` | Assignment |
| MOVE SPACES TO x | `x = '';` | PL/I pads CHAR with blanks |
| MOVE ZEROS TO x | `x = 0;` | Or `x = '0';` for CHAR fields |
| COMPUTE x = expr | `x = expr;` | Direct assignment |
| ADD a TO b | `b = b + a;` | Arithmetic assignment |
| STRING ... INTO | `result = a \|\| b \|\| c;` | Concatenation operator |
| UNSTRING ... INTO | `SUBSTR` + scanning logic | No direct equiv — use SUBSTR/INDEX |
| INSPECT TALLYING | `TALLY(string, char)` or loop | Use VERIFY/INDEX built-ins |
| INSPECT REPLACING | `TRANSLATE(string, to, from)` | Built-in function |
| DISPLAY text | `PUT SKIP LIST(text);` | SYSPRINT output |
| ACCEPT variable | `GET LIST(variable);` | SYSIN input |
| STOP RUN | `STOP;` | Terminates run unit |
| GOBACK | `RETURN;` | Returns to caller |
| CALL 'prog' USING args | `CALL prog(args);` | ENTRY DCL needed for external |
| CALL 'CEE3ABD' | `DCL CEE3ABD ENTRY(...) OPTIONS(ASM); CALL CEE3ABD(code,0);` | PL/I calls CEE3ABD directly |
| RETURN-CODE | `CALL PLIRETC(code);` | Set return code via LE |
| EXIT | (end of internal procedure) | No equivalent needed |

## Data Type Mapping

### Numeric Types

| COBOL PIC | PL/I DCL | Precision Notes |
|-----------|----------|-----------------|
| `PIC 9(n)` | `FIXED DEC(n)` | Unsigned integer |
| `PIC S9(n)` | `FIXED DEC(n)` | Signed integer (PL/I default is signed) |
| `PIC S9(n)V9(m)` | `FIXED DEC(n+m, m)` | Packed decimal with scale |
| `PIC S9(n)V99` | `FIXED DEC(n+2, 2)` | Common: dollar amounts |
| `PIC S9(n) COMP` | `FIXED BIN(p)` | p=15 for n<=4, p=31 for n<=9, p=63 for n<=18 |
| `PIC S9(n) COMP-3` | `FIXED DEC(n)` | PL/I FIXED DEC is natively packed |
| `PIC S9(n) COMP-5` | `FIXED BIN(p)` | Native binary (same as COMP) |
| `PIC 9(n)V9(m) COMP-3` | `FIXED DEC(n+m, m)` | Packed decimal |
| `PIC 9(4) BINARY` | `FIXED BIN(15)` | Halfword |
| `PIC S9(9) BINARY` | `FIXED BIN(31)` | Fullword |
| `PIC S9(9) COMP` | `FIXED BIN(31)` | Fullword |

### Character / Alphanumeric Types

| COBOL PIC | PL/I DCL | Notes |
|-----------|----------|-------|
| `PIC X(n)` | `CHAR(n)` | Fixed-length character |
| `PIC X` | `CHAR(1)` | Single character |
| `PIC A(n)` | `CHAR(n)` | Alphabetic (no PL/I equiv — use CHAR) |
| `PIC X(n) VARYING` | `CHAR(n) VARYING` | Variable-length (rare in COBOL) |
| `FILLER PIC X(n)` | `filler_nn CHAR(n)` | PL/I has no FILLER — use named field |

### Special Types

| COBOL Construct | PL/I Equivalent | Notes |
|----------------|----------------|-------|
| `88-level` condition | No direct equiv | Use named constants + IF conditions |
| `REDEFINES` | `UNION` (Enterprise PL/I) | `1 name UNION, 2 view1 ..., 2 view2 ...` |
| `OCCURS n TIMES` | Array dimension `(n)` | `DCL arr(n) FIXED DEC(...)` |
| `OCCURS DEPENDING ON` | `REFER` option | `DCL arr(m REFER(n))` for varying arrays |
| Level-number structure | Level-number structure | PL/I uses same 01/05/10 levels (1/2/3) |
| `VALUE` clause | `INIT(value)` | `DCL x FIXED DEC(5) INIT(0);` |
| `USAGE IS DISPLAY` | `CHAR(n) / PIC` | DISPLAY is default in COBOL; use CHAR in PL/I |

## Structure Mapping (Level Numbers)

COBOL level numbers map to PL/I level numbers:

```
COBOL:                          PL/I:
01  ACCOUNT-RECORD.             DCL 1 ACCOUNT_RECORD,
    05  ACCT-ID    PIC 9(11).       2 ACCT_ID    FIXED DEC(11),
    05  ACCT-NAME  PIC X(30).       2 ACCT_NAME  CHAR(30),
    05  ACCT-BAL   PIC S9(10)V99.   2 ACCT_BAL   FIXED DEC(12,2),
    05  FILLER     PIC X(10).       2 FILLER_01  CHAR(10);
```

**Rules**:
1. COBOL `01` → PL/I `1`
2. COBOL `05` → PL/I `2`, COBOL `10` → PL/I `3`, etc. (normalize to sequential)
3. COBOL hyphens in names → PL/I underscores (`ACCT-ID` → `ACCT_ID`)
4. COBOL `FILLER` → PL/I named filler (`FILLER_nn`)
5. Last field in a structure ends with `;`, all others end with `,`
6. Group items (no PIC) → PL/I structure level with no attributes

## REDEFINES → UNION

```
COBOL:
01  TWO-BYTES-BINARY    PIC 9(4) BINARY.
01  TWO-BYTES-ALPHA     REDEFINES TWO-BYTES-BINARY.
    05  TWO-BYTES-LEFT  PIC X.
    05  TWO-BYTES-RIGHT PIC X.

PL/I (Enterprise PL/I):
DCL 1 TWO_BYTES UNION,
      2 TWO_BYTES_BINARY FIXED BIN(15),
      2 TWO_BYTES_ALPHA,
        3 TWO_BYTES_LEFT  CHAR(1),
        3 TWO_BYTES_RIGHT CHAR(1);
```

For simple overlays without structure, use `DEFINED`:
```
DCL ORIGINAL CHAR(10);
DCL OVERLAY CHAR(5) DEFINED(ORIGINAL);
```

## 88-Level Conditions

COBOL 88-levels have no PL/I equivalent. Convert to named constants + IF:

```
COBOL:
01  APPL-RESULT         PIC S9(9) COMP.
    88  APPL-AOK         VALUE 0.
    88  APPL-EOF         VALUE 16.

PL/I:
DCL APPL_RESULT FIXED BIN(31) INIT(0);
DCL APPL_AOK    FIXED BIN(31) VALUE(0)  STATIC;
DCL APPL_EOF    FIXED BIN(31) VALUE(16) STATIC;

/* Usage: IF APPL_RESULT = APPL_AOK THEN ... */
/* Instead of COBOL: IF APPL-AOK ... */
```

## File I/O Mapping

### VSAM KSDS (Indexed Sequential)

```
COBOL:
SELECT ACCTFILE ASSIGN TO ACCTFILE
    ORGANIZATION IS INDEXED
    ACCESS MODE IS SEQUENTIAL
    RECORD KEY IS FD-ACCT-ID
    FILE STATUS IS ACCTFILE-STATUS.

FD  ACCTFILE-FILE.
01  FD-ACCTFILE-REC.
    05 FD-ACCT-ID     PIC 9(11).
    05 FD-ACCT-DATA   PIC X(289).

PL/I:
DCL ACCTFILE FILE RECORD INPUT KEYED
    ENVIRONMENT(VSAM);
DCL 1 FD_ACCTFILE_REC,
      2 FD_ACCT_ID    PIC '(11)9',
      2 FD_ACCT_DATA  CHAR(289);
DCL ACCTFILE_STATUS CHAR(2);

/* OPEN: */
OPEN FILE(ACCTFILE) INPUT;
/* READ sequential: */
READ FILE(ACCTFILE) INTO(FD_ACCTFILE_REC);
/* ON ENDFILE: */
ON ENDFILE(ACCTFILE) END_OF_FILE = 'Y';
```

### Sequential File (QSAM)

```
COBOL:
SELECT OUT-FILE ASSIGN TO OUTFILE
    ORGANIZATION IS SEQUENTIAL
    ACCESS MODE IS SEQUENTIAL
    FILE STATUS IS OUTFILE-STATUS.

PL/I:
DCL OUTFILE FILE RECORD OUTPUT
    ENVIRONMENT(CONSECUTIVE RECSIZE(n));
DCL 1 OUT_ACCT_REC,
      2 ...;

OPEN FILE(OUTFILE) OUTPUT;
WRITE FILE(OUTFILE) FROM(OUT_ACCT_REC);
CLOSE FILE(OUTFILE);
```

### Variable-Length Records

```
COBOL:
FD VBRC-FILE
    RECORDING MODE IS V
    RECORD IS VARYING IN SIZE
    FROM 10 TO 80 DEPENDING ON WS-RECD-LEN.
01 VBR-REC PIC X(80).

PL/I:
DCL VBRCFILE FILE RECORD OUTPUT
    ENVIRONMENT(V RECSIZE(80));
DCL VBR_REC CHAR(80) VARYING;

/* Write with actual length: */
VBR_REC = SUBSTR(source_rec, 1, actual_len);
WRITE FILE(VBRCFILE) FROM(VBR_REC);
```

### File Status → ON Conditions

| COBOL File Status | PL/I ON Condition | Meaning |
|-------------------|-------------------|---------|
| `'00'` | (normal return) | Success |
| `'10'` | `ON ENDFILE(file)` | End of file |
| `'22'` | `ON KEY(file)` | Duplicate key |
| `'23'` | `ON KEY(file)` | Key not found |
| `'35'` | `ON UNDEFINEDFILE(file)` | File not found |
| `'9x'` | `ON ERROR` | System error |

**Pattern**: Replace COBOL status-checking IF blocks with PL/I ON-units:

```
COBOL:
READ ACCTFILE-FILE INTO ACCOUNT-RECORD
IF ACCTFILE-STATUS = '00'
    ...
ELSE IF ACCTFILE-STATUS = '10'
    MOVE 'Y' TO END-OF-FILE
END-IF

PL/I:
ON ENDFILE(ACCTFILE) END_OF_FILE = 'Y';
ON ERROR BEGIN;
    PUT SKIP LIST('ERROR READING ACCOUNT FILE');
    PUT SKIP LIST('ONCODE=' || ONCODE());
    CALL PLIRETC(999);
    STOP;
END;
READ FILE(ACCTFILE) INTO(ACCOUNT_RECORD);
```

## Program Structure Template

```pli
/* ---------------------------------------------------------------- */
/* Program:  {PROGRAM_ID}                                           */
/* Purpose:  {description from IDENTIFICATION DIVISION}             */
/* Source:   Migrated from COBOL {source_program}.cbl               */
/* ---------------------------------------------------------------- */
{PROGRAM_ID}: PROC OPTIONS(MAIN);

   /* --- Include files (COBOL COPY → PL/I %INCLUDE) --- */
   %INCLUDE CVACT01Y;
   %INCLUDE CODATECN;

   /* --- File declarations (COBOL SELECT/FD) --- */
   DCL ACCTFILE FILE RECORD INPUT KEYED
       ENVIRONMENT(VSAM);
   DCL OUTFILE  FILE RECORD OUTPUT
       ENVIRONMENT(CONSECUTIVE RECSIZE(n));

   /* --- Record declarations (COBOL FD 01-levels) --- */
   DCL 1 FD_ACCTFILE_REC,
         2 ...;

   /* --- Working storage (COBOL WORKING-STORAGE) --- */
   DCL ACCTFILE_STATUS CHAR(2);
   DCL END_OF_FILE     CHAR(1) INIT('N');

   /* --- ON conditions (COBOL FILE STATUS handling) --- */
   ON ENDFILE(ACCTFILE) END_OF_FILE = 'Y';
   ON ERROR BEGIN;
      PUT SKIP LIST('UNEXPECTED ERROR, ONCODE=' || ONCODE());
      CALL PLIRETC(999);
      STOP;
   END;

   /* --- Main logic (COBOL PROCEDURE DIVISION) --- */
   PUT SKIP LIST('START OF EXECUTION OF PROGRAM {PROGRAM_ID}');
   CALL OPEN_ACCTFILE;
   /* ... main processing loop ... */
   CALL CLOSE_ACCTFILE;
   PUT SKIP LIST('END OF EXECUTION OF PROGRAM {PROGRAM_ID}');
   RETURN;

   /* --- Internal procedures (COBOL paragraphs) --- */

   OPEN_ACCTFILE: PROC;
      OPEN FILE(ACCTFILE) INPUT;
   END OPEN_ACCTFILE;

   CLOSE_ACCTFILE: PROC;
      CLOSE FILE(ACCTFILE);
   END CLOSE_ACCTFILE;

END {PROGRAM_ID};
```

## Include File Template

```pli
/* ---------------------------------------------------------------- */
/* Include: {MEMBER_NAME}                                           */
/* Purpose: {description}                                           */
/* Source:  Migrated from COBOL copybook {source}.cpy               */
/* ---------------------------------------------------------------- */
DCL 1 {RECORD_NAME},
      2 {FIELD_1}   {TYPE},
      2 {FIELD_2}   {TYPE},
      ...
      2 {FIELD_N}   {TYPE};
```

## PERFORM → Internal Procedures

Every COBOL paragraph becomes a PL/I internal procedure:

```
COBOL:
1000-ACCTFILE-GET-NEXT.
    READ ACCTFILE-FILE INTO ACCOUNT-RECORD.
    IF ACCTFILE-STATUS = '00'
        PERFORM 1100-DISPLAY-ACCT-RECORD
    END-IF.
    EXIT.

PL/I:
ACCTFILE_GET_NEXT: PROC;
    READ FILE(ACCTFILE) INTO(ACCOUNT_RECORD);
    /* ENDFILE handled by ON condition */
    IF END_OF_FILE ^= 'Y' THEN
        CALL DISPLAY_ACCT_RECORD;
END ACCTFILE_GET_NEXT;
```

**Rules**:
1. Paragraph name → procedure name (strip numeric prefix, use underscores)
2. `PERFORM para` → `CALL para;`
3. `PERFORM para THRU para2` → merge into single procedure
4. `EXIT.` at end of paragraph → (removed, implicit in END)
5. Nested PERFORMs become nested CALLs

## Naming Conventions

| COBOL | PL/I | Rule |
|-------|------|------|
| `ACCT-ID` | `ACCT_ID` | Hyphens → underscores |
| `1000-ACCTFILE-GET-NEXT` | `ACCTFILE_GET_NEXT` | Drop numeric prefix |
| `FILLER` | `FILLER_nn` | Number each filler uniquely |
| `FD-field` | `FD_field` | Preserve prefix |
| `WS-field` | `WS_field` | Preserve prefix |
| `OUT-ACCT-REC` | `OUT_ACCT_REC` | Preserve structure |

## External Program Calls

```
COBOL:
CALL 'COBDATFT' USING CODATECN-REC.
CALL 'CEE3ABD' USING ABCODE, TIMING.

PL/I:
DCL COBDATFT ENTRY EXTERNAL;
CALL COBDATFT(CODATECN_REC);

/* CEE3ABD — PL/I calls it directly (same LE service): */
DCL CEE3ABD ENTRY(FIXED BIN(31), FIXED BIN(31)) OPTIONS(ASM);
CALL CEE3ABD(ABCODE, TIMING);
```

If the external program source is unavailable, reimplement in PL/I as an internal procedure when the interface is known from the copybook.

## COMP-3 and Packed Decimal

COBOL `COMP-3` (packed decimal) maps directly to PL/I `FIXED DEC` which is natively packed on z/OS:

```
COBOL:
05  OUT-ACCT-CURR-CYC-DEBIT  PIC S9(10)V99 USAGE IS COMP-3.

PL/I:
2 OUT_ACCT_CURR_CYC_DEBIT FIXED DEC(12,2);
```

No special handling needed — PL/I `FIXED DEC` IS packed decimal on z/OS.

## Array (OCCURS) Mapping

```
COBOL:
05  ARR-ACCT-BAL OCCURS 5 TIMES.
    10  ARR-ACCT-CURR-BAL       PIC S9(10)V99.
    10  ARR-ACCT-CURR-CYC-DEBIT PIC S9(10)V99 COMP-3.

PL/I:
2 ARR_ACCT_BAL(5),
  3 ARR_ACCT_CURR_BAL       FIXED DEC(12,2),
  3 ARR_ACCT_CURR_CYC_DEBIT FIXED DEC(12,2);
```

**Rules**:
1. `OCCURS n TIMES` → `(n)` dimension on the group level
2. COBOL arrays are 1-based; PL/I arrays are 1-based by default (no adjustment)
3. `OCCURS DEPENDING ON` → PL/I `REFER` for adjustable extents

## Reference Modification → SUBSTR

```
COBOL:
MOVE VBRC-REC1 TO VBR-REC(1:WS-RECD-LEN).

PL/I:
SUBSTR(VBR_REC, 1, WS_RECD_LEN) = VBRC_REC1;
```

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
