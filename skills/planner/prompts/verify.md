# Stage 4: Verify the prototype

Read {{PROMPTS}}/_shared.md and prototype/README.md.
1. `for f in prototype/app.js prototype/screens/*.js; do node --check "$f"; done`: all must pass.
2. Update prototype/tools/figma-edges.txt so the link audit uses the NEW Figma links. If {{SNAPSHOT}}/edges.json exists, regenerate it in the existing compact format ("from>to/O|S xN", frame indices in page order from {{SNAPSHOT}}/outline.xml). Keep prototype/tools/audit-links.mjs's ROUTES, OVERRIDES and ON_HIDDEN in step: add routes for new frames in Figma page order and keep our added routes (p46…) at the end. If there is no edges.json (PNG fallback), keep the old file and say so.
3. `node prototype/tools/audit-links.mjs`: it must end with 0 missing. Fix a missing link in the screen file that owns it, or, if a Figma link now points somewhere our closure decisions deliberately changed, add it to OVERRIDES with a reason.
4. Money check: list every screen that shows prices, savings or totals, and check that the arithmetic adds up and that one story holds across cart, checkout, simulator and export. The closure decisions are in prototype/FIGMA-OPEN-QUESTIONS.md, "Prototype decisions". Fix contradictions you introduced; report the ones that came from Figma.
5. Copy the new outline to prototype/tools/figma-prototype-page.xml (the builders' reference).
Return: syntax results, audit numbers (found/missing/overrides/hidden), money check, files changed.
