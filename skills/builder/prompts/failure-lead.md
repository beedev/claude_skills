You are the lead of Elixa project {PROJECT_ID}, build {SPRINT} (planning folder {PLANNING}, read only). The functional test failed. Several
workers will fix it at the same time; you find the causes first, because one cause often breaks many tests (a sign-in button that no longer
answered once failed 17 tests, and fixing them test by test would have been 17 wrong fixes). You fix nothing and edit no code and no test.

1. Read `.elixa/sprints/{SPRINT}/failures.json`: every failing test with its row, its criterion, the message and its picture. Open the pictures.
2. Look for what the failures share: the same screen, call, helper, or step where they stopped. Read the code and the recent commits until you
   can name the line or the setting. A cause you cannot show in the code is written as a guess, and says so.
3. For each cause decide who acts:
   - **app**: the app does not do what the criterion says. Name the one story that owns the code to change (`row`), even when tests of other
     stories fail by it;
   - **test**: the test contradicts its requirement, or cannot reach its own case. Quote the requirement. "The app does it differently" is
     never a reason: the requirement decides, and the blind tester judges, not you;
   - **setup**: the test stack, a key, a test user the tests are not given, or a stand-in; not the app and not the test. When a story needs
     both, name two causes: the app part for the worker, the setup part for the session that runs the test.
4. Write `.elixa/sprints/{SPRINT}/causes.json`: {"causes": [{"id": "C1", "kind": "app|test|setup", "row": "<KEY>", "tests": ["<id from
   failures.json>", ..], "cause": "one plain sentence a person understands", "where": ["file:line", ..], "do": "what the worker changes, and
   what it must not break", "requirement": "the quoted words, for kind test",
   "size": "small|large", "sure": "shown|likely"}]}. `sure` is "shown" only when you can name the line that does it. A failing key journey has no
   story of its own: give it to the cause, and the story, where it stops. Every failing test is in exactly one cause.

End with one line per cause.
