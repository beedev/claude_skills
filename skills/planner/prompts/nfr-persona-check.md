# Stage A3: Non-functional and persona coverage of the requirement stories

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
Requirement stories usually describe features and leave out the non-functional needs and the permission rules. This stage checks the stories for both, and lists what is missing as GAPS for the BA to add to the backlog. It does not write a separate requirement set.

Stories: docs/requirements/stories.json (RS). If it doesn't exist, use the customer Excel stories docs/analysis/requirements-excel.json (XR/NR) instead, and say so.
Other inputs: the prototype (prototype/, routes in BUILD-GUIDE.md), the data model ({{DATA_MODEL}}), the architecture document in effect (inputs.json's `architecture` ref: a supplied document, or architecture-generated/ once a person approved it; a new project may have none yet), and, when it exists, an earlier persona analysis docs/analysis/requirements-personas.md (use it as a checklist, not as requirements).

1. **Non-functional areas.** For each area, list the stories that carry it, or record a gap: security and sign-in, roles and permissions, service-to-service auth, secrets, privacy and PCI, performance and volume, availability, accessibility, browsers and devices, audit, operations (logging, monitoring, alerts), compliance.
2. **Personas and permissions.** For each persona the prototype and the stories imply (author, approver, viewer, admin, codes manager, customer service, shopper, the cart system…) and each capability they touch, check that the stories say who may do it, at which scope (banner, country, site, channel), and what is refused. A missing "must not" case is a gap; segregation of duties (author ≠ approver) and the visibility of unannounced promotions are always checked.
3. For each gap: id NG-… (stable across runs), area or persona, what is missing, why it matters here (one line, with evidence: a screen, a model section or an architecture flow), a PROPOSED story or acceptance criterion the BA can paste into Jira (labelled "proposed"), and the question for the client or BA.
Write it through docs/analysis/build_nfr_persona_check.py, which writes docs/analysis/nfr-persona-gaps.md and .json. Return: gap counts by area and persona, and the top 5 gaps.

**Inputs.** Use the sources resolved in {{RUNS}}/{{DATE}}/inputs.json (supplied requirement stories, data model and architecture constraints supersede the defaults).
