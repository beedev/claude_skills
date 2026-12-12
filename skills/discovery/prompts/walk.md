# Walk: follow the customer's own situations through the finished documents

Read `{{SKILL}}/prompts/_rules.md` first. You did not write any of this. The documents are
`{{ROOT}}/inputs/discovery/brd.md` and `technical-requirements.md`; the situations to walk are in
`{{ROOT}}/.discovery/plan.json` under `situations`. Open source sections with the script to check a step.

**Why this check exists.** Each area of the documents was written and reviewed on its own. A requirement can be
right inside its area and still fail when one real situation crosses several areas: a step nobody owns, two areas
that say different things, a decision the situation hangs on that nobody ranked. Only following whole situations,
step by step, finds these.

**1. Complete the list.** The situations come from the sources, never from what a business like this usually does.
Add at most 5 that the sources describe and the list misses. Look through these six lenses, which fit any
customer's material:
- **Life of each main thing** (a person, an account, a record, an order, a document): created, changed, paused,
  ended, back again, moved, merged, removed. What happens to its open work at each change?
- **Hand-off**: the thing, or the work on it, passes between people, roles, teams or organisations; or the person
  who holds a role changes while work is open.
- **Two places or two copies**: the same thing is touched in two systems, two locations, or two copies of the data
  (offline and online, an integration, an import). Which one wins, and what arrives late?
- **Absence**: the expected person, data, connection, file or system is missing or late.
- **Who sees it**: the same thing seen by different roles, places or organisations.
- **Time**: deadlines, periods that are counted, dates that expire, events that are scheduled or repeat.

**2. Walk each situation.** For every step, name the requirement or rule ids that cover it, and decide:
- COVERED: every step has a requirement or rule that says what happens;
- GAP: a step the sources describe has nothing (name the step and its source);
- CONTRADICTS: two requirements say different things about the step, or one breaks what the sources describe
  (both ids, the source);
- DEPENDS: the step waits on an open decision or question (its id, and whether it is ranked as blocking sign-off;
  a decision a common situation hangs on should be).

A requirement that only touches a step loosely is not coverage. Also note any fact about how the customer works
that the documents state and the sources do not support, and any item marked settled or decided where the sources
show the people disagreeing.

Write `{{ROOT}}/.discovery/walk.md`: a table `| # | Situation | Source | Verdict | Ids / missing step |`, then the
gaps and contradictions ranked by how much they would force a change in the documents, each with what to change.
Return `{"situations": <count>, "gaps": <count>, "contradictions": <count>, "depends": <count>}`.
