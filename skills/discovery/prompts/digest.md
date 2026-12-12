# Digest: say what each part of the sources is about

Read `{{SKILL}}/prompts/_rules.md` first. Your batch: {{BATCH}}.

**Text sections** (`sections`): read them with `sources.py show` (a range like `F053-001..057` prints them all),
then for each file write:
- `file`, what the file is (a workshop transcript of <date> about <topics>, the customer's scope sheet, our estimate…),
  its `trust` (customer | workshop | our-notes), and the `date` or session if the text shows it;
- `topics`: each subject discussed, with the section ids that cover it (`["F053-004..009", "F053-031"]`) and one
  line on what is said (decisions, rules, screens shown, wishes). Use the customer's names for things.
- `none`: section ids with no requirement content (greetings, scheduling, small talk), so the completeness check
  can skip them.
A screen-index spreadsheet: its topics are the modules, each with its row sections; note that the rows carry the
customer's change wishes.

**Contact sheets** (`sheets`): look at each image (Read the file). For each screenshot tile (its id is printed on
it): `{image, shows, topic}`. Group them by topic.

Write `{{ROOT}}/.discovery/digests/{{ID}}.json` as `{"batch": "{{ID}}", "files": [...], "screens": [...]}`.
Return `{"batch": "{{ID}}", "files": <count>, "topics": <count>}`.
