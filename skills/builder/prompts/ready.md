# Builder step 1: is the slice ready to start?

Inputs: the planning folder {{PLANNING}} (read only), the slice {{SLICE}}, the code folder {{CODE}}.

Read the slice's section in `{{PLANNING}}/docs/deliverables/delivery-plan.md` (its stories, "Needs", "Done when",
"Who may do what"), then only the documents it names: the ADRs in `docs/deliverables/decisions/`, the client
questions in `docs/requirements/register.json` ("Client questions", with their "Default until answered"), the API
operations in `docs/deliverables/api/*.yaml`, the stories in `docs/requirements/register.json` "items".

Write `{{CODE}}/epics/{{SLICE}}/ready.md` with:
1. **Decisions needed** — each ADR the slice needs: id, title, status (accepted / proposed). For a proposed one, the
   decision this build will assume and why.
2. **Client questions** — each one the slice depends on, with its default until answered.
3. **Contradictions in the inputs** that this slice touches (two documents saying different things about the same
   thing: names of permissions, operations, fields, numbers). For each: both places, quoted, and which one the build
   follows and why.
4. **Environment for this run** — what the build may assume on this machine (Docker, Java 21, Maven, Node, ports),
   and what stands in for cloud pieces (e.g. a local folder for Blob Storage, a local OIDC server for sign-in).
5. **Blockers** — anything that cannot be assumed. Write "None" if the defaults cover everything.

Plain English (SEDFP: simple words, reasons shown, each term explained once). Cite file and section for every fact.
Return a three-line summary: decisions assumed, contradictions found, blockers.
