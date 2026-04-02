# Orchestrate Lane: Security

Audit, harden, and verify. Defense in depth.
**Bharath base layer active**: Security is non-negotiable. No shortcuts. No "good enough."

---

## Detection

```yaml
triggers: ["vulnerability", "CVE", "audit", "harden", "OWASP", "auth", "encrypt", "XSS", "injection", "CSRF"]
context_signals: ["security scan results", "compliance requirement", "pen test report", "data breach", "access control"]
confidence_boost: +0.3 if CVE/scan referenced, +0.2 if compliance framework mentioned
```

## CLI Intake (AskUserQuestion)

**Skip if**: Specific vulnerability and fix are clear from user request.

```
Q1: What's the security concern? (vulnerability found / compliance requirement / proactive hardening)
Q2: Scope? (specific endpoint / authentication system / full application / dependency audit)
Q3: Compliance requirements? (PCI-DSS / SOX / GDPR / HIPAA / None / Other)
Q4: Severity? (critical-production-at-risk / high / medium / proactive)
Q5: Any scan results to reference? (tool name, report location)
```

Write responses to `TASK_BRIEF.md`.

## Foundation Overrides

- **Baseline depth**: High — capture current security posture before changes
- **Key context**: Read auth flows, input validation, data handling, dependency versions
- **Security baseline**: Run available security scans, document current findings
- **Critical**: For severity=critical, skip normal flow — expedited fix path

## Persona + MCP Preferences

- **Primary persona**: Security (threat modeling, vulnerability assessment)
- **Secondary**: Backend (if server-side), Analyzer (if investigation needed)
- **Bharath layer**: Security is never "good enough." Zero compromise.
- **MCP**: Sequential (threat modeling, systematic analysis), Context7 (security patterns, OWASP)
- **Thinking depth**: `--ultrathink` for audits, `--think-hard` for specific fixes
- **Flags**: `--validate`, `--safe-mode` always active

## Bharath Approval Gates

### Gate 1: Threat Assessment (before fixing)

For vulnerabilities and hardening — present analysis:

```
## Security Assessment: [target]

**Threat**: [what the vulnerability/risk is]
**Severity**: [critical/high/medium/low] — [CVSS score if applicable]
**Attack Vector**: [how it could be exploited]
**Impact**: [what happens if exploited — data exposure, privilege escalation, etc.]

**Current State**:
- [what exists now — specific code/config]
- [why it's vulnerable — the root cause]

**Proposed Remediation**:
1. [change]: [how it addresses the threat]
2. [change]: [defense-in-depth layer]

**Verification Plan**:
- [how we'll confirm the vulnerability is resolved]
- [how we'll ensure no new attack surfaces]

**Compliance**: [which requirements this addresses, if applicable]

Approve this remediation? (yes/adjust/discuss)
```

### Gate 2: Verification Results (before commit)

Show that vulnerability is resolved AND no new issues introduced.

## Phase-Specific Guidance

### Security Audit Protocol (for full audits)

1. **Dependency Scan**: Check for known CVEs in dependencies
2. **Input Validation**: All user inputs validated and sanitized
3. **Authentication**: Auth flows reviewed for weaknesses
4. **Authorization**: Access control verified (no privilege escalation)
5. **Data Protection**: Sensitive data encrypted at rest and in transit
6. **Injection Prevention**: SQL, XSS, command injection, path traversal
7. **Configuration**: No secrets in code, secure defaults, CORS properly configured
8. **Error Handling**: No information leakage in error messages
9. **Logging**: Security events logged (without sensitive data)

### Generation Gates
**GATE CHECK**: Read `@orchestrate:rules § Gate: execute/generation`

- **OWASP Top 10**: Every change checked against current OWASP Top 10
- **Defense in depth**: Multiple layers — don't rely on single control
- **Principle of least privilege**: Minimum permissions necessary
- **Secure by default**: Fail closed, not open
- **No security through obscurity**: Assume attacker knows the code
- **Input validation at boundaries**: Validate ALL external input
- **Parameterized queries**: NEVER string concatenation for SQL/commands
- **chub before external APIs**: Fetch current security docs for third-party integrations

### Validation Criteria
- **Vulnerability resolved** — confirmed by re-testing the attack vector
- **No new attack surfaces** — security scan clean or improved
- **Functional tests pass** — security changes don't break features
- **Compliance maintained** — relevant framework requirements still met
- **No sensitive data exposed** — in logs, errors, or responses

### Deploy Expectations
- Commit format: `fix(security): <description>` or `feat(security): <hardening description>`
- Commit body: threat addressed, remediation approach, verification method
- **NEVER include** sensitive data (keys, tokens, passwords) in commits
- Consider security advisory if vulnerability was in production

## Quality Standards (Bharath Non-Negotiables)

- [ ] Threat fully understood before writing fix — no guessing at security
- [ ] Root cause addressed — not just the symptom patched
- [ ] Defense in depth — at least 2 layers of protection
- [ ] Verification proves vulnerability is resolved
- [ ] No new attack surfaces introduced
- [ ] Secrets management reviewed — nothing hardcoded
- [ ] Security is never traded for convenience
