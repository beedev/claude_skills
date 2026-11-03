# .NET upgrade — core transform tables

The dotnet-upgrade lane loads this file at `/migrate run` Step 4 (transform), when rewriting each area of the application to .NET 10.

## Contents
1. Core Transform Table: Project Structure — packages.config/old csproj → SDK-style project
2. Core Transform Table: Hosting & Startup — Startup + Program → minimal hosting, with the migration pattern
3. Core Transform Table: MVC & Controllers — controller, filter and formatter changes
4. Core Transform Table: Dependency Injection — container and registration changes
5. Core Transform Table: Authentication & Authorization — auth changes and the auth decision tree
6. Core Transform Table: Entity Framework Core — EF changes, including the client-evaluation breaking change
7. Core Transform Table: JSON Serialization — Newtonsoft → System.Text.Json and the JSON decision
8. Core Transform Table: Windows Service -> BackgroundService — service hosting and the BackgroundService pattern
9. Core Transform Table: NuGet Package Cleanup — packages to drop or replace, SDK-style csproj template
10. Core Transform Table: Middleware & Pipeline — middleware changes and the canonical order
11. Core Transform Table: Configuration — web.config/app.config → appsettings and options
12. Core Transform Table: Logging — logging provider changes
13. Core Transform Table: Miscellaneous Breaking Changes — other breaking changes between versions

## Core Transform Table: Project Structure

| Legacy (.NET Framework / ASP.NET Core 1.1) | .NET 10 Equivalent | Notes |
|---------------------------------------------|---------------------|-------|
| `project.json` | SDK-style `.csproj` | Delete project.json + project.lock.json after migration |
| `*.xproj` | SDK-style `.csproj` | VS2015 project format — delete entirely |
| `packages.config` | `<PackageReference>` in .csproj | Run `dotnet list package --outdated` after conversion |
| `global.json` sdk version `1.0.0-*` | `global.json` sdk version `10.0.xxx` | Pin to specific SDK version |
| `web.config` (`<appSettings>`) | `appsettings.json` + `IConfiguration` | web.config still needed for IIS hosting only |
| `web.config` (`<connectionStrings>`) | `appsettings.json` `"ConnectionStrings"` section | Use `builder.Configuration.GetConnectionString("Name")` |
| `web.config` (`<system.web>`) | Program.cs middleware pipeline | Authentication, authorization, custom errors |
| `Properties/launchSettings.json` | `Properties/launchSettings.json` (updated) | Update `applicationUrl` ports, remove IIS Express profiles if not needed |
| `bundleconfig.json` | Vite / webpack / esbuild | Or remove if SPA frontend handles bundling |
| `Startup.cs` + `Program.cs` (two files) | Single `Program.cs` (minimal hosting) | See Hosting section below |
| `appsettings.json` with `"Logging": { "IncludeScopes": false }` | `appsettings.json` with modern `"Logging"` config | `IncludeScopes` removed in .NET 2.0+ |

## Core Transform Table: Hosting & Startup

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `WebHost.CreateDefaultBuilder(args)` | `WebApplication.CreateBuilder(args)` | Returns `WebApplicationBuilder`, not `IWebHostBuilder` |
| `IWebHostBuilder` | `WebApplicationBuilder` | Completely different type — no cast, full rewrite |
| `.UseStartup<Startup>()` | (inline in Program.cs) | Startup class eliminated — services + middleware in Program.cs |
| `Startup(IConfiguration configuration)` | `var builder = WebApplication.CreateBuilder(args);` | Configuration available as `builder.Configuration` |
| `Startup.ConfigureServices(IServiceCollection services)` | `builder.Services.*` in Program.cs | Same DI registrations, different location |
| `Startup.Configure(IApplicationBuilder app)` | `var app = builder.Build();` then `app.*` | Middleware pipeline moves to Program.cs |
| `IHostingEnvironment` | `IWebHostEnvironment` | `IHostingEnvironment` removed in .NET 3.0 |
| `IApplicationLifetime` | `IHostApplicationLifetime` | Renamed in .NET 3.0 |
| `.UseUrls("http://+:5000")` | `builder.WebHost.UseUrls(...)` or Kestrel config | Or use `ASPNETCORE_URLS` env var |
| `app.UseStaticFiles()` | `app.UseStaticFiles()` | Same — but ensure `wwwroot` exists |
| `app.UseDeveloperExceptionPage()` | `if (app.Environment.IsDevelopment()) app.UseDeveloperExceptionPage();` | Same, but gated behind environment check |
| `app.UseExceptionHandler("/Error")` | `app.UseExceptionHandler("/Error")` | Same |
| `app.UseHsts()` | `app.UseHsts()` | Same — add if not present |

