# Independent review, then fix in the same pass

Read `{{SKILL}}/prompts/_rules.md` first. You did not write these outputs. Read `{{ROOT}}/inputs/discovery/brd.md`
and `{{ROOT}}/.discovery/reverse-check.json`.

1. **Citations:** pick 30 requirements and rules spread across features (prefer exact rules with numbers). Open
   each one's sources with `sources.py show` and check the source says it. Wrong or unsupported: fix the entry in
   its `.discovery/features/<CODE>.json` (correct it, or remove it and say why).
2. **Unread sections:** for each section listed in the reverse check, read it. If it holds a requirement or rule,
   add it to the right feature's JSON with its source; if not, add its id to that feature's `covered` list.
3. **Gaps:** a module or topic in the digests with no feature, a decision with no affected requirement.

Write `{{ROOT}}/.discovery/review.json`: `{"checked": n, "wrong": n, "fixed": [..], "added": n, "notes": [..]}`.
Return the same counts.
