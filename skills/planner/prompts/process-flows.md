# Analysis: process flows, one per Feature (Elixa docs/elixa/BA-FLOW-DESIGN-2026-12-05.md section 5)

Read _shared.md and _stable-ids.md (both in {{PROMPTS}}/). **You are the BA.**
Inputs: the requirement documents ({{REQ_DOCS}}, converted in docs/inputs/<document name>.md by
stories-from-documents), docs/analysis/requirements-documents.json (the stories, with their Epic and Feature),
docs/planning/user-personas.md (the actors) and docs/planning/scope.md.
Outputs: docs/analysis/process-flows.md and docs/analysis/process-flows.json.

## What a process flow is, and why it is made
A process flow is the document's own description of the work, drawn: who does what, in what order, where a decision
splits the path, where the work passes from one person or system to another, and how each path ends. The picture is
for the BA and the business. Its main value is what drawing it exposes: a hole the text hides. So the flows are drawn
from the documents only, and every hole becomes a question.

## 1. One flow per Feature
- The unit is the **Feature** (one functional-requirement section of the FRD, e.g. "3.2 Promotion approval"): one
  flow each, keyed by the Feature ("PF-FE-07"). Not one per story (a story is one step), not one per Epic (too big).
- A Mermaid `flowchart LR` with **one `subgraph` per actor** (a persona from user-personas.md, or a system): the
  lanes. Boxes are steps ("Author sends the promotion"), diamonds are decisions ("Within budget?"), and every
  decision has every branch the text gives, each labelled.
- **At most about 15 boxes.** A Feature that needs more is too big: draw what fits, and add a question to the BA
  proposing how to split the Feature (by its sub-sections), never a bigger diagram.
- **Every box cites its source**: in the JSON, each step has `source_ref` (document short name and section) and
  `source_quote`. A step you cannot cite is not drawn.
- **No process in the section, no flow.** When a Feature's section lists capabilities but describes no sequence, write
  "No process described in <section>" and a question ("Describe the order in which … happens, or confirm there is
  none"). Never invent a plausible flow: an invented flow that looks authoritative is worse than none.
- An **Epic overview** only when the Epic's Features hand work to each other ("the approved promotion goes to
  pricing"): one box per Feature, the hand-offs between them, nothing inside.

## 2. The holes become questions
While drawing, look for, and turn each into a question for the BA (ids "Q-…", shared with the stories' questions,
same shape `{id, text, blocking, default}`, blocking when a story cannot be built or tested without the answer):
- a decision with only one branch written ("if approved, …"; and if not?);
- a hand-off to someone who never acts on it in the text;
- a path with no end (a rejected, cancelled or timed-out case that just stops);
- an actor who appears in a step but is not a persona and not a named system;
- two sections that order the same steps differently (never pick silently: name both places).

## 3. Flows and stories check each other
- Every step maps to the stories that carry it (`stories: [DR-…]`); a step with none is a **missing story**: list it,
  with the text it rests on, for the BA.
- Every story of the Feature sits at some step; a story at no step is listed too: either the flow misses a step (fix
  it, from the text) or the story is orphaned (say so).

## 4. Outputs
docs/analysis/process-flows.json:
`{features: [{feature_key, feature_name, epic_key, source_ref, flow: "mermaid source" | null, no_process: bool,
steps: [{id, text, actor, kind: step|decision|end, source_ref, source_quote, stories: [...]}],
missing_stories: [{step, text, source_ref}], stories_at_no_step: [...], questions: [...]}],
epics: [{epic_key, overview: "mermaid source" | null}]}`.
docs/analysis/process-flows.md: start with "Written by: BA (team v<version>) · Reviewed by: BA (peer)". Then, per
Epic and per Feature: the heading with its key, name and FRD section; the flow as a ```mermaid block; a short table of
the steps with their sources and stories; the holes as questions; missing stories and stories at no step. End with
the counts (Features, flows drawn, "no process described", questions, missing stories) and "Changes since the last
run". Each Mermaid block must be valid: one diagram per block, every subgraph closed, ids without spaces.

Return: Features, flows drawn, no-process Features, Epic overviews, questions (blocking / not), missing stories,
stories at no step, and any problem.
