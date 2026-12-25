---
name: reports
description: Writes the three reports of an app Elixa built, for the customer - the functional test report (each requirement, what was expected, what was seen, pictures), the code coverage report and the vulnerability report - as one-file pages and PDFs in docs/reports/, every number counted by a script from the records. Use for "/reports all", "/reports functional", "/reports coverage" or "/reports vulnerability" in the code folder. It changes no code and no test, and runs no functional test (that is /functional-test).
---

# /reports: does it work, how much is tested, is it safe?

`SKILL_DIR` is the real folder of this file (resolve symlinks). `Q = python3 SKILL_DIR/../builder/scripts/quality_check.py`,
`RUN = python3 SKILL_DIR/../planner/scripts/elixa_run.py`. The current folder is the code folder. One command per call.

1. `RUN start reports "/reports <which>"`. Exit 3: say its words and stop.
2. Measure what the report needs, now:
   - `coverage`, `all`: `Q start slice`, then `Q wait` while it exits 3;
   - `vulnerability`, `all`: `Q start scan`, then `Q wait` while it exits 3. A finding is not an error;
   - `functional`: nothing. It is made from the newest functional test; when there is none, say that `/functional-test run` comes first.
3. `python3 SKILL_DIR/scripts/reports.py <which> --pdf`. Exit 2: nothing to report on; say so.
4. Say each report's line exactly as the script printed it, with its path. When the script says "not complete", or that results are from
   before the last change, say that first. Never write a number the script did not print, and never edit a report.
5. Tell the person to look through the pictures before sending the functional report to anyone: they show the test data.
6. One **report** notification (`codeloom_notify`) with those lines, then `RUN finish done "<the lines>"`. Commit nothing.
