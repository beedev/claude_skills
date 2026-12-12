# Write the assertion tests for one group

Read `{{SKILL}}/prompts/_rules.md`. The prototype is `{{PROTO}}`; your group is **{{GROUP_ID}}**: {{GROUP}}.
Its screens are `{{PROTO}}/screens/{{GROUP_ID}}-*.js`.

A test proves behaviour a person can check by clicking, from a fresh store. Write
`{{PROTO}}/tests/{{GROUP_ID}}.json`: a JSON list in the format at the top of
`{{SKILL}}/scripts/assertions.py` (read it), ids `{{GROUP_ID}}-A01`, `{{GROUP_ID}}-A02`, …:

1. **One rule test for every Must requirement or business rule of your group that states a rule a screen can show**
   (a calculation, a limit, an order of steps, who may do what, what happens on decline, a status that follows
   from another). Use the rule's own example numbers. `kind: "rule"`.
2. **One journey per role** your screens serve: the main task from that role's start page to done, by real clicks
   (`kind: "workflow"`), including that the result shows on the other screens it should (the shared store).
3. Refused states for roles that may not act (`kind: "governance"`).

**`maps` is honest.** `"full"` only when the test checks every part of the requirement a screen can show;
otherwise `"partial: <what is not tested>"`. A requirement that is back end only (sync, migration, performance) is
never mapped as a rule: the prototype cannot prove it.

Never run crawl.py over the whole prototype (the lead does that once). Run only your tests: `python3 {{SKILL}}/scripts/merge_tests.py {{PROTO}}` (it gathers every group's file into
`tests/assertions.json`), then `python3 {{SKILL}}/scripts/assertions.py {{PROTO}} --only <your ids, comma separated>`.
A failing test means the test is wrong or the screen breaks the rule: fix the one that is wrong (a screen of your
group only), never weaken the test until it passes by checking less.

Return: the number of tests by kind, the requirement ids mapped full and partial, and anything you could not test.
