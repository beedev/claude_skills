---
name: claude-md-audit
description: Audit and fix a project's CLAUDE.md — find instructions that are actively WRONG (stale deploy procedures, false "no test suite" claims, dead ports and paths, superseded pointers, reversed decisions), check coverage of the ten things a cold session needs, and compress archival history out of a file that loads into every context window. Use when onboarding to an unfamiliar repo, when a session wasted effort rediscovering how to build/deploy/test, when CLAUDE.md has grown past ~600 lines, or after a sprint whose decisions were never written down.
---

# CLAUDE.md audit

`CLAUDE.md` is read before every session and before anyone touches production. That
makes it the highest-leverage file in a repo — and the most dangerous when wrong.

**The core insight, learned the hard way:** the expensive failures are not gaps, they
are *confident inaccuracies*. A missing instruction makes someone look around. A
stale instruction gets followed.

The motivating incident (pfd-saas, 2026-09-11): `CLAUDE.md` documented production
deployment as a hand-rolled `docker build && docker rm -f && docker run`. A
`scripts/deploy-prod.sh` had existed for months with a commit-clean gate, an
automatic DB backup, git-SHA image labels and a required env var. The session
followed the file, not the script, and lost hours. The same file also asserted
"No test suite yet" next to a working 20-endpoint smoke test — so sessions
hand-clicked through the UI instead of running it.

Both were *written down*. Both were wrong.

## When to use

- Onboarding to a repo you do not know
- A session just burned effort rediscovering how to build, deploy, query the DB, or
  find the backups
- `CLAUDE.md` has grown past roughly 600 lines
- After a sprint, a post-mortem, or an abandoned effort whose decisions are not
  recorded
- Before handing a repo to someone else

## Run the mechanical checks first

```bash
python3 <skill-path>/scripts/audit_claude_md.py            # repo root
python3 <skill-path>/scripts/audit_claude_md.py --json     # machine-readable
```

Stdlib only. It reports what a machine can decide, so your judgement goes on what
it cannot:

- **Composition** — every section's line count and share. Anything over ~30% is
  probably archive.
- **Suspicious absolutes** — `no test suite`, `not yet`, `TODO`, `always`, `never`,
  `stubbed`, each with a line number to verify by hand.
- **Referenced paths that do not exist** — files, scripts and dirs named in the
  file, resolved against the repo.
- **npm scripts** named in the file but absent from `package.json`, and runnable
  scripts that exist but are never mentioned.
- **Bypass risk** — raw `docker`/`kubectl`/`terraform`/`psql` command blocks where
  a wrapper script of a similar name exists.
- **Coverage probe** — which of the ten topics below appear at all.

It exits non-zero when it finds missing paths or phantom npm scripts.

## Step 1 — Find what is actively WRONG (always first)

Work the script's findings, then hunt what it cannot see:

- **Procedures that bypass a safety script.** If the repo has a wrapper, read its
  header. Guards (clean-tree checks, backups, confirmations) exist because
  something went wrong once. The file must point at the wrapper *and* say what the
  guard prevents — a rule without its reason gets optimised away by the next reader.
- **False absolutes.** Test every one. "No test suite" is the classic.
- **Stale ports, paths, hosts, URLs, emails, branch names.** Resolve each. Flag
  hardest anything that now describes a *different* system than it used to: that
  makes a reader confidently debug the wrong machine.
- **Superseded pointers.** Any "read X first" where X is gone or now contradicts
  reality. Mark it superseded **in place**; deleting it silently loses the warning.
