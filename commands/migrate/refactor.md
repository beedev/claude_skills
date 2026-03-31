# /migrate refactor — Idiomatic Target Patterns + Pass 2

Phase skill for post-comparison refactoring. Loaded after compare completes.

**Lane loading**: If mainframe detected, also read @lanes/mainframe.md (transform tables for idiomatic patterns)

**CRITICAL: Do NOT change functional behavior.** Only change HOW logic is expressed, not WHAT it does.

---

## Refactor Checklist

Apply all relevant to target stack:

### 1. Idiomatic Patterns
- File I/O → context managers / try-with-resources
- Nested IF/EVALUATE → match/case or switch expressions
- Working-storage → dataclasses / Pydantic / POJOs / records
- PERFORM loops → for/while with iterators
- 88-level conditions → Enum classes or constants

### 2. Architecture
- Extract service classes from monolithic translations
- Constructor-based dependency injection
- Custom exceptions (not generic catch-all)
- Structured logging (replace print/display with logger)
- Externalize configuration (env vars, config files)
- Type hints / annotations throughout

### 3. Code Organization
- Group related functions by domain
- Extract shared utilities (dates, status codes, I/O helpers)
- Target naming conventions (snake_case / camelCase)
- Replace translated source comments with target docstrings
- Module-level docstrings

### 4. Target-Stack Conventions
- **Python**: PEP 8, pathlib, f-strings, generators, walrus operator
- **Java**: Google Style, records, sealed classes, Optional, streams
- **TypeScript**: strict mode, interfaces, async/await, proper error types
- **Spring Boot**: @Service/@Repository/@Controller layers, application.yml
- **FastAPI**: router organization, Pydantic schemas, Depends()

## Per-File Process

1. Read target file (after auto-fix)
2. Apply refactoring edits (multiple Edits per file OK)
3. Compile check after each file
4. If compile fails: revert last edit, retry simpler
5. Log: `Refactored: <file> — <summary>`

## Compare Pass 2

Re-run same CHECK A–F methodology against refactored code:

1. Print: `→ Running accuracy comparison (Pass 2 — post-refactor)…`
2. Source-first comparison (same as compare.md Step 3)
3. Any new bug from refactoring → auto-fix immediately
4. Score refactored code

Update MIGRATION_ACCURACY.md with both pass scores:

```markdown
## Score Summary
| Pass | Score | Fixed | Manual | Notes |
| Pass 1 (pre-refactor) | XX → YY | N | M | Functional translation |
| Pass 2 (post-refactor) | YY → ZZ | N | M | Idiomatic target code |
```

**Regression check**: If post-refactor < pre-refactor fixed score by > 5 points, auto-revert problematic refactors.

Persist via `codeloom_save_accuracy_report` with fixed_score = Pass 2 score.

Print: `→ Refactor + Pass 2 complete. Score: YY → ZZ/100`
