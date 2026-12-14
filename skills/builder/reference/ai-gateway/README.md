# Reference: the AI gateway and the web search port

**What this is.** A proven pattern for the one door every model call and every web search goes through, taken from
the CRM build of November 2026 (Java, Spring Boot), where Bharath built it by hand and it passed: the OpenAI-compatible
API, a model per purpose with a fallback, answers checked against a JSON Schema and repaired, one deadline, a daily
budget, logs with no personal data, embeddings, and a Tavily web search that can only send three fields. Package names
are neutral (`com.example.app`); the files end in `.txt` so no build picks them up.

**Why it is here (CRM rerun 6, 14 Dec 2026).** Left to build the AI layer story by story, the builder wrote a client
that posted its own request shape to a bare address, with no model and no key: no provider could answer it, it broke
the locked architecture answer N2, and every AI story was built on it. The November build worked because a person
built this layer. A layer every AI story stands on is built once, in sprint zero, from a pattern known to work.

**When to use it.** Sprint zero, when the architecture's `layers` list an AI gateway (answer N2 is an in-app gateway
or direct OpenAI-compatible calls). Build the project's gateway from this pattern **in the project's own stack,
package root, configuration names and standards** (the customer's pack wins, as everywhere). Read it, understand each
rule below, then write the project's version; never copy the files into the code as they are, and never across stacks
by translation line by line. A .NET or Python project builds the same rules with its own HTTP client and schema
validator.

## The rules the gateway keeps (each has a test in `java/GatewayTest.java.txt`)

| Rule | Why | Test |
|---|---|---|
| One interface (`AiGateway`): `complete`, `embed`, `webSearch`; nothing else in the app calls a model or a search service | N2; switching provider is configuration, not code; an architecture test enforces "only the gateway calls a model" | the project's architecture test |
| The OpenAI-compatible API: `POST {baseUrl}/chat/completions`, `/embeddings`, bearer key | OpenAI, Azure OpenAI, Anthropic's and Google's compatible endpoints, local models and outside gateways all speak it | `aGoodAnswerIsReturnedWithTheModelAndPromptVersion` |
| Base URL, key, model per purpose and fallback model per purpose come from configuration | change provider or model with settings only; the stack smoke proves the configured one answers | — |
| Purposes are an enum; each picks its model (`models.<purpose>`) | a cheap model where it is enough, a strong one where it matters (web reading needed the strong one) | — |
| Answers are checked against the caller's JSON Schema (`response_format: json_schema, strict`) and repaired at most `maxRepairs` times | the model's answer is data the app trusts only after checking | `aWrongShapedAnswerIsRepairedWithinTwoRepairs`, `anAnswerThatNeverFollowsTheSchemaIsRefusedAsUnavailable` |
| A fallback model is tried when the first is unavailable; repairs and fallback share **one deadline** | a slow provider cannot hold a person's request longer than the time-out | `repairsAndTheFallbackModelShareOneDeadline`, `aSlowProviderIsCutOffAtTheTimeLimitAndTheCallerGetsUnavailable` |
| Calls run on the gateway's own bounded pool; a full waiting line is refused at once as "AI busy" | a provider outage cannot exhaust the server's threads | `whenTheWaitingLineIsFullACallIsRefusedAtOnceAsBusy` |
| A daily token budget per person: reserved before the call, settled after; one statement so parallel calls see each other | cost cannot run away; background jobs count to a system account | `aPersonWhoUsedTheirDailyTokensGetsUnavailableWithoutACall`, `parallelCallsNearTheLimitCannotAllPassOnTheSameBalance`, the embedding and indexer tests |
| Every answer is capped in length | bounds one call's cost | `everyAnswerIsCappedInLength` |
| Nothing throws for a provider problem: the result is `Answer` or `Unavailable(reason)`, and the caller carries on without AI | the person types instead; standard search still works | the Unavailable tests |
| Every answer is stamped with the model and the prompt version | an answer can be traced (N11) | `aGoodAnswerIsReturnedWithTheModelAndPromptVersion` |
| Logs carry the purpose, the model and the outcome, never a prompt, an image, an answer or a key | personal data and secrets stay out of logs | review |
| `webSearch(userId, name, title, organisation)`: the method accepts only these three fields, so nothing else can leave; Tavily `POST {baseUrl}/search`, `max_results` 10 (which 5 Tavily returns varies between runs; the AI reading picks the ones about the person) | the privacy rule is proven by the method's shape, not by care | `aWebSearchSendsOnlyNameTitleAndOrganisation`, the budget tests |
| A web search counts to the same daily budget | one budget for one person's AI use | `aWebSearchIsRefusedWhenModelCallsAlreadyUsedTheBudget` |

## Configuration (the November settings, as an example)

```yaml
app:
  ai:
    base-url: ${OPENAI_BASE_URL:https://api.openai.com/v1}
    api-key: ${OPENAI_API_KEY:}
    timeout: PT30S
    pool-size: 8
    max-repairs: 2
    daily-token-cap: 200000
    web-search-tokens: 1000
    models: {extraction: <strong model>, search-proposal: <small model>, web-reading: <strong model>, embedding: <embedding model>}
    fallback-models: {extraction: <small model>}
  tavily:
    base-url: ${TAVILY_BASE_URL:https://api.tavily.com}
    api-key: ${TAVILY_API_KEY:}
    timeout: PT20S
```

Model names are chosen when the project is built, from the provider's current list, never from this file.

## How it is proven in the build

- The tests above run against a local fake provider (the test starts a small HTTP server; nothing leaves the machine).
- The stack smoke (SKILL.md, sprint zero) makes **one real call** through the gateway to the configured provider with
  the real `.env.test`, and one web search when a search key is set: the provider answers, or the build stops before
  any story is built on a gateway that cannot reach it.
- The standards gate runs the scripted N2 check (`scripts/arch_checks.py`) on every merge.
