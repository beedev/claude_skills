# Stage 1: Requirements from the customer's documents (design 17.2)

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/).
The documents: {{REQ_DOCS}} (paths in the project folder; Word, PDF or Markdown). They are the source. Your job is to turn
what they REQUIRE into numbered stories a team can groom, without adding anything they do not say.

## 1. Read the documents faithfully, with a script you keep
Write docs/analysis/build_requirements_documents.py (read every document → write the outputs), so a re-run gives the
same result and a new document version is a diff, not a rewrite.
- Word: python-docx. Keep the heading levels, every paragraph, numbered and bulleted lists, and every TABLE (row by
  row). Extract the embedded images to docs/inputs/<document name>/images/ and LOOK at each one with Read (they are
  often the diagrams the text refers to); note what each shows in one line.
- PDF: pdftotext or pypdf; Markdown: as is.
- Write each converted document to docs/inputs/<document name>.md. Refer to a place in a document by its short name
  and heading, for example "Final Design, section 'The four modes'".

## 2. Stories, one need each
docs/analysis/requirements-documents.json: an array of
`{id, title, story, acceptance:[...], assumed:[indexes into acceptance], priority, persona, category, nfr, source_ref,
source_quote, questions:[{id, text, blocking, default}], notes, status, last_seen}`.
- id: "DR-001"… for functional needs, "DN-001"… for non-functional ones (stable across runs, _stable-ids.md).
- story: "As a <role the document names>, I want …, so that …". The role is the document's own word.
- acceptance: Given / When / Then. Use the documents' own examples, numbers and rules first (they are often exact:
  "four modes", "28 templates", "to the cent"). A criterion you had to add so the story can be tested is allowed only
  when it follows directly from the text, and its index goes in `assumed`; it is shown as assumed, never as given.
  Thin text gives a thin story with an honest note, not invented detail.
- priority: the document's word (must, required, POC, phase 2, out of scope) mapped to Must / Should / Future; where
  it gives none, "Should" and say so in notes.
- source_ref: document short name + heading (+ table row or list item); source_quote: the sentence it rests on.
- questions: what the text leaves open for THIS story, as a decision request: `text` (a question), `blocking` (true when
  the story cannot be built or tested without the answer), `default` (what the build assumes if nobody answers). Every
  "to confirm", "assumption", "TBD", "proposal" in the documents becomes a question on the stories it affects. Ids
  "Q-001"…, shared by every story it affects.
- **Two documents that disagree**: never pick silently. Write the story the way the newer or more specific document
  says it, and add a blocking question naming both places.
- Out of scope in the documents: no story; list it in the coverage file (below) as "out of scope, by the document".

## 3. Two-way coverage (the fidelity check)
docs/analysis/requirements-documents-coverage.md:
- every requirement-bearing statement of every document (each heading's paragraphs, list items, table rows) → the story
  ids it became, or "not a requirement: <why>" (background, explanation, out of scope);
- every story → its source (no story without a source);
- the counts: statements, mapped, not-a-requirement; stories, all with a source.
A statement that should be a story and is not is a defect: fix it before you return.

## 4. The readable view
docs/analysis/requirements-documents.md: grouped by category, with counts by priority, the stories written out (story,
criteria with assumed ones marked "(assumed)", source, questions), then "Questions for the customer" (each once, with
the stories it affects), then "Changes since the last run".

Return: documents read (with images looked at), stories by priority (functional, non-functional), assumed criteria,
questions (blocking / not), coverage counts, conflicts between the documents, and any problem.
