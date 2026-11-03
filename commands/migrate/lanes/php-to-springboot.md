# Lane Knowledge: PHP (Laravel) → Java (Spring Boot)

## Contents
1. Detection Triggers
2. Frontend Strategy Gate (init Step 2 — MANDATORY before architecture)
3. Backend Architecture Gate (init Step 2 — MANDATORY, after the Frontend Strategy Gate)
4. Build System Gate (init Step 2 — MANDATORY, after the Backend Architecture Gate)
5. Target Platform Gate (Spring Boot setup — generated via Spring Initializr)
6. CodeLoom Knowledge Base Integration
7. MVP Clustering Guidance
8. Per-Phase Guidance
9. Context7 Lookup Map
10. Quality Gate Checklist
11. Common Pitfalls

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/php-to-springboot-ref/transforms.md` — routing/controllers, Eloquent → JPA, middleware and DI, config, validation map, Blade and jQuery strategy paths, auth, cloud, packages, mail, i18n, raw SQL, Flyway, procedural PHP

## Detection Triggers

- `codeloom_get_project_intel` → `file_breakdown` contains `php` (note: `detected_lanes` is registry-based and stays **empty** for PHP — detect from file_breakdown + markers below, same pattern as cobol-to-pli)
- `composer.json` requiring `laravel/framework` (Laravel) or `artisan` file present
- Directory markers: `app/Http/Controllers/`, `routes/web.php`, `routes/api.php`, `resources/views/*.blade.php`, `database/migrations/`
- Unit markers: `#[Route]` annotations in unit metadata, `script` units with `is_procedural: true` (legacy)
- Migration brief mentions "spring", "spring boot", "java"

Confidence: php share > 30% + target mentions Spring → load this lane.

## Frontend Strategy Gate (init Step 2 — MANDATORY before architecture)

PHP apps are frequently view-coupled. The target frontend architecture is a **user decision**, not an LLM inference.

**Coupling detection** (from CodeLoom intel):
```
blade_count = files matching resources/views/**/*.blade.php
api_only    = routes/api.php exists AND blade_count == 0 AND no echo-HTML script units
mixed_html  = script units with metadata.has_html == true (legacy pages)
```

| Detection result | Action |
|------------------|--------|
| `api_only` | **Skip the question.** Target = Spring Boot REST APIs only. Record `frontend_strategy: none (API-only)` in MIGRATION_BRIEF.md |
| `blade_count > 0` OR `mixed_html` | **Ask the user** (AskUserQuestion, below) |

**The question** (present during migration brief):

> This PHP app serves coupled frontend+backend (N blade templates / M HTML-emitting pages). How should the Spring Boot target be structured?
>
> - **(A) Spring MVC + Thymeleaf** — keep frontend/backend coupled; blades become Thymeleaf templates; fastest parity, same deployment shape
> - **(B) Spring Boot REST + React SPA** — decouple; blades become React components calling new REST endpoints; modernization, larger scope
> - **(C) Spring Boot REST + Angular SPA** — decouple; blades become Angular components; same trade-offs as (B)
> - **(D) Spring Boot REST + Next.js SSR** — decouple; blades become Next.js pages/components calling new REST endpoints; SSR retained, so UX/SEO parity with server-rendered Blade is the closest of the decoupled paths

If project documentation (TDD/architecture brief) names a frontend framework, mark that option **(Recommended)** when presenting — docs override default ordering.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `frontend_strategy: thymeleaf | react | angular | nextjs | none`
- `ARCHITECTURE.md` Migration Manifest rows:

| Source Type | Strategy A | Strategy B/C/D |
|-------------|-----------|--------------|
| `blade_template` | Thymeleaf template ✅ Auto | SPA component + REST endpoint + DTO contract 🔍 Review |
| `script` (has_html) | `@Controller` + Thymeleaf ✅ Auto | REST endpoint + SPA page 🔍 Review |
| `routes/web.php` entry | `@Controller` (view-returning) ✅ | `@RestController` ✅ |

- MVP clustering impact: Strategy B/C/D adds **REST contract first** (DTOs + endpoints land in backend MVPs), then **separate frontend MVPs** per feature area (see MVP Clustering Guidance).

## Backend Architecture Gate (init Step 2 — MANDATORY, after the Frontend Strategy Gate)

The backend can land as a single Spring Boot app or as multiple services. Like the frontend choice, this is a **user decision** — not inferred. **Default = Monolith** (if the user gives no answer); Microservices is an additive opt-in that loads the `microservices-decomposition` lane.

**The question** (present during migration brief, right after the frontend choice):

> How should the Spring Boot backend be structured?
>
> - **(A) Monolithic Spring Boot** — one deployable, domain-organized packages in a single `src/`, one schema; fastest parity, simplest ops. *(default if unanswered)*
> - **(B) Microservices** — per-service modules + databases, REST + async (Pub/Sub) boundaries, API gateway; independent scaling, larger scope. Loads the `microservices-decomposition` lane.

If project documentation (TDD/architecture brief) names services or mandates microservices, mark **(B) (Recommended)** when presenting — docs override default ordering.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `backend_architecture: monolith | microservices`
- `ARCHITECTURE.md` Migration Manifest rows branch on the choice:

| Source Type | Monolith (A) | Microservices (B) |
|-------------|-------------|-------------------|
| `controller` | `...essayevents.web` (single) ✅ Auto | per-service `...<service>.web` 🔍 Review |
| `eloquent_model` → JPA | shared `...domain` ✅ Auto | owned by one service; cross-service refs → IDs + REST/event 🔍 Review |
| `service_layer` | single `...service` ✅ Auto | per-service `...<service>.service` + inter-service clients 🔍 Review |
| `routes` entry | one `SecurityFilterChain` ✅ Auto | API gateway routing + per-service chains 🔍 Review |
| `stored_procedure` / raw SQL | shared data layer ✅ | owned by the data-owning service 🔍 Review |

- MVP clustering impact: **Monolith** = single unified `src/` (current behavior — unchanged). **Microservices** = Foundation (shared contracts/events/config/gateway) → per-service MVPs → integration → frontend MVPs → tests (see the `microservices-decomposition` lane for the full clustering + contract-first rules).

> **Monolith chosen → ignore everything microservices-specific in this lane and the decomposition lane; behave exactly as before.** The gate only ADDS the (B) branch.

## Build System Gate (init Step 2 — MANDATORY, after the Backend Architecture Gate)

Spring Boot builds with either **Maven** or **Gradle**. This is a **user decision** — not inferred. **Default = Gradle** (current target standard); Maven is the explicit override.

**Detection** (CodeLoom intel + docs):
```
gradle_* units (build.gradle/settings.gradle ingested) → Gradle signal
xml_dependency units (pom.xml ingested)                → Maven signal
TDD / brief names a build tool                         → mark it (Recommended)
none                                                   → default Gradle
```

**The question** (present during the migration brief, right after the backend choice):

> Which build system should the Spring Boot target use?
>
> - **(A) Gradle** — `build.gradle` (+ `settings.gradle` for multi-module); Spring Boot Gradle plugin; faster incremental builds, flexible tasks. *(default if unanswered)*
> - **(B) Maven** — `pom.xml`; multi-module via parent `<modules>`; `spring-boot-maven-plugin`; declarative, widely supported.

If project documentation names a build tool, mark that option **(Recommended)** — docs override the default.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `build_system: gradle | maven`
- `target_stack` (init Step 7) → `"build_system": "gradle"`

It drives **Foundation MVP (MVP 0)** build-file generation and the run-phase compile gate:

| Component | Gradle (default) | Maven |
|-----------|------------------|-------|
| Dependency file | `build.gradle` / `build.gradle.kts` | `pom.xml` |
| Multi-module (microservices) | root `settings.gradle` `include`, per-service `build.gradle`, root `subprojects {}` | parent `pom.xml` `<modules>` + per-module child poms |
| Spring Boot plugin | `id 'org.springframework.boot'` | `spring-boot-maven-plugin` |
| Dependency mgmt (BOM) | `dependencyManagement { imports { mavenBom '...' } }` (or Spring dep-mgmt plugin) | `<dependencyManagement>` import scope |
| Compile gate | `./gradlew compileJava` | `mvn compile -q` |
| Run (Foundation) | `./gradlew bootRun` | `mvn spring-boot:run` |
| `composer.json` deps | map once in Foundation `build.gradle` | map once in Foundation `pom.xml` |
| Wrapper | `gradlew` + `gradlew.bat` + `gradle/wrapper/gradle-wrapper.{jar,properties}` (pinned version) | `mvnw` + `mvnw.cmd` + `.mvn/wrapper/` (optional) |

> **Gradle wrapper is mandatory output.** The Spring Initializr skeleton (see the Target Platform Gate) ships the Gradle **wrapper** (`gradlew`, `gradlew.bat`, `gradle/wrapper/gradle-wrapper.jar` + `gradle-wrapper.properties`) pinned to a Gradle version that matches the chosen Spring Boot release — so the project builds with **only a JDK** (the wrapper downloads Gradle on first run; no local/global Gradle install). Every compile/run command uses `./gradlew …`, never a system `gradle`.

> **run: GATE** — read `build_system` from `MIGRATION_BRIEF.md` before generating any build file or running the compile gate. Generating `pom.xml` when Gradle was chosen (or vice-versa) = re-do the Foundation MVP.

## Target Platform Gate (Spring Boot setup — generated via Spring Initializr)

Spring Boot version, JDK, packaging, and config format **go stale if pinned** — never hardcode them. The Foundation (and each microservice) is **scaffolded by calling the Spring Initializr API** (`start.spring.io`), which always emits a current, internally-consistent skeleton: correct Boot version, a **matching Spring Cloud release train**, the build wrapper, and aligned plugin/BOM versions. The lane only collects the knobs + dependency list, then layers the CodeLoom-derived code into that skeleton.

**The knobs** (ask during the migration brief; modern defaults; user overrides any):

| Knob | Default | Options | Initializr param |
|------|---------|---------|------------------|
| Spring Boot version | **current latest stable** (never an EOL pin like 3.3.x) | any offered | `bootVersion` (**omit ⇒ latest**) |
| Language | **Java** | java / kotlin / groovy | `language` |
| JDK | **21 (LTS)** | 17 / 21 / 25 (≥ the Boot baseline) | `javaVersion` |
| Packaging | **jar** | jar / war | `packaging` |
| Build system | from Build System Gate (**gradle**) | gradle / maven | `type=gradle-project\|maven-project` |
| Configuration | **YAML** | yaml / properties | *post-process (no Initializr param)* |

**Record** in `MIGRATION_BRIEF.md`: `spring_boot_version` (or `latest`), `language`, `jdk`, `packaging`, `config_format` — and mirror into `target_stack`.

**Scaffold command** (Foundation; per-service for microservices — see decomposition lane):
```
curl -fG https://start.spring.io/starter.zip \
  -d type=gradle-project -d language=java -d javaVersion=21 -d packaging=jar \
  -d groupId=<group> -d artifactId=<service> -d name=<service> -d packageName=<base.pkg> \
  -d dependencies=web,data-jpa,validation,security,oauth2-resource-server,flyway,postgresql \
  -o <service>.zip          # omit bootVersion ⇒ current latest stable
