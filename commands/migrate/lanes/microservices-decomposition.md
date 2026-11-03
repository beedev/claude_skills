# Lane Knowledge: Monolith → Microservices Decomposition

Cross-cutting **concern lane** — composes with an application lane (e.g., php-to-springboot) and a DB lane (e.g., mysql-to-postgres). Activated ONLY when the Backend Architecture Gate records `backend_architecture: microservices`. If the gate says `monolith`, this lane is inert — the application lane behaves exactly as before.

Decomposition here is **doc-driven first, intel-grounded second**: the TDD usually NAMES the target services and their responsibilities. CodeLoom supplies the dependency facts to map code → services and to find the seams. This lane does NOT invent boundaries by algorithm when the docs already prescribe them.

## Contents
1. Activation
2. Step A — Service Identification
3. Step B — Per-Service Structure
4. Step C — Inter-Service Communication
5. Step D — Distributed Security (Keycloak)
6. Step E — Data: Database-per-Service
7. MVP Clustering (microservices mode)
8. Context7 Lookup Map
9. Quality Gate Checklist
10. Common Pitfalls

## Activation

- `MIGRATION_BRIEF.md` → `backend_architecture: microservices` (set by the Backend Architecture Gate).
- Loaded alongside the app lane: e.g., `php-to-springboot` + `mysql-to-postgres` + `microservices-decomposition` can all be active.

## Step A — Service Identification

**1. Docs first** (authoritative):
```
codeloom_search_knowledge(project_notebook_id, "service list responsibilities bounded context")
codeloom_search_knowledge(project_notebook_id, "<each candidate service name> responsibilities")
```
Extract from the TDD: the service list, each service's responsibility, and any prescribed inter-service contracts / events. This is the target topology — record it verbatim in ARCHITECTURE.md as the **Service Catalog**.

**2. Ground with CodeLoom intel** (map code → services):
- `codeloom_get_project_intel` → `source_type_inventory` (controllers/models/services/tables counts) + `file_breakdown`.
- `codeloom_get_import_graph` (file-level) → the dependency substrate. Package-level weighting is not a tool; aggregate the file edges by package yourself.
- `codeloom_list_units` → qualified names → package/route-prefix grouping.
- Layer metadata on units (`ui`/`business`/`data`) + route prefixes + Eloquent relation edges → assign each unit to exactly one service.

**3. Seam analysis** (the hard part):
- For the proposed unit→service mapping, every ASG edge (`calls`, `imports`, `type_dep`, route→controller, model→model relation) whose endpoints are in **different** services is a **seam** → becomes an inter-service call (REST) or event (Pub/Sub).
- Produce a **Seam Report** in ARCHITECTURE.md: source service → target service, edge type, what data crosses, sync (REST) vs async (event). Chatty or cyclic seams are a decomposition smell — flag for review (see Pitfalls).
- Shared entities used by ≥2 services → decide owner + replication strategy (see Data).

**Service Catalog + unit→service map + Seam Report are the deliverables of Step A** — they go in ARCHITECTURE.md and gate MVP clustering. If the TDD's service list and the dependency reality disagree badly (e.g., the docs put two highly-coupled domains in separate services), surface it to the user — do not silently follow either.

## Step B — Per-Service Structure

Each service is an independent Spring Boot app that **internally follows `claude-instruction.md` verbatim** (layered Web→Service→Domain→Infra, DTOs, MapStruct, `@Transactional` on services, BaseEntity, etc.). The decomposition layer only adds what's *between* services.

