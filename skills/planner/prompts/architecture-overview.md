# Deliverable: the architecture overview (a presentation)

Read _shared.md and _stable-ids.md. Output: docs/deliverables/architecture-overview.md (the source, written as
slides), then docs/deliverables/architecture-overview.html (the deck people present, made from it by a script).

**What it is for.** Bharath, 2026-11-28: "a nice presentation of architecture overview - basically, listing the
requirement and how the arch fits that requirement and tie it to constraints and risks and implementation process all
in SEDFP". The architecture document says how the system is built, part by part; the risk register, the threat model,
the decision log and the delivery plan each say one more thing. Nobody who was not in the room can hold all of them at
once. This deck walks one requirement group at a time and shows, on one slide, the need, the design that meets it, the
decisions and constraints it rests on, the risks and how each is handled, and when and how it is built and tested. Its
readers are the client, a new team member, a manager: people who must understand and trust the plan without reading
600 KB of documents. English is not every reader's first language.

**Made only from the planner's own documents, never invented.** Read, in this order (grep first, then read the parts
you need; most of these files are large):
- docs/planning/scope.md and docs/planning/user-personas.md: what the system is for and who uses it;
- docs/requirements/register.json: the requirements (id, title, priority, persona, story); the stories' ids are what
  each group slide cites;
- the architecture in effect (inputs.json's `architecture` ref, e.g. architecture-generated/ARCHITECTURE.md and its
  TRACE.md, or the supplied architecture document with docs/analysis/architecture-review.md): the parts, the flows
  (F-…), how each quality is met, the open questions;
- .elixa/architecture.json: the binding architecture answers and other constraints (what is fixed and by whom);
- the decision log: .elixa/decisions.json (status of every ADR) and docs/deliverables/decision-log.md (context,
  consequences, options rejected). Cite an ADR only if it exists; an accepted ADR binds, a proposed one is "waiting";
- docs/deliverables/nfr-baseline.md: the non-functional criteria (NFR-…), measurable, supplied or assumed;
- docs/deliverables/threat-model.md (TM-…) and docs/deliverables/risks.md (RK-…);
- docs/deliverables/delivery-plan.md: epics (EP-…), slices (SL-…), build steps (B-…), the critical path, what is later;
- docs/analysis/traceability-and-gaps.md: gaps and conflicts, for the "still open" slide;
- docs/deliverables/acceptance-tests.md and test-plan.md, if made: how each story is tested.
- docs/deliverables/feature-designs/index.json and its files, if made: each story's design (the parts, decisions,
  operations, tables, threats and layers that serve it, where it goes in the code). The epic's story-design file is
  where the group's slide points a developer for the detail.
Every fact on a slide comes from one of these and carries its id. If a document is missing (not made in this run or an
earlier one), say so on the slide where it would be used ("no threat model yet") and never fill the gap yourself.
Nothing here is new design: a gap you find is reported on the "still open" slide, never solved in the deck.

**The requirement groups.** One group per epic of the delivery plan (EP-01, EP-02, …), in the plan's order; its stories
are the epic's stories. Then one group per main non-functional area of the NFR baseline (for example performance,
availability and recovery, security and sign-in, privacy, accessibility), with its NFR ids. Every requirement in the
register is cited on at least one slide, and every NFR area has at least one of its criteria cited (the check script
fails otherwise). A group too big for one slide continues on a second slide with the same heading and "(2 of 2)".

**The slides** (Markdown; every `## ` heading is one slide, `###` are the parts inside a slide). First the two
standard lines of every deliverable ("Written by …" and "Inputs used …"), then:

1. `# Architecture overview: <project name>` — the title slide: one sentence on what the system is, for whom, and what
   this deck shows; the run key and the documents it is made from (one line each).
2. `## How to read this deck` — what each kind of id means, once, in plain words (a story id, ADR = an architecture
   decision record, RK = a risk, TM = a threat, NFR = a non-functional criterion, EP / SL / B = an epic, a slice, a
   build step, F = a flow), and the five parts every group slide has.
