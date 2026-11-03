# Lane Knowledge: .NET Framework 4.6.2 / ASP.NET Core 1.1 → .NET 10

Framework-specific migration guidance for upgrading legacy .NET applications
(.NET Framework 4.6.2, ASP.NET Core 1.1) to .NET 10 with modern hosting,
minimal APIs, System.Text.Json, and current platform conventions.

## Contents
1. Detection Triggers — signals that activate this lane
2. Per-MVP Guidance — the MVP 0-6 sequence and what each MVP covers
3. Context7 Lookup Map — which library docs to look up for which topic
4. Quality Gate Checklist — checks every MVP must pass
5. Approval Gates — the five human review gates and what each reviews
6. Common Pitfalls — mistakes that recur in this upgrade

**Load at run (transform step):** `~/.claude/commands/migrate/lanes/dotnet-upgrade-ref/transform-tables.md` — all Core Transform Tables (project, hosting, MVC, DI, auth, EF Core, JSON, services, NuGet, middleware, config, logging, misc) with their patterns and templates

## Detection Triggers

```yaml
triggers:
  file_patterns:
    - "project.json"
    - "global.json" with sdk version < 2.0
    - "*.csproj" with <TargetFramework>net462</TargetFramework>
    - "*.csproj" with <TargetFramework>netcoreapp1.1</TargetFramework>
    - "*.csproj" with <TargetFramework>netcoreapp2.*</TargetFramework>
    - "*.csproj" with <TargetFramework>netcoreapp3.*</TargetFramework>
    - "*.csproj" with <TargetFramework>net5.0</TargetFramework> through <TargetFramework>net9.0</TargetFramework>
    - "web.config" with system.web or system.webServer sections
    - "Startup.cs" with IWebHostBuilder or WebHost.CreateDefaultBuilder
    - "packages.config" (NuGet v2 format)
  keywords:
    - ".NET Framework", "ASP.NET Core 1.1", "netcoreapp1.1", "net462"
    - "Startup.cs", "WebHostBuilder", "IHostingEnvironment"
    - "project.json", "packages.config"
  confidence_boost: +0.4 if project.json present, +0.3 if Startup.cs with IWebHostBuilder
```

## Per-MVP Guidance

### MVP 0: Foundation

**Purpose**: Project file conversion, NuGet cleanup, framework reference, builds but does not run.

**Tasks**:
1. Convert `project.json` / old .csproj to SDK-style .csproj
2. Set `<TargetFramework>net10.0</TargetFramework>`
3. Remove all `Microsoft.AspNetCore.*` 1.1 NuGet packages (now in framework)
4. Upgrade remaining packages to .NET 10-compatible versions
5. Delete `project.json`, `project.lock.json`, `*.xproj`, `packages.config`
6. Enable nullable reference types: `<Nullable>enable</Nullable>`
7. Enable implicit usings: `<ImplicitUsings>enable</ImplicitUsings>`
8. Run `dotnet build` — fix compile errors only (not runtime)

**Gate**: `dotnet build` succeeds with zero errors. Warnings acceptable.

### MVP 1: Hosting & Startup

**Purpose**: Merge Startup.cs into Program.cs, switch to minimal hosting.

**Tasks**:
1. Create new `Program.cs` with `WebApplication.CreateBuilder(args)`
2. Move `ConfigureServices` body to `builder.Services.*` block
3. Move `Configure` middleware to `app.*` block after `builder.Build()`
4. Replace `IHostingEnvironment` with `IWebHostEnvironment`
5. Replace `IApplicationLifetime` with `IHostApplicationLifetime`
6. Remove `Startup.cs`
7. Verify middleware order matches canonical order (see Middleware section) (in `dotnet-upgrade-ref/transform-tables.md`)
8. Run `dotnet build` + basic smoke test (`/health` or root endpoint)

**Gate**: Application starts, responds to HTTP requests. No runtime crashes.

### MVP 2: Authentication & Authorization

**Purpose**: Migrate auth from middleware-based (1.1) to service-based (.NET 10).

