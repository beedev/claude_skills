# How every document is written (every skill: discovery, planner, builder reports)

Bharath, 2026-12-12: "Ensure that any output produced is SEDFP. No AI jargon." The people who read these documents
are the customer's staff, analysts, architects and developers. Many read English as a second language. A document
passes only if someone who was not in the room can act on it.

## SEDFP: Simple English, Detailed, First Principles

- **Simple English.** Short sentences, everyday words. Explain every technical or customer term once, where it first
  appears ("SCORM, the standard format for e-learning packages"). One idea per sentence.
- **Detailed.** Give the reasoning, the numbers, the source, and the alternatives that were rejected. Detail means
  facts and reasons, never volume: no padding, no repeating a point in other words, no stacked caveats.
- **First principles.** Start from what the thing is for and why it matters, then how it works. "Managers must see
  who has not finished compulsory training, because the regulator audits it" before the screen layout.

## No AI jargon

A document describes the customer's business and the system to be built. It never describes how it was produced.

- **Never in a document's body:** agent, AI, LLM, model (meaning an AI model), prompt, token, context window,
  workflow, pipeline, stage, run (meaning our run), reader, writer, lead, author, hand, master document, digest,
  evidence note, render, "generated", "the analysis found", "as an AI". Write what is true about the subject instead:
  not "the reader found no evidence", but "no document mentions this".
- **Never hype or filler:** leverage, robust, seamless, cutting-edge, state-of-the-art, empower, holistic, synergy,
  best-in-class, world-class, delve, streamline, unlock, game-changer, comprehensive solution, end-to-end solution,
  "it is important to note", "in today's world", "in conclusion". Say the specific thing.
- **Provenance in one place only.** A document may have one short section, "How this was written", in plain words:
  "written from 65 customer documents, 12 workshop transcripts and 1,940 screenshots, dated 2 to 11 December".
- **Words a person uses for the work are fine:** requirement, decision, open question, source, workshop, review.

## Also

- Never the "§" symbol; write "section 4".
- Tables only for content that really has columns; prose for reasoning.
- Cite sources so a person can find them: the document name and the place in it, never an internal file code alone.

## Reviewers

Breaking these rules is a finding: **major** when a customer would read it (the BRD, the requirements, the
architecture, the designs, the deck), minor in internal notes. Quote the sentence and give the plain rewrite.