3. `## What the system is, and for whom` — the problem, the users (personas, with what each is trying to get done), what
   is in scope and what is out (from scope.md), the numbers that shape it (users, volumes, load).
4. `## The big picture` — the parts and how a request moves through them, from first principles: the forces that shaped
   the design (what must be fast, what must never be wrong, what is fixed by a constraint) and the main parts, each in
   one line. A small diagram as indented text or a table (the deck works without a network, so no Mermaid).
5. `## The constraints everything rests on` — the binding architecture answers and the other constraints, with who
   fixed each and what it rules out; the accepted decisions every group relies on (ADR ids).
6. One slide per epic: `## EP-nn <epic name in plain words>`, with exactly these five parts:
   - `### The need` — the requirement in the users' words: who, what, why it matters, with the story ids
     (and their priority: Must, Should, …).
   - `### How the architecture meets it` — the parts, the data and the flows (F-…) that serve it; say why this design
     and not the obvious alternative, with the numbers that decided it.
   - `### What it rests on` — the constraints and decisions (ADR ids, architecture answers) this design depends on;
     what would change if one of them changed.
   - `### Risks and how each is handled` — each risk (RK-…) and threat (TM-…) that touches this group: what could go
     wrong, how likely and how bad (from the register), the mitigation and its owner, its status. If none touches it,
     write "None recorded" and say why that is believable.
   - `### How it is built and tested` — the slice and sprint, the build steps (B-…) in order and what each proves, the
     tests that prove the need (acceptance tests, the NFR's verification), what it waits for, and the epic's
     story-design file (`docs/deliverables/feature-designs/SD-<epic>-…md`) when it exists.
7. One slide per main non-functional area: `## Quality: <area> (NFR-…)`, with the same five parts (the need is the
   measurable target and whether it is supplied or assumed).
8. `## How it is built: the implementation process` — the slices and sprints in order, the critical path and what blocks
   it, how each sprint is tested and approved, what is deliberately later and why.
9. `## What was rejected, and why` — the alternatives the decision log and the architecture rejected (superseded and
   rejected ADRs, options rejected), each with the reason in one or two plain sentences.
10. `## What is still open` — open questions, decisions waiting, assumptions still on their default, gaps and conflicts
    from the traceability report, unconverged review issues: each with who must answer and what it would change.

**Writing (SEDFP, _shared.md).** Plain words; every technical term explained once, on first use ("pgvector, a
PostgreSQL extension that stores and searches vectors"). Detailed: reasons, numbers and rejected alternatives, not
slogans. First principles: each group slide starts from what the user needs and why, before how it is built. Short
sentences and short bullets: a slide is read on a screen, so at most about 12 lines of text per slide part; put the
detail on a second slide rather than shortening the reasoning. Never "§": write "section N".

**Stable across runs (_stable-ids.md).** When docs/deliverables/architecture-overview.md exists, update it: keep the
slide order and headings that still hold, change what the documents changed, and list the changes on a slide
`## Changes since the last run` right after the title slide (ids only, one line each).

**Then, in this order:**
1. `cd {{ROOT}} && python3 {{SCRIPTS}}/overview_check.py` — fix every FAIL line in the Markdown (a missing group, a
   missing part, an id that does not exist) and run it again until it prints `"ok": true`. A WARN you leave, you
   explain in your summary.
2. `cd {{ROOT}} && python3 {{SCRIPTS}}/diagram_check.py docs/deliverables/architecture-overview.md`.
3. `cd {{ROOT}} && python3 {{SCRIPTS}}/overview_deck.py` — writes docs/deliverables/architecture-overview.html. Never
   edit the HTML by hand; to change the deck, change the Markdown and run the script again.

Return: the number of slides and requirement groups, the check script's last line, and any WARN left with why.
