# Lane Knowledge: PHP (Laravel) → Java (Spring Boot)

Framework-specific migration guidance for PHP applications — Laravel-first, with a dedicated section for legacy/procedural PHP (mixed HTML+PHP, include-based apps). CodeLoom is the knowledge source (AST/ASG/RAG via MCP); all transforms happen in Claude's context against the local codebase.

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

## Core Transform Table — Routing & Controllers

| Laravel Concept | Spring Boot Equivalent | Notes |
|----------------|------------------------|-------|
| `routes/web.php` `Route::get('/x', [C::class,'m'])` | `@GetMapping("/x")` on controller method | Strategy A: `@Controller` returning view name; B/C/D: `@RestController` |
| `routes/api.php` entries | `@RestController` + `@RequestMapping("/api/...")` | Preserve the `/api` prefix unless brief says otherwise |
| `#[Route('/x')]` PHP 8 attribute | `@RequestMapping("/x")` | Attribute args map 1:1 (path, methods) |
| Route groups (`prefix`, `middleware`) | Class-level `@RequestMapping` + interceptor/Security config | Group middleware → see Middleware table |
| Route model binding `fn (User $user)` | `@PathVariable Long id` + explicit service lookup | **Never** assume auto-fetch; add `findById().orElseThrow()` |
| Controller (resource) | One `@RestController`, 7 verb methods | index→GET list, show→GET /{id}, store→POST, update→PUT/PATCH, destroy→DELETE |
| FormRequest (`rules()`, `authorize()`) | DTO + Bean Validation + `@Valid` + BindingResult; `authorize()` → `@PreAuthorize` | See Validation Rules Map |
| `request()->input('k')` / `$request->k` | `@RequestParam` / `@RequestBody` DTO field | Type it — no mixed bags |
| `response()->json($x, 201)` | `ResponseEntity.status(201).body(dto)` | |
| Redirects `redirect()->route('x')` | `"redirect:/x"` (A) or 3xx ResponseEntity (B/C/D) | |
| `abort(404)` | `throw new ResponseStatusException(NOT_FOUND)` | Or domain exception + `@ControllerAdvice` |

```php
// routes/web.php
Route::post('/users', [UserController::class, 'store'])->middleware('auth');
```
```java
@RestController
@RequestMapping("/users")
public class UserController {
    private final UserService userService;
    public UserController(UserService userService) { this.userService = userService; }

    @PostMapping
    public ResponseEntity<UserResponse> store(@Valid @RequestBody CreateUserRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(userService.create(request));
    }
}
// 'auth' middleware → SecurityFilterChain: .requestMatchers(POST, "/users").authenticated()
```

## Core Transform Table — Eloquent → Spring Data JPA

| Eloquent Concept | JPA Equivalent | Notes |
|------------------|----------------|-------|
| `class User extends Model` | `@Entity @Table(name="users")` | Table name: Laravel pluralizes by convention — make it explicit |
| `$fillable` / `$guarded` | Explicit DTO→entity mapping in service | JPA has no mass-assignment; this is a **feature**, map field-by-field |
| `$casts = ['active' => 'boolean']` | Typed fields / `@Convert` / `@Enumerated(EnumType.STRING)` | ASG `fields` metadata gives declared property types |
| `$hidden` / `$appends` | Response DTO shaping (never expose entities) | |
| `hasMany(Order::class)` | `@OneToMany(mappedBy="user")` | Default LAZY both sides; see Pitfall 5 |
| `belongsTo(User::class)` | `@ManyToOne @JoinColumn(name="user_id")` | |
| `belongsToMany(Role::class)` | `@ManyToMany @JoinTable(...)` | Pivot extra columns → dedicated join entity |
| `morphTo()` / `morphMany()` | **No direct equivalent** — see Pitfall 1 | Single-table `@DiscriminatorColumn` or separate FK tables |
| Query scopes `scopeActive($q)` | Repository method `findByActiveTrue()` or `Specification` | |
| Accessors/mutators (`getXAttribute`) | Getters / `@Convert` / service-layer mapping | |
| `SoftDeletes` trait | `@SQLDelete(sql="UPDATE ... SET deleted_at=now() ...")` + `@Where(clause="deleted_at IS NULL")` | Verify cascade semantics match |
| `created_at`/`updated_at` | `@CreatedDate`/`@LastModifiedDate` + `@EnableJpaAuditing` | |
| `Model::all()` / `find()` / `where()` | `JpaRepository<T, ID>` methods / derived queries | |
| `DB::transaction(fn() => ...)` | `@Transactional` service method | `rollbackFor = Exception.class` when SP semantics demand |
| Eager loading `with('orders')` | `@EntityGraph(attributePaths={"orders"})` or `JOIN FETCH` | Mandatory N+1 review — see Quality Gates |
| Pagination `paginate(15)` | `Page<T>` + `Pageable` | |

