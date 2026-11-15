# Reference pack: a Java / Spring Boot service, the way the builder writes it

**Status:** first edition, 2026-11-15, taken from PromoEngine SL-01 (approved, 51 of 52 checks plus one manual
item). Bharath approved using SL-01 as the exemplar ("all approvals provided"); a person should still read it as a
reference once. Versions come from the project's `.elixa/stack.json`, identity from `.elixa/engineering.json`; this
file names neither.

Why a reference pack: in SL-01 the first build agent decided the structure and every later agent copied it. That
happened to work, but it was an accident. This file makes the structure a decision, so every slice and every
project of this stack starts from the same shape.

## The shape of one service

`<basePackage>.<service>` (e.g. `com.htc.promoengine.calc`) holds:

| package / class | what it is for | SL-01 example |
|---|---|---|
| `<Service>Application` | the Spring Boot entry point, nothing else | `CalculationApplication` |
| `ClockConfig` | one injectable `java.time.Clock` bean; all time is read from it so tests can fix it | `ClockConfig` (all three) |
| `security/SecurityConfig` | the filter chain: which path needs which right; stateless; no sessions | `calc.security.SecurityConfig` |
| `security/TokenValidation` | how a bearer token is accepted (signature, issuer, expiry with zero skew, audience) and where rights are read from (configurable claim path) | `calc.security.TokenValidation` |
| `security/Refusals` | 401 and 403 written as problem details, with no hint of why a token failed | `calc.security.Refusals` |
| `logging/RequestLogFilter` | one JSON line per request (method, path, status, time, error class); never a token or a secret | `calc.logging.RequestLogFilter` |
| `Problems` | every error answer as RFC 9457 problem details, built in one place | `setup.Problems`, `calc.pricing.Problems` |
| `<feature>/<Feature>Controller` | one controller per API operation group; thin: check, call, answer | `calc.pricing.PriceCartController` |
| `<feature>/<Rule>` | the business rule in a plain class with no web or database code, so it is tested directly | `calc.pricing.CartPricer`, `CartRequestCheck` |
| `snapshot/...`, `outbox/...` | infrastructure patterns behind an interface (`SnapshotSource`, `SnapshotStore`), with a folder implementation for tests and local runs | `calc.snapshot.*`, `setup.outbox.*` |

## Rules the code follows

- **Money is `BigDecimal`**, travels as text in JSON, and is rounded where the decision says (ADR-028: per line,
  half-up). Never `double`.
- **Time comes from the injected `Clock`**; never `Instant.now()` or `LocalDate.now()` without it.
- **Security is deny-by-default**: every path not listed needs a right; a token for another audience is refused.
- **Errors are problem details** from `Problems`; a controller never builds an error body by hand.
- **Logs are one JSON line per request**, without secrets (a test proves it).
- **Configuration from the environment**, with local-only defaults clearly marked; no secret in the repository
  (`scripts/secret_scan.py` proves it).
- **Every class and method documented** to `prompts/doc-standard.md` (`doc_check.py` proves it).
- **Tests**: contract tests against the OpenAPI files; security tests with real tokens from the test sign-in
  server; Testcontainers for PostgreSQL; an end-to-end test through the running stack. Written first, then frozen.

## Build and run

- Maven, one module per service plus `e2e-tests`, parent `pom.xml` with the Spring Boot parent; a wrapper script
  (`scripts/mvn<java>.sh`) refuses to run with another Java than the manifest's.
- `scripts/stack.py up|down` starts the local stack (PostgreSQL, the sign-in server, the services) and tears it down.
- `scripts/ci-gate.sh`: secret scan, dependency scan (OSV, CVSS 7+ fails), documentation check.
