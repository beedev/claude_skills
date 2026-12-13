<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
## /planner kit

The deliverable kit: Office copies of the planning documents for customers (Markdown and JSON stay the source that
Elixa, the builder and the planner read; the copies are made fresh each time and never edited, a customer's change
comes back as feedback and changes the source).
1. **The architecture deck outline** is the foundation deliverable `architecture-deck` (prompts/architecture-deck.md),
   made and reviewed once the architecture is approved; the kit only draws it. When
   `docs/deliverables/architecture-deck.json` is missing, the kit says so on its error output and makes no deck: say
   it in the report (plan the deliverable at the next run), never write the outline here.
2. **Brand.** `.elixa/kit.json` (product, client, vendor, brand colours, a PNG logo, confidentiality line); ask the
   person once when it is missing, else the script uses neutral defaults.
3. **Make it:** `cd <project> && python3 SKILL_DIR/scripts/office_kit.py` → `docs/kit/<date>/` (word/, excel/,
   `<Product>-Architecture.pptx`, data-model/, README.md) and `docs/kit/<Product>-Deliverable-Kit-<date>.zip`.
4. **Check it:** `officecli validate` passes for every .docx, .xlsx and .pptx; look at the deck with
   `officecli view <deck> screenshot --page 1-10 --grid 2` (a stale view is officecli's cache: `officecli close <file>`
   first) and fix the outline, not the file, when a slide is wrong.
5. Commit with the run (`git add docs .elixa/kit.json`), and tell the person where the zip is.
