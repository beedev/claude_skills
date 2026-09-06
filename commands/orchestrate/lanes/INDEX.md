# Orchestrate Lane Index

Lanes inject domain-specific knowledge into the orchestration pipeline.
Auto-detected by detect.md based on task keywords and context signals.
Multiple lanes can be active simultaneously.

## Available Lanes

| Lane | Triggers | File | Gate Type |
|------|----------|------|-----------|
| **Feature** | add, implement, build, create, new endpoint | `feature.md` | Module design (new modules) |
| **Bug Fix** | fix, bug, broken, error, failing, regression | `bugfix.md` | RCA (mandatory) |
| **Greenfield** | new project, scaffold, bootstrap, from scratch | `greenfield.md` | Architecture design |
| **Refactor** | refactor, restructure, clean up, extract | `refactor.md` | Refactor plan |
| **Performance** | slow, optimize, bottleneck, latency, profile | `performance.md` | Profile-first |
| **Security** | vulnerability, CVE, audit, harden, OWASP | `security.md` | Threat assessment |

## How Lanes Are Loaded

1. detect.md Step 3: Match task against trigger keywords + context signals
2. Lanes with confidence > 0.3 are activated
3. Multiple lanes can be active (e.g., bugfix + performance for "fix the slow query")
4. Primary lane (highest confidence) controls: foundation depth, validation criteria, approval gate type
5. Secondary lanes add their gate checks and quality standards

## What Each Lane Provides

- **CLI Intake**: Lane-specific questions asked before planning
- **Foundation Overrides**: How much context to load
- **Persona + MCP Preferences**: Which specialists and servers to activate
- **Approval Gates**: What needs approval before proceeding (RCA, design, architecture, etc.)
- **Generation Gates**: Lane-specific coding standards
- **Validation Criteria**: What "done" means for this task type
- **Quality Standards**: Lane-specific non-negotiables
- **Deploy Expectations**: Commit format, PR style

## Adding a New Lane

1. Create `<lane-name>.md` in this folder
2. Follow the structure of an existing lane (bugfix.md is the most comprehensive)
3. Include: detection triggers, CLI intake, approval gates, generation gates, validation criteria, quality standards
4. Update this INDEX.md
5. Update the Lane Auto-Detection table in orchestrate.md — that table is now the
   only place lanes are detected. The `lane-detect.sh` hook that used to inject a
   lane on every prompt was removed on 2026-09-06: it could name a lane but never
   invoke a skill, and it misread questions as bug reports.
