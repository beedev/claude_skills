# /wm2b-convert — invariants

Context only. Anything checkable belongs in a gate; anything procedural belongs in a stage.

## The account

- **Throttle every write to 5 seconds or more.** Twelve unthrottled calls locked the account for
  twenty minutes.
- **Boomi has no delete.** A "delete" is a rename or a folder move, and both are the user's call.
  Deleting a folder in the UI removes its **components and the folder**, and every id for them.
- **Creating a component and wiring it are two writes.** Without the second the account holds the
  unwired version.
- **Boomi updates by PUT to `/Component/<id>`** and rejects a body whose `componentId` is blank.
- **The account is the only authority on what the account holds.** Twice, local files and every
  gate agreed on something the account did not have.

- **Boomi permits two components to share a name** and appends ` 2` to the second rather than
  refusing. So a duplicate is created silently, cannot be deleted, and a reviewer opening the name
  gets whichever one the picker lists first. Ask the account whether a name is free BEFORE pushing
  (`scripts/boomi-name-check.py`) — 235 components accumulated in a tree that held 158.
- **A component's id comes from the Companion CLI's sync state, keyed by FILENAME.** That record
  decides the URL a push goes to, and Boomi rejects a body naming any other id
  (`URL ID … does not match Component ID …`). Any ledger of our own must defer to it, never
  contradict it — 36 duplicates came from resolving an id by a component's OLD filename after a
  rename.
- **Moving a component breaks nothing.** References are by component id; `folderId` is location
  only. That is what makes `005 - Backups` a safe home for superseded components, and reversible.
- **Scope every account operation by FOLDER, never by name.** A name matches across every tree in
  the account, so a name-scoped move or check reaches into another group's work.
- **The search inventory files accumulate and never expire.** Read only the newest per folder, or
  a component moved out this morning is still reported as being in the folder it left.

## The platform

- A Boomi map joins two profiles **by numeric key**. A key from anywhere other than the profiles
  being joined maps nothing.
- `catcherrors`, never `trycatch`. First dragpoint is the try arm, second the catch.
- A dragpoint sits at the **target's** inbound port, offset `(-16, +10)`.
- A subprocess ending in `stop` returns no documents; its caller cannot continue past it.
- `Standard Get` runs a statement you supply; `Dynamic Get` builds SQL from the input document.
  The names read backwards.
- A Process Call's output port comes from a declared `<returnpaths>` branch. Without one the shape
  has no output and the canvas shows an unattached stub.

- **A literal newline, carriage return or tab inside an XML attribute value is normalised to a
  single SPACE** by every conforming parser — the XML specification, not a Boomi quirk. Write them
  as `&#10;` / `&#13;` / `&#9;` or a notification body carried byte-for-byte from the source
  arrives as one run-on line, with local files, every gate and the account all agreeing on the
  flattened value.
- **`pub.client:http` is not a platform primitive.** It is the interface's send. Treating it as
  native emitted no shape at all, so two interfaces ran their whole flow, took the no-error arm
  because the response property was never set, and marked their source rows PROCESSED without
  sending anything.
- **A shape drawn on top of another loses its arrows**, because a dragpoint sits on its target's
  inbound port. Graph depth and arm-row do not make a unique cell; claim a free one per shape.

## The environment

- zsh's `.` searches PATH: `. ./.env` works, `. .env` does not.
- macOS is case-insensitive — a rename differing only in case is the same file.
- Killing the backend trips `dev.sh`'s exit trap and takes the frontend with it.
- A multi-line XML value cannot be matched with a single-line pattern. Parse before calling
  something missing.

## Reasons

- **A reason that promises another part of the system does the work is not a reason.** "the REST
  connector call — the connection and operation carry it" was recorded against `pub.client:http`
  as INTENTIONAL; nothing carried it and nothing checked. Where a stage says a step is handled
  elsewhere, name the shape that handles it or emit it here.
- **Verify by CONTENT, never by size.** Two maps can both carry nine rows and map different fields.
  Compare keyed names, key pairs and shape sequences — and compare account copy against account
  copy, since a local-versus-account diff shows serialisation noise and hides the real question.

## Verdicts

`unchecked` is a fourth verdict, and it is not a warning. A **warning** means the rule is not yet
authoritative. **`unchecked` means this check could not look.** Collapsing them cost us twice, in
opposite directions:

- a check that could not tell reported nothing, and two maps with zero mappings reached a client's
  account through five green gates;
- a check that lost its inputs turned its own blindness into findings — run without
  `BOOMI_ACCOUNT_ID` the folder map cannot load, and every placement rule failed at once: **73
  failures on a build with none**.

A check that cannot tell must say so, and must not manufacture failures either.

Every `unchecked` carries one of three classifications, and an unclassified one defaults to the
third:

| | means | bears on a release |
|---|---|---|
| `informational` | the rule itself is not authoritative yet | no |
| `pre-push` | expected before a push, resolved by pushing | no |
| `release-blocking` | nobody looked, and it matters | **yes — exits non-zero** |

The default is deliberate. The safe reading of "nobody looked" is *not cleared*, never *fine*.

To proceed with one open, accept it **by name** — `--accept-unchecked direction` — so the decision
sits in the command that ran rather than behind a blanket switch. `--accept-unchecked all` exists
and is deliberately ugly.