```
- **Microservices deps** by role: gateway → `cloud-gateway`; discovery → `cloud-eureka-server` (clients: `cloud-eureka`); central config → `cloud-config-server` / `cloud-config-client`; messaging → `cloud-stream` / GCP Pub/Sub. Initializr resolves the Spring Cloud train matching the chosen Boot version.
- **config_format = yaml** (default): the zip ships `application.properties`; rename → `application.yml` (+ per-profile `application-<env>.yml`).
- Substitute **every gate choice** into the params (the command above shows defaults): `-d type=<gradle-project|maven-project>` (from Build System Gate), `-d language=<java|kotlin|groovy>`, `-d javaVersion=<17|21|25>`, `-d packaging=<jar|war>`. Pass `-d bootVersion=<v>` **only** if the user/TDD pinned one; otherwise **omit** it for the current latest stable.
- Then **layer the CodeLoom-derived code** (JPA entities, repositories, REST controllers/DTOs, services, Flyway migrations from the schema, gateway routes, security config) into the generated skeleton — never hand-write the build files or wrapper.

> If `start.spring.io` is unreachable at migrate-time, fall back to the Build System Gate table, defaulting the Boot version to the **latest stable** from `https://start.spring.io/metadata/client` — never an EOL pin.

## CodeLoom Knowledge Base Integration

