# Deliverable: persona-driven clickable prototype from the requirements
Read _shared.md and _stable-ids.md. Output folder: prototype-generated/ (never touch prototype/, which is the Figma-based one).
Inputs: the requirement stories in effect (inputs.json), the requirements' "who may do what" (docs/analysis/requirements-documents.md) (personas and what each may not do), docs/deliverables/nfr-baseline.json, the design system (the `design-system` input in inputs.json: a DESIGN.md), design documents in inputs.json, and the data model in effect (for real field names and values).

**The design system is binding, not inspiration.** When a DESIGN.md is supplied: every colour, type size and weight,
spacing step, radius and shadow in styles.css is a CSS custom property taken from it (named after its token), and
components (buttons, inputs, tables, cards, navigation) follow its component rules. Write prototype-generated/DESIGN-MAP.md:
each token of the DESIGN.md → the custom property and where it is used; anything the prototype needed that DESIGN.md does
not define, with the value chosen and marked ASSUMED. When no DESIGN.md is supplied: use a plain neutral set
(system font, one accent colour, 4-pixel spacing scale), and the start screen shows a banner "Design system assumed:
no DESIGN.md was supplied", so nobody mistakes it for the brand.
Assets the design system names (a logo, icons) are copied from where DESIGN.md says they are into prototype-generated/assets/
and used as DESIGN.md says (the logo's size and place in the app bar).
Never send the requirements or screens to an outside service (no Stitch, no hosted generators): build locally.

**When prototype-generated/ already exists** (made by an earlier run, and this is a redo with feedback): you EXTEND
it, you do not start again. Keep every screen that serves an in-scope journey; add what the feedback, the journeys in
docs/planning/user-personas.md and the stories need (missing steps, missing states); list a screen no in-scope journey
needs in prototype-generated/QUESTIONS.md for the Product Owner instead of deleting or redesigning it. Say in
TRACE.md what changed and why.

Work persona first; screens come last:
1. **Personas.** Take them from docs/planning/user-personas.md (the BA's, approved with the team): never invent new
   ones. Add only what the screens need (top tasks, how often they use it). Write prototype-generated/PERSONAS.md.
2. **Journeys.** Per persona, the 3–5 journeys that cover their stories, as steps, each step tagged with its story ids. Write prototype-generated/JOURNEYS.md.
3. **Screens.** Derive the screens from the journeys (merge shared ones). Every story's acceptance criteria must be visible: the happy path AND the refused, invalid, empty and error states.
4. **Build.** A static clickable prototype in the same shape as prototype/ (index.html, app.js router with plain hash routes, styles.css tokens, screens/*.js). No build step, opens from the file system. Use realistic, internally consistent data: the numbers must add up everywhere.
5. **View-as switch.** A persona selector in the prototype bar. Switching persona changes the navigation, the actions available, and shows the refused states ("Authors can't approve their own changes", read-only views, masked values).
6. **NFR criteria screen (always).** A screen "Non-functional criteria" reachable from every page. It lists each NFR from nfr-baseline.json: the criterion, the value, supplied or ASSUMED (clearly badged), how it's verified, and the possible changes with their effect, so the client can see and challenge what we assumed. If the stories supplied no NFRs at all, the screen opens with "None were supplied; these are our assumptions" and the questions to confirm.
6a. **States and usability, in the prototype** (the design spec and the usability review are retired since
   2026-12-08). Every screen shows its empty, loading, error and permission-denied states, reachable from a state
   switch in the prototype bar. Before you return, walk each persona's main journey against the usual usability
   rules (the next step is visible, the system says what happened, words are the user's own, a mistake can be undone,
   nothing is remembered that could be shown) and fix what fails; list what you kept and why in
   prototype-generated/TRACE.md "Usability notes", which the demo script reads.
7. **Traceability.** prototype-generated/TRACE.md: story id → screens/routes → state shown; persona → journeys → routes. Every Must story appears; a story that can't be shown says why.
8. Verify: node --check every script; a link audit (every route reachable from the start screen; no dead links); render each screen with headless Chrome (the command in prototype/BUILD-GUIDE.md when it exists; otherwise `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars --window-size=1440,900 --screenshot=<png> file://<path>#<route>`) and look at each PNG once (never re-read one; a fixed screen gets a new file name); recompute every money figure.
Plain, short UI copy (SEDFP for labels: plain words, no jargon). WCAG 2.1 AA contrast; visible focus.
