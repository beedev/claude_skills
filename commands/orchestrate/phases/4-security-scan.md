# Orchestrate — Phase 4: Security Scan

Part of `/orchestrate`. Loaded on entering this phase; see the Workflow index in
`orchestrate.md` for the sequence.

**Mark Phase 4 in_progress.**

Get the diff against base:
```bash
git diff <base>...HEAD
```

Spawn a Security Scan agent — subagent_type: `general-purpose`:

```
You are a security engineer. Scan this diff for vulnerabilities.

Task context: <task>
Lane: <lane>
Diff:
<diff>

Active tool stack: <TOOL_STACK>
- Use seq for systematic analysis of each vulnerability category
- Use c7 to verify secure usage patterns for any libraries

## Scan Categories (OWASP Top 10 + Secrets)

1. **Injection** — SQL injection, NoSQL injection, command injection, LDAP injection
2. **Broken Authentication** — hardcoded credentials, weak session handling, missing auth checks
3. **Sensitive Data Exposure** — API keys, tokens, passwords, PII in logs, missing encryption
4. **XXE** — unsafe XML parsing, external entity processing
5. **Broken Access Control** — missing authorization, IDOR, privilege escalation paths
6. **Security Misconfiguration** — debug mode, default credentials, overly permissive CORS/headers
7. **XSS** — reflected, stored, DOM-based cross-site scripting
8. **Insecure Deserialization** — untrusted data deserialization, prototype pollution
9. **Known Vulnerabilities** — outdated dependencies with CVEs (check package files in diff)
10. **Insufficient Logging** — security events not logged, sensitive data in logs
11. **Secrets Detection** — API keys, tokens, passwords, private keys, connection strings in code or config

## Scan Rules

- Only scan code in the diff — not the entire codebase
- For each finding, report: Category, Severity (CRITICAL/HIGH/MEDIUM/LOW), File:Line, Description, Fix recommendation
- Classify as AUTO_FIX (safe to fix automatically) or MANUAL_REVIEW (needs human judgment)
- AUTO_FIX criteria: the fix is mechanical, isolated, and cannot change behavior beyond the security improvement (e.g., parameterizing a query, removing a hardcoded secret, adding input sanitization)
- MANUAL_REVIEW criteria: fix requires architectural decision, changes business logic, or has unclear scope

## Output Format

Return a structured report:
SCAN_RESULT: CLEAN | FINDINGS

If FINDINGS:
### Auto-Fixable
- [SEVERITY] Category — file:line — description — proposed fix

### Manual Review Required
- [SEVERITY] Category — file:line — description — why manual

### Summary
- Total findings: N
- Auto-fixable: N
- Manual review: N
- Critical/High count: N
```

**If CLEAN** — mark Phase 4 complete, proceed.

**If FINDINGS with auto-fixable issues:**

Spawn a Security Fix agent — subagent_type: `general-purpose`:

```
Apply these security fixes to the codebase:

<auto-fixable findings list>

Rules:
- One fix per finding — minimal, targeted changes
- Read each file before editing
- Do not refactor or change unrelated code
- Each fix must address exactly the vulnerability described
- Add a brief inline comment only for non-obvious security fixes
```

Commit:
```bash
git add -A && git commit -m "orchestrator(security): fix <N> auto-detected vulnerabilities"
```

Re-run the security scan on the new diff to confirm fixes landed. Maximum 2 fix cycles.

**If MANUAL_REVIEW findings remain with CRITICAL or HIGH severity:**

Hard gate — present findings to user via AskUserQuestion:
```
Security scan found <N> issue(s) requiring manual review:

<findings list>

These CRITICAL/HIGH issues must be resolved before shipping.
```
> Options: Fix now (pause orchestration) / Acknowledge risk and continue / Abort

If "Fix now": user fixes manually or provides guidance, then re-scan.
If "Acknowledge risk": document acknowledged risks in audit trail, proceed.
If "Abort": stop orchestration.

MEDIUM/LOW manual findings are documented in the audit trail but don't block.

**Mark Phase 4 complete.** Update ORCHESTRATOR_CONTEXT.md.

---

