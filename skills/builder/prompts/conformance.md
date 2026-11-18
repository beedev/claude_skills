# Builder step 3b: the design checks, before the code

The tests of behaviour are written (step 3a, by an agent that never saw the design). You write the checks that prove the
DESIGN is followed (BUILDER-DESIGN.md Part E.3). Read `{{CODE}}/epics/{{SLICE}}/dod.json` and `dod.md` (the design
section "How it will be built" and its sources table), `ready.md`, and the planning documents the design halves cite
(in {{PLANNING}}, read only: the architecture decisions, the data model, the contracts, the design spec, the accepted ADRs of the decision log in `.elixa/decisions.json`).

1. For every item with a `design` half whose check is a command, and every item of kind `design`, write the files in
   that check's `tests`, at those paths, so its `run` decides it. Prove the decision, not a guess at it:
   - a structural rule by inspecting the code or the build (no HTTP client between modules of one application; every
     migration under `db/migration` and Hibernate never creating tables; each module's tables in its own schema);
   - a database rule against the real schema (the trigger that refuses an update exists AND refuses it);
   - a behaviour that is the design (one transaction: force a failure half way, then find no partial rows; a repeated
     order id: the second answer is read from the stored redemption, not computed again).
   Put them where test files live (`src/test/...`, `tests/...`): freeze.py refuses a configuration file. A check's class
   or spec name must not equal another slice's.
2. Run `python3 {{SCRIPTS}}/check.py epics/{{SLICE}}` once from the code folder, in the foreground. This is the one
   run before the code, for the behaviour tests and your design checks together. Before the code, a design half
   should fail. One that already passes is true from an earlier slice (say which) or proves nothing (strengthen it).
   Do not change the behaviour tests: list every behaviour item that passed, by id, for the orchestrator.
3. Commit: `git add -A && git commit -m "{{SLICE}}: design checks, before the code"`.

Return: design checks written per item, the check.py counts, any design half that passed before the code with why,
and the ids of behaviour items that passed before the code.