- **Reversed decisions.** Grep changelogs for direction statements ("X becomes the
  go-forward", "we will shut down Y") and check whether they held.
- **Personal or secret data.** Real names, work emails, account numbers in comments
  or fixtures — especially in anything that ships publicly.

Report as a table — claim → reality → evidence — before changing anything.

## Step 2 — Coverage: the ten things a cold session needs

Mark each present / partial / absent, with a line number when present.

1. **Run it in development** — command, the DB or services it expects, and any
   lifecycle hooks (`predev`, `prebuild`) whose output would otherwise read as an
   error.
2. **Deploy to production** — the one sanctioned command, what a manual sequence
   would skip, which branch or tag it must come from.
3. **Installation paths** — every audience, and what each does *not* get.
4. **Key modules** — a table of main source dirs, file counts, one line each. Test:
   can you answer "where does the tax math live?" in one lookup, without grepping
   release notes?
5. **Key scripts** — an inventory of what is runnable. Mark the destructive ones.
6. **Testing** — every suite and smoke test, how to run it, what it needs (env
   flags, headers, a running server), which are destructive.
7. **External APIs and services** — each one, its client module, whether it costs
   money, and **the specific trap it carries** (format drift, rate limits, silent
   staleness).
8. **Diagnosing a reported failure** — an outside-in procedure. Usually absent, and
   usually the highest-value thing you can add.
9. **Invariants** — the rules that must not break, each with its *why*.
10. **Permission and environment boundaries** — what an agent may do here versus
    what must be handed to a human, so sessions stop retrying blocked actions.

## Step 3 — Write the fixes

- **Tables over prose.** This is reference material, not narrative.
- **Every rule carries its reason**, ideally the incident that caused it.
- **Name the trap, not just the happy path.** "Use X" is weak. "Use X because doing
  Y by hand skips the backup and the clean-tree gate, which exists because
  \<incident\>" gets followed.
- **Build the diagnostic procedure from a real failure** the project has had.
  Generic advice is skipped; "confirm which commit is actually deployed before
  believing anything" is not.
- **Record tooling gotchas that cost you time this session.** The next session is
  you, with amnesia.

## Step 4 — Compress

`CLAUDE.md` loads every session, so every line is a standing context cost.
Completed-work narrative ("Phase 3b — added helper X") does not help anyone act
today.

- Any section over ~30% of the file is probably archive.
- **Move it; never delete it.** Check first whether `CLAUDE.md` is its only home —
  if `docs/changes/` covers only recent weeks, the old narrative exists nowhere
  else and deleting is data loss.
- Leave behind: current state, a headline list of what shipped, and the
  **deferred / still-open items** — consolidate those from wherever they are
  scattered. That list is what a session actually needs.
- Verify nothing was lost: grep each deferred item and a few detail markers across
  both files afterwards.

## Step 5 — Report

Give the owner: the wrong-claims table, the coverage verdict, what changed, the
before/after line count, and what you chose *not* to change and why. Anything that
is a judgement call about project direction is theirs — ask.

**Do not commit.** Show the diff. Which branch shared guidance lands on is the
owner's call, and in a repo with a protected or build-triggering default branch it
matters.

## Verify, never paraphrase

Every claim you write, and every claim already in the file, gets checked against the
repo:

| to check | use | not |
|---|---|---|
| a command exists | `package.json`, or read the script | trusting the doc |
| a path exists | `ls` | assuming |
| a fix is on a branch | `git grep <pattern> <branch> -- <path>` | `git show <branch>:<path> \| grep` — **returns false zeros in shell loops**; it reported fixes missing from `main` that were present |
| a DB value's location | sweep `information_schema.columns` | guessing table names |
| SQL through a container | write a `.sql` file, `docker cp`, `psql -f` | nested quotes — `''x''` collapses to bare `x` |

## Why each rule is here

| rule | failure it prevents |
|---|---|
| Wrong before missing | A stale deploy procedure was followed over an existing guarded script; it had already baked an untracked migration into a prod image once |
| Hunt false absolutes | "No test suite yet" sat beside a working 20-endpoint smoke test |
| Flag system-identity drift | A handoff doc still said the old app owned `:9999`; it was now a *different* app's production |
| Rules carry reasons | A clean-tree gate reads as bureaucracy until you see the incident in its header |
| Diagnostic procedure | A cron job reported `success` for three weeks while doing nothing; nothing said "green is not evidence" |
| Permission boundaries | Turns lost retrying actions the permission layer always refuses |
| Move, don't delete | 63% of one file was finished sprint narrative — and that file was its only copy |
| Don't commit | Which branch shared guidance lands on is the owner's decision |
