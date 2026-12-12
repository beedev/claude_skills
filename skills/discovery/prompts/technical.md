# Technical requirements

Read `{{SKILL}}/prompts/_rules.md` first. Read the cross-cutting features in `{{ROOT}}/.discovery/features/`
(group Technical or Foundation, and every requirement of kind nonfunctional anywhere), and the digests of the
technical discussions.

Write `{{ROOT}}/inputs/discovery/technical-requirements.md`, for an architect: deployment topology, environments,
data storage and replication, integrations (each system, direction, what passes), authentication and sign-in,
data migration (what moves, the controls), files and media, and the non-functional requirements written so they
can be tested (a target value and how it is measured; "TBC" where no source gives one). Every line cites its
sources. Note agreed proofs of concept and conflicts between the customer's IT decisions and our plan.
Return `{"sections": <count>, "nfrs": <count>}`.