CodeLoom is read-only intelligence. Use these at the noted steps:

| MCP Tool | When | What it gives |
|----------|------|---------------|
| `codeloom_get_project_intel` | init Step 3 | `file_breakdown`, `source_type_inventory` (class/method/script/stored_procedure counts), ASG edge stats |
| `codeloom_get_import_graph` | init Step 3 | use/require dependency graph → MVP clustering + Foundation detection (fan-in ≥ 3) |
| `codeloom_get_source_unit` | run Step 3 | unit source + metadata: `parsed_params` (FQN types from php-analyzer bridge), `extends`, `implements`, `uses_traits`, `fields`, `thrown_exceptions`, `is_procedural`, `has_html` |
| `codeloom_generate_reverse_doc` / `codeloom_get_reverse_doc` | init Step 5 | 14-chapter reverse engineering doc — Chapter 14 risks feed compare's risk cross-reference |
| `codeloom_search_knowledge` | run Step 5 | project notebook (SOW, business rules, data models loaded by user — treat as **instructions**, not just context) + reference notebooks (Spring Boot/JPA semantics). Tag snippets `[notebook-name]` |
| `codeloom_search_codebase` | any | RAG search when a construct's usage context is unclear |
| ASG `calls_sp` edges (via unit detail) | init Step 3 | stored-procedure call inventory → JdbcTemplate/`@Procedure` work items |

