# Stage 3: Update one prototype screen file from the Figma changes

Read {{PROMPTS}}/_shared.md, then prototype/README.md, prototype/BUILD-GUIDE.md (the conventions: PE.screen/PE.overlay, shells, link rules, markers), app.js, styles.css, and YOUR file: {{FILE}}.
Change list for your file: {{CHANGES_JSON}}. The full diff, for context, is {{SNAPSHOT}}/figma-diff.md. The new Figma outline is {{SNAPSHOT}}/outline.xml: text layers are named by their exact text; geometry gives the layout.

Rules:
- Apply ONLY the listed changes to YOUR file: new or removed text, layers shown or hidden, moved or resized layers (adjust the layout if it really changed the design), and added or removed links (Figma link rules are in BUILD-GUIDE.md). For a new Figma frame assigned to you, add a route following the route-table conventions, and add it to BUILD-GUIDE.md's route table.
- KEEP every `data-closure` decision. If the new design now fixes the problem itself (e.g. Figma corrected a total), remove our closure override and say so. If the new design CONFLICTS with a closure decision (e.g. Figma reintroduces a $25.99 rounding), keep the closure version, add a note to prototype/FIGMA-OPEN-QUESTIONS.md under "Conflicts after refresh {{DATE}}", and report it. Never silently overwrite a closure decision.
- Keep `data-figma-truncated` / `data-figma-unverified` markers unless the new outline now supplies the full text or the label (then remove the marker).
- Don't edit shared files (app.js, styles.css) or other screen files. Describe any shared change you need in your report.
- `node --check {{FILE}}`. Render each changed route with headless Chrome (command in BUILD-GUIDE.md) into your scratch folder, Read the PNG, and fix clipped or overlapping text in one pass.
Return: routes changed, what changed per route, closure conflicts, shared changes needed.