## Core Transform Table — Middleware, DI & Application Services

| Laravel Concept | Spring Boot Equivalent | Notes |
|----------------|------------------------|-------|
| Middleware (`handle($req, $next)`) | `HandlerInterceptor` or `OncePerRequestFilter` | Order matters — preserve `$middleware` array order in interceptor registration |
| `auth` / guards / Sanctum / Passport | Spring Security 6 `SecurityFilterChain` | Session guard → form login (A) or stateless JWT (B/C/D) |
| Service container bindings (`bind`, `singleton`) | `@Bean` in `@Configuration` / `@Service` | Constructor injection only — no field `@Autowired` |
| Service providers (`register`, `boot`) | `@Configuration` classes | `boot()` side effects → `@PostConstruct` or `ApplicationRunner` |
| Facades (`Cache::`, `Log::`, `DB::`) | Injected beans (`CacheManager`, `Logger`, repository) | **Zero facades may survive** — static access is the #1 smell |
| Jobs + queues (`dispatch()`) | `@Async` method / Spring `ApplicationEventPublisher` / message broker | Match original delivery guarantees; queued-with-retry → broker, fire-and-forget → `@Async` |
| Scheduler (`Kernel::schedule`) | `@Scheduled(cron="...")` | Convert Laravel fluent schedule to cron expressions |
| Events + listeners | `ApplicationEvent` + `@EventListener` | `ShouldQueue` listeners → `@Async @EventListener` |
| Mail / notifications | `JavaMailSender` / dedicated service | chub: lookup current API before writing |
| `Cache::remember(k, ttl, fn)` | `@Cacheable(cacheNames="k")` | TTL via cache manager config |
| Traits (behavior mixins) | Composition: extract `@Component` collaborator or default interface methods | Bridge metadata `uses_traits` lists them per class |

## Configuration & Environment

| Laravel | Spring Boot |
|---------|-------------|
| `config/*.php` returning arrays | `application.yml` sections + `@ConfigurationProperties(prefix="...")` records |
| `.env` + `env('KEY')` | `application.yml` placeholders `${KEY}` + environment variables |
| `config('app.name')` | Injected `@ConfigurationProperties` bean (never `@Value` scattered) |
| Per-env files (`.env.production`) | Spring profiles (`application-prod.yml`) |

## Validation Rules Map (FormRequest → Bean Validation)

| Laravel rule | Jakarta annotation |
|--------------|--------------------|
| `required` | `@NotNull` / `@NotBlank` (strings) |
| `email` | `@Email` |
| `max:255` / `min:3` | `@Size(max=255)` / `@Size(min=3)` |
| `integer` / `numeric` | typed field + `@Digits` if needed |
| `in:a,b` | enum-typed field or custom `@Pattern` |
| `unique:users,email` | Service-layer check or custom validator (DB-dependent — NOT an annotation) |
| `exists:users,id` | Service-layer `findById().orElseThrow()` |
| `confirmed` | Cross-field custom validator on DTO |
| `nullable` | No `@NotNull`; use `Optional`-friendly handling |
| `date` / `after:today` | `LocalDate` typed + `@Future` |

Custom rules / `withValidator` closures → `ConstraintValidator` implementations.

## Blade Strategy Paths

**Strategy A — Thymeleaf** (coupled parity):

| Blade | Thymeleaf |
|-------|-----------|
| `@extends('layout')` + `@section` | Layout fragments: `th:replace="~{layout :: body}"` |
| `@include('partials.x')` | `th:replace="~{partials/x}"` |
| `{{ $var }}` | `th:text="${var}"` (escaped, same as blade) |
| `{!! $html !!}` | `th:utext` — flag each one for XSS review |
| `@foreach ($users as $u)` | `th:each="u : ${users}"` |
| `@if` / `@unless` / `@empty` | `th:if` / `th:unless` |
| `@csrf` | Spring Security auto-injects `_csrf` hidden input with `th:action` |
| `@auth` / `@can` | `sec:authorize="isAuthenticated()"` / `hasAuthority(...)` |
| `old('field')` + `@error` | `th:field` + `th:errors` with `BindingResult` model |