**Tasks**:
1. Move `app.UseCookieAuthentication(options)` to `builder.Services.AddAuthentication().AddCookie(options)`
2. Move `app.UseOpenIdConnectAuthentication(options)` to `builder.Services.AddAuthentication().AddOpenIdConnect(options)`
3. Remove `AutomaticAuthenticate` and `AutomaticChallenge` (not needed)
4. Replace `HttpContext.Authentication.*Async()` with `HttpContext.*Async()`
5. Add `app.UseAuthentication()` + `app.UseAuthorization()` in correct order
6. If AD auth: evaluate OIDC migration (see Auth Decision Tree) (in `dotnet-upgrade-ref/transform-tables.md`)
7. Test login/logout/protected-route flows

**Gate**: Authentication works end-to-end. Protected endpoints reject unauthenticated requests.

### MVP 3: EF Core Upgrade

**Purpose**: Upgrade EF Core from 1.1 to 10, fix breaking query changes.

**Tasks**:
1. Upgrade `Microsoft.EntityFrameworkCore` packages to 10.x
2. If switching DB provider: `UseSqlServer` to `UseNpgsql` (separate lane concern)
3. Fix `FromSql` to `FromSqlRaw` / `FromSqlInterpolated`
4. Fix `ExecuteSqlCommand` to `ExecuteSqlRaw` / `ExecuteSqlInterpolated`
5. Remove `DbQuery<T>` — use `DbSet<T>` with `.HasNoKey()` in `OnModelCreating`
6. Remove `.ForSqlServer*()` fluent API calls — use generic equivalents
7. Audit ALL LINQ queries for client-side evaluation (CRITICAL — see EF Core section) (in `dotnet-upgrade-ref/transform-tables.md`)
8. Run `dotnet ef migrations add UpgradeCheck` — verify model snapshot compatibility
9. Run integration tests against actual database

**Gate**: All EF queries execute without `InvalidOperationException`. Migrations apply cleanly.

### MVP 4: JSON Serialization

**Purpose**: Migrate from Newtonsoft.Json to System.Text.Json (or bridge).

**Tasks**:
1. Decide: full migration to System.Text.Json OR keep Newtonsoft bridge (see JSON Decision) (in `dotnet-upgrade-ref/transform-tables.md`)
2. If full migration:
   - Replace `[JsonProperty("x")]` with `[JsonPropertyName("x")]`
   - Replace `JsonConvert.Serialize/Deserialize` with `JsonSerializer.Serialize/Deserialize`
   - Replace `JObject` / `JArray` with `JsonDocument` / `JsonNode`
   - Update `JsonSerializerOptions` (camelCase, null handling, enum handling)
3. If bridge: install `Microsoft.AspNetCore.Mvc.NewtonsoftJson`, add `.AddNewtonsoftJson()`
4. Test all API endpoints — verify JSON shape matches expected contracts

**Gate**: All API responses serialize correctly. No broken JSON contracts.

### MVP 5: Windows Services (if applicable)

**Purpose**: Migrate `ServiceBase` services to `BackgroundService`.

**Tasks**:
1. Replace `ServiceBase` with `BackgroundService`
2. Replace `OnStart` with `ExecuteAsync(CancellationToken)`
3. Replace `OnStop` — check `stoppingToken.IsCancellationRequested`
4. Replace `System.Timers.Timer` with `PeriodicTimer`
5. Replace `Thread.Sleep` with `await Task.Delay(interval, stoppingToken)`
6. Replace `EventLog` with `ILogger<T>`
7. Use `IServiceScopeFactory` for scoped service access
8. Register with `builder.Services.AddHostedService<T>()`
9. If deploying on Linux: use `builder.Host.UseSystemd()`

**Gate**: Service starts, runs periodic work, shuts down gracefully on SIGTERM.

### MVP 6: Cleanup & Modernization

**Purpose**: Apply .NET 10 idioms, remove legacy patterns, final polish.

**Tasks**:
1. Replace `WebClient` / `HttpWebRequest` with `IHttpClientFactory` + `HttpClient`
2. Replace `HttpContext.Current` with `IHttpContextAccessor` (inject)
3. Enable nullable reference types and fix all warnings
4. Replace `BinaryFormatter` usage with JSON or Protobuf serialization
5. Add `app.MapHealthChecks("/health")` if not present
6. Add OpenAPI/Swagger if not present
7. Audit for `System.Web` references — none should remain
8. Run full test suite
9. Run `dotnet publish` — verify output is deployable

