# Fix one area's review findings

Read `{{PROMPTS}}/_shared.md` and `{{PROMPTS}}/_stable-ids.md`. Area: {{AREA}}. Findings from an independent review:
{{ISSUES}}

Fix every blocker and major in the files, keeping the formats of the deliverables' prompts (`{{PROMPTS}}/`). When
a finding is about the foundation, change `docs/deliverables/foundation.md` first, then every rendered document it
touches, so they still agree. A finding you think is wrong: do not change the files for it; dispute it with the
evidence. After fixing, run the checks the targets' prompts name (design_check.py, plan_check.py,
acceptance_check.py, diagram_check.py, md_json_agree.py, whichever apply) and fix what fails.

Write `docs/reviews/{{RUN}}/{{AREA}}-response.md`: each finding, then "Fixed: <what changed, where>" or "Disputed:
<why, with evidence>". Return per finding {key, outcome: fixed|disputed|not-fixed, why}.
