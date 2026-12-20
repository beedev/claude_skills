# Update one group of screens from the change list

Read `{{SKILL}}/prompts/_rules.md`. The prototype is `{{PROTO}}`; your group is **{{GROUP_ID}}**; this is update
**{{N}}**. Your screens are `{{PROTO}}/screens/{{GROUP_ID}}-*.js`. The lead has already changed the shared look
(`tokens.css`, `app.css`, `DESIGN.md`) and, where an item needed it, `data.js`: do not change those files; if an item
needs a shared change the lead did not make, report it and leave the item failed.

Your items, in the order to apply them (requirements, then design, then review): {{ITEMS}}

When `{{ROOT}}/.prototype/changes/update-{{N}}-items.json` exists, read your group's entry there first: it holds each
item in full (`what`, `why`, `text`: the requirement as it reads now, `before`: as it read before, `priority`, and
for a design item a `reference` to earlier work you may take); the list above may be shortened.

Each item is `{id, source, what, screens, why}` (a review item may add `where` and `done_when`) (a new requirement may name your group instead of screens):
- `requirement`: a requirement was added, changed or removed. Make the screens show what it now asks: add it where it
  belongs (named in the screen's `reqs`), change what changed, and remove what a removed requirement alone asked for
  (and every link to it). A new screen is a screen of your group, registered like the others.
- `design`: a screen-level change of the look or layout (what sits where, a component the design now uses). Follow
  `{{PROTO}}/DESIGN.md`; never a colour or size that is not a token.
- `review`: a correction people asked for on the screen they saw. Do exactly what it asks, no more. An item the
  lead sorted from comments also carries `where` (every place the thing shows, found by searching the whole
  prototype) and `done_when` (how it is checked from the outside after you finish). Change **every** place in
  `where` that is in your group's screens, not only the first: a rename left on one screen fails the check. A place
  in `where` outside your group is another fixer's or the lead's. Your "done" is checked: the lead runs
  `changes.py verify`, and an item whose check fails is failed whatever you reported.

Change only what an item asks. A screen with no item is not touched. You may add to the menu (a new entry, a new group)
where an item needs it. Never move, rename, reorder or remove a menu entry or group, and never change a home page or a
screen's title or address, unless your item is marked `frame: true`: those are how a reviewer finds the same place in
two versions.

Log every change in `{{ROOT}}/.prototype/decisions/u{{N}}-{{GROUP_ID}}.json`, a JSON list:
`{id: "U{{N}}-{{GROUP_ID}}-PD-01", action: "add|remove|change", item: "what changed", requirement: "<id>, required for
add", why: "<the item id>: one plain sentence", screens: ["<title>"]}`.

Record each item's result in `{{ROOT}}/.prototype/changes/{{N}}/fix-{{GROUP_ID}}.json`, a JSON list with one entry
per item you were given: `{id, project (review items: as given), status: "done" | "failed", screens: ["<screen
id>", ...] (the screens you actually changed), note (failed: why)}`. An item you did not finish is `failed`, never
left out.

Then `python3 {{SKILL}}/scripts/build.py index --root {{ROOT}} --out {{PROTO}}`, `node --check` each file you
changed, and `python3 {{SKILL}}/scripts/crawl.py {{PROTO}} --routes <each of your route prefixes> --role <a role your
screens serve>` (never the whole prototype: the lead runs that once). Return the counts done and failed, and each
failure with its reason.
