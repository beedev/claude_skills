# Reader: collect the evidence for one module

Read `{{SKILL}}/prompts/_rules.md` and `{{ROOT}}/.discovery/plan.json` (the source codes and authorities) first.
Your module: {{MODULE}}. Read every section it lists (`sections`) and its screen-index rows, and nothing else unless a
section points to another place for the same subject.

You do not write requirements. You collect what the sources say, faithfully, for the writer who will. Write
`{{ROOT}}/.discovery/evidence/{{CODE}}.md`:

```
# {{CODE}} evidence
## <subject in the customer's words>
- WANTED | KEEP | TODAY | DECIDED | QUESTION | CONFLICT: <what is said, one or two sentences; exact numbers,
  names, statuses, timings, thresholds> — <readable cite> [<section id>]  "<the shortest exact quote that proves it>"
```
WANTED = they want it in the new system; KEEP = they want today's behaviour kept; TODAY = only a description of the
old system; DECIDED = settled in a decided source; QUESTION = asked and not answered; CONFLICT = two sources
disagree (give both lines). Keep every concrete detail (a number, a rule, an exception); drop greetings and
repetition. One line per fact; the same fact said twice is one line with both cites.
End with `## Read, nothing to note` listing the section ids that held nothing for this module.

Return `{"module": "{{CODE}}", "facts": <count>}`.
