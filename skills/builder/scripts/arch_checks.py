#!/usr/bin/env python3
"""Scripted checks for the locked architecture answers (Elixa `codeloom/core/planner/architecture.py`).

Why (CRM rerun 6, 14 Dec). Answer N2 was locked to "an LLM gateway in the application, speaking the
OpenAI-compatible API", with its check written as a sentence: "every model call goes through the gateway module; no
provider SDK in the build file; the model per purpose, the base URL and the key come from configuration". The built
AI client posted its own request shape to a bare address, with no model and no key, so no provider could answer it;
the standards gate, the lead and every merge check passed it, because nothing ran the sentence. A locked answer is a
promise to the customer: where it can be checked by a script, it is.

    python3 arch_checks.py --code <code folder> --planning <planning folder>      prints one FINDING line each

Used by standards_gate.py: each finding blocks like a standards breach (rule id `arch-<answer id>`). An answer with
no check here is not checked by script yet (listed with --list). Exit 0 none, 1 findings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKIP = {"node_modules", ".git", "target", "build", "dist", ".next", ".elixa", ".elixa-worktrees", "tests",
        "test", "__pycache__", ".venv", "venv"}
SOURCE = {".java", ".kt", ".py", ".ts", ".tsx", ".js", ".mjs", ".cs", ".go"}
CONFIG = ("application.yaml", "application.yml", "application.properties", ".env.example", "appsettings.json",
          "settings.py", "config.ts", "config.js")
PROVIDER_SDKS = {
    "pom.xml": [r"<artifactId>openai-java</artifactId>", r"com\.theokanning\.openai", r"langchain4j-open-ai",
                r"<groupId>com\.anthropic</groupId>", r"google-cloud-vertexai", r"azure-ai-openai"],
    "build.gradle": [r"openai-java", r"com\.theokanning\.openai", r"langchain4j-open-ai", r"com\.anthropic",
                     r"azure-ai-openai"],
    "package.json": [r'"openai"\s*:', r'"@anthropic-ai/sdk"\s*:', r'"@google/generative-ai"\s*:',
                     r'"@azure/openai"\s*:'],
    "requirements.txt": [r"^openai\b", r"^anthropic\b", r"^google-generativeai\b"],
    "pyproject.toml": [r'"openai', r'"anthropic', r'"google-generativeai'],
}


def files(code: Path, suffixes: set = None, names: tuple = None):
    for p in code.rglob("*"):
        if any(part in SKIP for part in p.relative_to(code).parts[:-1]) or not p.is_file():
            continue
        if (suffixes and p.suffix in suffixes) or (names and p.name in names):
            yield p


def read(p: Path) -> str:
    try:
        return p.read_text(errors="ignore")
    except OSError:
        return ""


def n2_gateway(code: Path, value: str) -> list:
    """N2, the in-app gateway or direct calls: the OpenAI-compatible API, no provider SDK, base URL, key and model
    from configuration. An app with no model call at all has nothing to check."""
    out = []
    src = {p: read(p) for p in files(code, SOURCE)}
    calls_model = {p: t for p, t in src.items() if re.search(r"(?i)\b(ai|llm|model)\s*(gateway|provider|client)", t)}
    if not calls_model:
        return out
    if not any(re.search(r"chat/completions|chat\.completions|/v1/responses", t) for t in src.values()):
        where = sorted(calls_model, key=lambda p: (not re.search(r"(?i)gateway|provider", p.name), str(p)))[0]
        out.append(f"{where.relative_to(code)}:1 no model call speaks the OpenAI-compatible API "
                   "(no /chat/completions anywhere in the code): the gateway must, so the provider can be switched "
                   "by configuration")
    for name, pats in PROVIDER_SDKS.items():
        for p in files(code, names=(name,)):
            t = read(p)
            for pat in pats:
                m = re.search(pat, t, re.M)
                if m:
                    line = t[:m.start()].count("\n") + 1
                    out.append(f"{p.relative_to(code)}:{line} a provider's own SDK in the build file ({m.group(0)}): "
                               "every model call goes through the gateway on the OpenAI-compatible API")
    cfg = "\n".join(read(p) for p in files(code, names=CONFIG))
    for what, pat in (("the provider's base URL", r"(?i)(base[-_]?url|api[-_]?base|AI_PROVIDER_URL|OPENAI_BASE)"),
                      ("the provider's key", r"(?i)(api[-_]?key)"),
                      ("the model per purpose", r"(?i)\bmodels?\b\s*[:=]|_MODEL\b|-model\b|\.model\b")):
        if not re.search(pat, cfg):
            out.append(f"configuration:1 {what} is not in the configuration (application settings or .env.example): "
                       "N2 needs it there, never in the code")
    return out


# answer id -> (applies to these values, check)
CHECKS = {
    "N2": (("an LLM gateway in the application, speaking the OpenAI-compatible API",
            "direct calls to the OpenAI-compatible API (base URL, key and model from configuration)"), n2_gateway),
}


def answers(planning: Path) -> list:
    try:
        return json.loads((planning / ".elixa" / "architecture.json").read_text()).get("answers") or []
    except (OSError, ValueError):
        return []


def run(code: Path, planning: Path) -> list:
    """[(rule id, rule text, [findings])] for every locked, answered answer with a scripted check."""
    out = []
    for a in answers(planning):
        if not isinstance(a, dict) or not a.get("locked") or a.get("status") != "answered":
            continue
        values, fn = CHECKS.get(a.get("id"), ((), None))
        if fn and a.get("value") in values:
            out.append((f"arch-{a['id']}", f"{a['question']}: {a['value']}", fn(code, a["value"])))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True)
    ap.add_argument("--planning", required=True)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    code, planning = Path(a.code).resolve(), Path(a.planning).expanduser().resolve()
    if a.list:
        for ans in answers(planning):
            if isinstance(ans, dict) and ans.get("locked") and ans.get("check"):
                print(f"{ans['id']}: {'scripted' if ans['id'] in CHECKS else 'not scripted yet'}: {ans['check']}")
        return 0
    found = 0
    for rid, rule, fs in run(code, planning):
        for f in fs:
            print(f"FINDING {rid} ({rule[:80]}): {f}")
            found += 1
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
