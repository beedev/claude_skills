# Deliverable: delivery plan
Read _shared.md. Output: docs/deliverables/delivery-plan.md (epic ids EP-…, sprint ids SL-…, stable) and docs/deliverables/story-order.json. Inputs: docs/requirements/register.json, docs/analysis/traceability-and-gaps.md, docs/deliverables/api/, the decision log (.elixa/decisions.json and docs/deliverables/decision-log.md: an accepted ADR binds, a proposed one is a decision waiting) and the architecture's "Main risks" section (docs/deliverables/risks.md when an older run made it).
1. Epics: **reuse the Epics the stories already carry** (`epic_key`, `epic_name` in register.json: the BA's story
   tree, Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 3.3), with the same keys and names, so the board, the
   requirements page and this plan show one Epic per area. Only stories that carry none are grouped by capability
   into new Epics, numbered after the highest key in use.
2. **Sprints, packed by a script** (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.1). A slice is a
   story; the demo is the increment's pull request, so do **not** cut thin demoable slices. Your part is the order:
   write `docs/deliverables/story-order.json` =
   `{"stories": [{"id": "DR-004", "needs": ["DR-001"], "area": "EP-02", "why": "the cart must exist first"}]}`,
   every register story (and every row Elixa holds that `.elixa/board-slices.json` lists in `rows` and no approved or
   started sprint holds) once, in the order you would build them when nothing else decides. `needs` lists only real
   dependencies (it reads data, calls an operation or shows a screen another story makes; a decision or client answer
   it waits on goes in "why", not in needs); `area` is the story's epic. **Outside services: gates last, enablers
   with their first story** (Bharath 2026-12-14: "any service that will block the app from being accessed will have
   to be moved to the end; any service that enables functionality will have to be done at the appropriate place";
   Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md section 4). List every service the app does not own that the
   architecture, the decision log or a feature design names, once, in a top-level
   `"services": [{"name": "OpenAI", "kind": "enabler", "why": "card reading and smart search (ADR-005, N2)",
   "keys": ["AI_API_KEY"]}]`. A service that is in .elixa/architecture.json's `services` keeps that name exactly, and every service in `deployment.services` is in your list. Sort each by what it does to the app, never by what kind of product it is:
   - a **gate** blocks access to the app while it is missing or wrong (an enterprise sign-in such as HFNAuth,
     Keycloak or Okta; single sign-on; a VPN or an IP allow-list; an API gateway in front of the app). The story that
     connects it gets `"connects": "<name>"`: the script builds it last, in its own sprint, and the stories that need
     it are built against the foundation's stand-in (a local sign-in with test users and roles behind the same
     interface, kept after the real one is connected as a switch that anyone can test with and that production
     refuses). Keep the needs on it as they are.
   - an **enabler** makes one feature work and the rest of the app works without it (an AI model, a web search
     service such as Tavily, payments for one order, maps, mail, SMS). Every story that calls it gets
     `"uses": ["<name>"]`; it is never marked outside and never moved to the end. The script names the first story
     that uses it (lowest wave), which wires it for real, and the wave by which its `keys` are needed.
   The same product can be either: a payment wall in front of every screen is a gate, paying for one order is an
   enabler. A story never connects a gate and uses an enabler at once: split it. `"outside": true` is the old
   marking and is refused without `connects`. Who may do what (roles, grants) is never a service: the app enforces
   it from the first story. Then run
   `cd {{ROOT}} && python3 {{SCRIPTS}}/pack_sprints.py`: it writes the plan's `## Sprints` section, one `### SL-nn`
   section per sprint of up to the sprint size set in Elixa (`.elixa/planner.json` "sprints".sprintSize, 1 to 12),
   needs first, stories of one area together; a sprint the board has approved or started keeps its stories and new
   sprints are numbered after the board's. A FAIL line names a cycle or a need on an unknown story: fix the order and
   run it again. Never write or edit the `## Sprints` or `## Build waves` section by hand. The script also writes
   `## Build waves` (which stories can be built at the same time, and the longest chain of needs) and
   `docs/deliverables/build-waves.json`, which the builder reads: several helpers build at once, each story as soon
   as everything it needs is built, so a real need left out makes two helpers clash and a need that is not real
   makes the build wait.
   **The sprint lines are a contract with Elixa** (the script writes them; know them to read the plan):

   ```
   ### SL-02 Percent off, priced in the cart and more
   - **Stories:** DR-004, DR-005, DR-006 to DR-009, DN-002
   - **Needs first:** SL-01.
   - **Shown at the end:** 6 stories built and tested: ...
   ```

   Elixa reads a sprint's stories only from the `**Stories:**` line under its `### SL-nn` heading (the key keeps the
   old name "SL": Elixa's board treats it as the sprint). Every register story is in exactly one sprint, and a sprint
   the board has approved or started holds only its own rows: the review runs scripts/plan_check.py, which fails a
   story in no sprint or in two, a sprint that names a story the register does not hold, and a taken number reused.
3. The critical path, and what blocks it (unanswered client questions, decisions waiting).
4. What is deliberately later, and why.
Plain English; a BA or PM reads the order and its reasons without a meeting.
