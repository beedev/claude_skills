---
name: discovery
description: Discovery for an Elixa project. Turns a customer's messy source material (workshop transcripts, meeting notes, demo screenshots, spreadsheets, old BRDs, proposals) into a BRD, technical requirements and design.md, top down - the features first, then one agent per feature reading only its own sources, every line citing its source - and puts them where the planner reads its inputs. Use for "/discovery run [<source folder> ...]", "/discovery update" (new and changed sources only), "/discovery resume" (go on from a stopped run's files) or "/discovery status" in a planning folder.
---

# /discovery: from customer material to requirements

**What it is for.** Real projects start with a folder of everything: transcripts of ten workshops, minutes, a
thousand screenshots of the old system, the customer's scope sheet, our proposal and estimate. This skill reads all
of it and writes what the customer needs, with every line traceable to where they said it. The planner then takes it
from there (Elixa design: docs/elixa/STANDARDS-DISCOVERY-LEAN-DESIGN-2026-12-12.md, section 5).

**The method** is a person's, made repeatable: name the features from the top down, then scan the sources for each
feature. Narrow questions over bounded text are where the model is thorough; one pass over everything drops the
small rules. Steps:

1. **Inventory** (a script, about 30 seconds): every file becomes text in numbered sections (`F003-012`);
   duplicates are dropped; screenshots the customer's screen index describes are read from the index, and the rest
   are tiled 9 to a contact sheet.
2. **Digest**: one agent per batch of about 70 sections says what each part is about.
3. **Skeleton**: one agent names the features (plus a cross-cutting group: roles, security, integrations, migration,
   NFRs), each with its sections.
4. **Features**: one agent per feature, in parallel, reads only its sections and writes its requirements, exact
   business rules, screens and change wishes, conflicts and questions.
5. **Merge**, three agents in parallel: decisions and questions (a conflict becomes a decision row, never "latest
   wins"; a requirement waiting on one becomes priority D), technical requirements, design.md.
6. **Review**: one fresh agent checks 30 citations against the sources, reads every section nothing cited, fixes.
7. **Assemble** (a script): the BRD, the workbook, the completeness check, the manifest Elixa reads.

**Speed is part of the design.** There is no stop in the middle and no review loop per document. A folder like the
Apollo LMS one (14 transcripts, 65 documents, 2,130 screenshots) should take under an hour. Do not add steps.

## Files

`SKILL_DIR` is the real folder of this file (resolve symlinks).

| File | What it is |
|---|---|
| `discovery.js` | the workflow (steps 2 to 6). Start it only by `scriptPath`; never paste or edit it |
| `prompts/` | `_rules.md` (every agent reads it), `digest.md`, `skeleton.md`, `feature.md`, `decisions.md`, `technical.md`, `design.md`, `review.md` |
| `scripts/sources.py` | the inventory (`scan`) and the section reader (`show`) |
| `scripts/assemble.py` | the BRD, workbook, completeness check and manifest |

**Commands.** Run every script as `python3 <full path> ...`, one command per call: no `cd`, no `&&`, no variable in
front of the command (the environment already holds `ELIXA_SEND` and the rest), so the launch's permissions match.
An Elixa install puts its Python first on the PATH, with python-docx, openpyxl, python-pptx, pypdf, xlrd and Pillow.

## Where things go

The current folder is the **planning folder** (the planner's; `.elixa/planner.json` links it to the Elixa project).
- `.discovery/`: working files (the text, digests, skeleton, feature JSON, decisions, checks). Kept, so `update`
  can reuse them.
- `inputs/discovery/`: the outputs: `brd.md`, `brd.json`, `brd.xlsx`, `technical-requirements.md`, `design.md`,
  `sources.md`, `manifest.json`. Elixa reads the manifest and shows these on the Documents tab as planner inputs
  (BRD → requirement documents, technical requirements → non-functional requirements, design.md → design documents).

## /discovery run and /discovery update

1. **The sources.** The folders given after the command; otherwise the project's "Discovery sources" location in
   Elixa (`codeloom_planner_get_input_locations`: its `discovery_sources`). None: say so (a `codeloom_notify` kind
   ask when linked to Elixa) and stop.
2. **Tell Elixa it started:** `python3 SKILL_DIR/../planner/scripts/elixa_run.py start discovery "/discovery <mode>"`.
   It never fails the run.
3. **Inventory:** `python3 SKILL_DIR/scripts/sources.py scan --root <planning folder> <sources...>` (add `--update` for
   update). Print its OK line and any UNREAD lines. In update mode with nothing new or changed: say so and stop.
4. **The workflow:** read `batches` from `.discovery/sources.json`, then
   `Workflow({scriptPath: "SKILL_DIR/discovery.js", args: {mode: "run"|"update", root: <planning folder>, skillDir: SKILL_DIR, batches}})`.
   Wait for it. Between steps you may run `elixa_run.py check "<step>"`; exit code 3 means a person asked to stop.
5. **Assemble:** `python3 SKILL_DIR/scripts/assemble.py --root <planning folder>` and print its OK line.
6. **Finish:** `elixa_run.py finish done "<the OK line>"` (or `failed` with the reason). When linked to Elixa, one
   `codeloom_notify` kind report: what was made, the counts, how many sections are unmapped, the decisions and open
   questions waiting for the customer, and the link `/project/<id>/planner?view=setup&sub=discovery`.

A failed feature or digest is listed in the workflow's return value. Rerun `/discovery update` after fixing its
cause, rather than starting over.

## /discovery resume

A run that stopped part-way (stopped by a person, a session that ended, a failed agent) goes on from its files: no new
scan. Step 2, then `python3 SKILL_DIR/scripts/sources.py progress --root <planning folder>` (one JSON line: the
digests, the skeleton and the features already written since the last scan), then step 4 with `mode: "run"` and that
JSON as `done`, then steps 5 and 6. Nothing is redone that was written.

## /discovery status

Print `inputs/discovery/manifest.json`'s counts and `changed_since_last`, and `.discovery/sources.json`'s counts.

## What this skill never does

- Make a prototype or choose a visual style (the planner does that, in the project's standards).
- Settle a conflict between sources by date or by guess (it becomes a decision).
- Send the customer's material to any outside service.
