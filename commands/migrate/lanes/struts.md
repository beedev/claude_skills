# Lane Knowledge: Apache Struts → Java (Spring Boot)

## Contents
1. Detection Triggers
2. Frontend Strategy Gate (init Step 2 — MANDATORY before architecture)
3. Backend Architecture Gate (init Step 2 — MANDATORY, after the Frontend Strategy Gate)
4. Build System Gate (init Step 2 — MANDATORY, after the Backend Architecture Gate)
5. Target Platform Gate (Spring Boot setup — generated via Spring Initializr)
6. CodeLoom Knowledge Base Integration
7. Core Transform Table — Actions & Controllers
8. Core Transform Table — ActionForm → DTO + Bean Validation
9. Core Transform Table — Services, DI, Interceptors
10. JSP → View Strategy Paths
11. jQuery / AJAX in JSP → SPA modernization (Strategy B/C/D)
12. Auth: Struts Security → Spring Security (+ Keycloak)
13. Localization (i18n)
14. Tiles → Layouts
15. Raw SQL & Stored Procedures (DAO layer)
16. Database Migrations → Flyway
17. MVP Clustering Guidance
18. Per-Phase Guidance
19. Context7 Lookup Map
20. Quality Gate Checklist
21. Common Pitfalls

## Detection Triggers

