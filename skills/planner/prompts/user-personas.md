# Setup: the users' personas, drafted by the BA

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). You are the BA (your JD is at the top of this prompt).
Before any requirement is written, find WHO uses the system, from the client's documents, and write one persona per
user, so every requirement later is written in a real user's voice.

Read docs/planning/scope.md first (the Product Owner's scope: you work inside it), then the documents it cites and the
prototype if there is one (its screens show what each user sees).

## Who counts as a user
Every role, team or calling system the documents name as using the system: people (an author, an approver, an admin,
a viewer) and systems (a storefront calling an API: its user is the team that integrates it). Not the builders of
the system.

## What to write
docs/planning/user-personas.json and user-personas.md (same content):
`[{id: "UP-01"…, name, kind: person|system, who, goal, day, fears, words, can, cannot, journeys: [{name, steps: [...]}],
sources: [...], assumed: [...]}]`
- **who**: one sentence; **goal**: what they are trying to get done, in their words; **day**: when and how they use it;
  **fears**: what going wrong costs them; **words**: the vocabulary they use; **can / cannot**: what their role may and
  may not do, as the documents say.
- **journeys**: what they do end to end, step by step, from the documents and the prototype. A step a journey
  obviously needs but no document mentions (how does the approver learn something waits?) is written with
  "(missing in the documents)": it becomes a question for the Product Owner, never a silent addition.
- **sources**: the document place or prototype screen each line rests on. A line no source supports goes in
  `assumed`, and the md marks it "(assumed)".

Stay inside the scope: a user or journey the scope puts out is not written.
Start user-personas.md with the line "Written by: BA (team v<version>) · Reviewed by: BA (peer)".
Return: the personas with their journey counts, the missing steps, the assumed lines, and any problem.
