# /migrate design — Design Layer (generalize rules + design)

Phase skill for `/migrate design`. Runs **after** the BRD and **before** MVP clustering. It produces the
**Design** (target architecture + data/state model + a decision sheet) and turns each analyzed rule into a
clean **Business Rule** plus design metadata.

## Principle — a business rule is migration-invariant
"Verify the card, skip invalid transactions, reject with a reason" is the same requirement in COBOL or
Java. What changes in a migration is the **implementation** (captured as design metadata) and, rarely, a
**business-visible** change. So the layer does NOT rewrite a source rule into a near-identical "target" rule.
For each rule it:
- **Generalizes** the source into ONE `business_rule` (`canonical_text`) — plain business language,
  `{placeholders}` for data, no implementation detail. Generalizing drops source syntax / field & program
  names / mechanism / internal log wording **regardless of source language** — so this step is
  language-agnostic and needs no per-lane rules.
- Keeps as **`invariants`** ONLY the values that must stay exact — formulas, thresholds, reference codes,
  customer-facing/regulatory messages. Mechanism, field names, and internal log strings are dropped (the
  upstream extractor often mis-tags these as invariants — don't keep them).
- Records **`design_category` + `design_refs`** — how the rule is realized in the target (the decisions).
- Records **`business_change`** (`target_text`) — a short note ONLY when a business user would notice a
  change (masking, paging, …); empty otherwise. Most rules have none.

---

## Step 1 — Produce the Design (propose-then-confirm)
1. Load: the approved BRD, the migration brief, deep analysis, and the active lane's **design decisions**
   (`@lanes/<lane>.md` → its "Modernize the Mechanism" / artifact→native table + data-model strategy +
   security defaults). These are DESIGN decisions (how code/architecture transforms), not rule-wording rules.
2. Build the **decision sheet** across the taxonomy — mark each category applicable/not:
   **Architecture & Flow · Data/State & Domain Model · Security & Compliance · Interface/Presentation ·
   Integration & Contracts · Cross-cutting** (errors, logging, concurrency, idempotency, observability).
   Each: `{id, category, source artifact/pattern, target-native decision, rationale, applies-to, status}`.
   Auto-propose from the lane + analysis; **ASK** the material ones (keys, PII/PCI, external-contract vs
   internal, framework/UI target).
3. Produce the **data/state model** (e.g. VSAM→relational schema; canonical docType→Boomi profile) and the
   **target architecture**. Write `DESIGN.md` + `SCHEMA.md`; persist to CodeLoom (`codeloom_generate_design`).

**GATE 1 (human — BRD + Design).** Present the decision sheet (RED-first for unresolved `asked`) + data
model. `AskUserQuestion`: Approve / Adjust / Auto-approve. Full-autonomy runs may auto-approve — record it.

## Step 2 — Generalize rules → Business Rules
Run `design_synthesize.synthesize_target_brs(session, project_id, decisions, target_env, llm)` (pipeline;
`codeloom_generate_design` wraps it). For each rule it produces the generalized `business_rule`, cleaned
`invariants`, `design_category`/`design_refs`, and `business_change` (empty when nothing business-visible
changes). The engine is **language-agnostic** — generalization is what removes source syntax, so there is no
`lane_guidance`/per-lane synthesis step. Report per-category counts + how many rules have a business change.

**GATE 2 (human — the rules).** Present a per-capability sample (Business Rule · Design · Business-visible
change · Invariants). `AskUserQuestion`: Approve / Adjust decisions & regenerate / Auto-approve. On adjust,
edit the decision sheet and re-run (idempotent; `replace=True`).

## Step 3 — Proceed
The Business Rules are the requirement checklist for `run`: each carries the rule (what), `design_refs`
(how it's realized), `invariants` (exact values/messages), and any `business_change`. MVP clustering / `run`
consume these; `compare` checks the target output against the Business Rule + invariants + any change.

---

## What the lane supplies (and what it does NOT)
Lanes supply **design decisions** — the architecture/schema/security/artifact→native mappings that Step 1's
decision sheet and the transform use (mainframe "Modernize the Mechanism": VSAM→relational, cursor→focus,
COMP-3→BigDecimal, batch→Spring Batch, external feeds kept; webMethods→Boomi: Flow→process, canonical→
profile, pipeline→DPP, shared service→reusable subprocess; struts/vbnet/storedproc/php likewise).

Lanes do **not** supply rule-generalization rules — generalization is language-agnostic by construction, so
the same engine cleanly recovers business rules from COBOL, webMethods, Struts, etc. with no per-lane wording
logic.
