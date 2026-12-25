# The release kits

`release/` is for a customer with only an AWS account; it is described here. `kubernetes/` is for a customer who already has Kubernetes with Argo
CD: see its README. `amplify/` releases only the web app, when it is hosted apart from the backend, and goes to `release/web/` beside either of them.
All answer to the same commands. `install.py` puts one of them into an app's repository.

# Put a backend on AWS, and prove that it serves

What it makes, for each of two environments (`test`, `production`): a private network, a PostgreSQL database, the app
in containers behind an HTTPS load balancer, a private bucket for files, secrets, logs and a cost alarm.

It never trusts ECS's own "successful". `verify` asks the load balancer which copies are healthy and compares them with
the copies of the new version. If they differ, or a key flow fails in test, the version that served before is put back.

## Set up once (a person with admin rights)

1. `python3 install.py aws <the app's folder>`, and copy `ci/github-release.yml` to `.github/workflows/release.yml`. (`/devops build` does both,
   for every writer. In `ci/` are files for GitHub and for GitLab; this writer has none for GitLab yet, because its roles trust GitHub only.)
2. Write `release/settings.json`. `release/settings.example.json` is a complete example.
   - `repository_subject` is how GitHub names the repository when it signs in to AWS. Repositories made after
     15 July 2026 use `OWNER@OWNER-ID/REPO@REPO-ID`; older ones use `OWNER/REPO`.
   - `backup_days` can be at most 1 on AWS's free plan.
   - `cost_scope: "project"` counts only this project's cost, but only after someone switches on the `Project` tag in
     AWS under Billing > Cost allocation tags. The default counts the whole account.
3. Ask for a certificate for each domain in AWS Certificate Manager and put its name (ARN) in the settings.
4. In `release/bootstrap`, run `terraform init`, then `terraform apply`. This makes the image store, the record store and
   every role. The pipeline can use the roles but not make or change one. Commit the state file; it holds no secret.
   Only jobs of the branch `main` can take the test and production roles; `branch` in the settings names another one.
   So protect that branch: who can push to it can release to test.
5. In GitHub: the variable `AWS_ACCOUNT_ID`, and the environments `test` and `production`, both for the branch `main`
   only, `production` with required reviewers. On a private repository, reviewers need GitHub Enterprise. Without them
   the production release refuses.

The first release stops twice, on purpose. It prints the load balancer's address, which each domain must point at. Then
it names the app's secrets that have no value yet; a person puts those in, in the AWS console.

## Every day

Run `python3 release/release.py --help`. The same commands work on a laptop, on a local copy of AWS and in any CI tool.

- `check` stops a database change the running version could not live with, such as a dropped column. A person can allow
  one by writing `-- release-allow: <reason>` in the file. Going back past it is then refused.
  It does not stop an `UPDATE` that changes values, except to empty them: a person must judge that.
- A version always goes to production with the settings it was tested with. A newer setting needs its own release to test.
- `accepted-risks.yaml` holds the known weaknesses a person accepted, each with a reason and an end date.
- `destroy test` deletes the test environment. Production is deleted by a person, by hand.

## What the permissions cannot promise

The production role cannot delete the database, its backups, files or secrets. AWS offers no way to also forbid it to
shorten the time backups or old files are kept, because Terraform needs that right. `release.py` refuses fewer than 7
days of backups in production. Both environments share one AWS account, so a hijacked test release could still start a
container in production's network, without its passwords. Two accounts close that.

## How it is tested

| command, in `tests/` | what it proves | time |
|---|---|---|
| `pytest test_migrations.py test_check.py` | the database change check, and `check` as a pull request runs it | seconds |
| `RELEASE_ON_FLOCI=1 pytest test_on_floci.py` | whole releases on a local copy of AWS, with good and broken versions. It gives Floci control of this computer's Docker | about 14 min |
| `python real_aws.py run ...` | the same on a real account, then deletes everything and asks AWS what is left. It costs money while it runs | about 50 min |

**Proven on real AWS on 25 Dec 2026**, for the test environment: first release, address list, broken versions, going
back, what the test role is refused, and deleting everything. A first release takes about 10 minutes, mostly the
database; a later one about 4. **Production has only run on Floci.**

Not tested by any of them: the sign-in of GitHub and GitLab, and the pipeline files on them, because both need a real repository there.
`pytest test_pipelines.py` proves that the files call only commands the kits accept.
