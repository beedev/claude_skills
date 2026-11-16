# Shared rules for every pipeline stage

Placeholders such as {{DATE}}, {{SNAPSHOT}}, {{PREV}} and {{REPORTS}} are filled in by the workflow. Paths are relative to the project root {{ROOT}}.

**Writing style (SEDFP: Simple English, Detailed, First Principles).** The readers include Bharath, whose first language isn't English, and client staff.
- Plain words; explain every technical term once, on first use.
- Show the reasoning, the numbers and the rejected alternatives. No padding, no stacked hedges.
- Start from what the thing is for before how it is built.
- Never use the "§" symbol; write "section N". Use tables only for content that really has columns.

**Evidence.** Every finding names its source: a prototype route (#p28-overview), a Figma frame name, an Excel cell (PromoEngine B12:C12, Price-Promo #11), a data-model section, or a story id (XR-, NR-, PS-, PR-), heuristic id (H-) or data-model review id (DM-, C-). Never invent client facts. A proposal is labelled "proposed".

**Markers in the prototype.** `data-figma-truncated` = text cut off in our copy of Figma; `data-figma-unverified` = a label we inferred; `data-closure` = a deliberate fix of a Figma design or flow error, with its reason; `gap-link` = a link Figma does not have. Don't report these as design flaws.

**Non-functional areas and persona permissions are always checked** (lessons of 2026-11-13 and 2026-11-14): the requirement stories must cover the non-functional areas (security, performance, availability, accessibility, browsers, audit, operations, compliance) and say, for each persona, who may do what, at which scope (banner, country, site, channel), and what is refused. Where they don't, it is a GAP (docs/analysis/nfr-persona-gaps.md), with a proposed story for the BA, not a separate requirement set.

**Change log.** Append a short entry for what you changed to docs/changes/CHANGES-{{DATE}}.md (create it if missing; one file per day, append only).

**Scratch files** go in your own subfolder of the session scratchpad, never shared with other agents.

**Input precedence (supplied beats default).** What the workspace holds by default was built from the prototype and the customer Excel: our requirement stories (XR/NR), our data model ({{DATA_MODEL}}) and the architecture document in effect (inputs.json's `architecture` ref: a supplied document, or architecture-generated/ once a person approved it; a new project may have none yet). When the team SUPPLIES its own requirement stories, data model or architecture constraints, the supplied one supersedes the default for that area. The resolved inputs for this run are in {{RUNS}}/{{DATE}}/inputs.json: read it first and use exactly those sources.
- Start every output you write with one line: "Inputs used: requirements = …, data model = …, architecture = default | constraints AC-01…AC-nn".
- A default is never deleted or overwritten. Where it disagrees with a supplied input, the supplied input wins in the output, and the difference is reported where it matters to the reader.
- **Architecture constraints apply in EVERY stage they touch, not only in the architecture.** Typical constraints: "no Istio, use certificates" (mTLS from Key Vault-issued certificates in each service; retries and canary releases from elsewhere), "single PostgreSQL database instead of one per service" (one schema per service with its own DB role; it changes the data model's ownership and deployment assumptions), a fixed region, a mandated library or pattern. If a constraint changes what a stage assumes (e.g. the data model's database-per-service), the stage works under the constraint and says what changed.
- If a supplied input weakens a quality (security, availability, traceability, performance…), say so plainly with the reasoning and propose how to recover it. But the output still follows the supplied input: that decision belongs to its owner.
