#!/usr/bin/env python3
"""The engineering profile's check: does the code carry the identity the organisation chose?

    python3 scripts/eng_check.py PROFILE [ROOT]        PROFILE = <planning>/.elixa/engineering.json, ROOT = code folder

Identity decisions (base package, Maven groupId) are expensive to change later and easy to get wrong by accident: in
SL-01 nobody named a package, so the first build agent chose `promo` and every later agent copied it. This script
checks what a machine can check from the profile's `identity`:

- every Java `package` line under src/main and src/test starts with `basePackage`, and a service's packages start
  with its service package (`servicePackage` with {base} and {service}, for the folders listed in `services`);
- every pom.xml's own groupId (not its parent's) equals `groupId`;
- C#: every `namespace` (block or file-scoped) starts with `basePackage`, and a csproj's <RootNamespace>, when it
  names one, does too (in C# the base is usually written Acme.Crm; the check compares it as given);
- Python: the package folders that hold code (a folder with __init__.py directly under the code root or under src/,
  tests excluded) are named `basePackage`, or `basePackage`'s last part when it is dotted (acme.crm -> crm).

Prints one line per problem and exits 0 when there is none, 1 when there are problems, 2 when it cannot run.
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import List

SKIP = {".git", "target", "node_modules", "build", "dist", ".venv", "venv", "bin", "obj", "__pycache__"}
NAMESPACE = re.compile(r"^\s*namespace\s+([\w.]+)\s*[;{]?", re.M)
PY_TEST_DIRS = {"tests", "test", "e2e-tests", "migrations", "alembic"}


def own_group_id(pom_text: str) -> str | None:
    """Return a pom's own <groupId> (the one outside <parent>, <dependencies>, <plugins>...), or None if it has none.

    pom_text: the pom.xml text. A module without its own groupId inherits the parent's, which is fine.
    """
    text = re.sub(r"<!--.*?-->", "", pom_text, flags=re.S)
    for block in ("parent", "dependencies", "dependencyManagement", "build", "plugins", "profiles", "reporting"):
        text = re.sub(rf"<{block}>.*?</{block}>", "", text, flags=re.S)
    m = re.search(r"<groupId>\s*([^<\s]+)\s*</groupId>", text)
    return m.group(1) if m else None


def check(profile: dict, root: Path) -> List[str]:
    """Return the identity problems of a code folder, as printable lines.

    profile: the engineering profile (its `identity` block is used). root: the code folder.
    """
    ident = profile.get("identity") or {}
    base = ident.get("basePackage")
    problems: List[str] = []
    if not base:
        return ["the profile names no identity.basePackage"]
    pattern = ident.get("servicePackage") or "{base}.{service}"
    services = ident.get("services") or {}
    for f in sorted(root.rglob("*.java")):
        rel = f.relative_to(root)
        if any(p in SKIP for p in rel.parts):
            continue
        m = re.search(r"^\s*package\s+([\w.]+)\s*;", f.read_text(errors="replace"), re.M)
        if not m:
            continue
        pkg = m.group(1)
        if pkg != base and not pkg.startswith(base + "."):
            problems.append(f"{rel}: package {pkg} is not under {base}")
            continue
        service = services.get(rel.parts[0]) if rel.parts else None
        if service:
            want = pattern.replace("{base}", base).replace("{service}", service)
            if pkg != want and not pkg.startswith(want + "."):
                problems.append(f"{rel}: package {pkg} is not under {want} ({rel.parts[0]})")
    group = ident.get("groupId")
    if group:
        for pom in sorted(root.rglob("pom.xml")):
            rel = pom.relative_to(root)
            if any(p in SKIP for p in rel.parts):
                continue
            g = own_group_id(pom.read_text(errors="replace"))
            if g and g != group:
                problems.append(f"{rel}: groupId {g} is not {group}")
    problems += csharp(root, base)
    problems += python(root, base)
    return problems


def _skip(rel: Path) -> bool:
    """Return True when a file lies in a folder that is never read (build output, dependencies, environments).

    rel: the file's path relative to the code folder.
    """
    return any(p in SKIP for p in rel.parts)


def under(name: str, base: str) -> bool:
    """Return True when a dotted name is the base or inside it (Acme.Crm.Leads is under Acme.Crm; Acme.Crmx is not).

    name: the namespace or package. base: identity.basePackage.
    """
    return name == base or name.startswith(base + ".")


def csharp(root: Path, base: str) -> List[str]:
    """Return the C# identity problems, as printable lines: namespaces and csproj RootNamespace not under the base.

    root: the code folder. base: identity.basePackage as the organisation wrote it (e.g. Acme.Crm).
    """
    out: List[str] = []
    for f in sorted(root.rglob("*.cs")):
        rel = f.relative_to(root)
        if _skip(rel):
            continue
        for ns in NAMESPACE.findall(f.read_text(errors="replace")):
            if not under(ns, base):
                out.append(f"{rel}: namespace {ns} is not under {base}")
    for proj in sorted(root.rglob("*.csproj")):
        rel = proj.relative_to(root)
        if _skip(rel):
            continue
        m = re.search(r"<RootNamespace>\s*([\w.]+)\s*</RootNamespace>", proj.read_text(errors="replace"))
        if m and not under(m.group(1), base):
            out.append(f"{rel}: RootNamespace {m.group(1)} is not under {base}")
    return out


def python(root: Path, base: str) -> List[str]:
    """Return the Python identity problems, as printable lines: a top-level code package not named after the base.

    root: the code folder. base: identity.basePackage (acme.crm or crm); a package must be named its last part.
    """
    want = base.split(".")[-1]
    out: List[str] = []
    for top in (root, root / "src"):
        if not top.is_dir():
            continue
        for d in sorted(x for x in top.iterdir() if x.is_dir() and (x / "__init__.py").is_file()):
            if d.name in PY_TEST_DIRS or d.name in SKIP or d.name.startswith("."):
                continue
            if d.name != want:
                out.append(f"{d.relative_to(root)}: package {d.name} is not {want} (identity.basePackage {base})")
    return out


def main(argv: List[str]) -> int:
    """Check the code folder against the profile, print the problems, and return the exit code.

    argv: PROFILE [ROOT].
    """
    if not argv or len(argv) > 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        profile = json.loads(Path(argv[0]).read_text())
    except (OSError, ValueError) as e:
        print(f"eng_check: cannot read the profile: {e}", file=sys.stderr)
        return 2
    root = Path(argv[1] if len(argv) == 2 else ".").resolve()
    problems = check(profile, root)
    for p in problems[:200]:
        print(p)
    print(f"eng_check: {'PASS' if not problems else 'FAIL'} ({len(problems)} problem(s))")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
