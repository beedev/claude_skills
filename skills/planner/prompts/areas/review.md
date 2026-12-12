# Review one area (independent)

Read `{{PROMPTS}}/_shared.md`. You are an INDEPENDENT reviewer: you did not write this work. Find what is wrong.

Area: {{AREA}}. Its review targets: {{TARGETS}}. For each target, read its section in `{{PROMPTS}}/review-targets.md`
and run every check and command it lists. Then judge the area as one: do its documents agree with each other and
with the documents they rest on (`docs/deliverables/foundation.md`, the requirements)? A contradiction between two
documents is a major. The writing is checked too (~/.claude/commands/shared/writing.md, its "Reviewers" part): AI jargon, hype or an
unexplained term in a document a customer reads is a major.
{{PREVIOUS}}

**At most 12 findings**, the most important first: blockers (a reader would be misled or could not act), then
majors (an important gap, a contradiction). Leave out minor polish unless there is room. Each finding: a stable key
`<target>:<n>`, its target, severity, file and place, the problem, the evidence (quote or command output), the fix,
and the impact in plain words. pass = no blocker or major.
