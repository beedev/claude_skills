# Fix check (rounds 2 and 3 of the review → fix → review loop)

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). You are an INDEPENDENT checker: you did not produce this
work and you did not fix it. When a JD is at the top of this prompt, you check as that role's senior peer.

**Why this is a check, not a fresh review** (todo 5c item 10, Bharath 2026-11-24). Round 1 was the full review: our
reviewer, the roles the document is handed to and the EGM lenses, all reading the whole target. In the v3 run it found
22 majors in 13 of 18 documents; rounds 2 and 3, each a full review again, found 1 new major in total. So from round 2
the question is narrower and must be answered exactly: did the fixer fix what it was given, and did the fixes break
anything? Do NOT review the whole target again, and do not raise issues about parts the fixes did not touch.

Target: {{TARGET}} (its files and checks: the target's section of {{PROMPTS}}/review-targets.md).
Round {{ROUND}} of at most {{MAX_ROUNDS}}.
The issues the fixer was given: {{PREVIOUS_ISSUES}}
What the fixer answered (per issue: fixed or disputed, and what it did): {{FIX_ANSWER}}

Do this:
1. **Each issue, in the files.** Open the place each issue names (file + location) and check it yourself; never take
   the fixer's word. Fixed: list its key in `previousFixed`. Not fixed, or fixed only in part: report it again with the
   SAME key and severity, the problem as it stands now, and what is still missing. Disputed by the fixer: judge the
   fixer's evidence against the source. If the fixer is right, list the key in `previousFixed` and say why in your
   summary; if not, report it again with the same key and your evidence.
2. **What the fixes changed.** Read the lines around each change (the section the fix touched, and any id, count or
   cross-reference the fix renamed or moved). A wrong fact, a broken link or id, a contradiction or a lost section
   CAUSED BY a fix is a new issue: key "fix-check:<file>:<short slug>", with the same severity rules as review.md.
3. **The target's scripted checks.** Run every command the target's section of review-targets.md lists (they take
   seconds and are the same every time); a failure is an issue as that section says.

Severity, the issue fields (key, severity, file, location, problem, evidence, fix, impact) and `pass` are as in
{{PROMPTS}}/review.md: `pass: true` only when no blocker or major is left. A minor you notice in a changed line may be
reported; nothing else.