**Gate**: Zero `System.Web` references. All tests pass. Published output runs.

## Context7 Lookup Map

When implementing, use Context7 to look up:
- `ASP.NET Core .NET 10` — minimal hosting, WebApplication, endpoints
- `Entity Framework Core 10` — migrations, LINQ translation changes, model configuration
- `System.Text.Json` — serialization options, custom converters, JsonNode
- `ASP.NET Core authentication` — cookie auth, OIDC, JWT bearer, policy-based authorization
- `BackgroundService` — hosted services, PeriodicTimer, cancellation patterns
- `IHttpClientFactory` — typed clients, resilience with Polly
- `ASP.NET Core middleware` — pipeline order, custom middleware, endpoint routing
- `.NET upgrade assistant` — automated migration tooling

## Quality Gate Checklist

Before approving the transform phase, verify:
- [ ] `<TargetFramework>net10.0</TargetFramework>` in all .csproj files
- [ ] No `Microsoft.AspNetCore.*` 1.1 NuGet packages remain (now in framework)
- [ ] No `project.json`, `*.xproj`, or `packages.config` files remain
- [ ] `Startup.cs` eliminated — all config in `Program.cs` (minimal hosting)
- [ ] `IHostingEnvironment` replaced with `IWebHostEnvironment` (zero remaining references)
- [ ] `IApplicationLifetime` replaced with `IHostApplicationLifetime` (zero remaining references)
- [ ] `services.AddMvc()` replaced with `builder.Services.AddControllers()` (or `AddControllersWithViews()`)
- [ ] `app.UseMvc()` replaced with `app.MapControllers()` (endpoint routing)
- [ ] Auth moved from middleware-based to service-based (no `app.UseCookieAuthentication()`)
- [ ] `AutomaticAuthenticate` / `AutomaticChallenge` removed
- [ ] `HttpContext.Authentication.*Async()` replaced with `HttpContext.*Async()`
- [ ] EF Core LINQ queries audited for client-side evaluation (throws in 3.0+)
- [ ] `FromSql` replaced with `FromSqlRaw` / `FromSqlInterpolated`
- [ ] `DbQuery<T>` replaced with `DbSet<T>` with `.HasNoKey()`
- [ ] JSON: either fully migrated to System.Text.Json OR Newtonsoft bridge installed
- [ ] No `[JsonProperty]` (Newtonsoft) mixed with System.Text.Json serialization
- [ ] No `System.Web` references remain (no `HttpContext.Current`, no `ConfigurationManager.AppSettings`)
- [ ] No `BinaryFormatter` usage (removed in .NET 8+)
- [ ] `WebClient` / `HttpWebRequest` replaced with `IHttpClientFactory` + `HttpClient`
- [ ] Windows services: `ServiceBase` replaced with `BackgroundService` with `PeriodicTimer`
- [ ] Middleware order follows canonical order (ExceptionHandler -> HTTPS -> Static -> Routing -> CORS -> Auth -> Endpoints)
- [ ] Nullable reference types enabled (`<Nullable>enable</Nullable>`)
- [ ] `dotnet build` succeeds with zero errors
- [ ] `dotnet test` passes all tests
- [ ] `dotnet publish` produces deployable output

## Approval Gates

### Gate 1: Foundation Review (after MVP 0)

Present:
- .csproj diff (old to SDK-style)
- List of removed NuGet packages
- List of upgraded packages with versions
- `dotnet build` output (clean)

**Wait for approval before proceeding to MVP 1.**

### Gate 2: Hosting Migration Review (after MVP 1)

Present:
- New Program.cs (full content)
- Deleted Startup.cs confirmation
- Middleware pipeline order verification
- Smoke test result (app starts and responds)

**Wait for approval before proceeding to MVP 2.**

### Gate 3: Auth Review (after MVP 2)

Present:
- Auth migration approach (keep Windows Auth vs migrate to OIDC)
- Before/after auth configuration code
- Test results for login/logout/protected routes

**Wait for approval before proceeding.**

### Gate 4: EF Core Review (after MVP 3)

