# /highway cluster — Stage 3, group processes by what they are for

The only stage that needs a language model. Stage 4 can compare processes without this;
what it cannot do is say *why* three processes belong together. "These all move
invoices" is a judgement about meaning, and meaning is the one thing a diff cannot
produce.

Reuse the shape already proven in `brd_synthesize`: one bounded call, an explicit
"business areas, not code folders" instruction, evidence and confidence required.

## Step 1 — build the pack

From the fingerprints, one compact card per process: name, package, entity, purpose,
systems touched, business entities, rule count, how it is started, what it subscribes
to, and which shared services it uses.

Cluster **processes**, not every helper service. Entry points and trigger targets are
the processes; the rest are their machinery.

Measured on the Gates pilot: ~700 characters per process. Comfortably one call for a
group. At estate scale this needs chunking by family first.

## Step 2 — ask

A capability is a business area — "keep the finance ledger in step with the ERP". It is
not a folder, not a technology, not a team.

Rules the answer must follow:

1. Every process appears in exactly one capability.
2. Invent nothing. Only the processes given.
3. Each capability: a name, one sentence of purpose, its processes, the evidence that
   led there, and a confidence.
4. A framework every capability uses — error handling, logging, config — is **not** a
   business capability. It goes in `cross_cutting`.
5. Genuine uncertainty goes in `uncertain` with its reason. A low confidence with an
   honest reason is worth more than a confident guess.

## Step 3 — validate before accepting

**GATE**: `@highway/rules.md` § Gate: cluster.

An unchecked model answer is a guess with good grammar. Reject and re-ask if it:

- names a process that was not in the pack
- drops one that was
- puts one in two capabilities
- gives a capability no evidence or no confidence

## Step 4 — expect disagreement, and surface it

Business grouping and structural grouping will not always agree. On the Gates pilot,
ExchangeRates belongs with finance reference data by meaning but is built like the
purchase-order interfaces. Grouping it by meaning gave 2 common stages against 11
deviations; by structure, a 7-stage highway.

That disagreement is a real architectural decision, not a bug. Carry it into `uncertain`
and let Stage 7's cohesion check confirm it independently.

Then `/highway patterns`.