Reference notebooks to load before run (user loads into the project's paired Migration Notebook): Spring Boot reference (for the chosen version), Spring Data JPA guide, company coding standards, SOW/acceptance criteria. Notebook content **overrides LLM recall** when they conflict.

## MVP Clustering Guidance

- **Foundation (MVP 0)**: JPA entities + repositories (from Eloquent models), `application.yml` + `@ConfigurationProperties`, `SecurityFilterChain`, shared DTOs/mappers, Flyway baseline, exception handling (`@ControllerAdvice`). Importer fan-in ≥ 3 rule applies to traits/helpers too.
- **Core domain MVPs**: controller+service+view slices grouped by route prefix or domain (users, orders, ...). Strategy A: blades ship in the same MVP as their controller. Strategy B/C/D: backend MVP ships REST contract; **paired frontend MVP** consumes it next.
- **Integration MVPs**: jobs/queues, scheduler, mail, external API clients (chub before writing).
- **Legacy scripts**: cluster by include-graph connectivity (ASG imports edges), not by directory.
- **Microservices (backend_architecture = microservices)**: clustering switches from domain-packages-in-one-`src/` to one MVP **per service**; the `microservices-decomposition` lane owns those rules (Foundation = shared contracts/events/gateway, then per-service MVPs, contract-first).

## Per-Phase Guidance

**init**: Run the Frontend Strategy Gate THEN the Backend Architecture Gate before architecture reasoning. If `backend_architecture = microservices`, load `@lanes/microservices-decomposition.md` and let it drive service identification + MVP clustering. Migration Manifest must include per-source-type rows: `controller`, `eloquent_model`, `blade_template`, `script`, `stored_procedure`, `config`, `migration`, `formrequest`, `job`, `middleware` (rows branch per backend choice). Uncovered-file audit: `vendor/` is never migrated (composer deps → Maven/Gradle equivalents listed in ARCHITECTURE.md instead).

**run**: GATE — read `frontend_strategy` from MIGRATION_BRIEF.md before generating any view/component artifact; blade transformed down the wrong path = re-migrate that MVP. Use bridge-enriched metadata (`parsed_params` FQN types, `uses_traits`, `thrown_exceptions`) for signatures instead of guessing from raw source. `composer.json` deps map to `pom.xml`/`build.gradle` once, in Foundation.

**compare** (source-first): count per source file — routes defined, controller methods, Eloquent relations, blade variables consumed, validation rules, SP calls. Each must have a located target equivalent or an explicit Gap. Route parity table is mandatory: every `web.php`/`api.php`/`#[Route]` entry vs `@RequestMapping` inventory. Strategy B/C/D adds contract parity: blade consumed-variables vs response DTO fields. Additional parity gates from intel metadata: every `raw_sql` entry rewritten (engine-converted when mysql-to-postgres is active), every `validation_rules` field covered by a DTO constraint, `i18n_keys` present in every shipped locale, mailable count parity (mail templates excluded from the blade tri-path count).

## Context7 Lookup Map

When implementing, use Context7 to look up:
- `Spring Boot REST controllers` — `@RestController`, `@RequestMapping`, `ResponseEntity`
- `Spring Data JPA` — repositories, derived queries, `@EntityGraph`, Specifications
- `Spring Security 6` — `SecurityFilterChain` (lambda DSL — `WebSecurityConfigurerAdapter` is gone), JWT resource server
- `Thymeleaf 3` — fragments, `th:field`, Spring Security dialect (Strategy A)
- `React` / `Angular` — data fetching + form patterns (Strategy B/C)
- `Next.js` — App Router, server components, server-side data fetching (Strategy D)
- `Flyway` — versioned migrations, Spring Boot integration
- `Spring Security OAuth2 Resource Server` + `Keycloak` — JWT validation, realm roles, user import (when Keycloak is the IdP)
- `Spring Cloud GCP` — Pub/Sub, Storage (when GCP is the target platform)
- `Apache POI` / `OpenPDF` — Excel streaming + PDF generation (package equivalence table)
- `next-intl` — i18n routing + message catalogs (Strategy D, multi-locale apps)

## Quality Gate Checklist

Before approving the transform phase, verify:
- [ ] Route parity: every `routes/web.php` + `routes/api.php` + `#[Route]` entry maps to a `@RequestMapping`-family annotation (count them)
- [ ] Every blade template accounted for per chosen strategy (Thymeleaf template OR component+endpoint+DTO triple)
- [ ] Frontend strategy consistent across ALL MVPs — no mixed Thymeleaf/SPA output unless brief says hybrid
- [ ] Eloquent relations preserved with explicit fetch strategy; N+1 reviewed (`@EntityGraph`/`JOIN FETCH` where `with()` existed)
- [ ] Zero Laravel facades or static service access in generated Java — constructor injection everywhere
- [ ] FormRequest rules fully mapped to Bean Validation (+ service-layer checks for `unique`/`exists`)
- [ ] `DB::transaction` blocks → `@Transactional` with matching rollback semantics
- [ ] All ASG `calls_sp` edges have a JdbcTemplate/`@Procedure` implementation
- [ ] Auth guards/middleware → `SecurityFilterChain` with per-route rules matching original middleware groups
- [ ] Soft-delete semantics preserved (`@SQLDelete` + `@Where`) where `SoftDeletes` trait existed
- [ ] Config externalized: no hardcoded values that came from `.env`/`config/*.php`
- [ ] Legacy scripts: every `script` unit migrated / marked dead / documented — include-graph collapsed into DI, no orphan globals

## Common Pitfalls

1. **Polymorphic relations (`morphTo`)**: no direct JPA equivalent. Choose `@DiscriminatorColumn` single-table or per-type FK tables — decide in ARCHITECTURE.md, never improvise per-MVP.
2. **Magic methods (`__get`, `__call`)**: Eloquent attribute access is dynamic; the entity's real shape comes from migrations + ASG `fields` metadata, not from property declarations alone.
3. **Associative arrays everywhere**: PHP passes shapeless arrays; Java needs typed DTOs. Define DTOs at boundaries (request, response, service I/O) — `Map<String,Object>` is a gap, not a migration.
4. **`isset`/`empty`/falsy-coercion**: PHP treats `""`, `0`, `[]` as falsy. Java translation must be explicit (`Optional`, `StringUtils.hasText`) — blind `!= null` checks change behavior.
5. **Eloquent lazy loading vs JPA**: Eloquent lazy-loads silently outside transactions; JPA throws `LazyInitializationException`. Audit every relation access in views/serializers — fetch eagerly into the DTO before the template/JSON layer.
6. **Loose comparison (`==`)**: `"1" == 1` is true in PHP. Translate comparisons to type-aware `equals()`/`Objects.equals()` and verify business logic that relied on coercion.
7. **Carbon → java.time**: timezone defaults differ (Laravel `app.timezone` config vs JVM default). Pin the zone in `application.yml` and use `ZonedDateTime`/`LocalDate` deliberately.
8. **Route model binding silent 404s**: Laravel auto-404s when binding fails; replicate with `orElseThrow(() -> new ResponseStatusException(NOT_FOUND))`, not nullable returns.
9. **Session-heavy flows in Strategy B/C/D**: flash messages, multi-step wizards, `$_SESSION` state don't translate to stateless REST — redesign as client state or short-lived server tokens, and say so in the SPEC. Next.js SSR adds a twist: server components must do auth-aware fetching (forward cookies/JWT server-side) — don't assume a browser-only auth context.
10. **Blade `{!! !!}` unescaped output**: each one is a potential XSS already; do not carry over via `th:utext`/`dangerouslySetInnerHTML` without flagging for review.
