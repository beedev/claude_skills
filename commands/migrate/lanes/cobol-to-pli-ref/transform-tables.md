# COBOL → PL/I — transform tables and templates

The cobol-to-pli lane loads this file at `/migrate run` Step 4 (transform), when generating PL/I from each COBOL program and copybook.

## Contents
1. Core Transform Table — COBOL statement → PL/I statement
2. Data Type Mapping — numeric, character and special PIC types → PL/I attributes
3. Structure Mapping (Level Numbers) — COBOL level numbers → PL/I structure levels
4. REDEFINES → UNION — overlay mapping
5. 88-Level Conditions — condition names → named constants and expressions
6. File I/O Mapping — VSAM KSDS, QSAM, variable-length records, FILE STATUS → ON conditions
7. Program Structure Template — skeleton of a converted program
8. Include File Template — skeleton of a converted copybook
9. PERFORM → Internal Procedures — paragraph and PERFORM mapping
10. Naming Conventions — COBOL name → PL/I name rules
11. External Program Calls — CALL → ENTRY declarations
12. COMP-3 and Packed Decimal — packed decimal mapping
13. Array (OCCURS) Mapping — OCCURS → arrays
14. Reference Modification → SUBSTR — substring mapping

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
