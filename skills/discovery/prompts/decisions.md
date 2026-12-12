# Decisions and open questions

Read `{{SKILL}}/prompts/_rules.md` first. Read every `conflicts` and `questions` entry in
`{{ROOT}}/.discovery/features/*.json`, and any question log the digests name (the customer's or ours).

Write `{{ROOT}}/.discovery/decisions.json`:
```
{"decisions": [{"id": "D-01", "title": "...", "sides": "what each source says", "baseline": "what the contract or
   scope sheet says, if anything", "proposal": "our proposed resolution", "owner": "customer|ours",
   "affects": ["requirement ids"], "sources": [...]}],
 "questions": [{"id": "Q-001", "feature": "CODE", "text": "...", "disposition": "answered|proposed|open|data-request|scope|parked|duplicate",
   "answer": "...or null", "blocks_signoff": true|false, "sources": [...]}],
 "pending": {"<requirement id>": "D-xx"}}
```
Every conflict becomes a decision (merge duplicates). Every question gets one disposition; one asked twice is one
question. `pending` lists requirements that cannot be agreed until a decision is made (they become priority D).
A question log's existing answers count as answered, with the answerer and date. Return
`{"decisions": <count>, "questions": <count>, "open": <count>, "blocks_signoff": <count>}`.
