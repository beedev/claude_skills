---
name: boomi-standards-check
description: Verify Boomi component XML against a customer's development standards — naming tags, application codes, folder placement, property prefixes, no-Groovy, and the shared error handler. Use after generating or before pushing Boomi components, and as a pre-push gate in any Boomi build. Profile-driven, so it serves any customer whose standards are written down, not just one.
---

# Boomi standards check

Peer review at Gates checks eight things (standards Section 6.2). Four are mechanical, two
are heuristic, two need a human. This skill runs the six a machine can do, so review time
goes on the two it cannot.

It is **verification, not guidance**. A generation-time skill tells an agent what to write;
this reads what was actually produced. Both are needed, and only this one can be a gate —
two skills loaded together have no precedence rule, so advice alone cannot enforce anything.

## When to use

- After generating Boomi component XML, before pushing it
- Before a peer-review submission, to clear the mechanical findings first
- On components **pulled back** from the platform, to check what is really deployed

## Run it

```bash
python3 <skill-path>/scripts/check_standards.py \
    --profile <path>/gates.yaml \
    --components <dir-or-file.xml> \
    [--source-flow <flow.json> --parity <manifest.json>] \
    [--format text|json] [--strict]
```

- `--profile` a standards profile (see below). Ships with `profiles/gates.yaml`.
- `--components` a directory of `.xml` component files, or one file.
- `--strict` treat warnings as failures.
- Exit code `0` clean, `1` failures, `2` could not run (missing profile, unreadable XML).

## What it checks

| Check | Rule | Verdict when it cannot tell |
|---|---|---|
| type tag | the name starts with the bracketed tag for its component type | — |
| main-process pattern | `[main] <source app code>_<target app code>_<object>` | — |
| application codes | both codes appear in the registered list | **warn** while the list is `provisional` |
| folder placement | the component sits in the folder its role requires | **warn** if no folder map is configured |
| property prefixes | property names carry `pp_` / `dpp_` / `ddp_` | — |
| no Groovy | no Groovy scripting shape | — |
| shared error handler | a process routes failures to the configured handler | **warn** if the handler is not configured |
| hardcoded environment values | no literal URLs, hosts or absolute paths | **warn** — heuristic, and a false positive is cheap |

## Source parity — the group that reads the source, not your output

`--source-flow` + `--parity` add a third group. The other two read only the target, which
makes them blind to the failure that matters most: a component that is well-named,
well-formed, deployable — and does something different from the source. A lock moved after
a decision passes every target-only check ever written.

- `--source-flow` the parsed source step tree (CodeLoom serves it at
  `/projects/{id}/flow-services/{unit}/steps`).
- `--parity` a manifest in which the **generator declares** what each source step became:
  `PRESENT` with the target shape, or `INTENTIONAL` with a reason.

Requiring a declaration rather than guessing the mapping is deliberate. A checker that
infers which shape matches which step is usually right, and fails silently in exactly the
unusual cases worth catching. A declaration can be falsified.

Four rules, each from a defect seen in practice:

| Rule | Catches |
|---|---|
| coverage | a source step nobody accounted for — silently dropped behaviour |
| existence | a declared shape that is not in the component — a manifest that drifted |
| reason | `INTENTIONAL` with no reason — "dropped because I forgot" |
| order | mapped shapes out of source order — a lock moved after a decision |
| **config** | the shape exists but is set up differently from the source |

`target_shape` may be a list. One source step routinely becomes several target shapes — an
adapter call that carried its own literal values becomes a Set Properties shape *and* a
shared connector step — and forcing a single answer makes the manifest lie.

### The config rules

Existence is a weak test: "step 4 became shape4" can be true while shape4 routes on the
wrong property or drops a value the source depended on.

| Fact from the source | Verdict if absent from the target |
|---|---|
| the field a branch switches on | **fail** |
| the collection a loop iterates | warn |
| a retry count | **fail** |
| a hardcoded value the source sets | **fail** |
| the service an INVOKE calls | unchecked — a connector names its operation by id |
| field-level mapping | unchecked — it lives in a separate map component |

Two allowances, both so the check does not punish correct work:

- **Renaming.** `/updateDetails/error_found` legitimately becomes `ddp_ErrorFound`; comparison
  is on letters and digits only, so the field identity survives the target's conventions.
- **Placeholders.** A source literal like `... at %currentDate%.` is resolved differently in
  the target. Each fixed fragment must be present; the placeholder is not required. The words
  a support team reads still have to be there — only the substitution mechanism may differ.

**unchecked is a real verdict.** Where a fact cannot be seen in the XML, the report says so
rather than implying a pass. A checker that silently skips what it cannot see is
indistinguishable from one that passes everything.

Order is compared only between steps the source actually sequences. Children of a BRANCH are
alternatives: exactly one arm runs, so asking whether one arm precedes another has no
answer, and answering it fails a correct process.

Two of Section 6.2's checks are deliberately **not** implemented: *"follows the approved
technical flow"* needs the architect's diagram, and *"load testing completed"* is not in the
XML. Claiming to check them would be worse than not checking them.

## The profile

A YAML file, so the rules are configuration. Each rule cites the section of the customer's
standard it came from, so a document revision can be re-checked line by line. Application
codes carry provenance and a confidence, and the list carries a `status` — while it is
`provisional`, an unrecognised code warns rather than fails. When the customer supplies the
authoritative list, replace it and set `unknown_code_policy: fail`. No code changes.

Add a customer by adding a profile. Nothing here is Gates-specific except `profiles/gates.yaml`.

## Reading the report

Findings are `[fail]`, `[warn]` or `[ok]`, each naming its rule and the standards section.
A `warn` means the rule itself is not yet authoritative — usually an incomplete
application-code list — not that the finding is minor.
