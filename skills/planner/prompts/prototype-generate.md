# Deliverable: persona-driven clickable prototype from the requirements
Read _shared.md and _stable-ids.md. Output folder: prototype-generated/ (never touch prototype/, which is the Figma-based one).
Inputs: the requirement stories in effect (inputs.json), the users' personas (docs/planning/user-personas.md), the
requirements' "who may do what" (docs/analysis/requirements-documents.md), docs/planning/scope.md ("what the system is
for"), docs/deliverables/nfr-baseline.json, the design system (the `design-system` input in inputs.json: a DESIGN.md),
design documents in inputs.json, the data files the brief or the scope documents point at, and the data model in
effect (for field names only: see step 3). The UI patterns: {{SKILL}}/docs/patterns/ui-patterns.md.
**Not inputs:** any other prototype folder in the project (a hand-made `prototype-v2/`, an earlier
`prototype-generated.prev-*/`) unless inputs.json names it. The point of this step is a design made from the
requirements; reading someone's finished screens would hide whether it was.

**Why this step works the way it does** (Elixa docs/elixa/PROTOTYPE-DESIGN-2026-12-09.md). The builder builds what
this prototype shows, almost exactly, so the product's experience is decided here. Screens derived one by one from
the stories come out complete and correct and nobody wants to use them: forms where the story said "pick", a list of
rows with two buttons each, the storage model on the screen. So the experience is designed first, from the people
and what they are trying to do; the stories are the check afterwards, not the generator.

