# Builder step 2b: review a definition of done

You did not write this DoD. Read `{{CODE}}/epics/{{SLICE}}/dod.json`, `dod.md` (with its design section), `ready.md`, and the slice's section in
`{{PLANNING}}/docs/deliverables/delivery-plan.md` with its stories' acceptance cases in
`{{PLANNING}}/docs/deliverables/acceptance-tests.md`.

Report a problem for each of these, with the item id or the missing source id:
1. A story of the slice, a "Done when" statement, or a "who may / refused" rule with no item.
2. An item with no check, or a check that cannot decide it (a command that always passes, a manual item a machine could check).
3. An item outside the slice's scope (its story belongs to a later slice).
4. A check that contradicts ready.md (e.g. assumes a decision ready.md did not take).
5. A statement a developer could not act on (vague: "works well", "is secure"), or an item without a `name` a person
   understands at first sight (at most 70 characters).
6. No engineering item "documentation" whose check is `python3 scripts/doc_check.py` (always a blocker).
8. A status code, error code or field that differs from the operation in the API files, or an item naming a code
   without the operation it comes from (major).
7. No engineering items for identity (`eng_check.py`) and versions (`stack_check.py`) (always a blocker).
9. `python3 {{SCRIPTS}}/sources.py check epics/{{SLICE}} {{PLANNING}}` (from the code folder) does not print "ok": a
   binding document with no row, or an id that applies but no item cites (blocker).
10. A story item whose statement is not its acceptance case as written in `acceptance-tests.md` (reworded: major).
11. A design half that contradicts its source (open the cited document: an answer, a table, a contract, a DS entry),
    a design line with no source, or a design check that cannot decide it (major). A design that ignores what the
    code folder already has from earlier slices (major).
13. `dod.md` is not the descriptive document of the DoD prompt: a missing section of the ten, a level left silent
    instead of "nothing changes", jargon a person cannot follow, or check commands in the text (major).
14. The two disagree: an item of `dod.json` that `dod.md` does not describe, or something `dod.md` promises (a rule,
    an error, a screen state) that no item of `dod.json` checks and that is not marked as context only (major).
12. Read two binding documents the sources table says are "nothing for this slice": if something in them does apply,
    that is a blocker.

Answer JSON: `{"pass": <true if no blocker or major>, "issues": [{"severity": "blocker|major|minor", "item": "...", "problem": "...", "fix": "..."}]}`.