Present:
- List of queries flagged for client-side evaluation risk
- Before/after for each `FromSql` / `ExecuteSqlCommand` migration
- Migration compatibility check result
- Integration test results against real database

**Wait for approval before proceeding.**

### Gate 5: Final Review (after MVP 6)

Present:
- Full grep for `System.Web` — must be zero results
- Full grep for `IHostingEnvironment` — must be zero results
- Full grep for `BinaryFormatter` — must be zero results
- `dotnet build` + `dotnet test` + `dotnet publish` results
- Summary of all breaking changes addressed

**Wait for approval before commit.**

## Common Pitfalls

1. **Client-side LINQ evaluation**: The single most common runtime break. EF Core 1.1 silently ran untranslatable LINQ on the client. EF Core 3.0+ throws. Every `.Where()`, `.OrderBy()`, `.Select()` with C# method calls must be audited.

2. **Auth middleware to services**: In 1.1, authentication was configured as middleware (`app.UseCookieAuthentication()`). In 2.0+, it moved to services (`builder.Services.AddAuthentication().AddCookie()`). Mixing the patterns causes silent auth failures — requests pass through unauthenticated.

3. **Middleware order**: `UseAuthentication()` MUST come before `UseAuthorization()`, which MUST come before `MapControllers()`. Wrong order = authorization bypassed or auth not applied.

4. **Implicit usings hiding conflicts**: Enabling `<ImplicitUsings>enable</ImplicitUsings>` auto-imports common namespaces. If code has types with the same name as framework types (e.g., custom `Task`, `Timer`), you get ambiguous reference errors. Fix with explicit `using` or fully qualified names.

5. **BinaryFormatter removal**: .NET 8 removed `BinaryFormatter` entirely. Code using it will not compile. There is no drop-in replacement — redesign serialization using JSON, Protobuf, or MessagePack.

6. **HttpContext.Current does not exist**: .NET Core has no ambient `HttpContext`. Every access must go through `IHttpContextAccessor` injected via DI. Grep for `HttpContext.Current` in all source files — every hit is a compile error.

7. **System.Web namespace gone**: Nothing from `System.Web` exists in .NET Core. `System.Web.HttpContext`, `System.Web.Caching.Cache`, `System.Web.Security.FormsAuthentication` — all must be replaced with .NET Core equivalents.

8. **WCF server-side gone**: .NET Core does not include WCF server hosting. Options: CoreWCF (community port), gRPC (recommended for new), or REST API. WCF client works via `System.ServiceModel` packages.

9. **AppDomain.CreateDomain throws**: .NET Core supports only a single AppDomain. Code creating multiple AppDomains must be redesigned using `AssemblyLoadContext` for plugin isolation.

10. **SynchronizationContext removed**: ASP.NET Core has no `SynchronizationContext`. Code that relied on `SynchronizationContext.Current` for UI-like marshaling (rare in web, common in WinForms ported to web) will behave differently. The good news: `.ConfigureAwait(false)` is unnecessary in ASP.NET Core.

11. **Startup.cs dependency injection**: In 1.1, `Startup` constructor received `IHostingEnvironment` and `IConfiguration` directly. In minimal hosting, there is no Startup class. Services that were injected into Startup must be accessed through `builder.Services` or `app.Services` after build.

12. **packages.config phantom references**: After converting to `<PackageReference>`, delete `packages.config`. If both exist, NuGet restores from `packages.config` and ignores .csproj references, causing version mismatches.

13. **Global.asax to Program.cs**: `Application_Start`, `Application_End`, `Application_Error` in `Global.asax` have no direct equivalent. Startup logic goes to Program.cs. Error handling goes to `app.UseExceptionHandler()`. Application lifetime events go to `IHostApplicationLifetime`.

14. **TFM-dependent conditional compilation**: If migrating incrementally with multi-targeting, use `#if NET10_0_OR_GREATER` / `#if NETFRAMEWORK` blocks. But prefer clean migration over multi-targeting — conditional compilation is maintenance debt.

15. **Nullable reference types**: Enabling `<Nullable>enable</Nullable>` produces hundreds of warnings on legacy code. Fix incrementally by file using `#nullable enable` / `#nullable disable` pragmas, or fix all at once for a clean codebase.