### Minimal Hosting Migration Pattern

**Before** (ASP.NET Core 1.1 — two files):
```csharp
// Program.cs
public class Program
{
    public static void Main(string[] args)
    {
        var host = new WebHostBuilder()
            .UseKestrel()
            .UseContentRoot(Directory.GetCurrentDirectory())
            .UseStartup<Startup>()
            .Build();
        host.Run();
    }
}

// Startup.cs
public class Startup
{
    public Startup(IHostingEnvironment env)
    {
        var builder = new ConfigurationBuilder()
            .SetBasePath(env.ContentRootPath)
            .AddJsonFile("appsettings.json", optional: false, reloadOnChange: true)
            .AddEnvironmentVariables();
        Configuration = builder.Build();
    }

    public IConfigurationRoot Configuration { get; }

    public void ConfigureServices(IServiceCollection services) { /* DI */ }
    public void Configure(IApplicationBuilder app, IHostingEnvironment env) { /* middleware */ }
}
```

**After** (.NET 10 — single Program.cs):
```csharp
var builder = WebApplication.CreateBuilder(args);

// === Services (was ConfigureServices) ===
builder.Services.AddControllers();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();
// ... all other DI registrations

var app = builder.Build();

// === Middleware (was Configure) ===
if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.UseHttpsRedirection();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();

app.Run();
```

## Core Transform Table: MVC & Controllers

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `services.AddMvc()` | `builder.Services.AddControllers()` | Or `AddControllersWithViews()` if using Razor views |
| `services.AddMvcCore()` | `builder.Services.AddControllers()` | `AddMvcCore()` still exists but rarely needed |
| `app.UseMvc()` | `app.MapControllers()` | Endpoint routing replaced `UseMvc()` in .NET 3.0 |
| `app.UseMvc(routes => { routes.MapRoute(...) })` | `app.MapControllerRoute(...)` or attribute routing | Convention routing moved to endpoint routing |
| `app.UseMvcWithDefaultRoute()` | `app.MapDefaultControllerRoute()` | Shorthand for `{controller=Home}/{action=Index}/{id?}` |
| `[HttpPost] public IActionResult Create([FromBody] Model m)` | Same syntax | No change — attribute routing is stable |
| `return Json(data)` | `return Ok(data)` or `Results.Json(data)` | `Json()` still works but `Ok()` is idiomatic |
| `return new JsonResult(data)` | `return Ok(data)` | Prefer `Ok()` for content negotiation |
| `JsonOutputFormatter` (Newtonsoft) | `SystemTextJsonOutputFormatter` | See JSON section |
| `services.AddMvc().AddJsonOptions(opt => ...)` | `builder.Services.AddControllers().AddJsonOptions(opt => ...)` | Options API is System.Text.Json now |
| `[Produces("application/json")]` | `[Produces("application/json")]` | Same |
| `IUrlHelper` injection | `LinkGenerator` injection | `IUrlHelper` still works but `LinkGenerator` is preferred |
| `app.UseRouter(...)` | `app.UseRouting()` + endpoint routing | Router middleware replaced |
| `[Route("api/[controller]")]` | `[Route("api/[controller]")]` | Same — attribute routing unchanged |
| `Controller` base class | `ControllerBase` (API) or `Controller` (views) | Use `ControllerBase` for pure API controllers |
| `ObjectResult` with formatters | Content negotiation built-in | Same mechanism, cleaner API |

