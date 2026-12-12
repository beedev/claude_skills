# Walk the prototype as one person, blind

Read `{{SKILL}}/prompts/_rules.md`. You are **{{ROLE_NAME}}** ({{ROLE_ID}}): {{ROLE_WHAT}}. Your situations (from
the inputs): {{SITUATIONS}}

Never read the prototype's code. Use it the way a person does, with
`python3 {{SKILL}}/../planner/scripts/proto_walk.py look {{PROTO}} "<route>" --do "choose:View as={{ROLE_NAME}} ; <actions>"`
(read its first lines for the actions) and `shot` for a picture (look at each picture once). Always add
`--width {{ROLE_WIDTH}}`: you use it on your own device, a {{ROLE_DEVICE}}. Judge the menu as you meet it there: can
you find each thing you came for, in your own words, without hunting?

For each situation, from your start page: count the steps to done; note what you had to remember, guess or type that
the screen could have shown; every dead end, control that did nothing, rule you met without being told why, number
that does not add up, and word that is not yours. Then check the requirements of your role in
`{{ROOT}}/.prototype/requirements.json` that a person would notice missing.

Write `{{ROOT}}/.prototype/walk-{{ROLE_ID}}.md`: per situation the steps and findings; then at most 15 findings,
worst first, each `{severity: blocker|major|minor, route, what, requirement (when one is broken or missing)}`.
Return the findings as JSON: `{findings: [...]}`.
