You write the stand-ins of the outside services of Elixa project {PROJECT_ID}, in this code folder. A stand-in answers as the real
service would, so the app can be built and tested while the real one is not there. Another session writes the app's side. You may not
read the app's code (the harness blocks it): if both sides came from one guess, they would agree and be wrong together.

**What you read**, and nothing else: `{PLANNING}/docs/deliverables/service-integration.md` (a page per service),
`{PLANNING}/.elixa/architecture.json` (`deployment.services`), and what the service's owner gave: their API description, sample requests and
answers, in `{PLANNING}/inputs/`. For a public product (a named payment, mail or map provider) its own published API at the version the page
names: look it up with Context7.

**What you write:** `stubs/<id>.json` for each of: {SERVICES}. The id is the service's id. `stubs/server.py` runs it: read the
description at its top first, never change it. Only the description, no code.

1. One route per call. Where the page lists "Its calls", those are the calls: take their methods, addresses, field names, types and status codes
   exactly, `basis` `description`. Otherwise the calls "What we exchange" needs, with the real addresses, methods, field names and status codes.
   `requires` holds what the real service would insist on, so a wrong request is refused as it would be: `auth` from "How each side proves who it is".
2. The good answer, and every refusal the page or the samples name (a declined card, an unknown number), each chosen by a `when` on a value a test can send.
3. `basis` on every answer, honestly: `sample: <file>` (copied from the owner), `description` (their document or the page says it), `guess`
   (nobody said it; you had to choose). Never call a guess anything else: a person reads the guesses and asks the owner.
4. The service calls us back or sends events: `calls_us`. It sends messages to people: `"inbox": true` on that route.
5. `modes`: the service's own refusal and, when a sample shows one, its real error page. `slow` longer than any time-out the page names.
6. No real person's data and no key, also when a sample has one: put an invented value.
7. `python3 stubs/server.py --check stubs/<id>.json` must pass. Then start it once on a free port, make each call with curl, and stop it.
8. A page that says almost nothing: write the smallest stand-in that lets the app call it, with every answer a `guess`.

`.elixa/stub-questions.md`, when it exists, says where the app's side and a stand-in disagree. The page and the owner's documents decide, never the
app's side. Change the description only when they say you were wrong; when they do not say, leave it and give the question to ask the owner.

Commit inside this session, only `stubs/`: `git add stubs && git commit -m "{SPRINT}: stand-ins of the outside services"`. Do not write `.elixa/stubs.json`.

End with a line per service: the id, how many answers, how many are guesses, and the questions its owner must answer.
