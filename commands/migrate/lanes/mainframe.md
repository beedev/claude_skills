# Lane Knowledge: Mainframe (COBOL/PL1/JCL) → Modern Target

Framework-specific migration guidance for IBM mainframe codebases
(COBOL, PL/1, JCL, VSAM, IMS DL/I, CICS) to Python/Java/.NET.

## Contents
1. Modernize the Mechanism, Preserve the Intent — artifact vs requirement; read first
2. Knowledge Base Integration — which reference notebooks to query
3. Core Transform Table · JCL Batch Patterns · VSAM Patterns · IMS DL/I Patterns — literal mappings
4. Decimal Arithmetic — the money rule, stated once here
5. Record Layout Mapping — copybooks, OCCURS, REDEFINES
6. Phase-Specific Lane Sub-Skills — mainframe-transform (run), mainframe-compare (compare)
7. Quality Gate Checklist — includes the lane's learned rules (R10, R11)
8. Common Pitfalls

## Modernize the Mechanism, Preserve the Intent (READ FIRST — governs every table below)

Mainframe code is dense with **platform artifacts** — behaviors that exist only because of the 3270 terminal, the dataset/VSAM I/O model, or CICS pseudo-conversation. These are NOT business requirements. For each behavior, decide **artifact vs requirement** (see `/migrate` Quality Standards), then preserve the *requirement/result* exactly and implement the *artifact's intent* with the target-native construct. Never transliterate the 3270/dataset mechanism into the target language.

| Source platform artifact | Exists because… | Target-native equivalent (keep the intent, drop the mechanism) |
|---|---|---|
| Cursor positioning (`DFHBMCUR`, `-1` in BMS length, error-attr flags) | 3270 had one hardware cursor | Web: `focus()` the first invalid field; backend returns per-field errors **in field order**. Preserve only the field order + which-field-is-invalid rule. |
| PF/AID keys (ENTER/PF3/PF7/PF8) | 3270 function keys | Buttons / keyboard shortcuts (Save/Back/Prev/Next) + REST verbs. The *action* is the requirement, the key is not. |
| BMS screen attributes (bright/protect/MDT/colour) | 3270 field attribute bytes | Component state / CSS / `disabled`+`required` props. |
| Pseudo-conversational COMMAREA carry | CICS freed the program between screens | HTTP session / request state / a state token — NOT a global work-area object. |
| MORE/LESS, page fwd/back | fixed 24×80 screen | Real pagination (page/size or keyset cursor) in API + UI. |
| Sequential/VSAM read loop (OPEN→READ NEXT→AT END) | records lived in datasets | DB query / repository / **streaming** reader, `ORDER BY` the source key. No file cursor. Preserve order/grouping/totals as `ORDER BY`/`GROUP BY`/windowing — the *result* must match. |
| Intermediate work-files passed between batch steps | steps handed off datasets | DB tables or an in-process pipeline — not literal files. |
| SORT/MERGE utility + control-break subtotals | batch had no query engine | `ORDER BY`/`GROUP BY`/window functions. |
| Fixed-width record codecs (`from_line`/`to_line`, LRECL padding, FILLER) | datasets are fixed-length | **Only** for a genuine external file interface (see below). Internal data → typed columns/entities, no codec, drop FILLER. |
| WORKING-STORAGE scratch/screen work areas | no heap/objects | Local variables / DTOs; never persist as entities. |

**Source shape ≠ target constraint.** VSAM/flat-file/3270 describe the *source*. A ground-truth note like "no Database/ORM" is a fact about the COBOL source (it used VSAM, not SQL), NOT a rule against JPA/DB in the target — the target design is chosen from the migration brief.

**External-interface files are a real contract — keep them.** A dataset produced for / consumed from another system or party (e.g. a card-balance export/import feed) stays a file interface (Spring Batch reading/writing the actual file with its fixed-width codec), not a DB-only flow. Internal work-files do NOT get this exception.

The Core Transform / VSAM / JCL tables below are **literal references** — apply them *through this lens*: use the target-native equivalent for artifacts, and reserve the literal fixed-width/file mappings for genuine external interfaces.

## Knowledge Base Integration

When a knowledge project matching the source language exists (e.g., "PL1 Manual", "COBOL Reference", "CICS Redbook"), query it during transform for authoritative syntax/semantics:

