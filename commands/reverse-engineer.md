# /reverse-engineer -- CodeLoom Reverse Engineering Documentation

Generate comprehensive reverse engineering documentation from an ingested codebase.

**This one genuinely is a CodeLoom driver, and it is honest to say so.** Unlike the other flows,
`/reverse-engineer` has no structure of its own to contribute: it calls
`codeloom_generate_reverse_doc`, polls it, and renders the chapters. There is no degraded local
path, because the thing being driven *is* the deep analysis.

Prerequisite: the CodeLoom MCP, with deep analysis complete for the project. If you want arc42
documentation without CodeLoom, that is a different job — write it from a BRD (`/brd`) rather
than reconstructing it by reading the source, which `shared:grounding-discipline` explains is the
expensive way to fail.

## Usage
/reverse-engineer                    -- Generate for selected project
/reverse-engineer status             -- Check generation progress
/reverse-engineer view [chapter#]    -- View specific chapter (1-14)

## Chapters (Arc42-based + RE enrichments)
1. Introduction & System Context
2. Constraints & Architecture Decisions
3. Technology Landscape & Inventory
4. Building Block View
5. Entry Points & Invocation Surface
6. Runtime View & Processing Flow
7. Business Rules & Domain Logic
8. Data Architecture & Persistence
9. Integration Boundaries & External Contracts
10. Cross-Cutting Concerns & Error Strategy
11. Deployment View
12. Quality Attributes & Performance Profile
13. Risks, Technical Debt & Migration Readiness
14. Glossary & Cross-References

## Flow

### Default (no subcommand): Generate
1. `codeloom_list_projects` -> display table of projects with columns: name, file_count, languages, asg_status, deep_analysis_status
2. Ask user to select a project (or use project ID if provided as argument)
3. `codeloom_get_project_intel(project_id)` -> check deep analysis status
4. If deep_analysis_status is not 'completed': STOP and tell user "Run deep analysis first (Understanding tab in UI, or trigger via API)"
5. `codeloom_generate_reverse_doc(project_id)` -> returns `{doc_id, status, chapters_generated, total_chapters}`
6. If status != 'completed': poll `codeloom_get_reverse_doc(doc_id)` every 10 seconds until status is 'complete' or 'failed'
   - On each poll, display progress: "Generating chapter N of 14..."
7. On completion, display summary:
   ```
   Reverse Engineering Documentation Complete
   -------------------------------------------
   Doc ID:    {doc_id}
   Chapters:  14 / 14
   Total:     {sum of all chapter char counts} characters
   Status:    complete
   ```
8. Ask user: "View all chapters, a specific chapter number, or download as .md?"
   - If "all": display each chapter title with first 200 chars preview
   - If number: display that chapter in full
   - If "download": concatenate all chapters into single markdown and save to disk

### status
1. `codeloom_list_projects` -> select project (or use cached project_id from session)
2. `codeloom_list_reverse_docs(project_id)` -> returns `{docs: [...], count}`
3. Display table of docs:
   ```
   Doc ID       Status      Progress    Created
   --------     ---------   ----------  -------------------
   {doc_id}     complete    14/14       2024-01-15 10:30
   {doc_id}     generating  7/14        2024-01-15 11:00
   ```
4. If latest doc is 'generating', offer to wait and poll until complete

### view [chapter#]
1. Get latest doc: `codeloom_list_reverse_docs(project_id)` and take the most recent, or use a specific doc_id if cached
2. If no doc exists: "No documentation generated yet. Run `/reverse-engineer` first."
3. If chapter# is specified (1-14):
   - Validate chapter number is in range
   - `codeloom_get_reverse_doc(doc_id, chapter=chapter_num)` -> the chapter's title and content
   - Display full chapter content as markdown
4. If no chapter# specified:
   - Display table of contents:
     ```
     Chapter  Title                                            Chars
     -------  ----------------------------------------------   ------
     1        Introduction & System Context                      4,521
     2        Constraints & Architecture Decisions               3,200
     ...
     14       Glossary & Cross-References                        2,100
     ```
   - Ask user which chapter to view

## API Endpoints Reference
All endpoints are under `/api/reverse-engineer/{projectId}/`:

| Method | Path                          | Purpose                              |
|--------|-------------------------------|--------------------------------------|
| POST   | /generate                     | Start generation                     |
| GET    | /docs                         | List all docs for project            |
| GET    | /doc/latest                   | Get latest doc with all chapters     |
| GET    | /doc/{docId}/chapter/{num}    | Get single chapter                   |

## Notes
- Generation typically takes 2-5 minutes depending on codebase size
- Each chapter is generated sequentially by the backend LLM pipeline
- The backend uses deep analysis results + ASG data + source code to produce each chapter
- SQL-aware chapters: when the project contains `.sql` units, **Chapter 8 (Data Architecture & Persistence)** incorporates table/FK relationships (ER) and proc→table read/write lineage, and **Chapter 6 (Runtime View)** incorporates the stored-procedure call graph (SP→SP edges). These derive from the SQL parser metadata (`reads_tables`/`writes_tables`, `foreign_keys`, `sp_calls`, `dialect`) and the SQL ASG edges — run `/migrate` `build-asg` first so the edges exist.
- Re-generating overwrites the previous document (one active doc per project)
- All 14 chapters are always generated; partial generation means the process is still running or failed

## Token budget

**Token budget** (2026-11-18): follow `~/.claude/commands/shared/token-budget.md` yourself, and start every agent prompt you write with its rules (bounded reads, command output through quiet.py, each screenshot once, hand-over after ~30 tool calls, answers of at most 15 lines). Every turn re-sends the whole context.
