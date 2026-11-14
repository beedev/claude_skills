# Deliverable: persona-driven clickable prototype from the requirements
Read _shared.md and _stable-ids.md. Output folder: prototype-generated/ (never touch prototype/, which is the Figma-based one).
Inputs: the requirement stories in effect (inputs.json), docs/analysis/nfr-persona-gaps.md (personas and the permissions the stories miss), docs/deliverables/nfr-baseline.json, design documents in inputs.json (follow their brand and design rules), and the data model in effect (for real field names and values).

Work persona first; screens come last:
1. **Personas.** From the stories' "As a …" roles and the persona check: name, goal, top tasks, what they may and may NOT do, how often they use it. Write prototype-generated/PERSONAS.md.
2. **Journeys.** Per persona, the 3–5 journeys that cover their stories, as steps, each step tagged with its story ids. Write prototype-generated/JOURNEYS.md.
3. **Screens.** Derive the screens from the journeys (merge shared ones). Every story's acceptance criteria must be visible: the happy path AND the refused, invalid, empty and error states.
4. **Build.** A static clickable prototype in the same shape as prototype/ (index.html, app.js router with plain hash routes, styles.css tokens, screens/*.js). No build step, opens from the file system. Use realistic, internally consistent data: the numbers must add up everywhere.
5. **View-as switch.** A persona selector in the prototype bar. Switching persona changes the navigation, the actions available, and shows the refused states ("Authors can't approve their own changes", read-only views, masked values).
6. **NFR criteria screen (always).** A screen "Non-functional criteria" reachable from every page. It lists each NFR from nfr-baseline.json: the criterion, the value, supplied or ASSUMED (clearly badged), how it's verified, and the possible changes with their effect, so the client can see and challenge what we assumed. If the stories supplied no NFRs at all, the screen opens with "None were supplied; these are our assumptions" and the questions to confirm.
7. **Traceability.** prototype-generated/TRACE.md: story id → screens/routes → state shown; persona → journeys → routes. Every Must story appears; a story that can't be shown says why.
8. Verify: node --check every script; a link audit (every route reachable from the start screen; no dead links); render each screen with headless Chrome (command in prototype/BUILD-GUIDE.md) and Read them; recompute every money figure.
Plain, short UI copy (SEDFP for labels: plain words, no jargon). WCAG 2.1 AA contrast; visible focus.