**Strategy B/C/D — REST + SPA/SSR** (per blade template, produce three artifacts):
1. **REST endpoint**: the controller method that previously rendered the blade now returns the view-model as JSON (`@RestController`)
2. **DTO contract**: the blade's consumed variables become the response DTO — enumerate every `{{ }}` / `@foreach` source variable; that list IS the contract
3. **Component skeleton**: React/Angular/Next.js component fetching the endpoint; blade conditionals → component conditional rendering; forms → controlled components POSTing JSON (CSRF → token header or cookie-to-header)

**Next.js specifics (Strategy D)**:
- Blade page → `app/` route rendered by a **server component** fetching the REST endpoint — SSR parity with Blade's server rendering
- `@extends`/`@section` layout chains → Next.js nested layouts
- Forms → server actions or client components POSTing JSON; `@csrf` → token header/cookie pattern
- i18n-heavy apps (large `lang/` trees) → next-intl / i18n routing as the language-pack mapping target

Frontend MVPs (React/Angular/Next.js per choice) consume contracts only after the backend MVP exposing them compiles — REST contract first, always.

## jQuery → SPA/SSR Modernization (Strategy B/C/D)

Legacy Laravel apps carry substantial behavior in jQuery (external `.js` + blade
inline `<script>`). CodeLoom inventories this layer — use it, don't re-read by hand:

**CodeLoom intel available**:
- JS files produce `script` units (jQuery-style files with zero named declarations
  are still ingested); metadata carries `ajax_calls`, `jquery_plugins`, `event_bindings`
- Blade units carry the same keys for inline scripts — `{{ url('x') }}` /
  `{{ route('name') }}` helper references are captured as endpoint refs (the
  legacy bridge pattern: blade injects URLs into JS globals)
- ASG `calls {via: "ajax"}` edges link JS/blade units → controller methods —
  **this is the page's API contract**; cross-check against the route parity gate

| jQuery pattern | Spring + SPA/SSR equivalent |
|----------------|------------------------------|
| `$.ajax/$.get/$.post` | Typed API client call (fetch/axios wrapper) to the migrated REST endpoint |
| DataTables `serverSide: true` + `ajax:` | Table component (TanStack Table / Angular Material / Next.js server component) + paginated `Page<T>` endpoint |
| jQuery Validate rules | react-hook-form/Formik + schema, or Angular reactive forms — **mirror the backend Bean Validation DTO**, one source of truth |
| `select2` / `autocomplete` | react-select / MUI Autocomplete / Angular Material autocomplete; Google Places → official JS SDK loader |
| `datepicker` / `datetimepicker` | Native `<input type=date>` or date-picker component; Carbon formats → ISO |
| `.modal()` | Component-state-driven dialog (no DOM imperative calls) |
| `$(document).ready(...)` | `useEffect`/`ngOnInit`/server-component fetch |
| `.on('click', sel, fn)` delegation | Component event handlers; delegation lists → per-row handlers |
| `$('#x').val()/.html()` DOM reads/writes | Component state — NEVER port direct DOM mutation |
| CSRF meta-tag header | Token header/cookie pattern of the chosen stack |

**Pitfalls**:
1. Global state on `window`/jQuery objects → lift into component/page state or a store; hidden cross-file globals (blade defines, JS consumes) are the #1 breakage source — the captured endpoint refs expose them
2. Inline `onclick=` handlers in blades don't appear in `.js` files — check blade `event_bindings` too
3. jQuery animations/show-hide chains → CSS transitions/conditional rendering, not ported timers
4. `ajax_calls` with `method: null` came from URL helpers — the HTTP verb lives in the route entry (`route_path` on the edge), trust that
5. Multi-row inline editing (DataTables editor patterns) → explicit edit-state per row in the component; don't simulate the plugin

## Auth: Laravel Guards → Keycloak + Spring Security

When the target IdP is Keycloak (OIDC), the backend becomes an **OAuth2 Resource Server** — Laravel's session auth does not port, it gets replaced:

