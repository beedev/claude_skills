# /wm2b-convert build — gate, push, verify

> **Whose account is this?** `in_gates_tree: false` records only where a component sits. Whether
> that is a *governance* signal depends on who owns the account, and this skill cannot tell. In a
> sandbox the team owns, every tree is their own work: reuse, move and reposition freely, and no
> approval gates reuse across trees. In a real client account the caution below applies in full.
> Settle it once per account — the one under `BOOMI_ACCOUNT_ID` — and record the answer in the
> group's checkpoint, where run state belongs. Never name an account in this file.


Transcription. The design is not the deliverable; the components in the account are, and this is
the step that crosses that line.

Each unit below is a script. **This skill decides when each runs and what stops the run** — a
sequence typed from memory is how a 70-component push once landed with no manifest, a registry a
day out of date, and a checkpoint saying nothing had been pushed.

## Before anything

| | how |
|---|---|
| a checkpoint | `project_id`, `output_dir`, `target_root` |
| the inventory exists | `declare.load()` returns non-None. **If it does not, run `/wm2b-convert declare` — do not derive** |
| the design is approved | `/wm2b-convert design` finished |
| a standards profile | `config/standards/<profile>.yaml` — the folder *shape*; ids come from the account |
| a registry for the account | `migration-output/shared-component-registry.<account>.json` |
| the CLI reaches Boomi | `boomi-component-create.sh --test-connection` |

## Step 0 — folders

```bash
python3 scripts/highway-ensure-folders.py --checkpoint <cp> --apply
```

Folder ids are account state, not a standard. Kept in the profile they went dead when a tree was
deleted, and the push failed **27 times with one identical message** at the last possible moment.
Idempotent — run it every time. A soft-deleted folder reads as absent and is recreated.

## Step 0b — does this group have a profile?

If `optimization/profiles/<group>.yaml` exists, **this stage does not build that group** —
`/wm2b-convert optimize` does, and it owns the push. Stop here and run that instead.

One group is built by one path. Two entry points into the same work is why a bash orchestrator
was deleted from this lane once already; the same reasoning applies to two build stages.

Steps 1–8 below remain the path for a group with no profile.

## Step 1 — the plumbing

```bash
python3 scripts/highway-build-boomi.py --checkpoint <cp> --out <staging>
```

It restores pushed component ids unconditionally. Boomi updates by PUT to `/Component/<id>` and
rejects a blank `componentId`, so a rebuild that drops ids cannot update what it just built — that
happened three times, once because a flag was forgotten and once because `--adopt` pointed at the
directory being overwritten.

**A rebuild with no design change must report `0 file(s) differ`.** If it does not, something is
non-deterministic and that is the finding.

Read the `skipped` list out loud. Every entry is a component the plan asked for and this could not
produce, with the reason. A skip is a decision to surface, never a footnote.

## Step 2 — compose

`@wm2b-convert/compose.md` for every `[main]` and every connector subprocess. It returns when its own
gates pass.

**It needs an interface spec per interface**, which `/wm2b-convert analyse` produces. If the specs
do not exist, stop here and run that stage — do not push plumbing with inert `[main]` processes
and compose later. Boomi has no delete, and six processes that cannot branch are six permanent
components.

## Step 3 — gate, before anything reaches the account

**`BOOMI_ACCOUNT_ID` must be exported first.** The checker resolves folder ids to paths through
`migration-output/boomi-folders.<account>.json`, keyed off that variable. Without it, nothing can
name the folder a component sits in — it reports every placement rule as `unchecked` and blocks,
which is right, but the run stops for a reason that is a missing shell variable rather than a
finding about the build.

```bash
export $(grep -E '^BOOMI_ACCOUNT_ID=' .env | xargs)
python3 ~/.claude/skills/boomi-standards-check/scripts/check_standards.py \
    --profile config/standards/<profile>.yaml --components <staging> --unwired-ok \
    --shared-with <shared-library-dir>          # when the build references one
```

`--unwired-ok` because an id cannot exist before its component is pushed. `--shared-with` because a
catch arm wired to a shared error route is otherwise unnameable and 7.14 fails on every process.

**Three verdicts stop the run**: any `failure`, any **release-blocking `unchecked`**, and a
non-zero exit. An `unchecked` is not a pass — it says nothing looked. Either supply the missing
input or accept it by name, `--accept-unchecked <rule>`, so the decision is in the command.

Then the completeness audit:

```bash
python3 scripts/highway-audit-completeness.py --dir <staging> --folders <folder-map>
```

