# builder skill: changes

## 2026-11-14: first version
- SKILL.md (init, slice, status), prompts for ready, dod, dod-review, tests, build-story, fix; scripts check.py
  (runs every DoD check, own process group, output to files, frozen-test tamper detection, results history),
  freeze.py, report.py (report from results, failures first). Design: Elixa docs/planner/BUILDER-DESIGN.md.
- Self-tested on a throwaway slice: pass, fail, manual and a tampered frozen test are each reported correctly.
