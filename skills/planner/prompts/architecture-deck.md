# Deliverable: the architecture deck outline (made once the architecture is approved)

Read _shared.md (in {{PROMPTS}}/). Output: docs/deliverables/architecture-deck.json, the outline that
`scripts/office_kit.py` draws as `<Product>-Architecture.pptx` in the deliverable kit (`/planner kit`).

**Why this is a deliverable of its own** (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.3). The deck
replaced the architecture overview, and until 2026-12-08 its outline was a side step of `/planner kit`: Study Anchors
ran the kit twice and never got a deck, because nothing made the outline and the kit leaves the deck out without it.
It is made right after a person approves the architecture, from the foundation documents, so it changes only when
they do.

## Inputs (paths in inputs.json)
The architecture in effect (ARCHITECTURE.md and architecture.json: parts, patterns, layers, security pattern,
deployment, NFR baseline, test strategy, main risks), docs/planning/scope.md and the personas, the data model in
effect, docs/deliverables/api/ (the operations by area), docs/deliverables/nfr-baseline.md and .elixa/decisions.json
(accepted decisions).

## Write 5 to 10 slides, in plain words (SEDFP)
1. title: the product and "Solution architecture", the date.
2. points: scope and size (what it is for, for whom, what is in and out, the number of stories by area).
3. points or table: the binding constraints used (the questionnaire answers and accepted decisions that shaped it).
4. diagram: the parts and components as PowerPoint shapes (users, the edge, the application's modules or services,
   the data stores, outside systems, operations), at most about 15 nodes, from architecture.json.
5. points: sign-in and access (the security pattern: who signs in how, where permissions are checked, secrets,
   customer separation).
6. points: scalability and performance (the NFR targets and the part or pattern that meets each).
7. points: extensibility (how a new feature fits: the patterns and layers it follows).
8. points: deployment and operations (environments, delivery, logs and alerts).
9. table: the main risks, each with how it is handled and the sign it is happening.
10. points: status and next steps (what is approved, what is open, the first sprints).
Every fact comes from those documents and each slide names its sources (`sources`); nothing new is designed in the
deck. The slide kinds and fields are in the header of `{{SCRIPTS}}/office_kit.py` (title, points, diagram, table).

## Verify before you return
The JSON parses; 5 to 10 slides; every slide but the title names its sources and each source exists; the diagram's
nodes are parts or components of architecture.json; every edge names two nodes that exist. Then draw it once:
`cd {{ROOT}} && python3 {{SCRIPTS}}/office_kit.py --no-zip --out <your scratch folder>` and read its JSON line (a
deck is listed).

Return: the slides (kind and title each), and anything the documents did not settle that a slide had to leave out.
