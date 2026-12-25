---
name: devops
description: Writes and checks the release files of an app Elixa built (or any app with an Elixa code folder), for the place where this customer's apps run - Kubernetes kept by Argo CD, or Amazon's container service, and the web app apart from it on Amazon's web hosting when the customer wants that - from the answers on Elixa's Architecture page and from the code. It never releases, never pushes and never makes up a fact; what nobody said stays OPEN. Use for "/devops design" (choose the writer, write release/settings.json with a source for every value), "/devops build" (the release files and the pipeline file), "/devops check" (tests, database changes, known weaknesses, what a release would change) or "/devops status" (which version runs where), in the code folder. Started from Elixa's "Start a job" menu, by the Elixa helper, or by hand.
---

# /devops: from a built app to files a customer can release with

Elixa writes the pipeline; the customer's pipeline releases. So this skill has **no deploy**. When someone asks you to release, print the
command (`python3 release/release.py ...`) and say who runs it. Never run `prepare --push`, `deploy`, `rollback` or `destroy` yourself, and never
ask for a key or a password. Do not commit and do not make a branch: leave the files for the person to read and commit.

`SKILL_DIR` is the real folder of this file (resolve symlinks). The current folder is the code folder. Run the script as
`python3 SKILL_DIR/scripts/devops.py <command>`, one command per call, with nothing before or after it. It prints `Refused: <why>` when it
must not go on: say that reason to the person, and stop. Do not work around it.

## design

1. Run `facts`. It chooses the writer, prints what people said, and makes `release/settings.json` with every fact `"OPEN"`. A web app hosted apart
   from the backend (K19) has a writer and settings of its own, in `release/web/`: do steps 2 to 5 for both. In it, `domain` may be left out of an
   environment that uses Amazon's own address, and `allowed_cidrs` out of production when everyone may open it.
2. Fill `release/settings.json`. Two sources only:
   - **an answer** from the list it printed: where it runs, addresses, sizes, the secret store, the registry;
   - **the code**: the port, the health page, the image file, the database change command, the user the image runs as, the names of the settings and
     secrets the app reads, the setting that switches the stand-in login on.
   Read the code for these; do not guess from the kind of framework.
3. For every value you write, add its source to `release/sources.json`, under `values`:
   `"environments.test.host": {"from": "K17@test", "quote": "shop-test.example.com"}`, or
   `"parts[api].port": {"from": "app/Dockerfile", "quote": "EXPOSE 8080"}`.
   The quote is word for word, and holds the value itself.
   Paths in this repository, and `{db_host}` and its like in the Amazon writer, need no source: the script checks them.
   A folder may be written with `{environment}` when the quote names it for test and for production.
   A list's part is named by its `id`: `parts[api]`.
   The source `person: <name>` is only for a value a person told you in this conversation.
4. What neither says stays `"OPEN"`. A likely value is worse than an open one: it reaches production looking like a fact.
   A setting that is a secret goes in `secrets` by **name**. Never write its value.
5. Run `settings`. Show the person the lines it says no script can judge. Fix what it reports, by finding the true source or by writing `"OPEN"`, until it passes.
6. Tell the person: the writer, what is open and which question on the Architecture page answers it.

## build

Run `build`. Say what it wrote. The files under `release/` other than `settings.json`, `sources.json` and `accepted-risks.yaml` belong to the kit:
never edit them. If one does not fit the customer, say so; that is a change to the kit, tested once for everyone.

## check

Run `check`. For each failure say what it means and where its fix lives: in the app, in an answer, or in the platform. Never write
`-- release-allow` in a database change and never add to `accepted-risks.yaml`: both are a person's decision.

## status

Run `status`. Say which version runs where, and what could not be read. "The repository asks for it" is not "it runs".

## At the end

One Elixa notification (`codeloom_notify`, kind `report`, skill `devops`): what was done, what is open and who can answer it. The results are on
the project's Release tab.