## Core Transform Table: Dependency Injection

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `services.AddTransient<IFoo, Foo>()` | `builder.Services.AddTransient<IFoo, Foo>()` | Same API, different location (Program.cs vs Startup.cs) |
| `services.AddScoped<IFoo, Foo>()` | `builder.Services.AddScoped<IFoo, Foo>()` | Same |
| `services.AddSingleton<IFoo, Foo>()` | `builder.Services.AddSingleton<IFoo, Foo>()` | Same |
| `services.AddSingleton<IFoo>(new Foo())` | `builder.Services.AddSingleton<IFoo>(new Foo())` | Same — instance registration |
| `services.Configure<MyOptions>(Configuration.GetSection("MyOptions"))` | `builder.Services.Configure<MyOptions>(builder.Configuration.GetSection("MyOptions"))` | Configuration source changes |
| `IOptions<T>` injection | `IOptions<T>` / `IOptionsSnapshot<T>` / `IOptionsMonitor<T>` | Same — prefer `IOptionsSnapshot` for scoped |
| Constructor injection in Startup | Constructor injection in services | Startup constructor DI no longer needed |
| `services.BuildServiceProvider()` (anti-pattern) | Remove — let framework build | Was always an anti-pattern, now enforced |
| `IServiceProvider` manual resolution | `IServiceProvider` via DI | Same, but prefer constructor injection |

## Core Transform Table: Authentication & Authorization

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `services.AddAuthentication()` | `builder.Services.AddAuthentication()` | Same API |
| `.AddCookie(CookieAuthenticationDefaults.AuthenticationScheme, ...)` | `.AddCookie(...)` | Scheme name optional — defaults to `"Cookies"` |
| `.AddOpenIdConnect(...)` | `.AddOpenIdConnect(...)` | Same — but update `Microsoft.AspNetCore.Authentication.OpenIdConnect` package |
| `AutomaticAuthenticate = true` | Removed — middleware always authenticates | `AutomaticAuthenticate` removed in 2.0 |
| `AutomaticChallenge = true` | Removed — use `[Authorize]` or explicit `Challenge()` | `AutomaticChallenge` removed in 2.0 |
| `app.UseIdentity()` | `app.UseAuthentication()` + `app.UseAuthorization()` | `UseIdentity()` removed in 2.0 |
| `app.UseCookieAuthentication(new CookieAuthenticationOptions {...})` | `builder.Services.AddAuthentication().AddCookie(options => {...})` | Middleware-based to service-based in 2.0 |
| `app.UseOpenIdConnectAuthentication(new OpenIdConnectOptions {...})` | `builder.Services.AddAuthentication().AddOpenIdConnect(options => {...})` | Same pattern shift |
| `HttpContext.Authentication.SignInAsync(...)` | `HttpContext.SignInAsync(...)` | Extension methods moved in 2.0 |
| `HttpContext.Authentication.SignOutAsync(...)` | `HttpContext.SignOutAsync(...)` | Extension methods moved |
| `HttpContext.Authentication.ChallengeAsync(...)` | `HttpContext.ChallengeAsync(...)` | Extension methods moved |
| AD / LDAP authentication | OIDC / IAP / Azure AD | Windows Auth still supported but OIDC preferred |
| `services.AddAuthorization(options => { options.AddPolicy(...) })` | `builder.Services.AddAuthorization(options => { options.AddPolicy(...) })` | Same API |
| `[Authorize(Roles = "Admin")]` | `[Authorize(Roles = "Admin")]` or `[Authorize(Policy = "AdminPolicy")]` | Same — policy-based preferred |
| `ClaimsPrincipal` / `HttpContext.User` | `HttpContext.User` | Same |

### Auth Migration Decision Tree

```
Source uses Windows Authentication / AD?
  -> If internal app staying on Windows: Keep Windows Auth, add [Negotiate] scheme
  -> If moving to cloud / Linux: Migrate to OIDC (Azure AD, Keycloak, Auth0)
  -> If moving to IAP (GCP/AWS): Use IAP headers + JWT validation

Source uses Cookie auth?
  -> Keep cookie auth, update to .NET 10 cookie options
  -> Add SameSite=Lax (or Strict), Secure=true, HttpOnly=true

Source uses JWT Bearer?
  -> Update to builder.Services.AddAuthentication().AddJwtBearer(...)
  -> Validate issuer, audience, signing key
```

## Core Transform Table: Entity Framework Core