| Laravel | Keycloak + Spring |
|---------|-------------------|
| `Auth::routes()` (login/register/reset controllers) | Keycloak realm flows — these controllers are NOT migrated as endpoints; mark `auth_scaffolding -> Keycloak` in the manifest |
| `middleware('auth')` | `.anyRequest().authenticated()` / route rules on `SecurityFilterChain` + `oauth2ResourceServer(jwt)` |
| Custom `RoleMiddleware` / role column checks | Realm/client roles → `@PreAuthorize("hasRole('...')")`; map the roles table → realm roles at import |
| `Auth::user()` / `$request->user()` | `@AuthenticationPrincipal Jwt` / SecurityContext claims |
| `users` table (bcrypt passwords) | **Keycloak user import — Laravel uses bcrypt and Keycloak supports imported bcrypt credentials: migrate hashes via Admin REST / partialImport JSON and users keep their passwords (NO forced reset)** |
| Password reset / email verification flows | Keycloak built-in flows (SMTP config in realm) |
| Session state / remember-me | Stateless JWT; SPA/SSR side uses oidc client (NextAuth/oidc-client-ts with Keycloak issuer) |
| CSRF (`@csrf`, VerifyCsrfToken) | Disabled for stateless JWT APIs; SSR form posts use the framework's token pattern |

Gate: every route's middleware list (from `routes` metadata) maps to an explicit SecurityFilterChain rule — no route silently loses protection. Local dev: Keycloak via docker compose + realm-export.json checked in.

## Cloud Services (GCP target)

Source Laravel apps are typically synchronous + S3; a GCP target adds redesign decisions — record them in ARCHITECTURE.md, don't improvise per-MVP:

| Concern | Guidance |
|---------|----------|
| `Storage::disk('s3')` / flysystem | Spring Cloud GCP Storage (GCS) or S3 SDK per brief; pre-signed URL flows map to signed URLs — inventory `Storage::` call sites during transform |
| Queues/events absent in source | Pub/Sub boundaries are NEW architecture (⚠️ User choice in manifest), not parity — propose only where the TDD names them |
| Bulk/long-running controllers (e.g., 5K-LOC certificate/result generators) | Extract the pipeline into a worker module — Cloud Run job / Spring Batch; the web endpoint enqueues + reports status; never port a 10-minute request handler as-is |
| Local file writes (`storage/`, `public/`) | Object storage; filesystem paths in code are a smell — flag each |
| Scheduler (none in source) → Cloud Scheduler | Only if TDD adds scheduled jobs |

## PHP Package → Java/Spring Equivalents (composer.json driven)

| composer package | Java/Spring equivalent | Notes |
|------------------|------------------------|-------|
| `tcpdf` / `elibyy/tcpdf-laravel` / `setasign/fpdi` | OpenPDF / Apache PDFBox / iText (license check) | **Certificate generation = pixel-parity risk**: template coordinates don't port 1:1 — add a visual-diff gate on sample certificates |
| `maatwebsite/excel` / `phpoffice/phpspreadsheet` | Apache POI (`SXSSFWorkbook` streaming) | Bulk uploads/exports: streaming mandatory per the 10K+ rows quality standard |
| `captcha-com/laravel-captcha` | reCAPTCHA/hCaptcha (SPA widget + server-side verify) | Old image-captcha libs don't port; this is a swap |
| `guzzlehttp/guzzle` | `RestClient` (Spring 6.1+) / `WebClient` | chub the current API before writing |
| `league/flysystem-aws-s3-v3` | S3 SDK / Spring Cloud GCP Storage | See Cloud Services |
| `laravel/ui` | nothing — auth scaffolding replaced by Keycloak | |
| `fruitcake/laravel-cors` | `CorsConfigurationSource` bean | Origins from config, not code |
| `doctrine/dbal` | Spring Data JPA / JdbcTemplate | Was used for schema ops — Flyway owns schema now |

## Mail Templates (frontend strategy does NOT apply)

Mailables and their blade templates stay **server-rendered** regardless of the chosen frontend strategy — never convert mail blades to SPA components:

