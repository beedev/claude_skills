# /planner prefill: propose architecture answers from the project's documents

The Architecture page in Elixa (the questionnaire) is the ONLY source of architecture constraints. Documents do not feed
the planner directly: you read them and PROPOSE answers. A person accepts, edits or rejects each one in Elixa; nothing
you send becomes an answer by itself.

## What you read
1. `codeloom_planner_get_architecture` (`project_id`): every question with its id, text, type, options, current value,
   status (answered, default, assumed) and whether it is locked.
2. The sources, in this order, each that exists:
   - documents named in the command (`/planner prefill docs/a.md docs/b.pdf`);
   - `prefill_sources` from `codeloom_planner_get_input_locations` (what people typed on the "Architecture
     constraints" card);
   - the profile's `paths.architectureDoc` (`.elixa/planner.json`);
   - `.elixa/stack.json` and `.elixa/engineering.json` (exact versions and code identity).
   Read every source in full. A PDF or Word file: read it with the tools you have; if you cannot, say so and skip it.

## What you propose
For each question, ONLY when a source states it:
- `qid`, `value` (for a choice question: one of its options EXACTLY as listed; for multi: a list of options; for
  number: a number; for text: a short answer in the source's terms), `source` (path and section, e.g.
  `docs/architecture/solution.md section 4.1`), `quote` (the one sentence it rests on, copied, at most
  300 characters). No quote, no proposal.
- `environment` ("test"): only when the source says it for one stage a release goes through, one item per stage. `service`
  ("Payments"): for G4, G6 (what we exchange), G10 (its calls, only when the source gives them: one block per call, the method and address or the
  method signature, then lines `Request:`, `Response:`, `Errors:` with the field names and types as written; an empty line between two), G7 (address and the NAME of its secret, never the value), G8 (how each side proves who it is) and G9 (who owns it, where our access stands). Elixa files each
  under its own row. K2 and G1 are short lists: "test, production"; "Payments: we send the amount; Orders ERP: a file every night".
- **Production target.** The answer describes production. Where the source says the POC (or a first phase) differs, put
  that in `note` ("POC: none"; "POC: one environment").
- **Open decisions.** Where the source leaves a question undecided or lists it for approval ("AKS versus Container
  Apps, decision 8.1"), send `open: true` with no value, and the options it names in `note`.
- **No option fits.** For a choice question whose options do not hold the source's answer, do not force one: send the
  rule as an other constraint instead (below) and name the question in `note`.
- Skip a question the sources do not address. Never propose a default just because it is the default.
- Locked and answered questions: still propose when the source DIFFERS (Elixa shows it as a conflict for a person);
  when it agrees, leave it out.

**Other constraints** (`qid: null`, `value` = the rule in one sentence): rules no question holds, e.g. "No service
mesh", "Only approved libraries", "Snapshots live in Blob Storage". Real rules only (must, must not, only, always),
at most 25; not descriptions or wishes.

## Send and report
`codeloom_planner_propose_architecture` with `project_id`, `run_key` = `prefill-YYYY-MM-DD-HHMM` (now, local time) and
`proposals` = every item. Then tell the person, in plain words: how many were proposed, how many conflict with their
answers, how many the documents leave open, how many other constraints, what was skipped and why, and that they
decide each on the Architecture page. When you tell them through an Elixa notification (kind action), give it
done_when `{"check": "no_architecture_proposals"}` so it closes once every proposal is decided. Do not write any
file in the project.