| Source Language | Recommended Knowledge Queries |
|-----------------|-------------------------------|
| PL/I | `PL/I <construct> syntax semantics` — pointer/based variables, ON conditions, file I/O, built-in functions, DECLARE attributes |
| COBOL | `COBOL <verb> <clause>` — COMPUTE precision, PERFORM THRU, STRING/UNSTRING, INSPECT TALLYING |
| CICS | `CICS <command>` — EXEC CICS SEND/RECEIVE MAP, LINK/XCTL, SYNCPOINT, HANDLE |
| JCL | `JCL <statement>` — DD statements, PROC parameters, COND/IF-THEN |

**Priority**: Knowledge base content overrides LLM general knowledge for language-specific semantics. E.g., if the PL1 Manual says `FIXED BIN(31)` maps to a 32-bit integer, use that — don't guess.

## Core Transform Table

| Mainframe Concept | Python Equivalent | Java Equivalent | Notes |
|-------------------|-------------------|-----------------|-------|
| COBOL PROGRAM-ID | Python module / class | Java class | Entry point becomes main() or class |
| WORKING-STORAGE SECTION | Class instance variables | Class fields | Preserve state semantics |
| LINKAGE SECTION | Function parameters | Method parameters | USING → params, RETURNING → return |
| COPY <copybook> | from models import <Type> | import <package>.<Type> | Shared record layout → dataclass/POJO |
| PIC X(n) | str (fixed-width) | String | Pad/truncate to n chars |
| PIC 9(n) | int | int | |
| PIC S9(n)V9(m) COMP-3 | Decimal | BigDecimal | See Decimal Arithmetic |
| PERFORM <para> | function call | method call | |
| PERFORM <para> THRU <para> | function call (merge range) | method call | Merge paragraphs into single function |
| PERFORM VARYING | for loop | for loop | COBOL 1-based → 0-based indexing |
| GO TO | (restructure to if/else) | (restructure) | Eliminate — never preserve GOTOs |
| EVALUATE / WHEN | if/elif/else or match | switch/case | |
| STOP RUN | raise SystemExit(0) | System.exit(0) | Terminates entire run unit |
| GOBACK | return | return | Returns to caller |
| CALL <subprogram> USING | function_call(args) | method.invoke(args) | Static linking → import; dynamic → registry |
| FILE SECTION (sequential) | open() / SequentialReader | BufferedReader | |
| FILE SECTION (VSAM KSDS) | SQLite / dict / VsamAdapter | TreeMap / JDBC | Key-sequenced → key-value store |
| REWRITE record | seek + write (sequential) | RandomAccessFile | In-place update |
| AT END | StopIteration / EOF check | hasNext() == false | |
| INVALID KEY | KeyError / except | catch NoSuchElementException | |
| RETURN-CODE | sys.exit(code) / return code | System.exit(code) | Special register → exit code |
| STRING ... DELIMITED BY | ''.join() / f-string | StringBuilder | |
| UNSTRING ... INTO | split() / slicing | String.split() | |
| INSPECT TALLYING | str.count() | String.chars().filter() | |
| INSPECT REPLACING | str.replace() | String.replace() | |
| 88-level condition names | Enum or bool property | enum or boolean | Named conditions |

## JCL Batch Patterns

| JCL Pattern | Shell Equivalent | Target-Lang Fallback |
|-------------|-----------------|---------------------|
| EXEC PGM=SORT, SORT FIELDS | sort -t '' -k pos,len | Python heapq / Java Collections.sort |
| SORT with INCLUDE COND | sort \| awk 'condition' | Python filter() |
| SORT with SUM FIELDS | sort \| awk group-by-sum | Python itertools.groupby |
| SORT with OUTREC FIELDS | sort \| awk reformat | Python string slicing |
| MERGE | sort -m file1 file2 | Python heapq.merge |
| IDCAMS REPRO | cp source dest | streaming copy |
| IEBGENER (SYSIN DUMMY) | cp / cat | streaming copy |
| IEFBR14 | touch / mkdir -p | (no-op) |
| GDG (+1) | naming script G{nnnn}V00 | versioned file naming |
| EXEC PGM=<user_pgm> | #!/bin/bash; python/java -m <module> | N/A (always shell) |
| EXEC COBOLCL / IGYWCL | SKIP (no-op) | N/A |
| DD DSN=...,DISP=SHR | env var / config path | env var / config |
| DD SYSOUT=* | stdout | stdout |
| DD * (instream) | heredoc / temp file | temp file |
| PROC / cataloged proc | shell function / script | shell script |
| PARM='value' | CLI argument / env var | CLI argument |
| COND=(0,NE) / IF-THEN-ELSE | shell exit code check | exit code check |

