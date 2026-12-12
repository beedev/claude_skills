# Render one deliverable from the foundation

Read `{{PROMPTS}}/_shared.md` and `{{PROMPTS}}/_stable-ids.md`. Then read and follow `{{PROMPTS}}/{{PROMPT}}` to make
the deliverable **{{ID}}**, in exactly its format and with its checks, with one difference that wins over anything it
says about deciding:

**You decide nothing.** The decisions are in `docs/deliverables/foundation.md` (the master, written by the foundation
author) and in the requirements. Every part, role, permission, entity, field, operation, quality target and decision
you write comes from there, with the same names. Where your format needs something the master does not settle, do
not invent it: write what the master does say, mark the place `GAP: <what is missing>`, and return it in `gaps`
(what is missing, the section of the master it belongs in, and your recommendation). Where the master contradicts a
requirement, return that in `gaps` too.

Inputs: those in `{{RUN_DIR}}/inputs.json` that your prompt reads, the master, and the documents of earlier areas.
Run your prompt's checks and fix what fails.

Return: a one-line summary with counts from the files; `gaps`; `problems`; `documentFixes` when rows were handed to you.
{{EXTRA}}
