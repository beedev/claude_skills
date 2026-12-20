---
name: prototype
description: The prototype stage of an Elixa project, after Inputs and before the planner. Makes a clickable prototype from the requirements in effect (a discovery BRD, stories, a customer Excel or a supplied requirements file) when none exists, or takes the supplied one; checks every prototype against the requirements in both directions; designs it per persona, each in its own form factor (phone, tablet or desktop) with a menu built around what that person does; updates it with no confirmation (adds what the requirements need, removes what none asks for; a supplied one in a copy); checks it by script (a crawl per persona on its device, layout per device, the menu rules, the rules that hold everywhere) and by blind walkers, then hands it to a person for a walkthrough; logs every decision and the time of every step. Use for "/prototype run", "/prototype update" (apply what changed since: the design from Figma, review comments, BRD edits, with a "Changes on this screen" footer), "/prototype resume" (go on from a stopped run's files), "/prototype status" or "/prototype stale" in a planning folder.
---

# /prototype: the requirements made clickable, and checked

**What it is for.** The prototype decides most of a product's experience: the builder builds what it shows. This
stage makes it as soon as there are requirements, checks it against them, and hands the planner a prototype that
shows every requirement that needs a screen and nothing else (design: Elixa
`docs/elixa/PROTOTYPE-STAGE-DESIGN-2026-12-12.md`).

**How it works: one mind designs, many hands build, a person judges.** You, the lead designer, hold the whole
product: the people and the device each uses, the look, the frame (each persona's menu, the header, the device
frame), the data and the screen map. Builders, one per screen group, build their screens in parallel on a shared kit
(router, one data store, roles with their devices and menus, requirement footers, decision banners, states, the
phone and tablet frames). Scripts check what a machine can: the crawl, the layout on every device, the menus, the
rules that hold everywhere, the coverage. Blind walkers use it as each kind of person on their own device. Fixers
close the gaps in one pass. Then a person walks it through: that is the gate a script cannot be.

**What it does not do: prove business rules on the mock.** A prototype is a static mock that exists so people agree
what to build. A rule "proven" on the mock proves only the mock; the builder proves it on real code. So there are no
rule tests per screen (a run may ask for them with `tests: true`). Each requirement in the coverage names its screen
and spells out the rule, for the planner and builder to test properly.

## Files

`SKILL_DIR` is the real folder of this file (resolve symlinks). `PLANNER` is `SKILL_DIR/../planner`.

| File | What it is |
|---|---|
| `prototype.js` | the workflow, three entry points: `build` (one builder per group, Sonnet), `walk` (one walker per role, on its device), `fix` (one fixer per group, Sonnet). Start it only by `scriptPath` |
| `kit/` | `core.js`, `kit.css`, `index.html`: the base every prototype made here stands on: the router, the store, the roles, each role's device (the Device switch, the phone and tablet frames) and menu (a side menu on desktop, a bottom tab bar on phone and tablet), the Connection switch, the prototype controls bar |
| `prompts/` | `_rules.md` (every agent), `screens.md`, `tests.md`, `walk.md`, `fix.md` |
| `scripts/requirements.py` | `collect` the requirements in effect; `check` them before anything is designed |
| `scripts/build.py` | `init` (lay down the kit), `copy` (working copy of a supplied prototype), `index`, `bundle` (one file) |
| `scripts/crawl.py` | per role, in the role's own device: every screen, every control, every form; dead controls, broken links, script errors |
| `scripts/assertions.py`, `merge_tests.py` | the checks of the whole app: LAYOUT (each persona in each of its devices), PHONE (phone personas' screens feel like a phone app), MENU (each persona's menu), NEVER_SHOW; plus any tests in `tests/` |
| `scripts/coverage.py` | requirement → screen and screen → requirement: COVERAGE.md, coverage.json, coverage.xlsx |
| `scripts/finish.py` | `time` (a step starts), `log` (the decision log), `manifest` (what it was made from, with each step's minutes), `stale` |
| `scripts/changes.py` | `detect` (what changed since: requirements by id, review exports, design files), `check` (the change list), `finish` (results, `changes.js` for the footer, the sources kept), `snapshot` |
| `scripts/frame.py` | `read` (each role's menu, home page, every screen's title and address) and `check` (against the version before: a move no `frame: true` item asked for fails; `changes.py freeze --kind update` refuses it). `changes.py rollback --v N` takes back the newest version when it is neither approved nor the build's: kept aside in `.prototype/rolled-back/`, the working prototype and the next update's "before" put back to version N-1 |
| `prompts/update.md` | the fixer of a prototype update: one group's items of the change list |

**Commands.** Run every script as `python3 <full path> ...`, one command per call: no `cd`, no `&&`. An Elixa
install puts its Python first on the PATH. Playwright with Chromium is needed (the crawl, the tests, the coverage).

**Where things go.** The current folder is the planning folder. `.prototype/` holds the working files. The
prototype is `prototype-generated/` when made here, `prototype-updated/` when it is a supplied one's copy.

## /prototype run

1. **Tell Elixa:** `python3 PLANNER/scripts/elixa_run.py start prototype "/prototype run"`; between steps
   `elixa_run.py check "<step>"` (exit 3: a person asked to stop; stop there). At the start of every step also run
   `python3 SKILL_DIR/scripts/finish.py time --root <planning folder> --step <step name>` (requirements, design,
   build, check-before, walk, fix, check-after, finish), and `--step end` last.
2. **Requirements:** `python3 SKILL_DIR/scripts/requirements.py collect --root <planning folder>`. Exit 2 (none):
   tell the person the three routes it prints (a `codeloom_notify` kind ask when linked) and stop. Then write
   `.prototype/people.json` from the inputs: the kinds of people who use it, `[{id, name, what, situations, device,
   devices, device_reqs}]` (situations: from discovery's `.discovery/plan.json` when it exists, else two or three per
   person in their own words, marked assumed). **The form factor is part of the persona:** `device` is what these
   people mainly use (phone, tablet or desktop), `devices` every one they use, `device_reqs` the requirement ids that
   say so ("mobile first", "crew on their own phones", "a tablet passed round", "shared office PCs"). When the inputs
   say nothing, desktop, marked assumed. Then `requirements.py check`; FAIL: report what it says and stop. Never guess
   requirements.
3. **Which prototype.** A supplied prototype is the `prototype` input (`codeloom_planner_get_input_locations`, or
   `.elixa/planner.json` `paths.prototype`): a folder holding an app (an index.html, at its top or in a part
   such as `staff/`), or screenshots with a screen map (`screens.json`, a design map), or both, as captured by
   hand from a site. Supplied: it is not made again.
   `python3 SKILL_DIR/scripts/build.py copy --from <supplied> --out <planning folder>/prototype-updated` and go to
   step 6 with it as PROTO (when Figma is set and newer than the code, first say so in the report: the planner's
   Figma refresh brings it up to date). Not supplied: PROTO = `<planning folder>/prototype-generated`, step 4.
   **Made before** (`.prototype/manifest.json` exists): **stop and run `/prototype update` instead** (it records
   what changed and why, for the footer; a run here would take the changes in without a record). The rest of this
   paragraph is how prototypes were updated before 16 Dec 2026, kept for a run that has no change to record:
   **made before** (`prototype-generated/` has `.prototype/manifest.json`): it is updated, never made again - its
   screens, flows and logged decisions are the person's reviewed work. Copy it aside first
   (`prototype-generated-<date>/`), then in step 4 only bring `PROTO/DESIGN.md`, `tokens.css`, `app.css` and the
   frame up to date with the inputs that changed (`finish.py stale` names them: a new design system or its page
   patterns, new requirements), keep data.js and plan.json, skip step 5, and go on from step 6 with the mode `updated`.
   The fix pass carries the changes into the screens.
   **A website address** (the input is `http://` or `https://`, not a folder): it is checked like any supplied one,
   never taken on sight (Elixa ONE-LANE-DESIGN-2026-12-13; CRM rerun 3 planned on a login page). Walk it per persona
   with Playwright as far as it opens without signing in (never ask for, read or type a password); PROTO =
   `<planning folder>/prototype-updated`; save each screen reached as `PROTO/screens/<id>.png` and write `.prototype/screen-map.json`
   from the walk; then step 6's coverage. When the screens reached leave Must requirements unshown because the site
   stops at a sign-in, end the run `failed` (step 10) with the coverage, and one `codeloom_notify` kind ask: give
   the prototype as a folder (or a build with sample data), or let the stage make one. A site that shows its
   screens goes on to steps 7 to 10 like a folder.
4. **You design it** (the step that decides the quality). Read the requirements, the people, every look input
   (first the `design-system` entry of Elixa's Documents, `codeloom_planner_get_input_locations` → `given`, type
   `design-system`: Elixa decides it once, the pack's DESIGN.md with origin `standards`, `binding` false meaning the
   Elixa default's neutral one, which keeps the "Design system assumed" banner; Elixa
   docs/elixa/DOCUMENTS-AGGREGATOR-DESIGN-2026-12-13.md. Without Elixa, or with no such entry,
   rule 7 of `_rules.md`, in this order: the standards pack, `inputs/standards/resolved.json` with the DESIGN.md it
   names (an org pack's DESIGN.md is binding; the Elixa default's neutral one keeps the "Design system assumed"
   banner); then the design-system DESIGN.md (the `design-system` input location, else
   `inputs/design-system/DESIGN.md`); Figma through its MCP tools; discovery's
   `inputs/discovery/design.md`) and `PLANNER/docs/patterns/ui-patterns.md`. Then
   `python3 SKILL_DIR/scripts/build.py init --root <planning folder> --out PROTO --name "<product name>"` and write:
   - `PROTO/DESIGN.md`, the design document a designer would hand over: the personas and the device each uses, and
     how that shapes their screens (phone people's screens are designed at 390 pixels first, then widened); each
     persona's menu and why it is ordered that way; the principles (from the requirements and the people, each with
     the requirement ids it serves), the colour and type tokens with their contrast ratios (the
     supplied design system's, or ours marked "no design system supplied"), the shared components and patterns, and
     each screen: who it is for, what it shows, its requirement ids, its states, and the decisions it waits on;
   - `PROTO/tokens.css` (custom properties: `--primary`, `--accent`, `--accent-light`, `--bg`, `--surface`,
     `--border`, `--border-strong`, `--text`, `--muted`, `--success`, `--success-bg`, `--warn`, `--warn-bg`,
     `--error`, `--error-bg`, `--font-head`, `--font-body`) and `PROTO/app.css` (the shared components DESIGN.md
     names, built once so every group uses the same ones, including the phone parts: rows (`P.row`), cards, a sticky
     action bar; responsive by `@container app`, never `@media`, rule 12; icons by `P.icon`, never emoji, rule 14);
   - `PROTO/data.js`: `APP_NAME`, `ROLES` (`[{id, name, device, devices, menu}]`, one per kind of person, plus an
     admin when the requirements have one; `device` and `devices` from people.json) and `SEED`: every record the screens share, real in shape (rule 6), with the worst
     cases on purpose (the longest name, an overdue item, an empty list) and an `activity` list;
     - **each role's `menu`, designed around what that person comes to do, never the system's modules:**
       `[{label, icon, sub, to: '<screen id>'} | {label, icon, sub, items: ['<screen id>' | {screen, label, sub}]}]`.
       Their own things first ("Me", "My team", "My learning"); their words, not the requirement's module names;
       a phone or tablet person gets at most 5 top entries (the last is usually "More"), a desktop person at most
       8; no group with one item (make it a direct entry); nothing the header already holds (sign out,
       notifications, profile); a program name (`PROGRAM_NAMES`, e.g. an onboarding journey's brand name) always
       with a plain `sub`. The MENU check fails the run on any of these;
     - `EVERYWHERE`: the requirement ids that hold across the whole app, not on one screen (mobile first, works on
       phones, white label, menus by permission, crew-friendly names): **never place them on a screen**; each is
       proven by a check: `LAYOUT_REQS` (the ids LAYOUT proves: no sideways scroll for any persona on any of its
       devices), `MENU_REQS` (the ids MENU proves), or a `NEVER_SHOW` entry. One with no check that fits goes in
       coverage-notes.json with the reason;
     - `CONNECTIONS` (`[{id, label}]`, e.g. Online, Ship has no internet, This device lost Wi-Fi) when the
       requirements make offline work normal: screens show each state through `P.connection()`;
     - when the requirements give each
     customer company its own brand or forbid the vendor's name (white label), `brandName(P)` returning the current
     user's company platform name; and `NEVER_SHOW`, one entry per requirement that must hold on every screen and can
     be read on it (`[{id, words, roles, req, why}]`, e.g. the vendor's name for tenant roles): the tests check every
     screen for it;
   - `.prototype/plan.json`: `groups` (4 to 8, as a person would split the product, each `{id (short, lower-case),
     title, modules, screens: [{id, title, route, roles, reqs, decisions, purpose}]}`), with every requirement of
     priority M, S, D or A on a screen, except the `EVERYWHERE` ids; a requirement no screen can show (back end, sync, migration, performance,
     post-MVP, pending a decision with no screen) goes instead into `.prototype/coverage-notes.json` with its status
     and reason (see `coverage.py`). Decisions: the open ones a screen depends on, from requirements.json.
5. **Build:** `Workflow({scriptPath: "SKILL_DIR/prototype.js", args: {step: "build", root, skillDir: SKILL_DIR, proto:
   PROTO, groups}})`. The builders build their groups in parallel, on Sonnet.
6. **Check, before:** run, one per call: `build.py index --root <root> --out PROTO`, `merge_tests.py PROTO`,
   `crawl.py PROTO --role <id>` once per role, as parallel background commands (the one whole-prototype crawl;
   each role in its own device), `assertions.py PROTO` (LAYOUT, PHONE, MENU, NEVER_SHOW, and DESIGN for each page pattern the design tags), `coverage.py --root <root> --proto PROTO --label before`. For a supplied
   prototype not built on the kit, crawl and tests do not apply (say so in the report); write
   `.prototype/screen-map.json` (`[{id, title, route, roles, reqs}]`, from walking it) for the coverage.
7. **Walk:** `Workflow({scriptPath, args: {step: "walk", root, skillDir, proto: PROTO, roles: <people.json>}})`. Each
   walker uses its persona's device. While they walk, fix what is yours: a failing MENU is your data.js; fix it now.
8. **Update, with no confirmation.** Build the work per group from the results: `missing` (coverage MISSING ids, by
   module), `remove` (screens without a requirement, and ids no requirement has), `layout` (LAYOUT's, PHONE's and DESIGN's screens, by
   group, with each PHONE reason), `dead` (crawl), `failing` (tests), `findings` (walks: blocker and major). Then `Workflow({scriptPath, args: {step: "fix", root, skillDir, proto:
   PROTO, work: [{group, work}]}})`. One pass, no loop.
9. **Check, after:** step 6 again with `--label after`; then `finish.py log --root <root> --proto PROTO` and
   `build.py bundle --out PROTO`. A Must still FAILING or MISSING after the fix pass, or a DESIGN check still failing (the supplied design's
   page patterns are as binding as its colours): fix it yourself, check once more, and if it still fails the run ends `failed` with what fails (step 10): a prototype that breaks a Must is not
   handed over as done. Other gaps stay in COVERAGE.md and the report, with the reason.
10. **Finish:** `changes.py snapshot --root <root>` (what this prototype is made from: the next update compares
    against it), `finish.py manifest --root <root> --proto PROTO --mode made|updated [--supplied <path>]`, then
    (after the bundle below) `changes.py freeze --root <root> --proto PROTO --v 1 --kind baseline`: the baseline,
    version 1, kept for good with every input it was made from (Elixa's Prototyping page), then
    `elixa_run.py finish done "<coverage after line>"` (or `failed "<the Musts that fail>"`). When linked to Elixa,
    one `codeloom_notify` kind report: the screens, each persona with its device and menu, the coverage before and
    after (Musts shown, failing, missing), the crawl per role, the checks, the decisions (added, removed, changed),
    each step's minutes, what is left, and **the walkthrough**: the file to open
    (`PROTO/prototype.html`, one file), and per persona what to try on which device. The person's walkthrough is the
    gate: their findings come back as the next run's input.

**Speed.** Builders run in parallel, walkers in parallel, fixers in parallel; the crawls run one process per role.
You write the design, the data, the frame and the plan, not the screens. Do not add steps or loops.

## /prototype update

Applies what changed since the newest version, from any of four sources (requirements, design, review exports, and
changes a person typed on Elixa's Prototyping page), makes the next version and writes on each screen what changed
and why (Elixa docs/elixa/PROTOTYPE-UPDATE-DESIGN-2026-12-16.md, PROTOTYPING-DESIGN-2026-12-16.md). The first
prototype is the baseline, version 1; each update makes the next version, never a new prototype. PROTO is the
manifest's `prototype`. No `.prototype/versions/1/` yet (made before 16 Dec): first `changes.py freeze --root <root>
--proto PROTO --v 1 --kind baseline --note "recorded at the first update"`.

1. **Tell Elixa:** `elixa_run.py start prototype "/prototype update"`; `elixa_run.py check "<step>"` between steps;
   `finish.py time --step <name>` at each (detect, design, sort, list, update, check-after, verify, finish), `--step
   end` last.
2. **Detect:** `python3 SKILL_DIR/scripts/changes.py detect --root <root>`. Exit 1 (nothing waits): finish `done`
   "nothing to update". Exit 3 (the requirements cannot be compared: their source changed, or most ids are new): end
   `failed` with what it printed and a `codeloom_notify` kind ask; never build a list of hundreds of items. Exit 0:
   read `.prototype/changes/pending.json` (`next` is the version this update makes: N). `pending.comments` are the
   review comments nobody sorted (an export with an "Every comment" section, Elixa
   docs/elixa/PROTOTYPE-REVIEW-COMMENTS-DESIGN-2026-12-20.md): you sort them in step 4. An older export without that
   section lists its unsorted comments in `notes` only: they are not read; say so in the report.
3. **Design, by you, before any fixer** (when `design.changed`): when Figma frames changed (`design.frames`), read
   them and write what they change into `inputs/design-system/DESIGN.md`, each change naming its frame (a
   customer's standards pack is never edited: where Figma and the pack disagree on a colour, type, spacing or
   component, the pack wins and the item is held with both sides); run detect again. Then bring `PROTO/DESIGN.md`,
   `PROTO/tokens.css` and `PROTO/app.css` (and `data.js` when an item needs it) up to the new design yourself: these
   files are shared by every group, so no fixer touches them. With no earlier copy (`design.first`), compare the
   design files with `PROTO/DESIGN.md` and `tokens.css` and list only what differs.
4. **Sort the comments, by you** (when `pending.comments` is not empty; no helper does this, it is one judgment):
   read each comment with what the reviewer saw (its screen and `screens`, `persona`, `device`, `address`,
   `in_view`), open that screen in PROTO, and give it one outcome: `change` (the prototype should change), `hold` (it
   changes what the product does: needs a BRD change first), `question` (unclear, or a choice only the customer can
   make: write the question with your proposed reading), `looks good`, or `declined` (a test comment, a duplicate of
   a decided point, out of scope: say why). Comments that ask for the same thing share one item. For each `change`,
   **search the whole prototype** (`grep -rn` in `PROTO/screens/`, `PROTO/data.js`, the menu) for every place the
   thing shows, not only the screen the reviewer was on (a rename asked on one screen is a rename everywhere it reads
   the same), and write the item as `{id: "R-N.<k>", source: "review", project, comments: [ids], what (the change,
   in plain words), where (every place found: "screen: what is there"), done_when, screens (every screen id in
   where), action: "apply", why (the comment ids and, when it touches a requirement, which)}`. **done_when** is the
   test of done: `{type: "absent", text}` for words that must be gone, `{type: "present", text}` for words that must
   show, each with `role` (the role id) and `screens` when it is not everywhere, and `regex: true` when the text is a
   pattern; `{type: "person", what}` for what only an eye can judge (a layout, "more engaging"). Never check for a
   requirement or decision id (`D-30`, `HOM-15`): ids show only when the prototype bar's "Requirement ids" is on,
   and checks read the page as a person sees it. Scripted checks run
   on the visible text of every screen whose address needs no record id, per role and device: text that shows only
   after a click (a tab, a dialog) or only on a record's page is a person check. Every comment goes in the list's
   `comments`: `[{id, project, outcome, item (change and hold: the item's id), why (question: the question;
   declined: the reason; others: one line)}]`. A comment already sorted on the review site (in an F-item, or
   declined there) is the person's decision: the F-item comes through `pending.review` as before; give it `where`
   and `done_when` too.
5. **The change list:** write `.prototype/changes/N.json`, `{n: N, at, items: [{id, source: requirement|design|review,
   ref, what, screens, scope, group (a new screen's group), project (review items), action: apply|hold, why, lead (true for
   a design item you applied in step 3)}]}`. **scope** is `shared` when the change was made once to a part many screens use
   (a chart, the cards, the top bar, a token: the footer folds these into one line and "What's new" lists them once) or
   `screen` when it belongs to the screens it names; `screens` names every screen it shows on, `["*"]` for all of them
   (a top-bar change): every pending requirement, review item and typed change (`pending.typed`,
   source `change`, its own id `C-<k>`), and one design item `D-N.<k>` per design change. **Hold** a review item that would change what the product does (a new capability, a rule
   dropped) and say which BRD change it needs; never apply it. The same rule holds for a typed change. **The frame does
   not move unless a change asks for it** (Bharath, 16 Dec: a reviewer compares two versions in the same place): the
   menus (groups, entries, their order), each role's home page, and every screen's title and address stay as in the
   version before. An item may change them only when its words name that navigation change (a requirement edit, a
   typed change or a review item such as "move Headcount under People"); mark it `frame: true`. A vague item
   ("restructure the menu", "make it cleaner") changes no frame: apply what it says plainly (the card colour) and put
   the rest in the report as a question with your proposed reading. A design pattern (DESIGN.md: "a short top level")
   changes how the menu looks, never what is in it. **Adding is free; reorganising is not** (Bharath, 16 Dec): a new
   entry or a new group needs no item, wherever an item needs it; moving, renaming, reordering or removing an existing
   entry or group does.
   A review item whose screen title matched two screens
   (`ambiguous`): pick the screen. Questions (`pending.questions`) go in the report, not the list. Add the step 4
   items and the `comments` list. Then `changes.py check --root <root> --n N` until OK (it refuses a list that leaves
   out a comment, a comment outcome with no item or reason, and an applied review item with no `where` or
   `done_when`).
6. **Copy aside** PROTO to `<PROTO>-<date>/` (the comparison), and `build.py refresh-kit --out PROTO` (the footer).
7. **Update:** `Workflow({scriptPath: "SKILL_DIR/prototype.js", args: {step: "update", root, skillDir: SKILL_DIR,
   proto: PROTO, n: N, items: [{group, items}]}})`, each group's applied items in the order requirements, design,
   review (a screen id's group is its file's prefix in `PROTO/screens/`). A review item goes to every group its
   `where` touches, with its `where` and `done_when`: each fixer changes the places in its own group. A place in a
   shared file (`data.js`, the menu) you change yourself before the Workflow, as with the design.
8. **Check, after:** `/prototype run` step 6 with `--label after`, then `finish.py log --root <root> --proto PROTO`.
   A Must failing or missing after the update: fix it yourself, check once more; still failing ends the run `failed`.
   Then **from the outside**: `changes.py verify --root <root> --proto PROTO --n N` runs every item's scripted
   `done_when` on what each screen shows; a FAIL is fixed by you once (the place it names), then verify again; a
   fixer's "done" never stands against a failed check. A check may be rewritten after verify only when the check
   itself was wrong (it looked for something a person never sees), never to make a change pass; the report lists
   every check rewritten after verify, before and after, with the reason. `changes.py compare --root <root> --proto PROTO --n N`
   compares every screen with version N-1: screens that changed with no item naming them, pages that now scroll
   sideways, and tables that now hide a column behind a sideways scroll; it writes the before-and-after page
   `.prototype/changes/N/compare/index.html`. Open each flagged screen's pictures: a change no item asked for, or a
   column pushed out of sight, is put back or fixed by you (then verify and compare again); what you leave goes in
   the report with the reason. The page is the update's report for the customer, one file with the pictures inside
   (Bharath, 20 Dec): the counts, the questions with your proposed answer, the held items and what blocks each,
   looks good and declined, the changes with no picture, what a person must look at, then each screen with what was
   modified there and who asked. It prints the item's `what` and the comment's `why` as written, so write both in the
   customer's words: no file names, function names or screen ids.
9. **Finish:** `changes.py finish --root <root> --proto PROTO --n N` (an item no fixer reported is failed, never
   done), `build.py bundle --out PROTO`, `finish.py manifest --root <root> --proto PROTO --mode update --version N`
   (the baseline's facts are kept), `changes.py freeze --root <root> --proto PROTO --v N --kind update` (it runs
   `frame.py check` and refuses a version whose frame moved with no `frame: true` item: put the menu, home page or
   screen name back as in version N-1, bundle again and freeze again; never mark an item `frame: true` to get past
   it), then
   `elixa_run.py finish done "<counts>"` (or `failed`). When linked to Elixa, one `codeloom_notify` kind report: the
   counts per source, each held item with the BRD change it needs, the questions, the failures, the screens to look
   at, and that the footer shows under "Changes" in the prototype bar. `finish` marks an applied item with scripted
   checks `done` only when verify passed it (else `failed`, with the check), lists its person checks as `look`, and
   carries compare's findings (`unexplained`, `layout`). **The report has one line per review comment** (its id, the
   reviewer's words shortened, the outcome, the item and its status, or the question or reason), then the items a
   person must look at with what to look at, and the link to the compare page.

**Resume of an update:** from step 2's `pending.json` and `.prototype/changes/N.json` when they exist; step 7 with
`done` `update:<group>` for each `.prototype/changes/N/fix-<group>.json`.

## /prototype resume

A run that stopped part-way (the watcher stops a session silent for 15 minutes; a usage limit) goes on from its
files. Step 1, then `build.py refresh-kit --out PROTO` (the kit's fixes reach the prototype; screens are kept). Then
skip what exists: requirements and people (step 2), DESIGN.md, data.js and plan.json (step 4: read them; add each
role's `device`, `devices` and `menu`, `EVERYWHERE`, `LAYOUT_REQS`, `MENU_REQS`, `brandName` and `NEVER_SHOW` to
data.js when they are missing). Step 5 with `done`: `build:<group>` for each group with files in `screens/` named
after it. Then step 6
unless `.prototype/coverage-before.json` exists; step 7 for the roles without `.prototype/walk-<role>.md`; step 8 with
`done` `fix:<group>` for each `.prototype/decisions/<group>.json`; steps 9 and 10. Nothing written is redone.

## /prototype status

Print `.prototype/manifest.json`'s counts and `finish.py stale`.

## /prototype stale

`python3 SKILL_DIR/scripts/finish.py stale --root <planning folder>`: CURRENT, or the inputs that changed since the
prototype was made. Elixa offers a new run when it is stale.

## What this stage never does

- Make a prototype from no requirements, or guess requirements to fill a gap.
- Edit a supplied prototype in place, or a Figma file.
- Keep a capability no requirement asks for (it is removed and logged, so a person can bring it back as a
  requirement).
- Present a proposal that waits on a customer decision as agreed (the banner says so).
- Send the customer's material to any outside service.
