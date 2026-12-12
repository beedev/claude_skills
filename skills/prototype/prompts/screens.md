# Build one group of screens on the kit

Read `{{SKILL}}/prompts/_rules.md`. You build the screens of group **{{GROUP_ID}}** of the prototype in
`{{PROTO}}`. The plan of your group (screens, routes, roles, requirement ids, decisions): {{GROUP}}

Read first: `{{PROTO}}/DESIGN.md` (the look, the shared components and how each persona's device shapes the
screens), `{{PROTO}}/data.js` (the roles with their devices and menus, and the
sample data: use these records; add rows to `SEED` only through your own file, see below),
`{{PROTO}}/app.css`, and the full text of each requirement you show in `{{ROOT}}/.prototype/requirements.json`
(also its rules: the rule ids starting with your modules' codes).

**Write only** `{{PROTO}}/screens/{{GROUP_ID}}-*.js` (one file per screen or a few related screens). Never edit
core.js, kit.css, data.js, index.html or another group's files. Extra sample records your screens need go at the
top of your own file: `SEED.<name> = SEED.<name> || []; SEED.<name>.push(...)` (before any screen reads them).

**The kit contract** (core.js):
```js
P.screen({
  id: 'crew-home', title: 'My learning', route: '/crew/learning',     // route params: '/courses/:id'
  roles: ['crew'],                    // role ids from data.js that may open it; [] = everyone
  reqs: ['TRG-01', 'TRG-04'],         // every requirement this screen shows
  decisions: ['D-39'],                // open decisions it depends on: the kit shows the "Proposed" banner
  // no nav: the lead's menu in data.js links the screens (rule 13)
  home: true,                         // the role's start page (one per role)
  render(params, query) { return `<h1>My learning</h1>...`; },      // an HTML string
  states: {empty: () => `<div class="state">...</div>`},            // optional, reached by ?state=empty
  actions: {                          // every data-act, data-form and data-change on the page
    sign(d, params) { P.store.update('documents', d.id, {signed: true}); P.store.log('Signed ' + d.id); P.toast('Signed'); },
    search(form) { ... },             // <form data-form="search">: gets the form's fields
    filter(value) { ... },            // <select data-change="filter">: gets the value
  },
});
```
- Buttons: `<button class="btn" data-act="sign" data-id="${doc.id}">Sign</button>`; the handler gets the
  button's `data-*` as `d`. After an action the page re-renders (return `false` to skip). Links: `href="#/route"`.
- Store: `P.store.get(name)`, `find(name, id)`, `add(name, row)`, `update(name, id, patch)`, `remove(name, id)`,
  `nextId(name, prefix)`, `log(text)` (the activity log every audited action writes to). Role: `P.role()`,
  `P.can(['manager'])`. Dialogs: `P.open(html)`, `P.close()`; a dialog's buttons use `data-act` like the page's.
  `P.toast(text)`, `P.esc(text)` (escape every value you print), `P.req('ID')` (requirement tag).
- Kit classes: `card`, `grid`, `btn` (+ `secondary`, `danger`), `pill` (+ `ok`, `warn`, `bad`), `banner info`,
  `state`, tables; plus the components DESIGN.md names in app.css.

**Design each screen**, from the people in `{{ROOT}}/.prototype/people.json`: what they came to do, the main task
first, on their device first (rules 11 and 12): a crew member's screen is designed at 390 pixels, then widened. Show the rules as the person meets them ("You can't sign: this document needs your manager's approval first",
with who can override). A role that may see a page but not act sees the controls disabled with the reason.

**Check before you return:** `node --check` each file you wrote. Then
`python3 {{SKILL}}/scripts/build.py index --root {{ROOT}} --out {{PROTO}}` and
`python3 {{SKILL}}/scripts/crawl.py {{PROTO}} --routes <each of your route prefixes> --role <one role your screens
serve>` (once more for a second role if your screens differ by role; never the whole prototype: it takes too long;
it crawls each role in its own device) and fix every dead control, not-found link and script error it reports. Look
at your primary screen once, at the width of its people's device (phone 390, tablet 820, desktop 1360):
`python3 {{SKILL}}/../planner/scripts/proto_walk.py shot {{PROTO}} "#<route>" {{ROOT}}/.prototype/shots/{{GROUP_ID}}.png --width <width> --do "choose:View as=<role name>"`.
Nothing may scroll sideways at that width.

Return: the screens you built (id, route, reqs), requirement ids of your group you could not place and why, and
any decision you depended on.