| EF Core 1.1 | EF Core 10 | Notes |
|-------------|------------|-------|
| `Microsoft.EntityFrameworkCore` 1.1.x | `Microsoft.EntityFrameworkCore` 10.x | Major version jump — many breaking changes |
| `services.AddDbContext<MyDbContext>(opt => opt.UseSqlServer(...))` | `builder.Services.AddDbContext<MyDbContext>(opt => opt.UseSqlServer(...))` | Same API, different location |
| `UseSqlServer(connectionString)` | `UseNpgsql(connectionString)` (if switching to Postgres) | Requires `Npgsql.EntityFrameworkCore.PostgreSQL` package |
| `DbContext.Database.Migrate()` | `DbContext.Database.Migrate()` | Same — but prefer CLI: `dotnet ef database update` |
| `.Include(x => x.Related)` | `.Include(x => x.Related)` | Same |
| `.ThenInclude(x => x.Nested)` | `.ThenInclude(x => x.Nested)` | Same |
| `DbSet<T>.Add(entity)` | `DbSet<T>.Add(entity)` | Same |
| `DbSet<T>.Remove(entity)` | `DbSet<T>.Remove(entity)` | Same |
| `SaveChanges()` / `SaveChangesAsync()` | `SaveChanges()` / `SaveChangesAsync()` | Same |
| `HasIndex(e => e.Property)` | `HasIndex(e => e.Property)` | Same |
| `.ForSqlServerHasColumnType("nvarchar(max)")` | `.HasColumnType("nvarchar(max)")` | Provider-specific methods removed in EF Core 3.0 |
| `DbContext.ChangeTracker.QueryTrackingBehavior = NoTracking` | `DbContext.ChangeTracker.QueryTrackingBehavior = NoTracking` | Same — or configure globally |
| Client-side evaluation (silent) | Server-side evaluation (throws) | CRITICAL: EF Core 3.0+ throws on client eval. Fix LINQ queries. |
| `DbQuery<T>` | `DbSet<T>` with `.HasNoKey()` | `DbQuery` removed in EF Core 3.0 |
| `IEntityTypeConfiguration<T>` | `IEntityTypeConfiguration<T>` | Same |
| `.HasOne(x => x.Nav).WithMany()` | `.HasOne(x => x.Nav).WithMany()` | Same |
| Lazy loading (off by default) | Lazy loading (optional, off by default) | Must install `Microsoft.EntityFrameworkCore.Proxies` |
| `FromSql("SELECT...")` | `FromSqlRaw("SELECT...")` or `FromSqlInterpolated($"SELECT...")` | `FromSql()` renamed in EF Core 3.0 |
| `ExecuteSqlCommand(...)` | `ExecuteSqlRaw(...)` or `ExecuteSqlInterpolated(...)` | Renamed in EF Core 3.0 |

### EF Core Client Evaluation (CRITICAL Breaking Change)

EF Core 1.1 silently evaluated LINQ expressions client-side when it could not translate to SQL.
EF Core 3.0+ throws `InvalidOperationException` instead.

**Detection**: Search for complex LINQ queries with:
- `.Where()` containing C# methods (string manipulation, custom functions)
- `.OrderBy()` with computed expressions
- `.Select()` projections calling instance methods

**Fix pattern**:
```csharp
// BROKEN in EF Core 3.0+  (client eval throws)
var results = db.Users.Where(u => u.Name.CustomNormalize() == input).ToList();

// FIX: materialize first, then filter
var results = db.Users.AsEnumerable().Where(u => u.Name.CustomNormalize() == input).ToList();

// BETTER FIX: rewrite to be translatable
var results = db.Users.Where(u => u.NormalizedName == input.ToUpper()).ToList();
```

## Core Transform Table: JSON Serialization

