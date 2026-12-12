# One feature: its requirements, from its sources only

Read `{{SKILL}}/prompts/_rules.md` first. Your feature: {{FEATURE}}

Read all its sections with `sources.py show` (ranges are fine), and its screens' index rows. Then write
`{{ROOT}}/.discovery/features/{{CODE}}.json`:

```
{"id": "{{CODE}}", "title": "...", "group": "...", "summary": "3 to 5 sentences: what this feature is for and who uses it",
 "requirements": [{"id": "{{CODE}}-01", "title": "short", "text": "what must be possible, in the customer's terms",
                   "kind": "functional|nonfunctional", "priority": "M|S|C", "sources": ["F003-012", "I0123"],
                   "scope": "MVP|post-MVP|unclear"}],
 "rules": [{"id": "{{CODE}}-BR-01", "text": "an exact business rule (numbers, bands, who may, when)", "sources": [...]}],
 "screens": [{"ref": "I0123 or the index section", "shows": "...", "change_wish": "the customer's wish, if any"}],
 "conflicts": [{"text": "source A says X; source B says Y", "sources": [...]}],
 "questions": [{"text": "...", "sources": [...], "answer": "the answer if a source gives one, else null"}],
 "covered": ["every section id you read that served this feature"]}
```

Be exhaustive about rules: exact values, bands, limits, who may do what, what happens on decline, what is kept,
for how long. A small rule stated once in a transcript is the most valuable thing you can catch. One requirement
per need; do not repeat a rule as a requirement. Priority M unless a source says otherwise; scope from the
customer's scope sheet when it lists the item. {{KEEP_IDS}}

Return `{"id": "{{CODE}}", "requirements": <count>, "rules": <count>, "questions": <count>}`.
