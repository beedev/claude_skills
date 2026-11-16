# Pipeline file contract (v1)

## What this is for

The refresh pipeline (`.claude/workflows/promo-refresh.js`) and the AI SDLC Planner app (`~/Desktop/ai-sdlc-planner`) never call each other. They talk only through files in the project folder. This document fixes the shape of those files. Both sides are built against it, so either can change inside without breaking the other. Any change to a file's shape bumps `"contract": 1` and is written here first.

All paths are relative to the project root. Dates are `YYYY-MM-DD`. A run is identified by its date; a second run on the same day uses `YYYY-MM-DD-2`, `-3`, … (the `runId`).

## 1. `tools/pipeline/catalog.json`: what the pipeline can produce (written by people)

```json
{
  "contract": 1,
  "inputTypes": [
    { "id": "figma", "title": "Figma design", "detect": "Figma link or PNG exports", "argument": "pngDir" }
  ],
  "phases": [
    { "id": "analysis", "title": "Analysis", "purpose": "…" }   // inputs | analysis | design | architecture | planning | reports | publish
  ],
  "deliverables": [
    {
      "id": "heuristic-review",
      "title": "Heuristic (usability) review",
      "purpose": "one sentence: what it gives the reader",
      "prompt": "heuristic.md",            // stage prompt in tools/pipeline/prompts/; "builtin:<name>" for script-driven stages
      "needs":    ["prototype"],           // ALL of these input types must be available
      "needsAny": [],                      // at least ONE of these (empty = no condition)
      "reads":    ["arch-constraints"],    // used when present, never required: a change (or a newly supplied one) forces produce; absence never blocks
      "after":    ["prototype-refresh"],   // deliverables that must finish first (when they are in the plan)
      "review":   "analysis:heuristic-review",  // review-loop target in prompts/review-targets.md; null = no loop
      "outputs":  ["docs/analysis/heuristic-review.md"],
      "readers":  ["Designer", "BA"],
      "default":  true,                    // false = only when asked for (request.json "want")
      "phase":    "analysis"               // one of catalog.phases
    }
  ]
}
```

## 2. `tools/pipeline/runs/<runId>/request.json`: what a person asked for (written by the app, or by hand)

```json
{
  "contract": 1,
  "runId": "2026-11-15",
  "requestedBy": "Bharath Devanathan",
  "inputs": {
    "reqSource": "jira-export:tools/pipeline/inputs/stories.csv",   // or "jira-jql:<query>" | "excel:<path>" | ""
    "dataModel": "tools/pipeline/inputs/model.docx",                 // "" = our default model
    "archConstraints": [".elixa/architecture.json"],                 // always the questionnaire (2026-11-16)
    "designDocs": ["tools/pipeline/inputs/ux-spec.pdf"],
    "reqDocs": ["inputs/brief.docx"],   // the customer's requirement documents (stage 1 makes stories from them)
    "designSystem": "DESIGN.md",       // the design system the generated prototype must use (optional)
    "prototypeGenerated": false,       // true: the prototype is prototype-generated/, approved by a person in Elixa
    "architectureGenerated": false,    // true: the architecture is architecture-generated/, approved by a person in Elixa
    "dataModelGenerated": false,       // true: the data model is data-model-generated/, approved by a person in Elixa
    "nfrs": "",                       // optional NFR file; otherwise NFRs come from the stories, or are ASSUMED (nfr-baseline)
    "pngDir": "tools/pipeline/png/2026-11-15",
    "skipFigma": false
  },
  "select": { "phases": ["design"], "deliverables": ["threat-model"] },  // run ONLY these (+ what they need: reused if outputs exist, else produced); empty = everything
  "want": ["api-contracts", "threat-model"],   // optional deliverables to add to the defaults
  "skip": ["demo-script"],                     // deliverables to leave out
  "approve": false,                            // false: plan and stop; true: execute the saved plan
  "notes": "free text for the planner"
}
```

The workflow takes the same fields as `args` (`date` = runId). When `args.request` names a request.json, its fields are used.

## 3. `tools/pipeline/runs/<runId>/inputs.json`: what is in effect (written by the planner)

