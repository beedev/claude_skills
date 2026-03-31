# Lane Knowledge: .NET Framework 4.6.2 / ASP.NET Core 1.1 → .NET 10

Framework-specific migration guidance for upgrading legacy .NET applications
(.NET Framework 4.6.2, ASP.NET Core 1.1) to .NET 10 with modern hosting,
minimal APIs, System.Text.Json, and current platform conventions.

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
7. Verify middleware order matches canonical order (see Middleware section)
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
6. If AD auth: evaluate OIDC migration (see Auth Decision Tree)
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
7. Audit ALL LINQ queries for client-side evaluation (CRITICAL — see EF Core section)
8. Run `dotnet ef migrations add UpgradeCheck` — verify model snapshot compatibility
9. Run integration tests against actual database

**Gate**: All EF queries execute without `InvalidOperationException`. Migrations apply cleanly.

### MVP 4: JSON Serialization

**Purpose**: Migrate from Newtonsoft.Json to System.Text.Json (or bridge).

**Tasks**:
1. Decide: full migration to System.Text.Json OR keep Newtonsoft bridge (see JSON Decision)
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
