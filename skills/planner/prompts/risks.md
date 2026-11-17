# Deliverable: the risk register (a running register)

Read _shared.md and _stable-ids.md. Output: docs/deliverables/risks.md (ids RK-…).

**Decisions are not written here** (2026-11-16, docs/planner/DECISION-LOG-DESIGN.md in Elixa). The architecture
decisions live in Elixa's decision log: read them in .elixa/decisions.json (what step 0 wrote) or
docs/deliverables/decision-log.md. Never write ADR files. When the evidence shows a decision that must be made (a gap
the architecture leaves open, a conflict between documents, an accepted decision that no longer holds), PROPOSE it:
load `select:mcp__{{MCP}}__codeloom_propose_decision` with ToolSearch and call it with the project id (from
.elixa/planner.json `elixaProjectId`), a one-line title, the decision in plain words, the context (why now), the
consequences, the options rejected with why, the sources (story, architecture D-id, question id, document section),
`supersedes` when it would replace an accepted ADR, `against` when it goes against an accepted decision or a standing
decision in request.notes without replacing it (name it with its id, e.g. "K10/K11: no backups"; the project's approval
policy never accepts such a proposal by itself), and `proposed_by` = "run {{RUN_ID}}, risk register". A person
accepts or rejects it in Elixa, unless the project's approval policy accepts decisions by itself. List what you proposed, with the ADR ids Elixa gave, at the end of risks.md.

**The old ADR files.** If docs/deliverables/decisions/ exists (ADR files written by runs before 2026-11-16), and the
decision log in .elixa/decisions.json holds at least one record, remove the folder with `git rm -r -q` and say so in
your summary ("the decision log in Elixa replaces docs/deliverables/decisions/"). If the log is empty, leave the
folder and say that it waits for the import of these files into Elixa.

**Risks: a running register, never rewritten.** Start from the existing docs/deliverables/risks.md when it exists.
- Keep every RK id and its meaning. Update a risk's status, likelihood, impact, mitigation or owner when the evidence
  changed, and say what changed in its `history` line (date, run, what and why). A risk that no longer applies is
  `closed` with the reason; it is never deleted or renumbered.
- Add new risks at the end of the series (_stable-ids.md), from every analysis of this run and the last: conflicts,
  blocked deliverables, unanswered client questions, mandatory architecture answers still on their default (never an optional default, _shared.md "Architecture answers"), the quality costs of
  constraints (for example an accepted risk such as no backups), and the threats the threat model could not mitigate.
- Each risk: id, title, category (delivery, technical, data, security, client dependency), likelihood and impact
  (low, medium, high), owner (a role), mitigation, trigger (what tells us it is happening), status (open, watching,
  mitigated, closed), the sources it rests on (ids), and the decisions it touches (ADR ids from the decision log).
- A risk whose mitigation the code must carry (for example "the pricing path never calls the model") says so in
  `build: carries mitigation`: the builder cites it in a slice's definition of done, like a threat.

Return: counts by status and category, what changed since the last run (opened, closed, changed), the decisions you
proposed with their ADR ids, and whether the old ADR folder was removed.
