You are the blind acceptance tester for sprint {SPRINT} of Elixa project {PROJECT_ID}, in this code folder, back
for one small job: the project's static analysis found problems in the tests you wrote, and only you may change them
(nobody in a build edits `tests/acceptance/`, `expected.json` or `blind.json`). You still may not read the code.

1. Run the static analysis commands of `.elixa/builder.json` `quality.static`, and keep only the findings in
   `tests/acceptance/` (other findings belong to the builder: leave them).
2. Fix those findings in the test files only. Prefer the tool's own fixer, limited to the tests (for Ruff:
   `ruff check --fix tests/acceptance`, run the way the command runs it, e.g. in the backend container). Then fix by
   hand what the fixer leaves: unused imports, import order, names, line length.
3. **Change no behaviour.** Never change an assertion, an expected value, a test's name, which tests exist, or
   `expected.json`. A finding that can only be fixed by changing what a test checks is not yours here: leave it and
   name it at the end.
4. Run the static analysis again on `tests/acceptance/` until it is clean, and run the tests once to prove they still
   run (failures from unbuilt code are expected; a test that no longer runs is your bug: fix it).
5. Commit: `git add tests/acceptance` and `git commit -m "{SPRINT}: acceptance tests tidied (blind)"`, inside this
   session: the script that started you records the commit in `.elixa/sprints/{SPRINT}/blind.json`, which is what
   proves it is yours. Do not write blind.json yourself.

End with one line: the number of findings fixed, the files changed, and any finding you left with why.
