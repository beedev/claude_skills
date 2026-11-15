# builder skill: changes

## 2026-11-15: code is documented as it is written
- `prompts/doc-standard.md` (new): the SEDFP standard for comments: every class and method says what it is for,
  every input, the output, the failures and the planning id behind a rule.
- `scripts/doc_check.py` (new, standard library only): checks Java (src/main), Python, TypeScript/JS and shell for a
  comment on every class and method, an @param for every parameter, @return, @throws; exit 1 on any gap. Test code
  is not checked (frozen). Copied into the code folder at init and at each slice start.
- `scripts/same_code.py` (new): proves a change touched comments only (code compared with comments removed).
- SKILL.md rule "the code is documented as it is written"; dod.md always adds the "documentation" item;
  dod-review.md blocks a DoD without it; build-story.md and fix.md write comments to the standard and run the check.
- The builder's own scripts documented to the same standard (comments only, proved with same_code.py).

## 2026-11-14: first version
- SKILL.md (init, slice, status), prompts for ready, dod, dod-review, tests, build-story, fix; scripts check.py
  (runs every DoD check, own process group, output to files, frozen-test tamper detection, results history),
  freeze.py, report.py (report from results, failures first). Design: Elixa docs/planner/BUILDER-DESIGN.md.
- Self-tested on a throwaway slice: pass, fail, manual and a tampered frozen test are each reported correctly.