It asks the question the standards check does not: **can this run?** Map keys resolving to real
fields, operations with a statement or a field list, processes whose every shape is reachable,
components something points at, and **maps carrying the number of rows the plan placed in them**.

It exits non-zero when anything cannot run or could not be ruled on. A map whose row count is
`unchecked` means compose never wrote `compose-manifest.json` for this build — which almost always
means compose never ran.

## Step 3b — ask the ACCOUNT whether these names are free

```bash
python3 scripts/boomi-name-check.py --dir <staging> --tree '<target_root>' --refresh --adopt
```

**Every other gate reads local files.** The standards check, the completeness audit, the shape
graph, the rebuild-determinism check — not one of them asks the account a question, and "is this
name already taken?" is only answerable there. Boomi permits two components to share a name and
appends ` 2` to the second rather than refusing, so a duplicate is created silently and can never
be deleted.

Measured on Gates G1, 2026-08-24: **235 components in the tree where the build had 158.** Seventy-
seven strays accumulated over weeks, and the component a reviewer opened was as likely to be an
empty 8-shape frame as the real 12-shape process. Three components shared the name
`[sub] SendBaswareAccountCombination`; two of them had no maps at all.

`--adopt` is the fix, not the refusal. A component of ours with no id, matching exactly one
component of the same name AND type in its target folder, IS that component — so it takes that id
and the push updates rather than creates. Where the match is ambiguous, or where our id disagrees
with the account's for that name, the check stops the run: an id is identity, and guessing at
identity is how the duplicates started.

Non-zero exit stops the run. Do not push past it.

## Step 4 — approval

Show, before a single write: how many components by folder; what changed since the last push, by
name; what was skipped and why; which components rebuild something that already exists canonically
in the client's own tree. Then ask. If this is a staging tree, say so in the same breath.

## Step 5 — push

```bash
bash scripts/boomi-push-tiered.sh --dir <dir> --apply
```

Tiered because a component names others by id and an id exists only after its component is pushed.
An **update pass** follows, because creating a component and wiring it are two different writes.
Any `FAILED` stops the run.

## Step 5b — put superseded components out of the way

```bash
python3 scripts/boomi-attic.py --dir <dir> --tree '<target_root>' --refresh --apply
```

Only where a tree has accumulated strays from earlier runs — Step 3b prevents new ones, and this
clears what is already there. It moves anything the build neither owns nor references into
`<tree>/005 - Backups`, the folder the client's own standard reserves for it.

Scoped by FOLDER, never by name: a name matches across every tree in the account, and moving
another group's component on a name match is the mistake being cleaned up after. A move breaks
nothing — references are by component id and `folderId` is location only — which also makes it
reversible.

**Verify by CONTENT before trusting it.** Comparing by size said every moved component matched its
live twin; size is a weak test, because two maps can both carry nine rows and map different fields.
Compare keyed field names, mapping key pairs and shape sequences, and compare account copy against
account copy rather than local file against account pull — a local-versus-account diff shows
serialisation noise and hides the real question.

## Step 6 — gate again, with no allowance

Same checks without `--unwired-ok`. Everything is pushed, so an empty reference is a component that
does not work.

## Step 7 — record

```bash
python3 scripts/highway-record-push.py --dir <dir> --project <name> --date <date> --apply
```

Not optional. The registry is what stops the next migration rebuilding what already exists.
Nothing from a staging tree enters `shared_components` — that is the account's blessed inventory,
and promotion is a decision, not a side effect of a push.

## Step 8 — verify against the account

```bash
python3 scripts/highway-verify-account.py --dir <dir> --all
```

Every other gate reads local files, and twice that was not enough. Once the files were fully wired
while the account held `processId=""`. Once both agreed exactly and the thing they agreed on could
not run, because every reader ended in a Stop. **The account is the only authority on what the
account holds.**

## Step 9 — report, and record the stage

State what is in the account and where, what each gate said, what was skipped and why, and what
still needs a human. Name the open questions rather than letting a clean gate imply there are none.

`codeloom_record_stage(run_id, "build", "approved", "<summary>")`.

**And say whether `/wm2b-convert compare` has run.** If it has not, the estate is unverified against its
source, however green the gates are.

## What this will not do

- **Push without asking.** Step 4 is a real gate.
- **Delete anything.** Boomi has no component delete.
- **Promote a staging tree.** That is a decision made once and lived with.
- **Invent a component the plan did not ask for.** A gap in the plan is reported, not filled.
