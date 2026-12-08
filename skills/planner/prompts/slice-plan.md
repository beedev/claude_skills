# Planner: the slice plan of one sprint backlog (stage 2b, gate 1)

Read _shared.md ({{PROMPTS}}/). Project folder: {{ROOT}}. Slice: {{SLICE}}. Run key: {{RUN_KEY}}.

You are given, as JSON, what people decided in Elixa for this sprint backlog (`codeloom_planner_get_decisions`,
slice {{SLICE}}): its requirements as groomed (title, story, acceptance criteria, priority, needs, answered questions —
`default_assumed` is an assumption — and every test case with its decision), and `sent_back_because` if a person sent
an earlier plan back. You also read `.elixa/architecture.json` (the locked foundation: design WITHIN it), the data model,
the API contracts in docs/deliverables/api/, the decision log (.elixa/decisions.json: accepted records bind, a proposed one
is a decision still to make), and the delivery plan's
earlier slices.

Write, and change nothing else:
1. **The slice section** in docs/deliverables/delivery-plan.md: replace the `### {{SLICE}}. …` section if it exists, else
   add it after the last slice. Same parts as the other slices: When, Size, What it proves, Needs (earlier slices, API
   operations, ADRs, client questions), Risks, Done when, Who may do what and what is refused, Stories (each
   `- KEY: title (priority)`), plus three new parts:
   - **Baseline**: the planning commit and the approved slices it stands on (`git -C {{ROOT}} rev-parse --short HEAD`);
   - **Contract changes**: the API operations this slice adds or changes, with their file; anything that touches a
     locked answer of the questionnaire is NOT planned here: list it under "Needs an unlock" for a person;
   - **Supersedes**: earlier slices' promises this slice legitimately replaces (`{slice, item, reason}`), if any.
2. **The acceptance cases**, only when docs/deliverables/acceptance-tests.md exists (an older project; since 2026-12-08
   the cases are Elixa's, one per criterion, and the blind tester writes the tests): replace each requirement's
   `### KEY …` section with its cases exactly as decided (accepted ones as they are, edited ones with their new text;
   rejected ones moved under a "Rejected cases" list with the reason; still-proposed ones marked "(proposed)"). Every
   expected value cites its written source.
3. **Contract changes** themselves in docs/deliverables/api/*.yaml, only for operations named in step 1.

Then an independent review of exactly these changes ({{PROMPTS}}/review.md, target "slice-plan:{{SLICE}}"), fix, and
review again (at most {{MAX_ROUNDS}} rounds). If `sent_back_because` is set, the plan must answer it point by point.

Answer with: the slice section's text (verbatim), the files you changed, the review result, and any "Needs an unlock".
