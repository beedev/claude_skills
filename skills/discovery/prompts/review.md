# Review: read it as the customer's architect would, before it goes out

The writing is checked too: ~/.claude/commands/shared/writing.md (its "Reviewers" part): jargon, hype or unexplained terms in a customer document are findings.

Read `{{SKILL}}/prompts/_rules.md` first. You did not write any of this. Read `{{ROOT}}/inputs/discovery/brd.md`
(its front part in full, then each group), `technical-requirements.md` and `design.md`. Open source sections with
the script to check what you doubt.

Find what would embarrass us in front of the customer, at most 12 findings, the worst first:
- a requirement that says something the source does not say, adds a detail (a condition, number, step or actor),
  turns today's behaviour, a habit or a wish into a rule, or keeps only one side of a discussion (check at least 20
  cites, chosen across every group, against their sections);
- something stated as settled that waits on a decision, or a conflict settled by recency instead of the baseline;
- an assumption from our own pre-sales documents presented as the customer's requirement;
- a whole subject the sources discuss that the documents miss (look at the module map against the digests);
- duplicates or contradictions between groups;
- non-functional requirements that cannot be tested (no number, no target);
- questions that are not traceable or have no owner.

Write `{{ROOT}}/.discovery/review.md`: a table `| # | Finding | Evidence | What to change |`, then the cites you
checked with OK or WRONG. Return `{"findings": <count>, "cites_checked": <count>, "wrong": <count>}`.
