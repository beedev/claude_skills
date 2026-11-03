# PHP → Spring Boot — transform tables

Loaded by the php-to-springboot lane at `/migrate run` Step 4. Moved here verbatim from the lane file on 2026-11-03.

## Contents
1. Core Transform Table — Routing & Controllers
2. Core Transform Table — Eloquent → Spring Data JPA
3. Core Transform Table — Middleware, DI & Application Services
4. Configuration & Environment
5. Validation Rules Map (FormRequest → Bean Validation)
6. Blade Strategy Paths
7. jQuery → SPA/SSR Modernization (Strategy B/C/D)
8. Auth: Laravel Guards → Keycloak + Spring Security
9. Cloud Services (GCP target)
10. PHP Package → Java/Spring Equivalents (composer.json driven)
11. Mail Templates (frontend strategy does NOT apply)
12. Localization (i18n)
13. Inline Validation (no FormRequests)
14. Raw SQL & Stored Procedures
15. Database Migrations → Flyway
16. Legacy / Procedural PHP (non-Laravel)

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
