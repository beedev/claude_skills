# Orchestrate: Routing Intelligence

Tool, persona, and MCP server selection based on detection output.
Maps detected patterns to optimal execution configuration.

---

## Step 1 — Persona Auto-Activation

### Multi-Factor Scoring

- **Lane match** (40%): Lane → persona affinity (see matrix below)
- **Domain match** (30%): Domain keywords → persona specialty
- **Complexity** (20%): Higher complexity → more specialized personas
- **User history** (10%): Past preferences from learn.md

### Lane-Persona Affinity Matrix

| Lane | Primary Persona | Secondary Persona(s) |
|------|----------------|---------------------|
| `feature` | Domain-specific (frontend/backend) | architect (if complex) |
| `bugfix` | analyzer | domain-specific |
| `greenfield` | architect | domain-specific, scribe |
| `refactor` | refactorer | architect (if structural) |
| `performance` | performance | backend, analyzer |
| `security` | security | backend, analyzer |

**Bharath persona is ALWAYS the base layer** — quality gates, approval workflow, craftsmanship apply regardless of lane.

## Step 2 — MCP Server Selection

### Auto-Activation Rules

| Signal | Server | Confidence |
|--------|--------|------------|
| External library imports detected | Context7 | 90% |
| Complexity > 0.7, multi-step reasoning | Sequential | 85% |
| UI component creation/modification | Magic | 80% |
| E2E testing, browser validation | Playwright | 85% |
| `--no-mcp` flag | None | 100% (override) |

### Lane-MCP Preferences

| Lane | Primary MCP | Secondary MCP |
|------|------------|---------------|
| `feature` | Context7 (patterns) | Magic (if UI) |
| `bugfix` | Sequential (analysis) | Playwright (repro) |
| `greenfield` | Context7 (stack docs) | Sequential (architecture) |
| `refactor` | Sequential (analysis) | Context7 (patterns) |
| `performance` | Playwright (metrics) | Sequential (analysis) |
| `security` | Sequential (threat model) | Context7 (security patterns) |

## Step 3 — Tool Selection

### Base Tool Matrix

| Action Type | Primary Tools | When to Upgrade |
|-------------|--------------|-----------------|
| Analysis | Read, Grep, Glob | +Agent for open-ended search |
| Creation | Write, Edit | +Context7 for framework patterns |
| Modification | Edit, MultiEdit | +Sequential for complex refactors |
| Debugging | Grep, Read, Bash | +Playwright for browser repro |

### Thinking Depth Selection

| Complexity | Thinking Flag | Token Budget |
|------------|--------------|--------------|
| 0.0-0.3 | (none) | 5K |
| 0.3-0.5 | `--think` | 10K |
| 0.5-0.7 | `--think-hard` | 15K |
| 0.7-0.9 | `--think-hard` | 25K |
| 0.9-1.0 | `--ultrathink` | 32K+ |

## Step 4 — Flag Assignment

### Auto-Flags Based on Detection

```yaml
auto_flags:
  - condition: "complexity > 0.7 AND files > 20 AND operation_types > 2"
    flags: ["--wave-mode", "--adaptive-waves"]

  - condition: "directory_count > 7"
    flags: ["--delegate", "--parallel-dirs"]

  - condition: "context_usage > 75%"
    flags: ["--uc"]

  - condition: "lane = security OR production_deploy"
    flags: ["--validate", "--safe-mode"]

  - condition: "lane = refactor"
    flags: ["--validate"]
```

### Flag Precedence (highest wins)

1. Safety flags (`--safe-mode`) > optimization flags
2. Explicit user flags > auto-activation
3. `--no-mcp` overrides all MCP flags
4. Thinking depth: `--ultrathink` > `--think-hard` > `--think`
5. Scope: system > project > module > file

## Step 5 — Routing Decision Output

```yaml
routing_decision:
  personas: [bharath (base), <primary>, <secondary>]
  mcp_servers: [<selected servers>]
  tools: [<selected tools>]
  flags: [<auto-assigned flags>]
  thinking_depth: <level>
  delegation_needed: true/false  # if true, hand off to delegate.md
  token_budget: <estimated>
```

If `delegation_needed`: pass to delegate.md
Otherwise: proceed to execution with this configuration.

## Master Routing Table (Quick Reference)

| Pattern | Lane | Persona | MCP | Flags |
|---------|------|---------|-----|-------|
| "add feature X" | feature | domain-specific | Context7 | --think |
| "fix bug in X" | bugfix | analyzer | Sequential | --think |
| "build new project" | greenfield | architect | Context7+Seq | --ultrathink |
| "refactor X" | refactor | refactorer | Sequential | --validate |
| "optimize X" | performance | performance | Playwright | --think-hard |
| "security audit" | security | security | Sequential | --ultrathink, --validate |
| "large system change" | (detected) | (detected) | All needed | --wave-mode, --delegate |
