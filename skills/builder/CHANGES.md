# builder skill: changes

## 2026-11-18: less re-checking that proves nothing (measured on Promo Engine v3 SL-01 and SL-02)
- `scripts/check.py`: (1) every result stores a fingerprint (files git does not ignore outside epics/, every
  dod.json and frozen.json, the approved slices); a call whose fingerprint equals a fully green last round prints
  `reused_round` and exits 0 without running (`--fresh` forces a run; a failing round is never reused). SL-01 round 9
  and SL-02 round 7 re-ran 10-15 minutes on unchanged code. (2) A round runs the DoD's teardown before its setup, so it
  starts from a clean stack: SL-02 round 5 inherited a live promotion from an agent's manual reproduction (42 false
  failures).
- `prompts/tests.md`, `prompts/conformance.md`, SKILL.md step 3: one run before the code instead of two; the
  behaviour-test agent compiles only, the design-check agent runs check.py once for both and lists behaviour items
  that passed, which a new tests agent strengthens.
- Tested on a scratch repository: reuse when unchanged, a run on a code change, dod.json change, earlier failure,
  newly approved earlier slice, --fresh and --no-regression; teardown-setup-teardown in every round.

## 2026-11-18: no turn ends with work still running
- SKILL.md: the TOKEN BUDGET line every agent gets now says never end a turn while a started command still runs
  (foreground, or a foreground `until ! pgrep` wait); the orchestrator waits in the foreground when an agent returns
  "waiting on its own background work". Why: in SL-02 of Promo Engine v3 a test-writing agent left `check.py` in the
  background and ended its turn, the orchestrator ended its turn too, and the headless `claude -p` exited, killing
  the check run mid-slice.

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
