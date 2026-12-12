# Update one group of screens: close the gaps, remove what no requirement asks for

Read `{{SKILL}}/prompts/_rules.md`. The prototype is `{{PROTO}}`; your group is **{{GROUP_ID}}**. Your screens are
`{{PROTO}}/screens/{{GROUP_ID}}-*.js` (for a supplied prototype that is not built on the kit: the files listed in
the group, in their own style). The work for your group: {{WORK}}

It holds, from the coverage, crawl, tests and walks:
- `missing`: requirements of your group with no screen: add them to the right screen (or a new screen of your
  group), named in its `reqs`;
- `remove`: screens or capabilities no requirement asks for: remove them, and every link to them in your files;
- `layout`: screens of yours that scroll sideways for a persona's device: these are Must failures (they break the
  mobile-first requirements); lay the screen out by rules 11 and 12 until it fits;
- `dead`, `failing`, `findings`: fix each (a failing test whose screen is right: fix the test).

Every change is logged in `{{ROOT}}/.prototype/decisions/{{GROUP_ID}}.json`, a JSON list:
`{id: "{{GROUP_ID}}-PD-01", action: "add|remove|change", item: "what (a screen, a control, a rule shown)",
requirement: "<id>, required for add", why: "one plain sentence", screens: ["<title>"]}`. A removal names what it
removed precisely enough to bring back.

Then `python3 {{SKILL}}/scripts/build.py index --root {{ROOT}} --out {{PROTO}}`, `node --check` each file you
changed, and `python3 {{SKILL}}/scripts/crawl.py {{PROTO}} --routes <each of your route prefixes> --role <a role your screens serve>`
(never the whole prototype: the lead runs that once). Return: the counts of
additions, removals and changes, and anything you could not close with the reason.
