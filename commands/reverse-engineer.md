# /reverse-engineer -- CodeLoom Reverse Engineering Documentation

Generate comprehensive reverse engineering documentation from an ingested codebase.
Prerequisite: Deep analysis must be complete for the project.

## Usage
/reverse-engineer                    -- Generate for selected project
/reverse-engineer status             -- Check generation progress
/reverse-engineer view [chapter#]    -- View specific chapter (1-14)

## Chapters
1. System Overview & Processing Patterns
2. Component Architecture & Module Dependencies
3. Entry Points & API Surface
4. Business Rules & Functional Specifications
5. Data Architecture & Entity Model
6. Database Architecture & SQL Patterns
7. Processing Flow & Call Hierarchies
8. Integration Architecture & External Systems
9. Error Handling & Recovery Patterns
10. Technology Stack & Platform Profile
11. Performance & Scalability Characteristics
12. Technical Debt & Complexity Assessment
13. Non-Functional Requirements & Compliance
14. Architecture Risks & Migration Gaps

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
1. Get latest doc: `codeloom_get_reverse_doc_latest(project_id)` or use specific doc_id if cached
2. If no doc exists: "No documentation generated yet. Run `/reverse-engineer` first."
3. If chapter# is specified (1-14):
   - Validate chapter number is in range
   - `codeloom_get_reverse_chapter(doc_id, chapter_num)` -> `{chapter_num, title, content}`
   - Display full chapter content as markdown
4. If no chapter# specified:
   - Display table of contents:
     ```
     Chapter  Title                                        Chars
     -------  -------------------------------------------  ------
     1        System Overview & Processing Patterns         4,521
     2        Component Architecture & Module Dependencies  6,102
     ...
     14       Architecture Risks & Migration Gaps           3,890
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
- Re-generating overwrites the previous document (one active doc per project)
- All 14 chapters are always generated; partial generation means the process is still running or failed
