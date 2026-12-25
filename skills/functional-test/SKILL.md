---
name: functional-test
description: Tests an app Elixa built against the approved requirements - a tester that cannot read the code writes a test for every criterion that has none, every test runs against the running app and keeps what was expected, what was seen and pictures, and the functional test report shows it requirement by requirement. Runs only when every wave is built and merged. Use for "/functional-test run" (test and report, change nothing) or "/functional-test fix" (test, then at most 3 cycles of fix and test again, then report), in the code folder. For an app that exists only as code, with no requirements in Elixa, use /test.
---

# /functional-test: does the app do what was asked?

`SKILL_DIR` is the real folder of this file (resolve symlinks). `B = SKILL_DIR/../builder/scripts`,
`RUN = python3 SKILL_DIR/../planner/scripts/elixa_run.py`. The current folder is the code folder. One command per call.

The scripts decide when a test may run, how many fix cycles are left, and every number. You never count, never change a
test, and never call a test wrong because the app does something else: the requirement decides.

**How it works: one lead judges, several workers work, one piece goes in at a time** (the shape of the build and the planner).
`scripts/crew.py` keeps the order; you start it, wait, and report. You write no test and fix no code yourself.

| Who | Sees the code? | Does |
|---|---|---|
| the testers' lead | no | reads every requirement once; sets the shared ground and the groups; checks the whole at the end |
| testers, one per group, at the same time | no | write the tests of their own requirements |
| the build's lead | yes, changes nothing | reads all failures together and names the causes: one broken button can fail 17 tests |
| fix workers, one per story, at the same time | yes | fix the cause they were given, in their own copy; merged one at a time by the build's own merge |

With 12 requirements or fewer one tester writes them all, with no lead.

1. `RUN start functional-test "/functional-test run"` (or `fix`). Exit 3: say its words and stop.
2. `python3 SKILL_DIR/scripts/functional.py ready` (`ready --fix` for `fix`).
   - Exit 2: say its reason and stop.
   - Exit 4: some requirements have no test. Run the command it prints (`crew.py start write …`), then
     `python3 SKILL_DIR/scripts/crew.py wait` again and again while it exits 3, then step 2 again. Still exit 4 for the same ones: say which, and stop.
3. The command it prints (`full_test.py start …`), then `python3 B/full_test.py wait` again and again while it exits 3. If the
   app does not start, start it the project's way once (the running memory) and run again; a second failure is a stop.
4. `python3 SKILL_DIR/scripts/functional.py next`.
   - Exit 5 (`fix` only): run the command it prints (`crew.py start fix …`) and `crew.py wait` while it exits 3. A test the lead
     finds wrong goes to the blind tester by itself. **The test setup is yours:** when the crew names a setup cause (a test user the tests were
     not given, an address, a stand-in that does not run), do it now, or the cycle is spent on nothing. Only the test stack's settings: the
     commands and the running note in `.elixa/builder.json`, the project's test settings file (not in git; make its values up, never print
     them) and stand-ins. Never app code, never a test, never a check made easier. A real key or account is a person's to give: say so and
     go on. **No test starts while a cause has no result:** the crew prints what still holds it. Settle each with
     `python3 B/fix_list.py done ID "what you did"` or `leave ID "why not"` (a sentence a person understands). What
     code can put right is fixed, functional or not. What depends on something outside our control (a browser this computer does not have, an
     account only the customer can open, production) is parked, `park ID "what is missing"`: not run, shown as not proven, never as failed. A fault of the app is never parked. A test correction the tester
     worked out and could not put in: put in exactly that change, nothing else, then `done`. Then step 3 again.
   - Exit 0 or 6: go on.
5. `python3 SKILL_DIR/../reports/scripts/reports.py functional --pdf`.
6. **The likely cause of each gap** goes in your notification, not in the report: the report holds only what was measured. Read the
   failure, its picture and the requirement; say it in one line each, as your opinion ("likely: …").
7. One **report** notification (`codeloom_notify`): the report's first line, copied from `docs/reports/reports.json`, the likely causes, the
   report's path. Then `RUN finish done "<that line>"`. Failures in the app do not make the run fail.

Commit nothing in `run`. In `fix`, the fix sessions commit their own work.