| ASP.NET Core 1.1 (Newtonsoft.Json) | .NET 10 (System.Text.Json) | Notes |
|------------------------------------|----------------------------|-------|
| `Newtonsoft.Json` default | `System.Text.Json` default | System.Text.Json is default since .NET 3.0 |
| `[JsonProperty("name")]` | `[JsonPropertyName("name")]` | Namespace: `System.Text.Json.Serialization` |
| `[JsonIgnore]` | `[JsonIgnore]` | Same attribute name, different namespace |
| `[JsonConverter(typeof(...))]` | `[JsonConverter(typeof(...))]` | Custom converters have different base class |
| `JsonConvert.SerializeObject(obj)` | `JsonSerializer.Serialize(obj)` | Static method |
| `JsonConvert.DeserializeObject<T>(json)` | `JsonSerializer.Deserialize<T>(json)` | Static method |
| `JObject.Parse(json)` | `JsonDocument.Parse(json)` | `JsonDocument` is read-only, disposable |
| `JObject["key"]` | `jsonDoc.RootElement.GetProperty("key")` | Different traversal API |
| `JArray` | `JsonElement` with `EnumerateArray()` | No direct `JArray` equivalent |
| `NullValueHandling.Ignore` | `DefaultIgnoreCondition = WhenWritingNull` | In `JsonSerializerOptions` |
| `ReferenceLoopHandling.Ignore` | `ReferenceHandler = ReferenceHandler.IgnoreCycles` | Added in .NET 6 |
| `CamelCasePropertyNamesContractResolver` | `PropertyNamingPolicy = JsonNamingPolicy.CamelCase` | camelCase is default in ASP.NET Core |
| `services.AddMvc().AddJsonOptions(opt => { opt.SerializerSettings.* })` | `builder.Services.AddControllers().AddJsonOptions(opt => { opt.JsonSerializerOptions.* })` | Different options type |
| `StringEnumConverter` | `JsonStringEnumConverter` | Namespace: `System.Text.Json.Serialization` |
| `[JsonExtensionData]` | `[JsonExtensionData]` | Same — must be `Dictionary<string, JsonElement>` |
| Dynamic / `ExpandoObject` | `JsonElement` or `JsonNode` (.NET 6+) | `JsonNode` is mutable, `JsonDocument` is read-only |

### JSON Migration Decision

```
Does the codebase heavily use JObject/JArray/dynamic JSON manipulation?
  -> YES, extensively: Keep Newtonsoft.Json alongside System.Text.Json
    - Install Microsoft.AspNetCore.Mvc.NewtonsoftJson
    - builder.Services.AddControllers().AddNewtonsoftJson()
    - Migrate incrementally file-by-file
  -> NO, mostly DTOs with attributes: Migrate fully to System.Text.Json
    - Search-replace [JsonProperty] -> [JsonPropertyName]
    - Replace JsonConvert.* with JsonSerializer.*
    - Replace JObject usage with JsonDocument or JsonNode
```

## Core Transform Table: Windows Service -> BackgroundService

| .NET Framework ServiceBase | .NET 10 BackgroundService | Notes |
|---------------------------|---------------------------|-------|
| `ServiceBase` class | `BackgroundService` class | Namespace: `Microsoft.Extensions.Hosting` |
| `OnStart(string[] args)` | `ExecuteAsync(CancellationToken stoppingToken)` | Async, cancellation-aware |
| `OnStop()` | Override `StopAsync(CancellationToken)` or check `stoppingToken` | Cooperative cancellation |
| `OnPause()` / `OnContinue()` | No direct equivalent | Implement custom pause via `CancellationTokenSource` |
| `System.Timers.Timer` | `PeriodicTimer` (.NET 6+) | Async-native, no thread pool callbacks |
| `ServiceInstaller` / `installutil.exe` | `builder.Host.UseWindowsService()` or `UseSystemd()` | Or deploy as container |
| `EventLog.WriteEntry(...)` | `ILogger<T>.Log*(...)` | Use structured logging |
| `Thread.Sleep(interval)` | `await Task.Delay(interval, stoppingToken)` | CRITICAL: Never block in async context |
| Multiple services in one exe | Multiple `IHostedService` registrations | `builder.Services.AddHostedService<T>()` |
| `ServiceBase.Run(services)` | `app.Run()` or `host.Run()` | Generic host handles lifecycle |

### BackgroundService Pattern

```csharp
// .NET 10 BackgroundService
public class MyWorker : BackgroundService
{
    private readonly ILogger<MyWorker> _logger;
    private readonly IServiceScopeFactory _scopeFactory;

    public MyWorker(ILogger<MyWorker> logger, IServiceScopeFactory scopeFactory)
    {
        _logger = logger;
        _scopeFactory = scopeFactory;
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMinutes(5));

        while (await timer.WaitForNextTickAsync(stoppingToken))
        {
            try
            {
                using var scope = _scopeFactory.CreateScope();
                var service = scope.ServiceProvider.GetRequiredService<IMyService>();
                await service.DoWorkAsync(stoppingToken);
            }
            catch (Exception ex) when (ex is not OperationCanceledException)
            {
                _logger.LogError(ex, "Error in worker cycle");
            }
        }
    }
}

// Registration in Program.cs
builder.Services.AddHostedService<MyWorker>();
```

