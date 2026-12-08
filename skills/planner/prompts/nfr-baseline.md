# Deliverable: NFR baseline (the non-functional criteria the work assumes)
Read _shared.md and _stable-ids.md. Outputs: docs/deliverables/nfr-baseline.md and nfr-baseline.json (ids NFR-…, stable across runs).
Non-functional requirements are ALWAYS part of the output. When the team supplies them (NFR stories among the requirement stories, or an `nfrs` input in inputs.json), those win. When they don't, we ASSUME them, say so, and show the options.
For each area (performance and latency, volume and scale, availability and recovery (SLO, RTO, RPO), security and sign-in, roles and permissions, privacy and PCI, accessibility, browsers and devices, audit, observability and operations, compliance, data retention):
- criterion: a measurable value (e.g. "price a 30-line cart against 500 active promotions in under 300 ms at p95 on one instance");
- source: supplied (story id) | assumed (why this value: the clarification row, a domain norm or an architecture need);
- how it is verified (a test, a dashboard or a document; the architecture's test strategy says at which level);
- possible changes: 2–3 alternatives (stricter or looser), each with its effect on cost, architecture and delivery time;
- the owner who must confirm it.
Read the requirement stories and the requirements' "who may do what" (docs/analysis/requirements-documents.md), the architecture constraints (the `nfr` list in .elixa/architecture.json is the starting value of those criteria: browsers, accessibility, session timeout, security level, test data volume, the AI quality bar), and only the clarification workbooks that inputs.json lists in an `extraRefs` entry whose `readBy` names nfr-baseline (no other workbook). JSON: [{id, area, criterion, value, unit, source, sourceRef, rationale, verification, options:[{change, effect}], owner, status: "assumed"|"supplied"|"confirmed"}].
