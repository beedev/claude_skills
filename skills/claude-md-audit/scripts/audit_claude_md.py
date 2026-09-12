#!/usr/bin/env python3
"""
Mechanical audit of a project's CLAUDE.md.

Reports only what a machine can decide, so human judgement goes on the rest:
composition (what share of the file is one section), suspicious absolute claims,
referenced paths that do not exist, npm scripts named but undefined (and runnable
scripts never mentioned), raw command blocks where a wrapper script exists, and a
coverage probe over the ten topics a cold session needs.

Stdlib only.  Exit 1 when it finds missing paths or phantom npm scripts.

    python3 audit_claude_md.py [repo_root] [--json]
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

# Absolutes worth re-testing by hand — each has been wrong in a real repo.
# High confidence: these have each been flatly false in a real repo.
SUSPICIOUS = [
    r"no test suite", r"no tests\b", r"not yet implemented", r"not implemented",
    r"\bTODO\b", r"\bFIXME\b", r"coming soon", r"will be added", r"placeholder",
    r"\bstubbed\b",
]

# Low confidence: legitimate in a rule ("never push to main") and noisy in tables.
# Reported separately so the high-confidence list stays worth reading.
WEAK = [r"\balways\b", r"\bnever\b", r"for now\b", r"\bstub\b"]

# Topics a session starting cold needs.  (label, regex)
COVERAGE = [
    ("run in development",      r"npm run dev|yarn dev|pnpm dev|make dev|docker compose up|\bdev server\b"),
    ("deploy to production",    r"deploy[-_ ]?prod|\bdeploy\.sh|kubectl apply|terraform apply|\bproduction deploy"),
    ("installation paths",      r"install\.sh|\bcurl -fsSL|brew install|pip install|npm i -g|\binstaller\b"),
    ("key modules / layout",    r"^\|.*\b(src|lib|app|pkg|internal)/|key modules|module map|directory (layout|structure)"),
    ("key scripts inventory",   r"scripts/\S+\.(sh|mjs|js|py|ts)"),
    ("testing",                 r"npm (run )?test|pytest|go test|\bsmoke\b|vitest|jest"),
    ("external APIs/services",  r"\bAPI\b.*\b(integrat|client|endpoint)|third[- ]party|external (api|service)"),
    ("diagnosing a failure",    r"diagnos|troubleshoot|\bdebug(ging)?\b|when .* fails|incident"),
    ("invariants",              r"invariant|don'?t break|must not|never (store|bypass|commit)"),
    ("permission boundaries",   r"permission|refused|blocked|hand (it |this )?(over|to the (human|user))|approval"),
]

RAW_CMD = re.compile(r"^\s*(docker|kubectl|terraform|psql|pg_dump|aws|gcloud)\s+\S+", re.M)
PATH_RE = re.compile(r"`([A-Za-z0-9_][\w./-]*\.(?:sh|mjs|cjs|js|ts|tsx|py|sql|ya?ml|json|md|toml))`")
NPM_RE = re.compile(r"(?:npm run|yarn|pnpm(?: run)?)\s+([a-zA-Z][\w:-]*)")

IGNORED_NPM = {"run", "install", "ci", "test", "start", "dev", "build", "lint"}


def _find_basename(root: Path, name: str) -> bool:
    skip = {"node_modules", ".git", ".next", "dist", "build", "electron-dist", "__pycache__"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]
        if name in filenames:
            return True
    return False


def sections(text: str) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    name, start = None, 0
    for i, line in enumerate(text.split("\n")):
        if line.startswith("## "):
            if name is not None:
                out.append((name, i - start))
            name, start = line[3:].strip(), i
    if name is not None:
        out.append((name, len(text.split("\n")) - start))
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv
    root = Path(args[0]).resolve() if args else Path.cwd()

    md = root / "CLAUDE.md"
    if not md.exists():
        print(f"No CLAUDE.md at {root}. Nothing to audit — create one.", file=sys.stderr)
        return 1

    text = md.read_text(encoding="utf-8", errors="replace")
    lines = text.split("\n")
    total = len(lines)

    secs = sorted(sections(text), key=lambda s: -s[1])
    archive = [(n, c) for n, c in secs if total and c / total > 0.30]

    suspicious, weak = [], []
    for i, line in enumerate(lines, 1):
        # skip table rows — "| never (by design) |" is a cell, not a claim
        is_row = line.lstrip().startswith("|")
        for pat in SUSPICIOUS:
            if re.search(pat, line, re.I):
                suspicious.append({"line": i, "pattern": pat.strip("\\b"), "text": line.strip()[:110]})
                break
        else:
            if not is_row:
                for pat in WEAK:
                    if re.search(pat, line, re.I):
                        weak.append({"line": i, "pattern": pat.strip("\\b"), "text": line.strip()[:110]})
                        break

    referenced = sorted(set(PATH_RE.findall(text)))
    missing = []
    for rel in referenced:
        if (root / rel).exists():
            continue
        if "/" not in rel:
            # a bare basename is a shorthand reference, not a path claim —
            # accept it if the file exists anywhere in the repo
            if _find_basename(root, rel):
                continue
        missing.append(rel)

    pkg = root / "package.json"
    declared: set[str] = set()
    if pkg.exists():
        try:
            declared = set(json.loads(pkg.read_text(encoding="utf-8")).get("scripts", {}))
        except Exception:
            pass
    mentioned = {m for m in NPM_RE.findall(text) if m not in IGNORED_NPM}
    phantom = sorted(mentioned - declared) if declared else []
    unmentioned = sorted(declared - mentioned - IGNORED_NPM) if declared else []

    # raw command blocks where a wrapper of a similar name exists
    wrappers = set()
    sdir = root / "scripts"
    if sdir.is_dir():
        wrappers = {f.name for f in sdir.iterdir() if f.is_file()}
    bypass = []
    for m in RAW_CMD.finditer(text):
        ln = text[: m.start()].count("\n") + 1
        tool = m.group(1)
        hits = [w for w in wrappers if tool in w.lower() or any(
            k in w.lower() for k in ("deploy", "backup", "restore", "migrate"))]
        if hits:
            bypass.append({"line": ln, "tool": tool, "wrappers": sorted(hits)[:4],
                           "text": m.group(0).strip()[:90]})

    coverage = []
    for label, pat in COVERAGE:
        n = len(re.findall(pat, text, re.I | re.M))
        coverage.append({"topic": label, "hits": n,
                         "verdict": "absent" if n == 0 else ("partial" if n < 3 else "present")})

    result = {
        "file": str(md), "total_lines": total,
        "sections": [{"name": n, "lines": c, "share_pct": round(c / total * 100, 1)} for n, c in secs],
        "archive_candidates": [{"name": n, "lines": c} for n, c in archive],
        "suspicious_claims": suspicious,
        "weak_claims": weak,
        "missing_referenced_paths": missing,
        "phantom_npm_scripts": phantom,
        "undocumented_npm_scripts": unmentioned,
        "bypass_risk": bypass,
        "coverage": coverage,
    }

    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print(f"CLAUDE.md — {total} lines  ({md})\n")

        print("COMPOSITION (largest first)")
        for s in result["sections"][:8]:
            flag = "  <-- archive candidate" if s["share_pct"] > 30 else ""
            print(f"  {s['lines']:5d}  {s['share_pct']:5.1f}%  {s['name']}{flag}")
        if archive:
            print("\n  A section over ~30% is usually completed-work narrative. Move it to")
            print("  docs/ — but check CLAUDE.md is not its ONLY copy before you do.")

        print("\nCOVERAGE (ten things a cold session needs)")
        for c in coverage:
            mark = {"absent": "MISSING", "partial": "partial", "present": "ok"}[c["verdict"]]
            print(f"  {mark:8} {c['topic']}  ({c['hits']} hits)")

        print(f"\nSUSPICIOUS CLAIMS — verify each by hand ({len(suspicious)})")
        for s in suspicious[:14]:
            print(f"  L{s['line']:<5} [{s['pattern']}] {s['text']}")
        if len(suspicious) > 14:
            print(f"  … {len(suspicious) - 14} more (use --json)")

        print(f"\n  (plus {len(weak)} lower-confidence always/never/for-now lines; --json to see)")

        print(f"\nREFERENCED PATHS THAT DO NOT EXIST ({len(missing)})")
        for p in missing:
            print(f"  {p}")

        if declared:
            print(f"\nNPM SCRIPTS named in CLAUDE.md but NOT in package.json ({len(phantom)})")
            for s in phantom:
                print(f"  {s}")
            print(f"\nRUNNABLE npm scripts never mentioned in CLAUDE.md ({len(unmentioned)})")
            print("  " + (", ".join(unmentioned) if unmentioned else "(none)"))

        print(f"\nBYPASS RISK — raw commands where a wrapper script exists ({len(bypass)})")
        for b in bypass[:10]:
            print(f"  L{b['line']:<5} {b['text']}")
            print(f"         wrappers present: {', '.join(b['wrappers'])}")

        print("\nNext: work Step 1 of SKILL.md (what is actively WRONG) before writing fixes.")

    return 1 if (missing or phantom) else 0


if __name__ == "__main__":
    sys.exit(main())
