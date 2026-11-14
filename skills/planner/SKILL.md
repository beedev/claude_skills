---
name: planner
description: AI SDLC Planner for an Elixa project. Takes stock of a project's inputs (stories, customer Excel, data model, architecture constraints, design docs, Figma, prototype), plans which of 26 SDLC deliverables can be made and stops for approval in Elixa, then makes the approved ones, each through a review, fix, review-again loop. Use for "/planner init", "/planner plan", "/planner run", "/planner status" or "/planner review <target>" in a project folder.
---

# /planner — the AI SDLC Planner

**Elixa holds, this machine runs.** Every agent runs here, in this Claude Code, on this person's own plan.
Elixa (any install, including a shared server) stores the run, shows it in the project's **Planner** tab, and
is where a person approves the plan, answers questions and decides review issues. They talk through the
Elixa MCP server (`codeloom_planner_*` tools). Design: `docs/planner/MODULE-DESIGN.md` in the Elixa repo.

This skill keeps Claude Code features (the Workflow tool, the `egm:egm-*` reviewer agents). Teams on other
tools take this folder and adapt it; the catalog, prompts and scripts are plain files.

## Files in this skill

`SKILL_DIR` below is the real folder of this file (resolve symlinks: `realpath` of the folder holding SKILL.md).

| File | What it is |
|---|---|
| `catalog.json` | the 9 input types, 7 phases and 26 deliverables |
| `CONTRACT.md` | the JSON shapes of the run files (request, inputs, plan, progress, run) |
| `planner.js` | the workflow: `mode` plan, run or review |
| `prompts/` | one prompt per stage, plus `_shared.md`, `review.md`, `fix.md`, `review-targets.md` |
| `scripts/` | deterministic steps: `figma_diff.py`, `build_register.py`, `build_start_page.py` (they work on the folder given in `PLANNER_ROOT`) |

## Before anything: the project profile and the connection

The project folder (the current directory) holds `.elixa/planner.json`:

```json
{ "contract": 2, "elixaProjectId": "<uuid>", "elixaUrl": "http://localhost:3005", "projectName": "PromoEngine",
  "mcpServer": "codeloom",
  "paths": { "prototype": "prototype/", "dataModel": "docs/design/model.md", "customerExcel": "Client use cases.xlsx",
             "architectureDoc": "docs/architecture/architecture.md",
             "runs": ".elixa/planner/runs", "state": ".elixa/planner/state.json" },
  "figma": { "fileKey": "", "pageId": "" } }
```

`mcpServer` is the name the Elixa MCP server has in this Claude Code (`claude mcp list`); tools are then
`mcp__<mcpServer>__codeloom_planner_*`. If the tools are missing, tell the person how to connect, and stop:
`claude mcp add --transport http elixa <elixa address>/mcp --header "Authorization: Bearer <Elixa API key from Settings>"`.
A server added during this session is only visible in a NEW Claude Code session.

## /planner init

1. If `.elixa/planner.json` exists, show it and ask what to change.
2. Otherwise: list projects (`codeloom_list_projects`) and ask which Elixa project this folder belongs to.
3. Draft `paths` from what is in the folder (prototype folder, data-model document, the customer's Excel,
   an architecture document) and show the draft. Write it only after the person confirms.
4. Check one Planner tool answers (e.g. `codeloom_planner_get_run` with a made-up id must answer `not_found`, not "unknown tool").

## /planner plan [options]

Options (all optional, from the person's words): stories source (`jira-export:<file>`, `excel:<file>`), a supplied data
model, architecture constraints (files or `text:` lines), design docs, an NFR file, `skipFigma`, select phases or
deliverables, `want`, `skip`, `notes`, `egm: false` (cheaper: our reviewer only), `maxRounds`.

1. Read the profile. Build `request` = `{ inputs: {reqSource, dataModel, archConstraints, designDocs, nfrs, pngDir, skipFigma}, select: {phases, deliverables}, want, skip, notes }`.
2. Call `codeloom_planner_start_run` with `project_id` = elixaProjectId, `request`, `catalog` = the parsed
   `SKILL_DIR/catalog.json`, `client` = `{cli: "claude-code", machine: <hostname>}`. Keep `planner_run_id` and `run_key`.
3. Run the workflow: `Workflow({scriptPath: "SKILL_DIR/planner.js", args: {mode: "plan", root: <absolute project folder>,
   skillDir: SKILL_DIR, runId: run_key, plannerRunId, profile, request, egm, maxRounds, mcpServer}})`. Wait for it.
4. Read `<runs>/<run_key>/plan.json` and `inputs.json`. Call `codeloom_planner_save_plan` with:
   `summary`; `deliverables` = each plan deliverable `{id, decision, reason, missing, after, review}`;
   `inputs` = each `{type, status, ref, fingerprint, changed, quality, note}` plus `origin`: "supplied" when it came from
   the request, else "found"; `questions`; `inputs_fingerprint` = plan.json's `inputsFingerprint`.
5. If the plan's own review left issues open, call `codeloom_planner_save_issues` with target "planner" and them.
6. Tell the person, briefly: the counts (produce / reuse / skip / blocked), the questions, and
   `<elixaUrl><link>` where it waits for approval. **Stop. Do not start the run.**

## /planner run

1. Find the run: the newest `awaiting_approval` or `approved` run of this project (or the run key the person named),
   via `codeloom_planner_get_run`. If not approved, say who must approve it where, and stop. If `stop` is true, stop.
2. Show the person's answers and issue decisions from Elixa; pass answers into `request.notes` so stages see them.
3. Run the workflow with `mode: "run"`, the same args as plan, and `approvedBy` = the approver.
4. When it returns:
   - `stopped: "stale"` → `codeloom_planner_event` (`_run`, `stale`, payload `{detail}`) and tell the person to plan again;
   - otherwise `codeloom_planner_finish` with status `stopped` if it stopped, `failed` if any deliverable failed,
     else `done`, and a two or three sentence summary.
5. Tell the person what was made, what failed, and the unresolved review issues waiting for a decision in Elixa.

## /planner status

`codeloom_planner_get_run` for the newest run: status, approval, open questions, undecided issues, and what
the Planner tab will show as "needs you".

## /planner review <target>

Re-run one review loop on the current files: the workflow with `mode: "review"`, `only: [<target>]`, and the
latest run's key and id. Targets are the section names in `prompts/review-targets.md`.
