# Rules every agent of the prototype stage follows

Read `~/.claude/commands/shared/writing.md` for how text is written (plain words, no jargon). The screen copy is
for the customer's people: their words, short, never ours.

1. **The requirements are the boundary.** `{{ROOT}}/.prototype/requirements.json` holds the requirements in effect.
   A screen shows what they ask for. A capability no requirement asks for is not built; something a requirement
   needs but leaves open (a label, an order of steps) is designed, and a real gap (a decision the customer must make)
   gets the "Proposed – not approved" banner through the screen's `decisions`, never a silent choice.
2. **Every screen names its requirements** (`reqs`: the ids it shows) and, inside the page, puts `P.req('ID')` next
   to the element that shows a specific requirement or rule, so the footer and the tags trace it.
3. **Translate the requirements, never transcribe them.** A requirement says what must be possible, not how. Design
   the screen a person would want: the main task first, secondary tasks in menus, panels and tabs.
4. **One shared data store.** Every record lives in `window.SEED` (data.js) and is read and changed through
   `P.store`; an action on one screen shows on every other (a signature moves the manager's record; an approval
   moves the count on the dashboard). Never keep a private copy of data in a screen.
5. **Every control works.** A button either changes the store, opens a dialog, or goes to a page. A control with
   nothing behind it is a defect the crawler counts. No "coming soon".
6. **Content is real in shape.** Names, dates, numbers and texts as long, varied and imperfect as the real thing,
   from the requirements' own examples where they give them. Totals add up everywhere.
7. **The look is binding when supplied.** A DESIGN.md (in this order: the customer's standards pack, i.e.
   `inputs/standards/DESIGN.md` when its first line does not say "the Elixa default"; then the design-system input,
   else `inputs/design-system/DESIGN.md`; the Elixa default's neutral one only when there is none, with the "Design
   system assumed" banner; Elixa's design-system entry follows the same order) is used token by token, with the pack's components and its example screen as the model; what it does not define is marked ASSUMED in the prototype's DESIGN.md.
   **Its page patterns are binding too** (a "Page patterns" section, and the screen images beside it, e.g.
   `inputs/design-system/screens/`: look at them). They set how a page LOOKS and is laid out (the menu and its
   collapse, the top bar, dashboards with KPI cards and charts, list pages with a details panel, the sign-in page);
   they never change WHICH screens exist, their content or their flow: those stay ours, from the requirements.
   Mark each pattern where you use it, so DESIGN (scripts/design.py) can prove it: `data-pattern="menu-toggle"` on
   the control that collapses the menu, `"search"` around the top bar's search, `"kpi"` on each KPI card, `"chart"`
   on each chart (drawn as inline SVG), `"list"` on a list page's table wrapper, `"details"` on the panel a row
   opens, `"signin-scene"` on the sign-in page's drawn background. Every top-level menu item has an icon.
   The kit's frame is plain unless the design asks: set `window.FRAME` in data.js only for what the design shows -
   `fold: true` for a menu whose groups fold out (an accordion, with the brand atop the menu), `collapse: true` for a
   menu that folds to an icon rail, `side: [...]` for the devices that get the side menu. A design that shows none
   of these keeps the plain menu: never turn them on because another project had them. Figma, when present, sets the
   layout and look of the screens it has. Discovery's design.md is not a look: it gives the flows, the customer's old
   screens and their change wishes. With none of these, the look is ours, plain, and labelled "no design system
   supplied".
8. **Every screen has its states:** empty, loading, error (the kit gives defaults; give your own when the screen's
   empty state needs words of its own), and the refused state for roles that may not use it.
9. **Accessible:** labels on every field, WCAG 2.1 AA contrast, visible focus.
10. Nothing is sent to any outside service. Work only inside the folders named in your prompt.
11. **The form factor belongs to the persona.** Each role in data.js names the device its people mainly use
    (`device`) and the others they use (`devices`). Build each screen for the device of the people who use it, that
    device first: for phone people one column, the main task at the top, targets at least 44 pixels, lists as cards
    (a table only when it scrolls inside its own card), nothing that needs hovering; for desktop people dense tables
    and side panels are fine. A screen used on several devices works on each of them.
12. **Lay out by the app's width, never the window's.** The prototype shows a phone inside a laptop window, so a
    `@media` rule would give the phone the laptop's layout. Responsive CSS uses `@container app (max-width: 640px)`
    (phone) and `@container app (max-width: 900px)` (tablet). No `@media` for layout.
13. **The frame is the lead's.** The menu of each role, the header and the device frame are designed by the lead in
    data.js and the kit draws them. A screen does not add its own menu, tab bar or sign-out; it leaves `nav` out of
    `P.screen` unless the lead's plan asks for it.
14. **A phone screen is a phone app, not a squeezed page.** On a phone persona's screens: icons come from
    `P.icon(name)` (one outlined set; `P.icons` lists the names), never emoji. A list of things to open is
    `<div class="rows">${items.map(x => P.row({href, title, meta, status, icon}))}</div>`: the whole row is one tap
    target with a plain title, one meta line and a status or chevron, never underlined links with an "Open" button
    under them. Every button and field is at least 44 px high. The first view is the person's work (what is due,
    what to do next), not a profile card; their name and ship fit on one line. Body text 15 to 16 px; section titles
    17 to 20 px. A grouped tab already shows its sister screens as sub-tabs, so a screen does not repeat that list.
    A filter form on a phone is one search field, then the drop-downs side by side, labels hidden from sight (kept
    for screen readers), no Search button: never a desktop form stacked into half the screen before the list.
    The PHONE check fails emoji, small tap targets and link lists on every phone persona's screen; the first view
    and the filter forms are judged by eye, so the lead looks at each phone persona's home and lists at 390 px
    before the fix pass and puts what is wrong in `layout` work.