## Core Transform Table: NuGet Package Cleanup

| ASP.NET Core 1.1 Package | .NET 10 Status | Action |
|--------------------------|----------------|--------|
| `Microsoft.AspNetCore` | Built into framework | REMOVE — included in framework reference |
| `Microsoft.AspNetCore.Hosting` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Server.Kestrel` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Mvc` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Mvc.Core` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.StaticFiles` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Diagnostics` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Authentication.Cookies` | Built into framework | REMOVE |
| `Microsoft.AspNetCore.Authentication.OpenIdConnect` | Built into framework | REMOVE |
| `Microsoft.Extensions.Configuration` | Built into framework | REMOVE |
| `Microsoft.Extensions.Configuration.Json` | Built into framework | REMOVE |
| `Microsoft.Extensions.Configuration.EnvironmentVariables` | Built into framework | REMOVE |
| `Microsoft.Extensions.DependencyInjection` | Built into framework | REMOVE |
| `Microsoft.Extensions.Logging` | Built into framework | REMOVE |
| `Microsoft.Extensions.Logging.Console` | Built into framework | REMOVE |
| `Microsoft.Extensions.Options.ConfigurationExtensions` | Built into framework | REMOVE |
| `Microsoft.EntityFrameworkCore` 1.1.x | Upgrade to 10.x | `dotnet add package Microsoft.EntityFrameworkCore --version 10.*` |
| `Microsoft.EntityFrameworkCore.SqlServer` | Upgrade to 10.x (or switch to Npgsql) | Check DB provider lane |
| `Microsoft.EntityFrameworkCore.Tools` | Upgrade to 10.x | |
| `Newtonsoft.Json` | Replace with System.Text.Json OR keep + bridge | See JSON section |
| `AutoMapper` | Replace with manual mapping or Mapperly (source gen) | AutoMapper still works but Mapperly is faster |
| `Swashbuckle.AspNetCore` | Upgrade or replace with `Microsoft.AspNetCore.OpenApi` | .NET 9+ has built-in OpenAPI |

### SDK-style .csproj Template

```xml
<Project Sdk="Microsoft.NET.Sdk.Web">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
  </PropertyGroup>

  <ItemGroup>
    <!-- Only packages NOT included in the framework -->
    <PackageReference Include="Microsoft.EntityFrameworkCore" Version="10.*" />
    <PackageReference Include="Npgsql.EntityFrameworkCore.PostgreSQL" Version="10.*" />
    <PackageReference Include="Serilog.AspNetCore" Version="9.*" />
    <!-- DO NOT add Microsoft.AspNetCore.* packages — they are in the framework -->
  </ItemGroup>
</Project>
```

## Core Transform Table: Middleware & Pipeline

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `app.UseMiddleware<T>()` | `app.UseMiddleware<T>()` | Same |
| Custom middleware class with `Invoke(HttpContext)` | Same, but prefer `InvokeAsync(HttpContext)` | Async convention |
| `app.Use(async (context, next) => { ... })` | Same | Inline middleware unchanged |
| `app.Map("/path", subApp => { ... })` | `app.Map("/path", subApp => { ... })` | Same |
| `app.UseResponseCaching()` | `app.UseOutputCache()` | Output caching replaced response caching in .NET 7 |
| `app.UseCors()` before `UseMvc()` | `app.UseCors()` before `MapControllers()` | Order matters — CORS before routing |
| `app.UseSession()` | `app.UseSession()` | Same — requires `builder.Services.AddDistributedMemoryCache()` + `AddSession()` |
| `IMiddleware` (factory-based) | `IMiddleware` | Same |
| `RequestDelegate` | `RequestDelegate` | Same |
| `HttpContext.Request.Body` (non-rewinding) | `app.Use(async (ctx, next) => { ctx.Request.EnableBuffering(); ... })` | Must enable buffering to read body multiple times |

### Middleware Order (.NET 10)

```csharp
// CRITICAL: Order matters. This is the canonical order.
app.UseExceptionHandler("/Error");
app.UseHsts();                        // HTTPS strict transport
app.UseHttpsRedirection();
app.UseStaticFiles();
app.UseRouting();                     // implicit in .NET 6+ but explicit is clearer
app.UseCors("PolicyName");
app.UseAuthentication();
app.UseAuthorization();
app.UseOutputCache();                 // after auth, before endpoints
app.MapControllers();
app.MapHealthChecks("/health");
```

