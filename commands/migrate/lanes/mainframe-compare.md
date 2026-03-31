# Lane: Mainframe Accuracy Comparison Rules

Loaded during `/migrate compare` when mainframe (COBOL/PL1/JCL/CICS) is detected.

---

## Source-First Rule (NON-NEGOTIABLE)

NEVER score accuracy by reading only target files. The process is:
1. Pull ALL source units for the program via `codeloom_get_source_unit`
2. Count every paragraph in the source
3. For each source paragraph, find the corresponding target method
4. Score only after completing the FULL paragraph-by-paragraph comparison

A 97-line Java class "looks reasonable" until you discover the source was 4,000 lines with 48 paragraphs and 17 validators.

## Mainframe-Specific Scoring Rules

- **Validation routines count individually**. 17 EDIT-* paragraphs = 17 constructs to check. Collapsing them into "validation: partial" is NOT allowed.
- **BMS screen management** (SEND MAP, screen attributes, cursor positioning) IS an acceptable intentional deviation — but ONLY the screen I/O part. Field editability rules, error messaging, and state transitions extracted from screen logic ARE business logic and must be preserved.
- **Each EIBAID branch** in an EVALUATE statement is a construct. If PF3/PF5/PF7/PF8/PF12/ENTER/CLEAR are handled, each must map to a target action or be documented as deviation.
- **VSAM cursor operations** (STARTBR/READNEXT/READPREV/ENDBR) represent pagination logic. If target uses offset pagination or no pagination, score as deviation with justification — not as "correct."
- **FILE STATUS granularity**: Source handles codes 00, 10, 23, 35 individually. Target that catches generic IOException scores as Gap unless the distinct handling wasn't functionally meaningful.

## Conservative Scoring

When unsure between Correct and Gap, classify as **Gap**. False negatives (flagging correct code as a gap) are far less costly than missing real deficiencies.

When unsure between Gap and Bug, classify as **Bug**. Bugs get fixed; gaps get documented. Erring toward Bug ensures action.

## Line Ratio Red Flag

For each program, compute `target_lines / source_lines`:
- Above 0.3 → probably adequate (still verify paragraph-by-paragraph)
- 0.15-0.3 → likely missing significant logic, investigate thoroughly
- Below 0.15 → almost certainly incomplete, flag for re-migration

## Re-Migration Trigger

Any program scoring below 40% accuracy → flag for **re-migration**, not surgical fixes. A program at 18% cannot be patched to parity. It needs to be re-generated from scratch using the paragraph mapping table approach from @lanes/mainframe-transform.md.

## Quality Gate Verification

During comparison, verify these mainframe-specific gates passed in the transform:
- [ ] All COMP-3 / implied decimal → BigDecimal (never float/double)
- [ ] Comparison operators match source exactly (> vs >=)
- [ ] STOP RUN → proper termination (not return)
- [ ] GOBACK → return
- [ ] Copybook field widths match PIC declarations in fromLine()/toLine()
- [ ] AT END → proper EOF handling
- [ ] PERFORM THRU ranges merged (no GO TO simulation)
- [ ] 88-level conditions → named constants or enum
- [ ] Cycle counters reset to ZERO at end-of-cycle (not accumulated)
- [ ] No .abs() on cycle counter amounts
- [ ] Iteration model matches source (correct file being iterated)
- [ ] Optimistic concurrency preserved (READ UPDATE → @Version)
- [ ] Validation routine count: source N = target N