```json
{
  "contract": 1,
  "runId": "2026-11-15",
  "inputs": [
    {
      "type": "requirements-stories",    // an inputTypes id from the catalog
      "status": "supplied",              // supplied | default | missing
      "ref": "tools/pipeline/runs/2026-11-15/inputs/stories.csv",
      "fingerprint": "sha256…",
      "changed": true,                   // since the last run
      "quality": "212 stories; 31 without acceptance criteria",   // one line, or ""
      "note": "",
      "extraRefs": [                     // optional: companion files of this input that a stage reads
        { "ref": "Clarifications.xlsx", "fingerprint": "sha256…", "readBy": ["nfr-baseline"] }
      ]
    }
  ]
}
```

**Fingerprints.** Every fingerprint (of a `ref` or an `extraRefs[].ref`) is computed with `scripts/fingerprint.py <ref>`, run from the project root, by the planner and by the executor alike. For a file it is the sha256 of its bytes; for a folder, the sha256 of a sorted listing of per-file sha256 values (the script's docstring has the exact method). Never re-describe or re-implement the method: two agents following a prose recipe do not get the same bytes.

**extraRefs.** A stage reads a file only if inputs.json lists it, as a `ref` or as an `extraRefs` entry naming that stage in `readBy`. A file next to an input that no entry lists is not read.

## 4. `tools/pipeline/runs/<runId>/plan.json` (+ `plan.md` for people): what will be produced (written by the planner)

```json
{
  "contract": 1,
  "runId": "2026-11-15",
  "createdAt": "2026-11-15T09:12:00",
  "inputsFingerprint": "sha256…",  // scripts/fingerprint.py --combine over every fingerprint in inputs.json, extraRefs included; the executor refuses a stale plan
  "summary": "two or three plain sentences",
  "deliverables": [
    {
      "id": "architecture-review",
      "title": "…",
      "decision": "produce",       // produce | reuse | skip | blocked
      "reason": "why (inputs it uses; for reuse: unchanged since <runId>)",
      "missing": [],               // for blocked: the input types or deliverables it lacks
      "after": ["data-model-review", "nfr-persona-check"],   // only deliverables that are in this plan
      "prompt": "architecture-review.md",
      "review": "analysis:architecture-review",
      "readers": ["Architect"]
    }
  ],
  "questions": [{"question": "plain, ends with ?", "context": "why it is asked, 2-4 sentences", "options": [{"label": "…", "consequence": "what happens"}], "recommendation": "which and why", "ifUnanswered": "the assumption the run makes", "affects": ["deliverable ids"]}],
  "approved": false,
  "approvedBy": "",
  "approvedAt": ""
}
```

`reuse` means the output exists and nothing it depends on changed, so it is kept as it is (incremental runs). Only `produce` deliverables run.

## 5. `tools/pipeline/runs/<runId>/progress.jsonl`: live progress (appended by the executor, read by the app)

One JSON object per line, in order:

```json
{"t": "2026-11-15T09:40:02", "deliverable": "heuristic-review", "event": "started"}
{"t": "…", "deliverable": "heuristic-review", "event": "review", "round": 1, "blockers": 0, "majors": 2, "minors": 3}
{"t": "…", "deliverable": "heuristic-review", "event": "done", "converged": true, "rounds": 2, "summary": "…"}
{"t": "…", "deliverable": "api-contracts", "event": "failed", "error": "…"}
```

Events: `started`, `review`, `fix`, `done`, `failed`, `skipped`. The run itself logs `deliverable: "_run"` with `event: "started" | "finished" | "stopped"`.

## 6. `tools/pipeline/runs/<runId>/run.json`: the run record (written at the end)

The existing shape: `date`, `kind`, `summary`, `inputs`, `stages`, `reviews: [{target, converged, rounds, open: [...]}]`, plus `contract: 1`, `runId`, `plan: "plan.json"` and `outputs: {deliverableId: [paths]}`.

## 7. Other files the app reads

- `docs/START-HERE.md`, `docs/reports/<runId>/**`: the outputs.
- `tools/pipeline/state.json`: the last run, the fingerprints, and one **build record** per deliverable: `"deliverables": {"<id>": {"run": "<runId>", "inputs": {"<ref>": "<fingerprint>"}}}`, written by the executor when the deliverable is produced, with the fingerprints of the inputs it read (from that run's inputs.json). The planner reuses a deliverable only if its record equals today's fingerprints; with no record, it decides by judgment and says so.
- `docs/changes/CHANGES-<date>.md`: the change log.