- Base package per service: `org.heartfulness.unifiedplatform.<service>` (e.g., `...participant`, `...certificate`).
- One build module per service (multi-module repo) OR repo-per-service per the brief; shared contracts in a `commons`/`contracts` module. Build layout follows the **Build System Gate** (`build_system` in MIGRATION_BRIEF.md):
  - **Gradle (default)** — root `settings.gradle` lists every module (`include 'commons'`, `'api-gateway'`, `'<service>'`, …); root `build.gradle` holds shared config via `subprojects { … }` (Java/Spring plugins, repos, common deps, dependency-management BOM import); each service + `commons` + `api-gateway` has its own `build.gradle` (its deps + the Spring Boot plugin where it's an app). Foundation MVP (MVP 0) scaffolds `settings.gradle` + root `build.gradle` + the **Gradle wrapper** (`gradlew`, `gradlew.bat`, `gradle/wrapper/`) + the `commons`/gateway/discovery modules — so the whole repo builds with `./gradlew build` and only a JDK installed.
  - **Maven** — parent `pom.xml` (`<packaging>pom</packaging>`, `<modules>`, `<dependencyManagement>` BOM import); each module a child `pom.xml` with `<parent>`. Foundation MVP scaffolds the parent + commons/gateway/discovery child poms.
- Per-service `application.yml`, own Flyway (`db/migration` scoped to that service's schema), own `SecurityFilterChain`.
- A service NEVER imports another service's entities/repositories — only its published DTOs/clients/events.

## Step C — Inter-Service Communication

| Need | Pattern |
|------|---------|
| Synchronous query/command across services | REST via a typed client (`RestClient` / OpenFeign per brief) against the other service's published API contract |
| Asynchronous domain events ("participant registered", "certificate ready") | **GCP Pub/Sub** (Spring Cloud GCP) — publisher in the owning service, subscriber(s) elsewhere; ties into the php lane's GCP section |
| Read-heavy cross-service data | Replicate the needed fields via events into a local read model — avoid synchronous fan-out on hot paths |
| Request routing / single entry point | **API Gateway** (Spring Cloud Gateway) — external clients (Next.js/React SPA) hit the gateway, not services directly |
| Service-to-service discovery / config | Service discovery + centralized config per brief (Eureka/Consul/K8s DNS; Spring Cloud Config / GCP) |

Contracts are explicit artifacts: each inter-service REST call and each event topic + payload schema is documented in the consumer's and producer's SPEC.md (the Seam Report is the master list).

## Step D — Distributed Security (Keycloak)

Builds on the php lane's Keycloak section:
- API Gateway validates the Keycloak JWT once; **propagates the token** (Authorization header) to downstream services.
- Each service is an OAuth2 Resource Server validating the same realm's JWT; `@PreAuthorize` uses realm/client roles.
- No service trusts another's claims blindly — every service validates the JWT signature/issuer.
- Service-to-service system calls (no user context) → client-credentials tokens, not user tokens.

## Step E — Data: Database-per-Service

- **Default**: database-per-service (own schema); a service owns its tables exclusively. Map the source 55-table schema → service ownership in ARCHITECTURE.md (every table assigned to exactly one service).
- **Shared reference data** (e.g., Indian districts, categories): a small shared-reference service OR replicate read-only copies via events. Decide per table; record it.
- **Cross-service consistency**: no distributed ACID transaction. Use the **saga** pattern (choreography via Pub/Sub events, or orchestration) + the **transactional outbox** pattern (write event to an outbox table in the same local transaction, relay to Pub/Sub) for reliable event publishing.
- **Joins that crossed tables now in different services** → replaced by API composition or a read model fed by events. Flag every such source query (from `raw_sql` / Eloquent `with()` eager loads) in the Seam Report.

## MVP Clustering (microservices mode)

Overrides the app lane's single-`src/` clustering:

1. **Foundation (MVP 0)** — shared `contracts`/`commons` module: cross-service DTOs, event payload schemas, common error envelope, shared config conventions, API Gateway skeleton, Pub/Sub topic definitions, base Security (JWT validation) config. NO business logic.
2. **Per-service MVPs** — one MVP per service from the Service Catalog: that service's controllers + services + repositories + entities + its Flyway + its `application.yml` + its inter-service clients/publishers. Ordered by the dependency DAG (a service that only publishes events ships before its subscribers need the contract).
3. **Integration MVPs** — API Gateway routing, service discovery/config, cross-service sagas, distributed tracing wiring.
4. **Frontend MVPs** — per the Frontend Strategy Gate (React/Angular/Next.js), consuming the gateway; ship after the backend services expose their contracts.
5. **Tests MVP** — per-service unit/slice tests + cross-service contract tests + end-to-end.

**Contract-first ordering** (mandatory): a consuming MVP starts only after the producing service's REST/event contract is defined in Foundation or the producer MVP. SYMBOLS.md tracks cross-service contract names (endpoints + topics), not just renamed exports.

## Context7 Lookup Map

- `Spring Cloud Gateway` — routing, filters, JWT relay
- `Spring Cloud GCP Pub/Sub` — publisher/subscriber, ack/retry
- `Spring Cloud OpenFeign` / `RestClient` — typed inter-service clients
- `Spring Cloud Config` / service discovery — centralized config, registry (per brief)
- `Resilience4j` — circuit breaker, retry, bulkhead for inter-service calls
- `Micrometer Tracing` + OpenTelemetry — distributed tracing across services
- transactional outbox / saga — reliable eventing + cross-service consistency

## Quality Gate Checklist

- [ ] Service Catalog matches the TDD's named services (count + responsibilities); every unit assigned to exactly one service
- [ ] Every table assigned to exactly one owning service (no shared write-access); shared reference data strategy recorded
- [ ] No service imports another service's entities/repositories — only published DTOs/clients/events (grep the generated code)
- [ ] Every seam (cross-service edge from the Seam Report) has a concrete REST endpoint OR Pub/Sub topic + payload schema
- [ ] API Gateway routes every externally-exposed endpoint; SPA/clients never call services directly
- [ ] JWT validated per service; gateway propagates token; service-to-service system calls use client-credentials
- [ ] Cross-service writes use saga + outbox (no 2PC/distributed ACID assumed)
- [ ] Each service compiles, boots, and passes its own tests independently
- [ ] Cross-service contract tests exist for each seam
- [ ] No source business behavior lost at a boundary (a flow that was one DB transaction in the monolith has a defined consistency story)

## Common Pitfalls

1. **Distributed monolith** — services that must deploy together / call each other synchronously on every request. If the Seam Report shows dense chatty coupling between two services, they probably belong together — merge before generating.
2. **Shared-database leakage** — two services reading/writing the same table defeats the point. Enforce single-owner per table; cross-service reads go through API/events.
3. **Synchronous fan-out on hot paths** — a request that synchronously calls 4 services serially. Prefer async events + local read models; use Resilience4j on unavoidable sync calls.
4. **Distributed transactions** — porting a monolith DB transaction that spanned tables now in different services as if it's still atomic. It is not — design a saga + compensations, and say so in the SPEC.
5. **N+1 across the network** — Eloquent `with()` eager loads that crossed tables now in different services become per-row REST calls. Replace with batch endpoints or event-fed read models.
6. **Premature / wrong-grained decomposition** — following the TDD's service count blindly when the code reality disagrees. The Service Catalog must reconcile docs + dependency facts; flag mismatches to the user, don't guess.
