# The web hosting writer: AWS Amplify

For a web app of **finished files** that is hosted apart from its backend. A web app that needs a server of its own runs with the backend.

## Set up once per app

1. `python3 kit/install.py amplify <the app's folder>` writes `release/web/`.
2. Write `release/web/settings.json`; `settings.example.json` is complete.
   - `state_bucket`: a private S3 bucket of the customer's, with versioning on. Terraform's state, the built files and the records are kept there.
   - `allowed_cidrs`: who may open the site. Test must have it, because it has a stand-in login. It costs about 21 USD a month for each closed site.
   - `domain`: left out, the site has Amazon's own address. The domain's owner must add the records that the first `deploy` prints.
3. Who runs it is signed in to AWS, and may use Amplify, that bucket, and the address lists (`wafv2`, in us-east-1).

## What was proved

| command, in `tests/` | what it proves | time |
|---|---|---|
| `pytest test_amplify.py` | closed before anything is on it, released, broken and put back, going back, a closed site seen from outside the list, what it refuses. AWS is played | 40 seconds |
| `AWS_PROFILE=... python3 real_amplify.py <account> <folder>` | the same on a real account; then deletes everything and asks AWS what is left. **Not run yet** | some minutes |

Not covered: a customer's own domain, and a list with IPv6 addresses.
