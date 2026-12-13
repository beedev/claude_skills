---
name: discovery
description: Discovery for an Elixa project. Turns a customer's messy source material (workshop transcripts, meeting notes, demo screenshots, spreadsheets, old BRDs, proposals) into a BRD, technical requirements and design.md the way a good analyst does - you, the lead, weigh the sources and draw the module map; readers collect cited evidence in parallel; one writer per module group writes the whole area; you consolidate with a decision register and ranked questions; an independent reviewer checks - and puts them where the planner reads its inputs. Use for "/discovery run [<source folder> ...]", "/discovery update" (new and changed sources only), "/discovery resume" (go on from a stopped run's files) or "/discovery status" in a planning folder.
---

# /discovery: from customer material to requirements

**What it is for.** Real projects start with a folder of everything: transcripts of ten workshops, minutes, a
thousand screenshots of the old system, the customer's scope sheet, our proposal and estimate. This skill reads all
of it and writes what the customer needs, each line traceable to where they said it, at the grain of a good BRD. The
planner takes it from there (Elixa design: docs/elixa/STANDARDS-DISCOVERY-LEAN-DESIGN-2026-12-12.md, section 5).

**How it works: one mind judges, many hands read.** You are the lead analyst for the whole run. Quality comes from
few minds holding whole subjects: you weigh the sources and draw the map; one writer per module group writes that
whole area and judges what matters in it; you reconcile across groups. Speed comes from reading in parallel: readers
collect the evidence for one module each and write no requirements. Never let many agents each write fragments: that
gives volume, duplicates and no judgment. Scripts do what is mechanical (text, sections, the workbook, the
completeness check).

## Files

`SKILL_DIR` is the real folder of this file (resolve symlinks).

