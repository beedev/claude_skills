---
name: standards
description: Drafts an Elixa standards pack from a customer's standards documents (coding standards, architecture guidelines, a design system or component kit, PDFs, Word, Markdown), for a person to approve on Elixa's Setup › Standards tab. Every rule quotes the sentence it came from; every rule a script can test gets a check script that scans the whole code; the answers the documents decide become locked architecture answers; what the customer says they do not use becomes the not-taken list. Launched by Elixa as "/standards draft" in a planning folder, after Elixa copied the documents to inputs/standards-draft/sources/.
---

# /standards draft: from the customer's documents to a pack

**What it is for.** Every Elixa project starts with the Elixa default standards (core rules plus one layer per
stack, and a neutral DESIGN.md). Most customers have their own: a Java service standard, UI guidelines, a component
kit. This skill turns their documents into the customer's layer, in the shape Elixa reads, so their rules win where
they speak and the Elixa default stays in force where they are silent. A person approves the draft before it binds
anything (Elixa design: docs/elixa/STANDARDS-DISCOVERY-LEAN-DESIGN-2026-12-12.md section 4, and the 13 Dec addendum).

**How it works: one mind.** You read every document yourself and write the whole pack. A pack is small (tens of
rules), so there is no fan-out: judgment about what is a binding rule, what is advice and what is already in the
Elixa default matters more than speed. Scripts do what is mechanical: the text of each document, and the pack check.

`SKILL_DIR` is the real folder of this file (resolve symlinks). Run every script as `python3 <full path> ...`, one
command per call: no `cd`, no `&&`, no variable in front of the command. The current folder is the planning folder.

## Steps

1. **Text.** `python3 SKILL_DIR/scripts/text.py inputs/standards-draft` writes the text of every source (PDF, Word,
   Markdown, text, HTML) to `inputs/standards-draft/text/<file>.txt` and prints the list with sizes. Images and
   archives are listed as assets. Read every text file whole.
2. **The Elixa default.** Elixa copied the default the customer's layer sits on into `inputs/standards-draft/elixa/`:
   `core/standards.json` and `stacks/<stack>/standards.json`. A customer rule that says the same as a default rule
   takes the default's `id`, so it replaces it instead of adding a duplicate; a rule the default has and the customer
   does not mention is left out of the draft (the default stays in force).
3. **Write the pack** in `inputs/standards-draft/pack/`:
   - `standards.json`: `{"name": "<customer> standards", "layer": "org", "about": "...", "rules": [...],
     "architecture": {...}, "not_taken": [...]}`.
     - A rule is `{"id", "rule", "covers": [ui|backend|auth|data|docs|build ...], "check": "<check id>" or "review",
       "source": {"file": "<source file>", "quote": "<the sentence, word for word>"}}`. Only binding statements
       ("must", "always", "never", "use X", a table of required values) become rules; advice ("consider", "prefer
       where possible") does not, unless the document makes it the default.
     - `architecture`: answers the documents decide, keyed by the question ids of Elixa's architecture questionnaire
       (B = pattern, H1 backend, H2 frontend, H3 build tools, J = security). The questions, with their
       options, are in `inputs/standards-draft/elixa/architecture-questions.json`. Each is `{"value": ..., "why": "<file>: <quote>"}`; the value
       must fit the question's options. Leave a question out when the documents do not decide it.
     - `not_taken`: `[{"what", "why"}]`, what the customer says they do not use or have dropped.
   - `constraints.md`: the rules in plain English by area, each with its source.
   - `DESIGN.md`, only when the sources include a design system or UI guidelines: colours, type, spacing, components
     and the patterns, in the shape of Elixa's core DESIGN.md. It replaces the default design as a whole.
   - `architecture.md`, when the documents describe code structure (packages, layers, modules).
   - `assets/`: logos, component kits, reference screens copied from the sources as they are.
   - `checks/<id>.py`: one script per rule whose `check` is not `review`. Contract (Elixa's `checks/run.py` runs it):
     `python3 <id>.py --code <code root> [--<arg> <value>]`, prints `FAIL <file>:<line> <what>` per finding, exits 0
     clean, 1 findings, 2 crash. It scans the WHOLE code root (every file of the kind it checks, outside
     node_modules, build output and vendored code), never one folder: a check that looks at part of the code passes
     breaches in the rest (CRM 13 Dec: a test that scanned only app/components missed nine leaks). Standard library
     only. A rule a script cannot honestly test (judgment, wording, process) is `"check": "review"`.
4. **Check.** `python3 SKILL_DIR/scripts/check_pack.py inputs/standards-draft` checks the shape, that every quote is
   word for word in its source's text, that every check script exists and runs on an empty folder and on a small
   sample without crashing, and that no rule duplicates a default rule under a new id. It writes
   `inputs/standards-draft/pack-check.json`; Elixa offers "Use this pack" only when it says ok. Fix what it reports
   and run it again until it passes.
5. **Hand over.** One Elixa notification (codeloom_notify, kind report, skill standards): the number of rules (checked
   by script and judged by a person), the answers it would lock, the not-taken items, whether it replaces the design,
   and anything in the documents you could not turn into a rule. The person approves on Setup › Standards.

Never write into `inputs/standards/` (the project's standards in force): only Elixa changes it, when the person
approves the draft.