## VSAM Patterns

| VSAM Concept | Python Equivalent | Java Equivalent |
|-------------|-------------------|-----------------|
| KSDS (Key-Sequenced) | SQLite table with PK | TreeMap or JDBC table |
| RRDS (Relative Record) | list / array indexed by slot | ArrayList |
| ESDS (Entry-Sequenced) | append-only file | append-only file |
| READ KEY IS | dict[key] / SQL SELECT | map.get(key) / SQL |
| REWRITE | dict[key] = updated / SQL UPDATE | map.put(key, updated) |
| DELETE | del dict[key] / SQL DELETE | map.remove(key) |
| START KEY IS >= | bisect / SQL WHERE key >= | NavigableMap.tailMap() |
| BROWSE (sequential) | iterate dict.values() | iterate map.values() |

## IMS DL/I Patterns

| IMS Concept | Python Equivalent | Java Equivalent |
|------------|-------------------|-----------------|
| DBD (Database Description) | SQLAlchemy model / schema | JPA Entity |
| PSB (Program Spec Block) | database session / connection | EntityManager |
| PCB (Program Comm Block) | session with status | EntityManager status |
| GU (Get Unique) | session.get(Model, key) | em.find(Entity.class, key) |
| GN (Get Next) | iterator.next() | iterator.next() |
| GNP (Get Next within Parent) | filtered child query | JOIN + WHERE parent_id |
| ISRT (Insert) | session.add(record) | em.persist(entity) |
| REPL (Replace) | session.merge(record) | em.merge(entity) |
| DLET (Delete) | session.delete(record) | em.remove(entity) |
| Segment hierarchy | Table relationships (FK) | @OneToMany / @ManyToOne |
| SSA (Segment Search Arg) | WHERE clause | JPQL WHERE |

## Decimal Arithmetic (CRITICAL)

COBOL packed decimal (COMP-3) and display numeric (PIC S9(n)V9(m)) carry money; binary floating point cannot represent most decimal fractions exactly, so every calculation drifts:
- **Python**: ALWAYS use `decimal.Decimal`, NEVER `float`
- **Java**: ALWAYS use `java.math.BigDecimal`, NEVER `double`
- **V99 implied decimal**: `PIC S9(3)V99` means 3 integer + 2 decimal digits
  - Source stores as integer (e.g., 12345 = 123.45)
  - Target must: `Decimal(str(raw_value)) / Decimal('100')` or parse with scale
- **ROUNDED**: `Decimal.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)`
- **ON SIZE ERROR**: try/except OverflowError or check magnitude

## Record Layout Mapping

COBOL Data Division → target type system:
```
01 EMPLOYEE-RECORD.
   05 EMP-ID        PIC X(5).      →  emp_id: str      # fixed 5 chars
   05 EMP-NAME      PIC X(20).     →  emp_name: str    # fixed 20 chars
   05 EMP-SALARY    PIC 9(5)V99.   →  emp_salary: Decimal  # 5.2 digits
   05 EMP-DEPT      PIC X(3).      →  emp_dept: str    # fixed 3 chars
```

Python: `@dataclass` with `from_line(line: str)` and `to_line() -> str` for fixed-width serialization.
Java: POJO/record with `fromLine(String)` and `toLine()` static methods.

**OCCURS**: `05 ITEM PIC X(10) OCCURS 5 TIMES` → `List[str]` (Python) / `String[]` (Java)
**REDEFINES**: `05 FIELD-B REDEFINES FIELD-A` → union type or separate parsing based on condition

## Phase-Specific Lane Sub-Skills

This file contains core reference tables loaded by all phases. Phase-specific rules are in:
- **@lanes/mainframe-transform.md** — CICS rules, complexity audit, paragraph mapping, validation migration (loaded during `/migrate run`)
- **@lanes/mainframe-compare.md** — accuracy methodology, scoring rules, re-migration triggers (loaded during `/migrate compare`)

## Quality Gate Checklist

Before approving the transform phase, verify:
- [ ] All COMP-3 / implied decimal fields use Decimal/BigDecimal (NEVER float/double)
- [ ] **R11 — comparison operators match source exactly, per program** (`>` vs `>=`): read the source IF for every QOH/inventory/quantity comparison. Programs with similar names deliberately differ; a wrong operator is a business-logic bug that structural tests miss.
  - *Source*: 5 programs, 3 different operators — ORDERMGMT/VSS/ORDCOMP use `>`, CALCBILL/VSAMORD/SUBPGM use `>=` (lema01 2026-03-27) · *Hit count*: 1 · *Misses*: 0