| File | What it is |
|---|---|
| `discovery.js` | the workflow, three entry points: `digest`, `write` (readers, then writers and design notes), `review`. Start it only by `scriptPath` |
| `prompts/` | `_rules.md` (every agent reads it), `digest.md`, `reader.md`, `writer.md`, `design.md`, `review.md` (area by area), `walk.md` (the customer's situations followed across areas) |
| `scripts/sources.py` | `scan` (the inventory), `show` (read sections), `progress` (what a stopped run wrote) |
| `scripts/assemble.py` | brd.md, technical-requirements.md, brd.json, `<project>_BRD.xlsx` (Elixa's project name; brd.xlsx when not linked), the completeness check, the reference and authority checks (a requirement resting only on our own material must be A) and the manifest |
| `scripts/workbook.py` | brd.xlsx, the customer's review copy: Overview, Summary, Modules, Requirements, Technical requirements, Business rules, Decisions, Settled conflicts, Open questions, Question disposition; clean text in every cell, Status and comment columns with drop-downs |

**Commands.** Run every script as `python3 <full path> ...`, one command per call: no `cd`, no `&&`, no variable in
front of the command, so the launch's permissions match. An Elixa install puts its Python first on the PATH.

**Where things go.** The current folder is the planning folder (`.elixa/planner.json` links it to Elixa).
`.discovery/` holds the working files; `inputs/discovery/` the outputs, which Elixa shows on the Documents tab as
planner inputs (BRD → requirement documents, technical requirements → NFRs, design.md → design documents).

## /discovery run

1. **Sources.** The folders given after the command; otherwise Elixa's (`codeloom_planner_get_input_locations`: its
   `discovery_sources`). None: say so (a `codeloom_notify` kind ask when linked) and stop.
2. **Tell Elixa:** `python3 SKILL_DIR/../planner/scripts/elixa_run.py start discovery "/discovery run"`. Between
   steps, `elixa_run.py check "<step>"`; exit code 3 means a person asked to stop: stop there (resume continues).
3. **Inventory:** `python3 SKILL_DIR/scripts/sources.py scan --root <planning folder> <sources...>`. Print its OK and
   UNREAD lines.
4. **Digest:** `Workflow({scriptPath: "SKILL_DIR/discovery.js", args: {step: "digest", root, skillDir: SKILL_DIR,
   batches}})` with `batches` from `.discovery/sources.json`.
5. **You weigh the sources and draw the map** (the step that decides the quality). Read `.discovery/sources.md` and
   every digest in `.discovery/digests/`. Open a section only where a digest leaves you unsure. Write
   `.discovery/plan.json`:
   - `sources`: one entry per source or session: a short `code` people can read (`8D` for the 8 Dec workshop, `SCOPE`
     for the scope sheet), its `files`, `what` it is, its `date`, its `authority` (decided, customer, workshop,
     ours-plan, ours-presales, open-log; see `_rules.md`) and why;
   - `baseline`: what binds when sources disagree (normally the agreed scope sheet, the SOW and the estimate; a
     workshop statement that changes it becomes a decision, never "latest wins");
   - `groups`: 4 to 7 module groups as a person would split the product (for example foundation, learning, talent,
     documents and communication, technical), each `{id, title, file: "<id>-<slug>.md", technical: true|false,
     modules: [{code (2 to 4 capitals), title, covers, sections (every section id about it), screens (index rows or
     image ids)}]}`. Every section with requirement content belongs to at least one module. Put non-functional
     needs, security, sync, integration and migration in the technical group.
   - `situations`: 8 to 15 end-to-end situations the sources themselves describe, each `{id: "S-01", title,
     steps: [short lines], sources: [cites]}`. Take them from the material, never from what a business like this
     usually does. Choose the ones that cross areas, seen through six lenses: the life of each main thing (created,
     changed, paused, ended, back again, moved, removed), hand-offs between people or teams (and a role's holder
     changing while work is open), two places or copies of the same thing, something expected that is absent or
     late, who sees what, and time (deadlines, counted periods, expiry). They are walked through the finished
     documents in step 9.
6. **Read and write:** `Workflow({scriptPath, args: {step: "write", root, skillDir, groups}})`. Readers collect each
   module's evidence; each group's writer starts when its readers finish; the design notes follow.
7. **You consolidate.** Read each `.discovery/groups/<id>.json` (not the whole documents). Then:
   - the same need written in two groups: keep it in the owner, edit the other to refer to it (`Edit` in
     `inputs/discovery/groups/`); a contradiction between groups becomes a decision;
   - a conflict the authority order settles (the higher source wins, nothing for the customer to choose) is NOT a
     decision for the customer: record it with `status: "settled"`, `baseline` = what stands and the source that
     settles it, `proposal` = what changes in our documents; it is printed in its own table, kept out of the
     register. Only what the customer must choose is a decision (on the LMS run, 70 of 121 "decisions" were our own
     corrections, which made the register too long to discuss in a meeting);
   - write `.discovery/decisions.json`: the decision register, `[{id: "D-01", title, sides: [{says, source}],
     baseline, proposal, owner, affects: [requirement ids], status}]`, every conflict from every group, and set those
     requirements to priority D in their groups (name the decision as `D-nn` in the requirement); give a decision
     `group` when it belongs to one area;
   - a conflict is `settled` only when the sources show the choice made; quote what each person said in `sides`.
     Two people who said different things is a decision, even if one of them is senior;
   - write `.discovery/questions.json`: every question, merged, ranked by what blocks the most work (a decision or
     question that one of the situations in plan.json hangs on blocks sign-off), `[{id: "Q-01",
     rank, group, text, to, disposition (open, data-request, scope, answered, proposed), blocks_signoff}]`;
   - write `inputs/discovery/00-front.md`: the title and what the document is; how to read it (the source codes with
     their authority, the priority codes, every technical term explained, the baseline rule); then three markers on
     lines of their own, under headings of yours: `<!-- module-map -->`, `<!-- decision-register -->`,
     `<!-- top-questions -->`, `<!-- settled -->`; and a short glossary of every abbreviation and technical term the
     documents use (MVP, SOW, RPO, P95, the product names), one plain line each. Never type those tables: the assembly script prints them from plan.json and the
     registers, and prints each area's decisions and questions where its writer left `<!-- register -->`. The
     registers are the one copy; to change a decision or a question, change the register and assemble again.
8. **Assemble:** `python3 SKILL_DIR/scripts/assemble.py --root <planning folder>`. Print its OK line. REFERENCE
   PROBLEMS (in manifest.json `reference_problems`: an id named in a document that no register holds, or one id
   used twice) are fixed in the registers or the documents now, and assembled again; any unmapped
   section is read now and added to a module's evidence or listed in the front part as not used, with the reason.
9. **Review and walk:** `Workflow({scriptPath, args: {step: "review", root, skillDir}})`. Two fresh agents at once:
   the review (`.discovery/review.md`, area by area, as the customer's architect) and the walk
   (`.discovery/walk.md`: each situation in plan.json followed step by step through the documents; it finds the
   step nobody owns, two areas that disagree, the decision a situation hangs on). Then fix every finding of both
   yourself (in the group documents, the decisions or the questions: a gap becomes a requirement where the sources
   say what happens, otherwise a question; a contradiction becomes one rule or a decision; a decision a situation
   hangs on is ranked to block sign-off), add `## Review and what changed` to `00-front.md` (each finding and the
   change), and assemble again.
9b. **Outside review, one round by Codex** (only when Codex is installed): `python3 <planner skill>/scripts/outside_review.py
   --root <planning folder> --prompt SKILL_DIR/prompts/review.md --out .discovery/outside-review.json --done
   inputs/discovery/00-front.md` (the planner skill's folder is next to this one). `ok` true: fix each blocker and
   major as in step 9, add them under `## Review and what changed` as "Outside review", and assemble again. `ok`
   false with `skipped`: write one line under that heading ("No outside review: <skipped>") and go on. It never
   stops the run.
10. **Finish:** `elixa_run.py finish done "<the OK line>"` (or `failed` with the reason). When linked to Elixa, one
    `codeloom_notify` kind report: what was made, the counts, the decisions and blocking questions waiting for the
    customer, and the link `/project/<id>/planner?view=setup&sub=discovery`.

**Speed.** Readers run all at once; writers, one per group, in parallel; every agent follows this session's model
(Elixa's discovery model on How Elixa runs). You write the plan,
the front part and the fixes, not the requirements. A folder like the Apollo LMS one (14 transcripts, 65 documents,
2,130 screenshots) should take well under an hour. Do not add steps or loops.

## /discovery update

New or changed sources after a run. Step 2, then step 3 with `--update` (nothing new: say so and stop), step 4 (only
the new batches are digested). Then read the new digests, add their sections to the right modules in `plan.json` (a
new module when nothing fits), delete the evidence notes of the modules that gained sections and the group index
(`.discovery/groups/<id>.json`) of their groups, and run steps 6 to 10 with `done` from step 3 of resume below:
untouched modules and groups are kept. Keep every existing requirement id; new ones follow the last.

## /discovery resume

A run that stopped part-way goes on from its files, with no new scan: step 2, then
`python3 SKILL_DIR/scripts/sources.py progress --root <planning folder>` (one JSON line: digests, plan, evidence,
groups, design, front, review written since the last scan). Pass it as `done` to each workflow step, skip the steps
whose output exists (no plan: from step 5; no front: from step 7), and go on. Nothing written is redone.

## /discovery status

Print `inputs/discovery/manifest.json`'s counts and `changed_since_last`, and `.discovery/sources.json`'s counts.

## What this skill never does

- Make a prototype or choose a visual style (the planner does that, in the project's standards).
- Settle a conflict between sources by date or by guess (it becomes a decision).
- Present our own pre-sales assumptions as the customer's requirements.
- Send the customer's material to any outside service.