- `app/Mail/*` Mailables → `JavaMailSender` (or provider SDK per brief) + a `MailService`
- `resources/views/mails/*.blade.php` → Thymeleaf/FreeMarker **email** templates (subject + HTML body); blade `{{ }}` vars become template model attributes — the consumed_vars list is still the contract
- Mark mail blades in the Migration Manifest as `mail_template -> thymeleaf email template ✅` — EXCLUDE them from the blade tri-path counting
- Inline styles/table layouts in mail HTML are intentional (email client compat) — port as-is, don't "modernize"
- Gate: mailable count parity (every Mailable has a service method + template + trigger call site)

## Localization (i18n)

Multi-language apps (`resources/lang/{locale}/*.php` + `Localization` middleware):

- Lang PHP arrays → backend: `messages_{locale}.properties` (MessageSource); SPA/SSR: JSON catalogs (next-intl / react-i18next / Angular i18n per strategy)
- CodeLoom `i18n_keys` metadata (from `__()`/`trans()`/`@lang` across controllers + blades) is the **key-parity gate**: every referenced key exists in every shipped locale; report missing-per-locale
- Laravel pluralization (`'apples' => 'apple|apples'`) → ICU plural syntax — not 1:1, convert deliberately
- Locale resolution middleware → `LocaleResolver` + interceptor (backend) / i18n routing (Next.js)
- Validation messages localize through the framework — wire MessageSource into Bean Validation

## Inline Validation (no FormRequests)

Legacy apps validate inline (`$request->validate([...])`, `Validator::make`). CodeLoom captures these as `validation_rules` metadata per method — use it as the DTO ground truth: each method's rules map to its request record's Bean Validation annotations (see Validation Rules Map). Gate: every method with `validation_rules` metadata has a DTO whose constraints cover every field rule (count them).

## Raw SQL & Stored Procedures

CodeLoom captures every `DB::raw/select/statement` + `->whereRaw/selectRaw/...` literal as `raw_sql` metadata (with `mysql_functions` / `has_backticks` flags) — that list IS the conversion checklist; when the DB engine also changes, the mysql-to-postgres lane's function map applies to each entry.

| PHP pattern | Spring equivalent |
|-------------|-------------------|
| `DB::select('select ...')` | Repository `@Query` (JPQL if entity-shaped, native if not) |
| `$pdo->prepare("CALL usp_x(?)")` / `mysqli_query("CALL ...")` | `JdbcTemplate`/`SimpleJdbcCall` or `@Procedure` | 
| Inline mysqli/PDO in pages (legacy) | Extract to `@Repository` class first, then map |

Inventory comes from ASG `calls_sp` edges — every edge must appear in the work plan. If stored procedures are themselves being migrated, activate the `storedproc.md` lane alongside this one.

## Database Migrations → Flyway

- `database/migrations/*.php` (Schema builder) → `V{n}__description.sql` Flyway scripts
- Order by Laravel migration timestamp prefix → Flyway version sequence
- `database/seeders/` → `data.sql` / Flyway repeatable migrations (test data per brief)
- Foundation MVP runs the app (`bootRun`) to validate Flyway + Hibernate `ddl-auto=validate` agree

## Legacy / Procedural PHP (non-Laravel)

CodeLoom marks these as `script` units (`metadata.is_procedural: true`, `has_html: true|false`). Treat each script as a use case, not a file copy.

| Legacy pattern | Spring equivalent |
|----------------|-------------------|
| Mixed HTML+PHP page (`has_html`) | Strategy A: `@Controller` + Thymeleaf template; B/C/D: REST endpoint + SPA/SSR page |
| `include`/`require` composition | Constructor-injected collaborators — the include graph (ASG `imports` edges) IS the dependency graph |
| Global functions in included files | Utility `@Component`/`@Service` beans grouped by domain |
| `$_GET['x']` / `$_POST['x']` | `@RequestParam` / `@ModelAttribute` DTO |
| `$_SESSION` | `@SessionAttributes` (A) / stateless token claims (B/C/D) |
| `$_FILES` | `MultipartFile` parameter |
| `header('Location: x.php')` | `redirect:` or ResponseEntity 3xx |
| Inline `mysqli_*`/`new PDO` per page | One shared `DataSource` + repositories — collapse duplicated connection code into Foundation |
| `echo`-built HTML strings | Template/component per chosen strategy — never string-concatenate HTML in Java |
| `die()`/`exit()` mid-page | Exceptions + `@ControllerAdvice` handlers |

Page-to-endpoint naming: `report.php` → `ReportController` (`/report`). Querystring dispatch (`page.php?action=edit`) → separate handler methods per action value.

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
