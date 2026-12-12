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
7. **The look is binding when supplied.** A DESIGN.md (the design-system input or the standards pack) is used token
   by token; what it does not define is marked ASSUMED in the prototype's DESIGN.md. Figma, when present, sets the
   layout and look of the screens it has. Discovery's design.md is not a look: it gives the flows, the customer's old
   screens and their change wishes. With none of these, the look is ours, plain, and labelled "no design system
   supplied".
8. **Every screen has its states:** empty, loading, error (the kit gives defaults; give your own when the screen's
   empty state needs words of its own), and the refused state for roles that may not use it.
9. **Accessible:** labels on every field, WCAG 2.1 AA contrast, visible focus, works at 390 pixels wide.
10. Nothing is sent to any outside service. Work only inside the folders named in your prompt.
