# Migration Lane Index

Lanes inject domain-specific knowledge into the migration pipeline.
Auto-detected by `/migrate init` based on source language and framework.
Multiple lanes can be active simultaneously.

## Available Lanes

| Lane | Source | Target | File | Confidence Trigger |
|------|--------|--------|------|--------------------|
| **Mainframe** | COBOL, PL/1, JCL, CICS | Java, Python, .NET | `mainframe.md` | cobol/pli/jcl files detected |
| **Mainframe Transform** | (sub-lane) | — | `mainframe-transform.md` | Loaded during `/migrate run` |
| **Mainframe Compare** | (sub-lane) | — | `mainframe-compare.md` | Loaded during `/migrate compare` |
| **.NET Upgrade** | .NET Framework 4.6, ASP.NET Core 1.x-3.x | .NET 10 | `dotnet-upgrade.md` | csharp + old TFMs detected |
| **SQL Server → PostgreSQL** | SQL Server, T-SQL | PostgreSQL, Cloud SQL | `sqlserver-to-postgres.md` | sql stored_procedures detected |
| **Stored Proc → ORM** | Stored Procedures, functions, triggers, views (T-SQL / MySQL / PostgreSQL / **Oracle PL/SQL** incl. packages + `DBMS_METADATA` export dumps) | Spring Data JPA / EF Core / Django / SQLAlchemy | `storedproc.md` | `stored_procedure`/`sql_function`/`trigger`/`view` units detected; branch on `unit_metadata.dialect` |
| **Struts → Spring Boot** | Apache Struts 1.x/2.x | Spring Boot (current stable, via Spring Initializr) (+ Thymeleaf or React/Angular/Next.js) | `struts.md` | struts config detected |
| **PHP → Spring Boot** | PHP, Laravel, Blade, legacy procedural PHP | Spring Boot (current stable, via Spring Initializr) (+ Thymeleaf or React/Angular/Next.js) | `php-to-springboot.md` | php files + target mentions Spring |
| **MySQL → PostgreSQL** | MySQL/MariaDB schema + app SQL | PostgreSQL | `mysql-to-postgres.md` | table units dialect=mysql + target mentions Postgres |
| **Microservices Decomposition** | any monolith targeting Spring Boot | per-service Spring Boot + gateway + Pub/Sub | `microservices-decomposition.md` | **gate-activated**: `backend_architecture: microservices` (Backend Architecture Gate) |
| **VB.NET → C#** | VB.NET, WebForms | C# ASP.NET Core MVC | `vbnet.md` | vbnet files detected |
| **VBScript → PowerShell** | VBScript, WSH (`.vbs`/`.wsf`/`.vbe`) | PowerShell 5.1 / 7 | `vbscript-to-powershell.md` | vbscript files detected (deprecated in Windows; PowerShell is the sanctioned replacement) |
| **webMethods → Boomi** | webMethods IS (flow services, adapters, triggers) | Dell Boomi iPaaS | `webmethods.md` | language=webmethods detected |
| **COBOL → PL/I** | COBOL programs, copybooks | Enterprise PL/I (z/OS) | `cobol-to-pli.md` | cobol files + target=PL/I |

## How Lanes Are Loaded

1. `/migrate init` Step 3: `codeloom_get_project_intel` returns `detected_lanes`
   (lanes without a CodeLoom registry entry — e.g., PHP → Spring Boot — are detected skill-side from `file_breakdown` + repo markers instead)
2. Lanes with confidence > 0.3 are activated
3. Multiple lanes can be active (e.g., mainframe + stored procs for COBOL+DB2; or `storedproc` + an **engine** lane — `mysql-to-postgres` / `sqlserver-to-postgres` — co-activated by `unit_metadata.dialect` when the DB engine also changes)
4. Each lane provides: transform tables, quality gates, per-MVP guidance, approval gates

## Adding a New Lane

1. Create `<lane-name>.md` in this folder
2. Follow the structure of an existing lane (mainframe.md is the most comprehensive)
3. Add detection triggers + transform tables + quality gates + per-MVP guidance
4. Update this INDEX.md
5. Update `migrate.md` dispatcher's Lane Auto-Detection table