- `codeloom_get_project_intel` → `detected_lanes` contains `struts_to_springboot` (registry-detected from struts config), OR `file_breakdown`/`source_type_inventory` shows Struts unit types
- Config markers: `struts-config.xml` (Struts 1), `struts.xml` (Struts 2), `validation.xml` / `validator-rules.xml`, `tiles-defs.xml` / `tiles.xml`, `web.xml` with the Struts `ActionServlet` / `org.apache.struts2.dispatcher.filter.StrutsPrepareAndExecuteFilter`
- View markers: JSP (`.jsp`/`.jspx`/`.jspf`/`.tag`) with Struts taglibs (`html:`/`bean:`/`logic:`/`s:`) **or JSTL** (`c:forEach`/`c:if`); **FreeMarker** (`.ftl` — Struts 2's default templating, `<@s.form>`/`<#list>`) and **Velocity** (`.vm`, `#foreach`/`#if`) — all three parse to `jsp_page` units carrying a `template_lang` tag + normalized `view_has_form|iteration|conditionals|links|errors` flags, so the strategy paths + deterministic component generation below apply uniformly regardless of view engine
- Unit markers: `struts_action`, `struts2_action`, `struts_form_bean`, `struts_validation_rule`, `struts_tile_def`, `jsp_page` (with `struts_tags`/`struts2_tags`/`view_has_*` metadata; `template_lang` = jsp|freemarker|velocity)
- Java markers: classes extending `Action`, `DispatchAction`, `MappingDispatchAction`, `LookupDispatchAction` (Struts 1) or `ActionSupport` / implementing `com.opensymphony.xwork2.Action` (Struts 2); `ActionForm` subclasses. **Struts 2 Convention plugin** (`@Namespace`/`@Action`/`@Result` annotations, no `struts.xml`) is detected on the Java class → `struts_actions`/`struts_results`/`namespace` metadata.
- Persistence markers: Hibernate `.hbm.xml` (`hibernate-mapping`) → `orm_entity`/`orm_query` units; MyBatis/iBATIS mapper (`mapper`/`sqlMap`) → `sql_mapper_statement` units (with table lineage). Inline SQL/HQL in Java DAOs (`JdbcTemplate`, `createQuery`, `@Query`) → `raw_sql`/`hql` metadata on Java units.
- Config-completeness: `struts.properties` constants (DMI/devMode) surfaced; `<package extends>` inheritance recorded per action; SiteMesh `decorators.xml` → `sitemesh_decorator`; custom `.tld` → `jsp_taglib`; `validator-rules.xml` globals → `struts_validator_def`.
- Migration brief mentions "spring", "spring boot", "java"

Confidence: Struts config detected + target mentions Spring → load this lane. Struts 1 vs 2 is auto-distinguished from the config schema (`struts_action` vs `struts2_action`).

## Frontend Strategy Gate (init Step 2 — MANDATORY before architecture)

Struts apps are view-coupled (JSP + taglibs + Tiles). The target frontend architecture is a **user decision**, not an LLM inference.

**Coupling detection** (from CodeLoom intel):
```
jsp_count   = count of jsp_page units
tiles_count = count of struts_tile_def units
api_only    = jsp_count == 0 (pure action→JSON services, rare for Struts)
```

| Detection result | Action |
|------------------|--------|
| `api_only` | **Skip the question.** Target = Spring Boot REST APIs only. Record `frontend_strategy: none (API-only)` in MIGRATION_BRIEF.md |
| `jsp_count > 0` | **Ask the user** (AskUserQuestion, below) |

**The question** (present during the migration brief):

> This Struts app serves coupled frontend+backend (N JSP pages / M Tiles definitions). How should the Spring Boot target be structured?
>
> - **(A) Spring MVC + Thymeleaf** — keep frontend/backend coupled; JSPs become Thymeleaf templates, Tiles become the Thymeleaf Layout Dialect; fastest parity, same deployment shape
> - **(B) Spring Boot REST + React SPA** — decouple; JSPs become React components calling new REST endpoints; modernization, larger scope
> - **(C) Spring Boot REST + Angular SPA** — decouple; JSPs become Angular standalone components + `HttpClient` services; same trade-offs as (B)
> - **(D) Spring Boot REST + Next.js SSR** — decouple; JSPs become Next.js pages/components; SSR retained, so UX/SEO parity with server-rendered JSP is the closest of the decoupled paths

If project documentation (TDD/architecture brief) names a frontend framework, mark that option **(Recommended)** — docs override default ordering.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `frontend_strategy: thymeleaf | react | angular | nextjs | none`
- Mirror into `target_stack.view_layer` using the lane's vocabulary: `thymeleaf | react | angular | nextjs | rest` (**`none` → `rest`**). The CodeLoom Struts lane reads `target_stack.view_layer` to pick the deterministic view generator (React `.tsx`, Angular standalone components, or the server-side/Thymeleaf path) — a wrong value ships the wrong frontend.
- `ARCHITECTURE.md` Migration Manifest rows:

| Source Type | Strategy A (Thymeleaf) | Strategy B/C/D (SPA/SSR) |
|-------------|------------------------|--------------------------|
| `jsp_page` | Thymeleaf template ✅ Auto | SPA component + REST endpoint + DTO contract 🔍 Review |
| `struts_tile_def` | Thymeleaf Layout fragment ✅ | SPA layout component 🔍 Review |
| `struts_action` / `struts2_action` | `@Controller` (view-returning) ✅ | `@RestController` ✅ |

- MVP clustering impact: Strategy B/C/D adds **REST contract first** (DTOs + endpoints in backend MVPs), then **separate frontend MVPs** per feature area.

## Backend Architecture Gate (init Step 2 — MANDATORY, after the Frontend Strategy Gate)

The backend can land as a single Spring Boot app or as multiple services. A **user decision** — not inferred. **Default = Monolith**; Microservices is an additive opt-in that loads the `microservices-decomposition` lane.

**The question** (right after the frontend choice):

> How should the Spring Boot backend be structured?
>
> - **(A) Monolithic Spring Boot** — one deployable, domain-organized packages in a single `src/`, one schema; fastest parity, simplest ops. *(default if unanswered)*
> - **(B) Microservices** — per-service modules + databases, REST + async boundaries, API gateway; independent scaling, larger scope. Loads the `microservices-decomposition` lane.

If project docs name services or mandate microservices, mark **(B) (Recommended)**.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `backend_architecture: monolith | microservices`
- `ARCHITECTURE.md` Migration Manifest rows branch on the choice:

| Source Type | Monolith (A) | Microservices (B) |
|-------------|--------------|-------------------|
| `struts_action` → controller | single `...web` package ✅ Auto | per-service `...<service>.web` 🔍 Review |
| Action's Service/DAO layer | shared `...service` / `...repo` ✅ Auto | owned by one service; cross-service refs → IDs + REST/event 🔍 Review |
| `struts_form_bean` → DTO | shared `...dto` ✅ Auto | owned by the consuming service 🔍 Review |
| MessageResources / Tiles | shared config/view layer ✅ | per-service or shared UI shell 🔍 Review |

> **Monolith chosen → ignore everything microservices-specific; behave exactly as before.** The gate only ADDS the (B) branch.

## Build System Gate (init Step 2 — MANDATORY, after the Backend Architecture Gate)

Spring Boot builds with **Maven** or **Gradle**. A **user decision**. **Default = Gradle**; Maven is the explicit override.

**Detection** (CodeLoom intel + docs):
```
pom.xml ingested (xml_dependency units, struts/spring groupIds) → Maven signal
build.gradle / settings.gradle ingested                        → Gradle signal
TDD / brief names a build tool                                  → mark it (Recommended)
none                                                           → default Gradle
```

**The question** (right after the backend choice):

> Which build system should the Spring Boot target use?
>
> - **(A) Gradle** — `build.gradle` (+ `settings.gradle` for multi-module); Spring Boot Gradle plugin; faster incremental builds. *(default if unanswered)*
> - **(B) Maven** — `pom.xml`; multi-module via parent `<modules>`; `spring-boot-maven-plugin`; declarative, widely supported.

If docs name a build tool, mark that option **(Recommended)**.

**Record the choice**:
- `MIGRATION_BRIEF.md` → `build_system: gradle | maven`
- `target_stack` (init Step 7) → `"build_system": "gradle"`

It drives **Foundation MVP (MVP 0)** build-file generation and the run-phase compile gate:

| Component | Gradle (default) | Maven |
|-----------|------------------|-------|
| Dependency file | `build.gradle` / `build.gradle.kts` | `pom.xml` |
| Multi-module (microservices) | root `settings.gradle` `include`, per-service `build.gradle` | parent `pom.xml` `<modules>` + child poms |
| Spring Boot plugin | `id 'org.springframework.boot'` | `spring-boot-maven-plugin` |
| Compile gate | `./gradlew compileJava` | `mvn compile -q` |
| Run (Foundation) | `./gradlew bootRun` | `mvn spring-boot:run` |
| Struts `pom.xml` deps | map once in Foundation `build.gradle` | map once in Foundation `pom.xml` |
| Wrapper | `gradlew` + `gradle/wrapper/*` (pinned) | `mvnw` + `.mvn/wrapper/` (optional) |

> **Gradle wrapper is mandatory output.** The Spring Initializr skeleton (see the Target Platform Gate) ships the wrapper pinned to a Gradle version matching the chosen Boot release, so the project builds with **only a JDK**. Every compile/run uses `./gradlew …`, never a system `gradle`.

> **run: GATE** — read `build_system` from `MIGRATION_BRIEF.md` before generating any build file or running the compile gate. Wrong build file = re-do the Foundation MVP.

> **Deterministic foundation fallback + real compile gate.** When the pipeline runs the CodeLoom lane directly (no Spring Initializr call), the lane emits a complete buildable foundation itself — `pom.xml`/`build.gradle` (packaging, JDK, and deps from `target_stack`: web, data-jpa + JDBC driver, security, springdoc, actuator, WebLogic WAR, test), `Application.java` (a `SpringBootServletInitializer` for WAR), **dev/prod profiles** (`application-dev.yml` = in-memory H2 so it boots with no external DB; `application-prod.yml` = the real engine), `GlobalExceptionHandler` (`@RestControllerAdvice`), `CorsConfig`, `MessageConfig` + `messages.properties` (i18n), `README.md`, `docker-compose.yml` (Oracle XE), the Angular workspace, and a **test safety net** (`@SpringBootTest` context-load, `@DataJpaTest` per entity, `@WebMvcTest` per controller). The `compile_check` gate is real: it structurally validates every generated file (package present, braces balanced, legal identifiers, no `<%` residue) and — with `CODELOOM_GATE_MVN=1` — runs an actual `mvn`/`gradle compile`. The full CEFA app's generated project (272 Java files: entities, PL/SQL bindings, controllers, services, configs) compiles clean (`BUILD SUCCESS`).

## Target Platform Gate (Spring Boot setup — generated via Spring Initializr)

Spring Boot version, JDK, packaging, and config format **go stale if pinned** — never hardcode them. The Foundation (and each microservice) is **scaffolded by calling the Spring Initializr API** (`start.spring.io`), which always emits a current, internally-consistent skeleton. The lane only collects the knobs + dependency list, then layers the CodeLoom-derived code into that skeleton.

**The knobs** (ask during the migration brief; modern defaults; user overrides any):

| Knob | Default | Options | Initializr param |
|------|---------|---------|------------------|
| Spring Boot version | **current latest stable** (never an EOL pin) | any offered | `bootVersion` (**omit ⇒ latest**) |
| Language | **Java** | java / kotlin / groovy | `language` |
| JDK | **21 (LTS)** | 17 / 21 / 25 (≥ the Boot baseline) | `javaVersion` |
| Packaging | **jar** | jar / war | `packaging` |
| Build system | from Build System Gate (**gradle**) | gradle / maven | `type=gradle-project\|maven-project` |
| Base package | **com.app** | any valid pkg (e.g. `com.rbi.cefa`) | `packageName` |
| Configuration | **YAML** | yaml / properties | *post-process (no Initializr param)* |

**Record** in `MIGRATION_BRIEF.md`: `spring_boot_version` (or `latest`), `language`, `jdk`, `packaging`, `package`, `config_format` — and mirror into `target_stack`. The CodeLoom lane reads `target_stack.package` (aliases: `base_package`, `group`) and rebases the generated project onto it — paths, `package` declarations, imports, and the pom/build groupId; unset ⇒ `com.app`.

**Scaffold command** (Foundation; per-service for microservices):
```
curl -fG https://start.spring.io/starter.zip \
  -d type=gradle-project -d language=java -d javaVersion=21 -d packaging=jar \
  -d groupId=<group> -d artifactId=<service> -d name=<service> -d packageName=<base.pkg> \
  -d dependencies=web,data-jpa,validation,security,thymeleaf,flyway,postgresql \
  -o <service>.zip          # omit bootVersion ⇒ current latest stable
```
- Drop `thymeleaf` from `dependencies` for SPA strategies (B/C/D); add `oauth2-resource-server` when the target IdP is Keycloak/OIDC.
- **Microservices deps** by role: gateway → `cloud-gateway`; discovery → `cloud-eureka-server`/`cloud-eureka`; config → `cloud-config-server`/`cloud-config-client`; messaging → `cloud-stream`. Initializr resolves the Spring Cloud train for the chosen Boot version.
- `config_format = yaml` (default): rename the shipped `application.properties` → `application.yml` (+ per-profile files).
- Substitute **every gate choice** into the params; pass `-d bootVersion=<v>` **only** if the user/TDD pinned one.
- Then **layer the CodeLoom-derived code** (controllers/DTOs, JPA entities/repositories, services, Flyway migrations, security config, Thymeleaf templates or SPA scaffolding) into the generated skeleton — never hand-write build files or wrapper.

> If `start.spring.io` is unreachable, default the Boot version to the **latest stable** from `https://start.spring.io/metadata/client` — never an EOL pin.

## CodeLoom Knowledge Base Integration

CodeLoom is read-only intelligence. Use these at the noted steps:

| MCP Tool | When | What it gives |
|----------|------|---------------|
| `codeloom_get_project_intel` | init Step 3 | `file_breakdown`, `source_type_inventory` (struts_action / struts2_action / struts_form_bean / jsp_page / struts_validation_rule counts), ASG edge stats |
| `codeloom_get_import_graph` | init Step 3 | Java import graph → MVP clustering + Foundation detection (fan-in ≥ 3) |
| `codeloom_get_source_unit` | run Step 3 | unit source + metadata (see the Struts intel keys below) |
| `codeloom_generate_reverse_doc` / `codeloom_get_reverse_doc` | init Step 5 | 14-chapter reverse-engineering doc; Chapter 14 risks feed compare |
| `codeloom_search_knowledge` | run Step 5 | project notebook (SOW, business rules) + reference notebooks (Spring/JPA semantics) |
| `codeloom_search_codebase` | any | RAG search when a construct's usage context is unclear |
| ASG Struts edges (via unit detail) | init Step 3 | action→class, action→form, action→JSP forward/result, action→interceptor (custom), global-result→JSP, plugin→class, tile→JSP, validation→form-bean, jsp→jsp include |

**Struts intel metadata keys** (from CodeLoom's `struts_intel` — inventory these, don't re-read raw XML/JSP by hand):
- On `struts_action` / `struts2_action`: `roles` (declarative security → `@PreAuthorize`/SecurityFilterChain), `wildcard_mapping` (one mapping → many URLs — enumerate the concrete endpoints), `dynamic_method` (`method="{1}"` name-driven dispatch), `dmi_enabled` (Dynamic Method Invocation on — a security smell to make explicit), `interceptor_refs` (Struts 2 interceptor stack → `HandlerInterceptor` order), `forwards`/`results` (with `redirect` flags)
- On `jsp_page`: `ognl_refs` (`%{...}`/`#session` ValueStack expressions with no 1:1 mapping — review each), `message_keys` (i18n keys referenced from the view — the key-parity gate), `has_token` (`<s:token>`/`<html:token>` CSRF flows), `security_refs` (`<sec:authorize>` / `isUserInRole`), and **scriptlet intel** — `has_scriptlets`, `scriptlet_count`/`expression_count`/`declaration_count`, `scriptlet_loc` (embedded-Java line count = migration-effort proxy), `scriptlet_db_access` (JDBC/SQL run straight from the view — highest-risk), `scriptlet_imports` (domain/DAO/util classes the page pulls in). Scriptlet business logic must be **lifted into a controller/service**, never copied into the target component.
- On `struts_validation_rule`: `field_name`, `validator_type` (Struts 1 `depends` **and** Struts 2 `<field-validator type>` — DTO Bean-Validation ground truth)

**Completeness intel** (run `POST /projects/{id}/build-asg` first — it backfills Struts intel). Exposed as `GET /api/projects/{id}/graph/struts/*` and surfaced in the Analysis tab (StrutsRefsPanel):
- `GET /graph/struts/unresolved-references` → action `type`/`class` with no Java unit, forwards/results pointing at missing JSPs, form names with no form-bean
- `GET /graph/struts/construct-scan` → inventory by construct: DMI, wildcard mappings, OGNL, CSRF tokens, redirect forwards, role guards, interceptor stacks, **scriptlets** (JSPs with embedded `<% … %>` Java, ranked by LOC / DB-access)
- `GET /graph/struts/dynamic-dispatch` → resolves wildcard (`name="user_*"`) + DMI (`action!method`) actions to the concrete endpoints referenced from JSPs — the enumeration needed to convert one wildcard `<action>` into explicit `@*Mapping` methods (see Pitfalls 2 & 4)

Reference notebooks to load before run: Spring Boot reference (chosen version), Spring Data JPA guide, Spring Security 6 guide, company coding standards, SOW/acceptance criteria. Notebook content **overrides LLM recall** on conflict.

## Core Transform Table — Actions & Controllers

| Struts Concept | Spring Boot Equivalent | Notes |
|----------------|------------------------|-------|
| `struts-config.xml` `<action path="/x" type="XAction">` (Struts 1) | `@RequestMapping("/x")` on a controller | Path from `path`; class from `type` |
| `struts.xml` `<action name="x" class="XAction" method="m">` (Struts 2) | `@RequestMapping` + method | `name`→path, `class`→controller, `method`→handler |
| `Action.execute(mapping, form, req, res)` | `@GetMapping`/`@PostMapping` method | Bind `form`→`@ModelAttribute`/`@RequestBody`; verb from `input`/usage |
| `DispatchAction` / `MappingDispatchAction` / `LookupDispatchAction` | One controller, one `@*Mapping` method per dispatch value | `parameter=` dispatch → separate handlers (not a switch) |
| `ActionForward findForward("success")` | Controller return value | Strategy A: view name / `"redirect:/x"`; B/C/D: `ResponseEntity<DTO>` |
| `<forward redirect="true">` | `"redirect:/x"` (A) or 3xx `ResponseEntity` (B/C/D) | `redirect` flag is in `forwards`/`results` metadata |
| Struts 2 `<result type="redirect|redirectAction">` | 3xx redirect / `RedirectView` | Preserve target action |
| `request.getParameter("k")` | `@RequestParam` / DTO field | Type it — no `String` casting |
| `request.setAttribute` / `session.setAttribute` | Model attribute / `@SessionAttributes` (A) or JWT claims / client state (B/C/D) | Session-heavy flows → see Pitfalls |
| Wildcard action `name="user_*"` (`dynamic_method`) | Explicit `@*Mapping` per concrete action | Enumerate from `wildcard_mapping` + usage; DMI → never carry over `action!method` |
| Struts 2 `ValueStack` / OGNL in results | Model attributes / DTO fields | `ognl_refs` lists the ValueStack reads; resolve each explicitly |

```xml
<!-- struts.xml -->
<action name="saveUser" class="com.example.UserAction" method="save">
  <result name="success" type="redirect">/users</result>
  <result name="input">/WEB-INF/jsp/user/form.jsp</result>
</action>
```
```java
@RestController
@RequestMapping("/users")
public class UserController {
    private final UserService userService;
    public UserController(UserService userService) { this.userService = userService; }

    @PostMapping
    public ResponseEntity<UserResponse> save(@Valid @RequestBody CreateUserRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(userService.create(request));
    }
}
```

## Core Transform Table — ActionForm → DTO + Bean Validation

| Struts Concept | Spring Boot Equivalent | Notes |
|----------------|------------------------|-------|
| `ActionForm` / `DynaActionForm` subclass | POJO DTO (record or `@Data`) | Bridge/`fields` metadata gives declared property types. The lane emits a Lombok `@Data` DTO (auto-imports `java.util.Date`/`BigDecimal`/`List`… as needed) — **Lombok must be a target dependency** (add it in the Target Platform gate), or switch the DTO to a record/explicit accessors |
| `reset(mapping, request)` | Constructor defaults / DTO immutability | No reset lifecycle in Spring |
| `validate(mapping, request)` → `ActionErrors` | Bean Validation on the DTO + `@Valid` + `BindingResult` | Move field checks to annotations |
| `validation.xml` `<field depends="required,email">` (Struts 1) | `@NotNull`/`@NotBlank` + `@Email` on the field | `validator_type` metadata lists the validators |
| `<field-validator type="requiredstring">` (Struts 2) | `@NotBlank` | Struts 2 per-action `*-validation.xml` now parses into `struts_validation_rule` units |
| `ActionMessages` / `ActionErrors` | `BindingResult` + `@ControllerAdvice` error DTO | Field errors → `FieldError` |

**validation.xml → Bean Validation map**:

| Struts validator | Jakarta annotation |
|------------------|--------------------|
| `required` / `requiredstring` | `@NotNull` / `@NotBlank` |
| `minlength` / `maxlength` | `@Size(min=..)` / `@Size(max=..)` |
| `email` | `@Email` |
| `integer` / `long` / `double` | typed field + `@Digits` if needed |
| `intRange` / `doubleRange` | `@Min` / `@Max` |
| `mask` (regex) | `@Pattern(regexp=..)` |
| `date` | `LocalDate` typed + `@Past`/`@Future` as needed |
| `requiredif` / custom validator | `ConstraintValidator` (cross-field) |

Gate: every `struts_validation_rule` field maps to a DTO constraint (count them — `validation_coverage`).

## Core Transform Table — Services, DI, Interceptors

| Struts Concept | Spring Boot Equivalent | Notes |
|----------------|------------------------|-------|
| Action calling `new ServiceImpl()` / `ServiceLocator` | Constructor-injected `@Service` | Zero `new` for collaborators — the #1 smell. The lane's `@Service` always exposes `execute()` (the controller's entry) + lifts other business methods as TODO comments |
| DAO (`HibernateDaoSupport`, `JdbcDaoSupport`, iBATIS) | `@Repository` / Spring Data JPA / `JdbcTemplate` | God-class Action → Controller + Service (the lane splits these); the service wires the schema repositories inside `execute()` |
| SQL `table` unit (parsed schema) | **Real** `@Entity` + Spring Data `@Repository` | One per table: SQL→Java column types, `@Id`/`@GeneratedValue`, `@Column(name)`, `@ManyToOne`/`@JoinColumn` from FKs (resolved to the referenced entity), `@Table(name, schema)`. PK/FK from inline **or** standalone `ALTER TABLE ADD CONSTRAINT`; `@SequenceGenerator` when a sequence links to the table via proc intel; composite keys flagged for `@IdClass` |
| PL/SQL package proc/function (`stored_procedure`/`sql_function`) | `@Repository` + `SimpleJdbcCall` binding | **Strangler**: one binding class per package, a typed wrapper per proc that *calls the existing PL/SQL* (`.withSchemaName/.withCatalogName/.withProcedureName`) — no rewrite. IN params in the signature, OUT in the result map |
| Struts 2 Interceptor / `RequestProcessor` | `HandlerInterceptor` / `OncePerRequestFilter` / `@ControllerAdvice` | Preserve `interceptor_refs` **order**; generated code uses `jakarta.servlet` (Spring Boot 3) |
| `web.xml` `ActionServlet` / `StrutsPrepareAndExecuteFilter` | Spring `DispatcherServlet` (auto) | Delete — Boot owns the front controller; the lane emits a documented no-op config, not a filter bean |
| `web.xml` filter/listener | `@Bean` `FilterRegistrationBean` (jakarta `OncePerRequestFilter` stub) / `@Component` listener | url-patterns → filter registration |
| Wildcard action (`user_*`) / DMI (`action!method`) | Explicit `@*Mapping` per concrete endpoint | The lane sanitizes the wildcard to a valid class name as a placeholder — **enumerate** the real endpoints (see Pitfalls) |
| Struts `PlugIn` (init/destroy) | `@Component` + `@PostConstruct`/`@PreDestroy` or `ApplicationRunner` | Lifecycle side effects |
| Static/shared state in singleton Actions | Stateless `@Service` (or `@Scope("prototype")`) | Struts 1 Actions are singletons — audit static fields (thread-safety) |
| EJB session bean (`ejb-jar.xml` `<session>`, `*FacadeBean`) | `@Service` (the lane generates one per bean) | Business logic ported from the ejb-class; the LocalHome/Home factory interfaces are dropped (Spring DI replaces the JNDI lookup) |
| `<ejb-local-ref>` / `<ejb-ref>` (delegation graph) | `@Autowired` field typed to the target bean's `@Service` | The lane wires these from `ejb_refs` metadata (e.g. BusinessDelegate → its facades) — never `new`/`ServiceLocator.lookup` |
| `transaction-type` / `<assembly-descriptor>` `<container-transaction>` `<trans-attribute>` | Class-level `@Transactional` (method `*`); `RequiresNew`→`propagation=REQUIRES_NEW`, `Supports`/`Mandatory`/`NotSupported`/`Never` similarly | `container_transactions` metadata is the CMT ground truth; per-method attributes are surfaced for individual annotation. BMT (`transaction-type=Bean`) → `@Transactional` + verify per-method boundaries |
| `javax.mail` `Session`/`MimeMessage`/`Transport.send` | `org.springframework.mail.javamail.JavaMailSender` + `spring-boot-starter-mail` | Inject `JavaMailSender`; SMTP host/port/creds → `spring.mail.*` config (externalize the password) |

## JSP → View Strategy Paths

> **View engine is orthogonal to strategy.** JSP (Struts tags or JSTL), FreeMarker (`.ftl`) and Velocity (`.vm`) all normalize to the same `jsp_page` view intel (`form_actions`, `form_fields`, `el_refs`, `includes`, `message_keys`, `view_has_*`). The deterministic React/Angular generation and the Thymeleaf path below apply to all three — FreeMarker `<@s.form>`/`<#list>`/`<#if>` and Velocity `#foreach`/`#if` map to the same React/Angular constructs as their JSP-tag equivalents. Check `template_lang` on the unit to phrase engine-specific notes.

**Strategy A — Thymeleaf** (coupled parity): backend stays `@Controller` returning view names; `ActionForm` → form-backing object bound with `th:object`/`th:field`.

| JSP / Struts tag | Thymeleaf |
|------------------|-----------|
| `<html:form>` / `<s:form>` | `<form th:action="@{/x}" th:object="${form}">` |
| `<html:text property="x">` / `<s:textfield name="x">` | `<input type="text" th:field="*{x}">` |
| `<logic:iterate>` / `<s:iterator>` | `th:each="item : ${items}"` |
| `<logic:present>` / `<s:if>` | `th:if="${...}"` |
| `<bean:write>` / `<s:property>` | `th:text="${var}"` |
| `<bean:message key>` / `<s:text name>` | `th:text="#{key}"` (MessageSource) |
| `<html:errors>` / `<s:fielderror>` | `th:errors="*{field}"` + `BindingResult` |
| Tiles definition/insert | Thymeleaf Layout Dialect fragments (`th:replace`, `layout:decorate`) |
| `<%@ include>` / `<jsp:include>` | `th:replace="~{fragment}"` |
| `<% … %>` scriptlet (control flow / logic) | **Extract to controller/service** — never a template equivalent; the view gets only the resulting model. `scriptlet_db_access` views port to a `@Service` + repository first |
| `<%= expr %>` expression | `th:text="${expr}"` (Thymeleaf) / `{{ expr }}` (SPA) — a value read, safe to inline |
| `<%! decl %>` declaration (helper method/field) | Move to the controller/service or a util bean; nothing goes in the view |

**Strategy B/C/D — REST + SPA/SSR** (per JSP page, produce three artifacts):
1. **REST endpoint**: the action that rendered the JSP now returns the view-model as JSON (`@RestController`)
2. **DTO contract**: the JSP's consumed variables (`el_refs` + `${}`/`%{}` + form fields) become the response DTO — that list IS the contract
3. **Component skeleton**: React/Angular/Next.js component fetching the endpoint; Struts tags → framework constructs (tables below); forms → controlled/reactive inputs POSTing JSON; `<s:token>` CSRF → header/cookie pattern

CodeLoom's Struts lane emits the deterministic component skeleton per the chosen `view_layer` — React `.tsx` (+ `Api.ts` + `.types.ts`), or Angular standalone component (`.component.ts` + `.component.html` + `HttpClient` `.service.ts` + `.model.ts`). It also emits a **complete, buildable frontend workspace**: for `react`/`nextjs` a Vite + React + TypeScript scaffold (`package.json`, `tsconfig.json`, `vite.config.ts` with an `/api` proxy, `index.html`, `src/main.tsx`, and a route-wired `src/App.tsx`); for `angular` the Angular workspace + `app.routes.ts`. Use those as the starting point; complete data binding and business logic.

**JSP taglib → React / Angular**:

| Struts tag | React | Angular |
|------------|-------|---------|
| `html:form` / `s:form` | `<form onSubmit={...}>` | `<form (ngSubmit)="onSubmit()">` |
| `html:text` / `s:textfield` | controlled `<input value onChange>` | `<input [(ngModel)]="model.x">` |
| `logic:iterate` / `s:iterator` | `{items.map(...)}` | `*ngFor="let item of items"` |
| `logic:present` / `s:if` | `{cond && <.../>}` | `*ngIf="cond"` |
| `bean:write` / `s:property` | `{var}` | `{{ var }}` |
| `bean:message` / `s:text` | `{t('key')}` (react-i18next) | `{{ 'key' \| translate }}` (ngx-translate) |
| `html:link` / `s:a` | `<Link to>` (react-router) | `<a [routerLink]>` (RouterModule) |
| Tiles layout | Layout component | Layout component + `<router-outlet>` |

**Next.js specifics (Strategy D)**: the CodeLoom lane does **not** deterministically scaffold a Next.js app-router project — for `view_layer=nextjs` it emits the **React (Vite) SPA** scaffold plus a `FRONTEND_NOTE.md` saying so (the components/services/types are framework-portable). Converting to Next.js app-router is a follow-up you drive in-context: view-returning actions → server components fetching the REST endpoint (SSR parity with server-rendered JSP); Tiles chains → nested `app/` layouts; forms → server actions or client components POSTing JSON.

Frontend MVPs consume contracts only after the backend MVP exposing them compiles — REST contract first, always.

## jQuery / AJAX in JSP → SPA modernization (Strategy B/C/D)

Legacy JSPs carry behavior in inline `<script>` + external `.js` (jQuery). CodeLoom inventories this (JS `script` units + JSP `frontend_intel`: `ajax_calls`, `jquery_plugins`, `event_bindings`) — use it, don't re-read by hand.

| jQuery pattern | Spring + SPA equivalent |
|----------------|-------------------------|
| `$.ajax/$.get/$.post` to an action URL | Typed API client call to the migrated REST endpoint |
| DataTables `serverSide` | Table component + paginated `Page<T>` endpoint |
| jQuery Validate | react-hook-form / Angular reactive forms — mirror the Bean-Validation DTO |
| `$(document).ready` | `useEffect` / `ngOnInit` / server-component fetch |
| DOM reads/writes (`.val()`/`.html()`) | Component state — never port direct DOM mutation |
| CSRF meta/hidden token | Token header/cookie pattern of the chosen stack |

## Auth: Struts Security → Spring Security (+ Keycloak)

| Struts | Spring |
|--------|--------|
| `<action roles="admin,manager">` (Struts 1) / roles interceptor `allowedRoles` (Struts 2) | `@PreAuthorize("hasRole('...')")` or `SecurityFilterChain` rule per route — the `roles` intel is the checklist |
| Container-managed security (`web.xml` `<security-constraint>`) | `SecurityFilterChain` request matchers |
| `request.isUserInRole` / `<sec:authorize>` in JSP | `@PreAuthorize` (backend) + role-gated rendering (view) — `security_refs` lists them |
| Custom `login.do` action + session user | Form login (A) or stateless JWT / OIDC (B/C/D); Keycloak → OAuth2 Resource Server |
| Session-based auth state | Stateless JWT; SPA uses an OIDC client |

Gate: every action with `roles` maps to an explicit Spring Security guard — no route silently loses protection (`security_role_parity`). Local dev: Keycloak via docker compose + realm-export.json when Keycloak is the IdP.

## Localization (i18n)

Struts `MessageResources` (`ApplicationResources_{locale}.properties`) + `<bean:message>`/`<s:text>`:
- Resource bundles → Spring `messages_{locale}.properties` (MessageSource) — same format, wire `MessageSource` into Bean Validation for localized messages
- SPA/SSR: JSON catalogs (react-i18next / ngx-translate / next-intl per strategy)
- CodeLoom `message_keys` metadata (from JSP `<bean:message>`/`<s:text>`) is the **key-parity gate**: every referenced key exists in every shipped locale; report missing-per-locale (`message_key_coverage`)
- Struts `LocaleAction` / locale switch → `LocaleChangeInterceptor` + `LocaleResolver`

## Tiles → Layouts

- `struts_tile_def` (base + inheriting definitions) → Thymeleaf Layout Dialect fragments (Strategy A) or SPA layout components (B/C/D)
- Preserve the definition inheritance chain (`extends`) → nested layouts
- Tiles `put-attribute` slots → layout fragment parameters / component slots/props

## Raw SQL & Stored Procedures (DAO layer)

If DAOs use raw JDBC / iBATIS / stored procs, CodeLoom's SQL intel + ASG `calls_sp` edges inventory them:

| Struts DAO pattern | Spring equivalent |
|--------------------|-------------------|
| `JdbcTemplate`-style raw SQL | Repository `@Query` (JPQL if entity-shaped, native if not) |
| iBATIS/MyBatis mapper | MyBatis-Spring mapper OR Spring Data JPA (per brief) |
| `CALL usp_x(?)` (stored proc) | `SimpleJdbcCall` / `@Procedure` |

Every ASG `calls_sp` edge must appear in the work plan. If stored procedures are themselves migrated, activate the `storedproc.md` lane alongside this one.

**Shared data-access graph**: DAO SQL — MyBatis mapper statements, Hibernate named queries, and Java inline SQL — carries the *same* `reads_tables`/`writes_tables`/`deletes_tables` lineage as stored procedures, and edges to the same `table` nodes. Use `GET /projects/{id}/graph/table-consumers[?table=NAME]` for a cross-layer "who touches table X" map (database + mybatis + hibernate + java_dao) to scope table-level migration impact before moving a DAO. When the DB engine also changes, Java/mapper SQL flagged with `mysql_functions`/`has_backticks` flows into the `mysql-to-postgres` lane's function map.

## Database Migrations → Flyway

- Existing schema (DDL scripts / Hibernate hbm.xml / JPA) → `V{n}__description.sql` Flyway scripts (baseline the current schema)
- Foundation MVP runs the app (`bootRun`) to validate Flyway + Hibernate `ddl-auto=validate` agree

## MVP Clustering Guidance

- **Foundation (MVP 0)**: JPA entities + repositories, `application.yml` + `@ConfigurationProperties`, `SecurityFilterChain`, shared DTOs/mappers, Flyway baseline, `@ControllerAdvice`, the Spring Initializr skeleton + build files. Importer fan-in ≥ 3 → Foundation.
- **Core domain MVPs**: controller + service + view slices grouped by action namespace / URL prefix (users, orders, ...). Strategy A: JSPs ship with their controller. Strategy B/C/D: backend MVP ships the REST contract; **paired frontend MVP** consumes it next.
- **Integration MVPs**: interceptors/filters, scheduled jobs, mail, external clients.
- **Microservices**: clustering switches to one MVP **per service**; the `microservices-decomposition` lane owns the rules (Foundation = shared contracts/events/gateway, then per-service MVPs, contract-first).

## Per-Phase Guidance

**init**: Run the Frontend Strategy Gate → Backend Architecture Gate → Build System Gate → Target Platform Gate before architecture reasoning. If `backend_architecture = microservices`, load `@lanes/microservices-decomposition.md`. Migration Manifest must include per-source-type rows: `struts_action`/`struts2_action`, `struts_form_bean`, `jsp_page`, `struts_validation_rule`, `struts_tile_def`, `properties_file` (MessageResources), `xml_servlet`/`xml_filter` (web.xml), DAO/service classes. Uncovered-file audit: the Struts `ActionServlet`/filter config is deleted (Boot owns the front controller), not migrated.

**run**: GATE — read `frontend_strategy` (→ `target_stack.view_layer`) from MIGRATION_BRIEF.md before generating any view/component artifact; a JSP transformed down the wrong path = re-migrate that MVP. Use `codeloom_get_source_unit` metadata (`roles`, `wildcard_mapping`, `dynamic_method`, `interceptor_refs`, `ognl_refs`, `message_keys`) instead of guessing from raw XML/JSP. Enumerate wildcard actions into concrete endpoints; make DMI explicit; never leave `action!method` dispatch.

**compare** (source-first): count per source — action paths, form fields, validation rules, JSP consumed variables, message keys, interceptor refs, `calls_sp` edges. Each needs a located target equivalent or an explicit Gap. Mandatory parity tables: action-path → `@RequestMapping` inventory; Strategy B/C/D adds contract parity (JSP consumed-variables vs response DTO fields). Additional gates from intel: every `roles` action has a Spring Security guard; every `message_keys` key present per locale; every `validation_rule` field covered by a DTO constraint. Cross-check `get_struts_unresolved_references` (dangling action classes / missing JSPs / missing form-beans) — each must be resolved or documented.

## Context7 Lookup Map

When implementing, use Context7 to look up:
- `Spring Boot REST controllers` — `@RestController`, `@RequestMapping`, `ResponseEntity`
- `Spring MVC controllers` / `Thymeleaf 3` — `@Controller`, `th:field`, Layout Dialect (Strategy A)
- `Spring Data JPA` — repositories, derived queries, `@EntityGraph`
- `Spring Security 6` — `SecurityFilterChain` (lambda DSL), `@PreAuthorize`, method security
- `Spring Security OAuth2 Resource Server` + `Keycloak` — JWT validation, realm roles (when Keycloak is the IdP)
- `React` / `Angular` (standalone components, reactive forms, HttpClient) / `Next.js` (App Router, server components) — per chosen strategy
- `Flyway` — versioned migrations, Spring Boot integration
- `Jakarta Bean Validation` — constraint annotations, `ConstraintValidator`

## Quality Gate Checklist

Before approving the transform phase, verify:
- [ ] Endpoint parity: every `<action>` path (Struts 1) / `<action name>` (Struts 2), wildcards enumerated, maps to a `@RequestMapping`-family annotation (count them)
- [ ] Every `ActionForm` field exists in the target DTO; `reset()`/`validate()` lifecycle removed
- [ ] Every `validation.xml` / `<field-validator>` rule → Bean Validation annotation (`validation_coverage`)
- [ ] Every JSP accounted for per chosen strategy (Thymeleaf template OR component+endpoint+DTO triple), one target per JSP (`view_component_parity`); frontend strategy consistent across ALL MVPs
- [ ] Every Struts action has a corresponding `@Service` (`service_layer_parity`); zero `new ServiceImpl()` / ServiceLocator in generated Java — constructor injection everywhere
- [ ] Struts 2 interceptor stack (`interceptor_refs`) preserved as ordered `HandlerInterceptor`s; `web.xml` `ActionServlet`/filter deleted, custom filters/listeners re-registered
- [ ] Every action with `roles` → explicit Spring Security guard (`security_role_parity`); no route loses protection
- [ ] DMI made explicit; no `action!method` dynamic dispatch survives; wildcard mappings expanded to concrete endpoints
- [ ] OGNL / ValueStack expressions (`ognl_refs`) each resolved to a DTO field or explicit model attribute — none silently dropped
- [ ] JSP scriptlet logic (`has_scriptlets` / `scriptlet_count`) lifted into a controller/service — no `<% … %>` residue in any generated component/template (`scriptlet_extraction`); `scriptlet_db_access` views ported to `@Service` + repository, not JDBC-in-view
- [ ] Singleton-Action static/shared state made stateless (thread-safety)
- [ ] Every EJB session facade (`ejb-jar.xml` `<session>`) → a wired `@Service`; `<ejb-local-ref>` delegation graph reconstructed as `@Autowired` — no facade dropped (`ejb_migration`)
- [ ] Transaction boundaries preserved: `<container-transaction>` `<trans-attribute>` / `transaction-type` → `@Transactional` (matching propagation); no method silently loses its tx semantics
- [ ] Every legacy JDBC data-source (Orion/WebLogic JNDI) reflected in target config — none dropped (`datasource_parity`)
- [ ] MessageResources keys (`message_keys`) present in every shipped locale (`message_key_coverage`)
- [ ] All ASG `calls_sp` edges have a `JdbcTemplate`/`@Procedure` implementation
- [ ] Tiles definition inheritance preserved as nested layouts

## Common Pitfalls

1. **Singleton Actions with static/instance state**: Struts creates ONE Action instance shared across requests (Struts 1) or per-request (Struts 2). Static/instance fields holding request data become race conditions in Spring singletons — make services stateless.
2. **Dynamic Method Invocation (DMI)**: `action!method` and `method="{1}"` wildcard dispatch are security-sensitive and implicit. Convert each reachable method to an explicit `@*Mapping`; never carry the DMI switch over.
3. **OGNL / ValueStack**: `%{...}`, `#session`, `#request`, `#parameters` have no JSX/Thymeleaf 1:1. Each `ognl_ref` is a review item — resolve to a typed DTO field or model attribute, and beware OGNL injection when the expression came from user input.
4. **Wildcard action mappings**: `name="user_*"` fans one mapping into many URLs (`method("{1}")`). Enumerate the concrete actions/methods from usage before mapping — a single `@RequestMapping` will silently drop endpoints.
5. **Tiles + ForwardAction**: pure forwarding actions and Tiles composition don't map to REST — Thymeleaf layouts (A) or SPA layout components + routing (B/C/D).
6. **ActionForm ≠ entity**: form beans are request-shaped, not persistence-shaped. Define DTOs at the boundary; map field-by-field to entities in the service (no mass-assignment).
7. **Session-heavy flows (Strategy B/C/D)**: multi-step wizards, `session.setAttribute` state, flash-scope don't translate to stateless REST — redesign as client state or short-lived server tokens and say so in the SPEC.
8. **Struts 2 interceptor ordering**: interceptors run in declared order (params, validation, workflow, ...). Preserve `interceptor_refs` order when mapping to `HandlerInterceptor`s / `@ControllerAdvice`; omitting one changes behavior (validation, file upload, token).
9. **CSRF token (`<s:token>`)**: Struts token pattern → Spring Security CSRF (server-rendered) or header/cookie token (SPA). Don't drop it — `has_token` flags the pages that had protection.
10. **`ForwardConfig` redirect vs forward semantics**: `redirect="true"` changes the URL and drops request attributes; a plain forward keeps them. Preserve the distinction (`"redirect:"` vs view return / 3xx vs 200) — the `redirect` flag is in the intel.
