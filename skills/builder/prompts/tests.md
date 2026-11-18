# Builder step 3: write the tests BEFORE the code

You write tests; another agent writes the code later and may not change your tests. Read
`{{CODE}}/epics/{{SLICE}}/dod.behaviour.json` (the DoD without its design), `ready.md`, and only the planning documents
the items cite (in {{PLANNING}}, read only): acceptance cases, API files, NFR and threat entries. **Never open
`dod.json` or `dod.md`, the planning data model or the design spec**: they hold the design, and a test written from the
design proves only that the design was followed, not that the story works (BUILDER-DESIGN.md Part E.3). Another agent
writes the design checks.

1. For every item whose check is a command, write the test files listed in its `check.tests`, at those paths, so that
   its `check.run` decides it. Test the BEHAVIOUR the item states (status codes, responses, refusals, files, scan
   results), through the public interface (HTTP, CLI, files), not internal classes the coder has not written. Use the
   stack in ready.md. Tests must be deterministic and runnable on this machine. **Each test owns its data**: it
   creates what it needs under unique names and checks only that, never a global state ("the list is empty", "the
   seeded record exists"); later slices add data, and an assumption about all of it breaks in their regression
   (SL-02's A-5). A configuration promise (".local/ is ignored", "no real password in the realm template") is a test
   of that promise, never a configuration file listed in `check.tests` (freeze.py refuses it). A new test's class or
   spec name must not equal another slice's test (freeze.py refuses that too).
2. Write the `setup` and `teardown` steps the checks need to `{{CODE}}/epics/{{SLICE}}/setup.json` as
   `{"setup": [...], "teardown": [...]}` (the builder merges them into dod.json) (e.g. build, `docker compose up -d` of
   what the services need, wait for health, start the services; then stop them). Setup may build the code: before the
   code exists, setup or the checks fail, and that is expected.
3. You may add project skeleton files that tests need to compile (a build file with test dependencies, a compose file
   for Postgres and a local OIDC server), but no production logic.
4. Run `python3 {{SCRIPTS}}/sources.py setup epics/{{SLICE}}`, then make sure the test code compiles with the
   stack's own test-compile command (for example `mvn -q -DskipTests test-compile`, `npx tsc --noEmit`). Do NOT run
   `check.py`: the design-check agent that comes after you makes the one run before the code, for your tests and its
   checks together (two full runs gave the same evidence twice, 2026-11-18). Write each test so it cannot pass before
   the code exists; if an item is genuinely true already, say why.
5. Commit: `git add -A && git commit -m "{{SLICE}}: tests and checks, before the code"`.

Return: tests written per item, the compile result, and any item you expect to be true already with the reason.

- **Versions and libraries**: use the versions in `{{PLANNING}}/.elixa/stack.json` and the identity in
  `{{PLANNING}}/.elixa/engineering.json` (base package, groupId); never choose either from memory. If the Context7 MCP
  tools are available, look up any library API you are not sure of at that version: resolve the library id, then
  query the VERSIONED id (`/org/project/vX.Y.Z`) that matches the manifest, else the nearest lower version of the
  same minor line (4.1.0 for 4.1.2), else of the same major line; never the plain id, which serves whatever version
  Context7 holds by default. Name the id you used in your answer. Send only library names and questions, never this
  project's code or data. If the tools are not available, say so in your answer. Follow `{{SCRIPTS}}/../reference/<stack>.md` for the structure of the code.