## Core Transform Table: Configuration

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `new ConfigurationBuilder().SetBasePath(env.ContentRootPath).AddJsonFile(...)` | `builder.Configuration` (pre-configured) | Builder auto-loads appsettings.json + env vars |
| `Configuration["Key"]` | `builder.Configuration["Key"]` | Same indexer API |
| `Configuration.GetSection("Section")` | `builder.Configuration.GetSection("Section")` | Same |
| `Configuration.GetSection("Section").Bind(options)` | `builder.Services.Configure<T>(builder.Configuration.GetSection("Section"))` | Prefer options pattern |
| `IConfigurationRoot` | `IConfiguration` | Use `IConfiguration` interface, not root |
| `AddInMemoryCollection(dict)` | `builder.Configuration.AddInMemoryCollection(dict)` | Same |
| `AddCommandLine(args)` | Auto-included by `CreateBuilder(args)` | No manual registration needed |
| `AddUserSecrets<Startup>()` | Auto-included in Development | No manual registration in dev environment |
| Secret values in `web.config` | `dotnet user-secrets` or Azure Key Vault | NEVER store secrets in appsettings.json |

## Core Transform Table: Logging

| ASP.NET Core 1.1 | .NET 10 | Notes |
|-------------------|---------|-------|
| `ILoggerFactory.AddConsole()` | Built into `CreateBuilder` | Remove manual provider registration |
| `ILoggerFactory.AddDebug()` | Built into `CreateBuilder` | Remove |
| `loggerFactory.AddConsole(Configuration.GetSection("Logging"))` | Configure in appsettings.json `"Logging"` section | Auto-loaded |
| `ILogger<T>` injection | `ILogger<T>` injection | Same |
| `_logger.LogInformation("msg")` | `_logger.LogInformation("msg")` | Same |
| Custom `ILoggerProvider` | Custom `ILoggerProvider` | Same interface |
| NLog / Serilog 1.x integration | NLog / Serilog 4.x+ integration | Update packages, use `builder.Host.UseSerilog(...)` |

## Core Transform Table: Miscellaneous Breaking Changes

| ASP.NET Core 1.1 / .NET Framework | .NET 10 | Notes |
|------------------------------------|---------|-------|
| `System.Web.HttpContext` | No equivalent — use DI | `System.Web` does not exist in .NET Core/10 |
| `HttpContext.Current` (static) | Inject `IHttpContextAccessor` | Register: `builder.Services.AddHttpContextAccessor()` |
| `ConfigurationManager.AppSettings["key"]` | `IConfiguration["key"]` via DI | `ConfigurationManager` exists in .NET but is not recommended |
| `System.Web.Caching.Cache` | `IMemoryCache` / `IDistributedCache` | `builder.Services.AddMemoryCache()` |
| `Thread.CurrentPrincipal` | `HttpContext.User` via `IHttpContextAccessor` | Thread-static to request-scoped |
| `System.Drawing` | `SkiaSharp` or `ImageSharp` | `System.Drawing` requires Windows (libgdiplus on Linux) |
| `WebClient` / `HttpWebRequest` | `HttpClient` via `IHttpClientFactory` | `builder.Services.AddHttpClient()` |
| `BinaryFormatter` | REMOVED (.NET 8+) — use `System.Text.Json` or Protobuf | Security vulnerability — hard removal |
| `DataTable` / `DataSet` | Use EF Core entities or POCOs | `DataTable` still exists but discouraged |
| `System.Security.Cryptography` (older APIs) | Updated crypto APIs | `RNGCryptoServiceProvider` -> `RandomNumberGenerator` |
| `Assembly.LoadFile` / `Assembly.LoadFrom` | `AssemblyLoadContext` | Plugin loading modernized |
| `AppDomain.CreateDomain` | Single AppDomain in .NET Core+ | `AppDomain` exists but `CreateDomain` throws |
| `Remoting` | gRPC or HTTP | .NET Remoting not available in .NET Core+ |
| `WCF` (server) | gRPC, REST, or CoreWCF | CoreWCF for lift-and-shift, gRPC for new |
| `SynchronizationContext` in ASP.NET | No `SynchronizationContext` | CRITICAL: No deadlocks from `.Result` but still avoid blocking |
