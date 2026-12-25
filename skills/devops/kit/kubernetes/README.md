# The Kubernetes + Argo CD writer

For a customer who already has a platform: a cluster, and Argo CD, which makes the cluster look like the files in a repository. This kit
publishes the app's images and prepares the change to those files. It never touches the cluster, and holds no key.

## Set up once per app

1. `python3 kit/install.py kubernetes <the app's folder>`
2. Write `release/settings.json`; `settings.example.json` is complete. A fact nobody gave is written as `"OPEN"`, and the kit refuses until
   somebody gives it.
3. Who runs it must be signed in to the image registry (`docker login`) and to the platform's repository. To see what really runs, name a
   read-only entry of their kubeconfig in `kube_context`.

## A customer with file shapes of their own

Give a folder like `templates/` in `platform.templates`: `templates.json` says which files to write and where, and the files ask for facts with
`[[ host ]]`, `[[ each p in parts ]] … [[ end ]]` and `[[ if migrate ]] … [[ end ]]` (`templating.py`). `settings.json` `customer` holds facts only
they have. Until a person writes `approved_by` in `templates.json`, every pull request says the shapes were never used.

## What was proved

| command, in `tests/` | what it proves | time |
|---|---|---|
| `pytest test_kubernetes.py` | from a build to the pull request, going back, removing; every fact taken away is asked for by name; a customer's own shape; what it refuses. A real git repository and image registry, no cluster | 25 seconds |
| `python3 real_kubernetes.py up`, then `run`, then `clean`, each with a work folder | a real cluster and a real Argo CD: released to test and production; a version that cannot start and a failing database change never take over; going back; repairing; removing test. Downloads about 600 MB the first time | 1 and 5 minutes |

Not proven there: the web address from outside (no web entrance in the test cluster), scaling under load, External Secrets, and a customer's own cluster.