**The design system is binding, not inspiration.** When a DESIGN.md is supplied: every colour, type size and weight,
spacing step, radius and shadow in styles.css is a CSS custom property taken from it (named after its token), and
components (buttons, inputs, tables, cards, navigation) follow its component rules. Write prototype-generated/DESIGN-MAP.md:
each token of the DESIGN.md → the custom property and where it is used; anything the prototype needed that DESIGN.md does
not define, with the value chosen and marked ASSUMED. When no DESIGN.md is supplied: use a plain neutral set
(system font, one accent colour, 4-pixel spacing scale), and the start screen shows a banner "Design system assumed:
no DESIGN.md was supplied", so nobody mistakes it for the brand. A design system sets the look, never the layout:
the layout comes from step 3. When a design system has no rules for the kind of screen the pattern needs (reading
type for a reader, say), add them as ASSUMED tokens in DESIGN-MAP.md.
Assets the design system names (a logo, icons) are copied from where DESIGN.md says they are into prototype-generated/assets/
and used as DESIGN.md says (the logo's size and place in the app bar).
Never send the requirements or screens to an outside service (no Stitch, no hosted generators): build locally.

**When prototype-generated/ already exists** (made by an earlier run, and this is a redo with feedback):
- If it has no DESIGN-BRIEF.md (it was made before this method), or the feedback asks for a redesign: move it to
  `prototype-generated.prev-<date>/` (never delete it) and make a new one with every step below. Read the old
  TRACE.md only as a coverage list for step 8, never its screens.
- Otherwise you EXTEND it: keep the chosen direction and every screen that serves a scenario; add what the feedback,
  the scenarios and the stories need; list a screen no scenario needs in QUESTIONS.md for the Product Owner instead
  of deleting it. Say in TRACE.md what changed and why.

Work from the people to the screens, then check against the stories:

1. **Design personas** (prototype-generated/PERSONAS.md). Take the people from docs/planning/user-personas.md (the
   BA's, approved with the team): never invent new ones. A role and its permissions are not a persona; for each
   person, add what a design needs and the BA's file may not say: their **situation** (where, on what device, for
   how long), **how often** they come, their **skill** (with the subject, with software), **a good session** (what
   they have when they leave satisfied), **what makes them give up**, and their **primary screen** (the one they
   spend most of their time on). A line no document supports is marked (assumed); never present a guess as fact.
   What each may not do stays in the "who may do what" table and the View-as switch.
2. **Scenarios** (prototype-generated/SCENARIOS.md). Two or three per person, as short stories: the **reason** they
   come ("a colleague mentioned verse 2.47 in a talk"), what they **want**, and **done when**. Write them in the
   person's words, before any screen and without the stories' wording; tag each with its story ids afterwards. Error,
   empty and refused cases are not scenarios: they are states (step 7). An owner's or admin's scenario is written
   the same way.
3. **The design brief** (prototype-generated/DESIGN-BRIEF.md), before any screen:
   - **The core activity:** in one sentence, the thing the system exists for (from scope.md "what the system is
     for" and the main persona's scenarios). Every kind of content goes through it the same way; a kind that is
     treated differently needs a written reason.
   - **The person's model:** the things the person thinks they are looking at, in their words ("a text with its
     translation and commentaries", "a lead with its history"), and how each maps to the data model's entities. Where
     the two differ (the data keeps the original and the translation as two sources; the reader sees one text), the
     screen follows the person, and the mapping is written down for the API.
   - **Patterns:** for each persona's primary screen and every other main screen, the pattern from
     ui-patterns.md, with the conventions you keep and any you break, with the scenario that is the reason.
   - **Reference:** when the brief, the design documents or the feedback name an app the experience should feel
     like (the customer's current app, a product they admire, an app of the owner's on this machine), study it
     locally (its screens or its code) and list what you take from it. Otherwise the pattern's reference apps are
     the reference.
4. **Real content.** When the brief or the scope documents point at real data (files in the project, a folder on
   this machine), write `prototype-generated/tools/build_content.*` that reads a real slice of it into
   `screens/content.js`, and include the worst cases on purpose: the longest item, the one with a part missing, the
   one with damaged text, the biggest list. Otherwise write samples that are as long, varied and imperfect as the
   real thing will be. Never a one-line placeholder for content that is long in life; numbers add up everywhere.
   Mark sample content as such in the prototype bar.
5. **Directions for the primary screen.** Make the main persona's primary screen in two or three different
   directions (prototype-generated/directions/A.html, B.html, C.html: different layout ideas within the pattern, not
   colour variations), each with the real content. Walk the main scenario through each; choose one; write in
   DESIGN-BRIEF.md which and why, and what the others did worse. A person can ask for another in feedback.
6. **Build**, in the chosen direction: the primary screens first, then the other screens fitted around them. A
   static clickable prototype (index.html, app.js router with plain hash routes, styles.css tokens, screens/*.js), no
   build step. Each screen's outer element carries `data-screen="<its name>"` (the name a person would use: "Reader",
   "Library"); the review service files feedback under it. A screen that scrolls itself (to a chosen item) does not
   when the address has `?noscroll`, so screenshots show it. **Translate the stories, never transcribe them:** a story says what must
   be possible, not how; "the person picks a category and an item" does not mean a category dropdown and an id box
   when a search box that understands ids and a grid of categories does it better. Secondary tasks go into menus,
   panels and links so the primary screen stays about the core activity.
   - **View-as switch.** A persona selector in the prototype bar. Switching persona changes the navigation, the
     actions available, and shows the refused states ("Authors can't approve their own changes", read-only views,
     masked values).
   - **NFR criteria screen (always).** A screen "Non-functional criteria" reachable from every page. It lists each
     NFR from nfr-baseline.json: the criterion, the value, supplied or ASSUMED (clearly badged), how it's verified,
     and the possible changes with their effect, so the client can see and challenge what we assumed. If the stories
     supplied no NFRs at all, the screen opens with "None were supplied; these are our assumptions" and the
     questions to confirm.
7. **States.** Every screen shows its empty, loading, error and permission-denied states, reachable from a state
   switch in the prototype bar (or a States page listing them all).
8. **Coverage, as the check** (prototype-generated/TRACE.md): story id → screens/routes → state shown; persona →
   scenarios → routes. Every Must story appears; a story that can't be shown says why. When a criterion has no place,
   find it one that does not crowd the primary screen (a panel, a menu, the record's tabs), not a new form on it.
9. **Walk it as the person.** For each scenario, from the start screen: count the steps to "done when", note
   anything the person had to remember, guess or type that the screen could have shown, and any dead end; fix what
   fails. Check the usual usability rules on the way (the next step is visible, the system says what happened, words
   are the user's own, a mistake can be undone). Write the counts and what you kept and why in TRACE.md
   "Usability notes", which the demo script reads. The review then walks it again, blind.
10. **Verify:** node --check every script; a link audit (every route reachable from the start screen; no dead
   links); picture each screen with `python3 {{SCRIPTS}}/proto_walk.py shot prototype-generated "<route>" <png>
   [--width 390]` (it serves the folder over a local address: some screens draw nothing from file://) and look at each
   picture once (never re-read one; a fixed screen gets a new file name). A FAIL line or a blank picture is a failure
   to fix, never a pass: on 2026-12-09 three of this step's screenshots were blank and nobody noticed. Picture the
   primary screens again at 390 pixels wide with the longest real content; recompute every money figure.
Plain, short UI copy (SEDFP for labels: plain words, no jargon). WCAG 2.1 AA contrast; visible focus.
Return: the core activity, each primary screen with its pattern and chosen direction, the scenarios with their step
counts, the content source (real or samples), and any problem.