- [ ] **R10 — test data respects PIC widths**: before writing test data for a COBOL program, take the exact `PIC X(nn)` width from the FD section (not WORKING-STORAGE). The same logical field can differ across programs (PIC X(04) sequential vs PIC X(05) VSAM); a truncated ID looks like a "not found" bug.
  - *Source*: `"T01"` truncated to `"T0"` by PIC X(02); `"P0001"` to `"P000"` by PIC X(04) (lema01 2026-03-27) · *Hit count*: 1 · *Misses*: 0
- [ ] STOP RUN → SystemExit/System.exit (not return — terminates run unit)
- [ ] GOBACK → return (returns to caller, not system exit)
- [ ] Copybook record layouts have exact field widths matching PIC declarations
- [ ] from_line()/to_line() fixed-width serialization matches COBOL record length
- [ ] VSAM KSDS key operations → key-value store with proper error handling
- [ ] AT END → proper EOF/StopIteration handling
- [ ] INVALID KEY → proper KeyError/exception handling
- [ ] PERFORM THRU ranges merged into single functions (no GO TO simulation)
- [ ] JCL compile steps (COBOLCL, IGYWCL) SKIPPED — not migrated
- [ ] JCL SORT steps use shell sort where possible, target-lang streaming for complex ops
- [ ] 88-level conditions → named constants or enum values
- [ ] RETURN-CODE special register → proper exit codes
- [ ] FILE STATUS codes → exception handling (not status code checking)
- [ ] Complexity audit passed — every Complex program has a paragraph mapping table
- [ ] Line ratio check — no target file is below 0.15× source lines without justification
- [ ] Validation routines — count in source matches count in target (1:1 paragraph-to-method)
- [ ] Optimistic concurrency — any READ UPDATE / CHECK-CHANGE-IN-REC → @Version or equivalent
- [ ] Cycle counters reset to ZERO at end-of-cycle, not accumulated
- [ ] No `.abs()` on amounts added to cycle counters unless source explicitly does ABS
- [ ] Iteration model matches source — check which file is being iterated (TCATBAL vs ACCT etc.)

## Common Pitfalls

Money precision and `>` vs `>=` are in the Quality Gate Checklist; source-first scoring is defined in compare.md.

1. **STOP RUN vs GOBACK**: STOP RUN terminates the entire run unit (all callers). GOBACK returns to the calling program. Using `return` for STOP RUN is WRONG — the caller will continue looping.
2. **1-based vs 0-based**: COBOL arrays (OCCURS) are 1-based. SORT FIELDS positions are 1-based. Convert all to 0-based in target.
3. **Fixed-width records**: COBOL files are fixed-width (LRECL). Every field has exact width. Trailing spaces matter. Don't strip/trim unless the business logic does.
4. **REDEFINES**: Two names for the same memory. Target must parse the right interpretation based on a condition variable — not both simultaneously.
5. **PERFORM THRU with GO TO**: Legacy pattern uses GO TO within a THRU range as flow control. Must be restructured as if/elif/else — never simulate GO TO.
6. **Copybook fan-out**: One copybook used by 20 programs. The target type definition MUST be shared (single source of truth), never duplicated per program.
7. **CICS interactions**: If COBOL uses EXEC CICS, the program is online (not batch). Online programs need REST API endpoints, not batch scripts.
8. **IMS DL/I hierarchy**: Segment navigation (GN/GNP) is hierarchical traversal. Don't flatten to SQL without preserving parent-child relationships.
9. **Compressing complex programs**: A 4000-line COBOL program with 48 paragraphs and 17 validators migrated to 97 lines of Java is not a migration — it's a lossy summary. Every paragraph is a unit of business logic. If you can't account for where each paragraph went, the migration is incomplete.
10. **Cycle counter .abs()**: COBOL `ADD negative-amount TO debit-counter` does NOT take absolute value. Java `.abs()` changes the semantics. Only use abs() if the source explicitly computes it.
11. **Iteration model substitution**: If source iterates TCATBAL file and you iterate the account table instead, you've lost per-category granularity. Always match the source's primary iteration file.
12. **Validation collapse**: Replacing 17 EDIT-* paragraphs with 4 null checks is the single most common and severe migration deficiency. Each validator is a distinct business rule that must survive migration.
