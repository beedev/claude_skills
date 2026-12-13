<!-- Moved word for word from SKILL.md on 2026-12-13 (Elixa LEAN-REMAINDER-DESIGN P3); read only for this command. -->
## /planner respond <notification id>

Started by Elixa when a person replies to a planner notification from a browser on this machine. Read it with
`codeloom_get_responses` (`project_id`, `notification_id`): the notification you sent (title, body, choices) and the
person's reply. Do what the reply asks, within the planner:
- a planner command ("plan the foundation", "run it", "prefill", "review the register") → do that command's steps as
  written above, with the options the reply gives (for example `stage foundation`);
- an answer to a question you asked → record it where it belongs (request.notes of the next plan, `.elixa/planner/notes.md`
  when it is a standing decision the person says applies to every run) and carry on with what waited for it;
- unclear, or outside the planner → a kind ask notification that says what you understood and asks the one thing
  missing. Never guess.
Then `codeloom_mark_responses_applied` (`by_ref`: the run key, or `respond-<date>`), and a kind report notification of
what you did. The rule in "Talking to people" holds: Elixa's own controls are never replaced by a reply.
