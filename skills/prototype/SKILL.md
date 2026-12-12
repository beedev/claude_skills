---
name: prototype
description: The prototype stage of an Elixa project, after Inputs and before the planner. Makes a clickable prototype from the requirements in effect (a discovery BRD, stories, a customer Excel or a supplied requirements file) when none exists, or takes the supplied one; checks every prototype against the requirements in both directions; updates it with no confirmation (adds what the requirements need, removes what none asks for; a supplied one in a copy); proves it with a crawler per role and assertion tests per rule; logs every decision. Use for "/prototype run", "/prototype resume" (go on from a stopped run's files), "/prototype status" or "/prototype stale" in a planning folder.
---

# /prototype: the requirements made clickable, and checked

**What it is for.** The prototype decides most of a product's experience: the builder builds what it shows. This
stage makes it as soon as there are requirements, checks it against them, and hands the planner a prototype that
shows every requirement that needs a screen and nothing else (design: Elixa
`docs/elixa/PROTOTYPE-STAGE-DESIGN-2026-12-12.md`).

**How it works: one mind designs, many hands build.** You, the lead designer, hold the whole product: the people,
the look, the data, the screen map. Builders, one per screen group, build their screens in parallel on a shared kit
(router, one data store, roles, requirement footers, decision banners, states), each with a test writer behind it.
Scripts prove what can be proven by machine: the crawl, the tests, the coverage. Blind walkers use it as each kind of
person. Fixers close the gaps in one pass.

## Files

`SKILL_DIR` is the real folder of this file (resolve symlinks). `PLANNER` is `SKILL_DIR/../planner`.

| File | What it is |
|---|---|
| `prototype.js` | the workflow, three entry points: `build` (builder, then test writer, per group), `walk` (one walker per role), `fix` (one fixer per group). Start it only by `scriptPath` |
| `kit/` | `core.js`, `kit.css`, `index.html`: the base every prototype made here stands on |
| `prompts/` | `_rules.md` (every agent), `screens.md`, `tests.md`, `walk.md`, `fix.md` |
| `scripts/requirements.py` | `collect` the requirements in effect; `check` them before anything is designed |
| `scripts/build.py` | `init` (lay down the kit), `copy` (working copy of a supplied prototype), `index`, `bundle` (one file) |
| `scripts/crawl.py` | per role: every screen, every control, every form; dead controls, broken links, script errors |
| `scripts/assertions.py`, `merge_tests.py` | the tests in `tests/`, plus the layout test at three widths |
| `scripts/coverage.py` | requirement → screen and screen → requirement: COVERAGE.md, coverage.json, coverage.xlsx |
| `scripts/finish.py` | `log` (the decision log), `manifest` (what it was made from), `stale` |

**Commands.** Run every script as `python3 <full path> ...`, one command per call: no `cd`, no `&&`. An Elixa
install puts its Python first on the PATH. Playwright with Chromium is needed (the crawl, the tests, the coverage).

**Where things go.** The current folder is the planning folder. `.prototype/` holds the working files. The
prototype is `prototype-generated/` when made here, `prototype-updated/` when it is a supplied one's copy.

## /prototype run

1. **Tell Elixa:** `python3 PLANNER/scripts/elixa_run.py start prototype "/prototype run"`; between steps
   `elixa_run.py check "<step>"` (exit 3: a person asked to stop; stop there).
2. **Requirements:** `python3 SKILL_DIR/scripts/requirements.py collect --root <planning folder>`. Exit 2 (none):
   tell the person the three routes it prints (a `codeloom_notify` kind ask when linked) and stop. Then write
   `.prototype/people.json` from the inputs: the kinds of people who use it, `[{id, name, what, situations}]`
   (situations: from discovery's `.discovery/plan.json` when it exists, else two or three per person in their own
   words, marked assumed). Then `requirements.py check`; FAIL: report what it says and stop. Never guess
   requirements.
3. **Which prototype.** A supplied prototype is the `prototype` input (`codeloom_planner_get_input_locations`, or
   `.elixa/planner.json` `paths.prototype` holding an index.html). Supplied: it is not made again.
   `python3 SKILL_DIR/scripts/build.py copy --from <supplied> --out <planning folder>/prototype-updated` and go to
   step 6 with it as PROTO (when Figma is set and newer than the code, first say so in the report: the planner's
   Figma refresh brings it up to date). Not supplied: PROTO = `<planning folder>/prototype-generated`, step 4.
4. **You design it** (the step that decides the quality). Read the requirements, the people, every look input
   (rule 7 of `_rules.md`: the design-system DESIGN.md, the standards pack, Figma through its MCP tools, discovery's
   `inputs/discovery/design.md`) and `PLANNER/docs/patterns/ui-patterns.md`. Then
   `python3 SKILL_DIR/scripts/build.py init --root <planning folder> --out PROTO --name "<product name>"` and write:
   - `PROTO/DESIGN.md`, the design document a designer would hand over: the principles (from the requirements and
     the people, each with the requirement ids it serves), the colour and type tokens with their contrast ratios (the
     supplied design system's, or ours marked "no design system supplied"), the shared components and patterns, and
     each screen: who it is for, what it shows, its requirement ids, its states, and the decisions it waits on;
   - `PROTO/tokens.css` (custom properties: `--primary`, `--accent`, `--accent-light`, `--bg`, `--surface`,
     `--border`, `--border-strong`, `--text`, `--muted`, `--success`, `--success-bg`, `--warn`, `--warn-bg`,
     `--error`, `--error-bg`, `--font-head`, `--font-body`) and `PROTO/app.css` (the shared components DESIGN.md
     names, built once so every group uses the same ones);
   - `PROTO/data.js`: `APP_NAME`, `ROLES` (`[{id, name}]`, one per kind of person, plus an admin when the
     requirements have one) and `SEED`: every record the screens share, real in shape (rule 6), with the worst
     cases on purpose (the longest name, an overdue item, an empty list) and an `activity` list; `NAV_ORDER` (the
     menu's group names in the order a person expects, their own area first); when the requirements give each
     customer company its own brand or forbid the vendor's name (white label), `brandName(P)` returning the current
     user's company platform name; and `NEVER_SHOW`, one entry per requirement that must hold on every screen and can
     be read on it (`[{id, words, roles, req, why}]`, e.g. the vendor's name for tenant roles): the tests check every
     screen for it;
   - `.prototype/plan.json`: `groups` (4 to 8, as a person would split the product, each `{id (short, lower-case),
     title, modules, screens: [{id, title, route, roles, reqs, decisions, purpose}]}`), with every requirement of
     priority M, S, D or A on a screen; a requirement no screen can show (back end, sync, migration, performance,
     post-MVP, pending a decision with no screen) goes instead into `.prototype/coverage-notes.json` with its status
     and reason (see `coverage.py`). Decisions: the open ones a screen depends on, from requirements.json.
5. **Build:** `Workflow({scriptPath: "SKILL_DIR/prototype.js", args: {step: "build", root, skillDir: SKILL_DIR, proto:
   PROTO, groups}})`. Each builder builds its group; its test writer follows.
6. **Check, before:** run, one per call: `build.py index --root <root> --out PROTO`, `merge_tests.py PROTO`,
   `crawl.py PROTO` (the one whole-prototype crawl), `assertions.py PROTO`, `coverage.py --root <root> --proto PROTO --label before`. For a supplied
   prototype not built on the kit, crawl and tests do not apply (say so in the report); write
   `.prototype/screen-map.json` (`[{id, title, route, roles, reqs}]`, from walking it) for the coverage.
7. **Walk:** `Workflow({scriptPath, args: {step: "walk", root, skillDir, proto: PROTO, roles: <people.json>}})`.
8. **Update, with no confirmation.** Build the work per group from the results: `missing` (coverage MISSING ids, by
   module), `remove` (screens without a requirement, and ids no requirement has), `dead` (crawl), `failing` (tests),
   `findings` (walks: blocker and major). Then `Workflow({scriptPath, args: {step: "fix", root, skillDir, proto:
   PROTO, work: [{group, work}]}})`. One pass, no loop.
9. **Check, after:** step 6 again with `--label after`; then `finish.py log --root <root> --proto PROTO` and
   `build.py bundle --out PROTO`. What is still MISSING, dead or failing after the one pass stays in COVERAGE.md and
   the report, with the reason.
10. **Finish:** `finish.py manifest --root <root> --proto PROTO --mode made|updated [--supplied <path>]`, then
    `elixa_run.py finish done "<coverage after line>"`. When linked to Elixa, one `codeloom_notify` kind report: the
    screens, the coverage before and after (Must requirements shown, rules proven), the crawl per role, the tests,
    the decisions (added, removed, changed), what is left, and the link `/project/<id>/planner?view=setup`.

**Speed.** Builders and their test writers run in parallel; walkers in parallel; fixers in parallel. You write the
design, the data and the plan, not the screens. Do not add steps or loops.

## /prototype resume

A run that stopped part-way (the watcher stops a session silent for 15 minutes; a usage limit) goes on from its
files. Step 1, then `build.py refresh-kit --out PROTO` (the kit's fixes reach the prototype; screens are kept). Then
skip what exists: requirements and people (step 2), DESIGN.md, data.js and plan.json (step 4: read them; add
`NAV_ORDER`, `brandName` and `NEVER_SHOW` to data.js when they are missing). Step 5 with `done`: `build:<group>` for
each group with files in `screens/` named after it, `tests:<group>` for each with `tests/<group>.json`. Then step 6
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
