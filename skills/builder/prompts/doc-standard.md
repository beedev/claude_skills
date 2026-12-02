# The documentation standard for code the builder writes

Every class and every method of the production code carries a comment that lets a person who was not in the room
understand it without reading the body. The style is **SEDFP: Simple English, Detailed, First Principles.**

- **Simple English.** Plain words, short sentences. Many readers do not have English as their first language. Name
  a technical term once and say what it means ("an idempotency key: a value the caller sends so that sending the
  same request twice has the effect of once").
- **Detailed.** Say what it does, what it is given and what it gives back, what it refuses and why, and any rule it
  follows (with the planning id that decided it: a story, AT, ADR, NFR or threat id). Detail means facts a reader
  needs, never padding.
- **First principles.** Start from what the thing is for, in the business or the system, not from how the code
  happens to do it. "Works out what the cart costs after promotions" before "loops over lines".

## What every comment holds

| what | Java (`/** ... */`) | C# (`///` XML) | Python (docstring) | TypeScript / JS (`/** ... */`) | shell (`#`) |
|---|---|---|---|---|---|
| file | — | — | module docstring: what the file is for, how to run it if it runs | — | header: what the script does, how to call it, exit codes |
| class / type | what it is for and the rule it keeps; a record's every component as `@param` | `<summary>`; a record's or primary constructor's parameters as `<param>` | what it is for | what it is for; a component's props | — |
| method / function | a first sentence saying what it does; then the why and the rules | `<summary>`, the same | the same | the same | a comment above each function |
| inputs | `@param name` for **every** parameter: what it means, its unit or format, allowed values, what happens when it is null or empty | `<param name="x">` for every parameter, the same facts | each parameter by name, the same facts | `@param` for each | the arguments |
| output | `@return` (unless `void` or a constructor): what comes back, and what it is in the edge cases (empty, not found) | `<returns>` (unless `void`, `Task`, `ValueTask` or a constructor) | "Returns ..." | `@returns` | what is printed, the exit code |
| failures | `@throws X` for every exception it throws on purpose (in the `throws` clause or thrown by its body) and when | `<exception cref="X">` and when | "Raises X when ..." | `@throws` | — |

Tags each start on their own line. A one-line comment (`/** ... */` on one line) is fine for a small thing, but it
still needs its `@param` and `@return` lines when it has parameters or a result: use the multi-line form then.

Overrides and framework methods (`doFilterInternal`, `commence`, `handle`, a `@Bean` method, a controller method, a
Razor page handler such as `OnGetAsync`, a Blazor component's `OnInitializedAsync`; `<inheritdoc/>` only when the
base's words are true of this one)
are documented too: say what THIS one does (for a controller method, the HTTP operation, who may call it, what each
answer means; for a `@Bean`, what the bean is and why it is set up this way).

## What not to write

- Not the code again in words ("increments i", "returns the result"). Say why and what for.
- Not history ("changed in round 3", "fixed the bug"): that is what git and the change log are for.
- Not guesses. If you do not know why a rule exists, find its source in the planning documents; if there is none,
  say what it does and nothing more.

## Who checks it

`python3 scripts/doc_check.py` (copied into the code folder by `/builder`) checks that every comment is there and
covers every parameter, result and declared exception. It cannot judge whether the words are good: that is this
standard, and the person who reads the report. Test code is not checked (its name and assertions are its
documentation, and tests are frozen).
