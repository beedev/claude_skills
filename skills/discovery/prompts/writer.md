# Writer: one module group, as an analyst writes it

Read `{{SKILL}}/prompts/_rules.md` and `{{ROOT}}/.discovery/plan.json` (the sources, their authority, the baseline
rule, the module map) first. Your group: {{GROUP}}. Read the evidence notes of its modules in
`{{ROOT}}/.discovery/evidence/<code>.md`. Open a source section only to settle a doubt.

You are the analyst for this whole area: judge, merge and choose. A requirement is one thing the new system must do
that a developer can build and a tester can check, at the grain of a good BRD: usually 6 to 20 per module, never a
row per sentence of the workshop. Fold details (numbers, exceptions, statuses) into the requirement or into a rule.
The same need said in two modules is written once, in the module that owns it, and referred to from the other.

Write `{{ROOT}}/inputs/discovery/groups/{{FILE}}`:
- `# <group title>` and two lines on what the area is for.
- For each module, `## <CODE>. <title>`: a short paragraph on what it is for and, when it helps, **How it works
  today** (two to four sentences, context only). Then a table
  `| Id | Requirement | Priority | Sources |` with ids `<CODE>-01`…, the requirement as **bold short name**: one to
  three plain sentences, the priority code (M required, S improvement the customer asked for, C nice to have,
  A assumption to confirm, D waits on a decision, X not needed, P after the MVP) and readable cites. Then
  **Business rules** (`<CODE>-BR-01`…), as a table `| Id | Rule | Sources |`: the exact rules (thresholds, bands,
  sequences, who may do what), every one with its source; a rule only our pre-sales documents state is not a rule
  but a requirement marked A.
- **Priority follows what is settled.** M only when a customer or decided source settles the whole requirement. If any
  part is still open (undefined, assumed, proposed only by us), split it: the settled outcome keeps its priority, the
  open part is its own row, D (waits on a decision) or A (our proposal to confirm).
- **The standards bind.** When the planning folder has `inputs/standards/resolved.json` (the customer's pack), a
  requirement that goes against one of its rules (a different sign-in, a component the design system does not have,
  a tool the pack does not allow) becomes a D row with a decision that names the rule; never silently rewritten.
- End the document with the line `<!-- register -->` and nothing after it. Do not write your own conflicts or
  questions section and do not number questions: they go in the JSON below, the lead puts them in the one register,
  and the assembly script prints this area's decisions and questions where the marker is (copies written by hand went
  stale once the lead corrected the register, 2026-12-12).
{{TECHNICAL}}
Then write `{{ROOT}}/.discovery/groups/{{ID}}.json` for the lead:
`{"group": "{{ID}}", "requirements": [{"id", "module", "title", "priority"}], "rules": [{"id", "text"}],
"conflicts": [{"topic", "sides": [{"says", "source"}], "proposed"}], "questions": [{"text", "to", "blocks_signoff"}],
"overlaps": [<needs this group touches that another group owns, one line each>]}`.

Return `{"group": "{{ID}}", "requirements": <count>, "rules": <count>, "conflicts": <count>, "questions": <count>}`.
