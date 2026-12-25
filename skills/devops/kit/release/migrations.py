#!/usr/bin/env python3
"""Can the version running now still work after these database changes? Going back is only safe when it can.

    python3 migrations.py <folder> [--base <commit>]

A release may add tables and columns. Dropping, renaming or tightening one waits for a later release, when no running
version needs the old shape. With --base, only files added since that commit are read, and changing or deleting an
older one is a finding. A person allows a finding with a comment in the file:   release-allow: <the reason>

Reads SQL (Flyway, Prisma, plain), Alembic and Liquibase (XML, YAML, JSON). A file it cannot read is a finding, never a
pass. Exit 0 safe, 1 findings, 2 a usage error. Standard library only.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

ALLOW = re.compile(r"release-allow:\s*(\S.{4,})")
NOT_MIGRATIONS = {"__init__.py", "env.py", "script.py.mako", "readme", "readme.md", "alembic.ini", "migration_lock.toml",
                  ".gitkeep", ".ds_store"}
NAME = r'((?:"[^"]+"|[\w$]+)(?:\.(?:"[^"]+"|[\w$]+))*)'
UNREADABLE = " ; UNREADABLE_TEXT ; "
LIQUIBASE = {"dropColumn": "drops a column", "dropTable": "drops a table", "dropView": "drops a view",
             "renameColumn": "renames a column", "renameTable": "renames a table", "renameView": "renames a view",
             "modifyDataType": "changes a column's type", "addNotNullConstraint": "makes a column mandatory",
             "mergeColumns": "merges columns", "addUniqueConstraint": "forbids doubles the old version may still write"}


def _bare(sql: str) -> str:
    """Return the SQL without comments, and with every quoted text emptied. Read in order: a "--" inside a text is not a
    comment, and a quote inside a comment opens no text. A text that never ends hides what follows, so it is marked."""
    out, i = [], 0
    while i < len(sql):
        if sql.startswith("--", i):
            i = sql.find("\n", i)
            if i < 0:
                break
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            out.append(" " if j >= 0 else UNREADABLE)
            i = j + 2 if j >= 0 else len(sql)
        elif sql[i] == "'":
            slash = bool(re.search(r"(?<![\w$])[eE]$", sql[max(0, i - 2):i]))                # E'it\\'s'
            j = i + 1
            while j < len(sql) and (sql[j] != "'" or sql[j + 1:j + 2] == "'"):
                j += 2 if sql[j] == "'" or (slash and sql[j] == "\\") else 1
            out.append("''" if j < len(sql) else UNREADABLE)
            i = j + 1
        elif (m := re.match(r"\$(?:[A-Za-z_]\w*)?\$", sql[i:])) and (j := sql.find(m[0], i + len(m[0]))) >= 0:
            out.append(f" ; {_bare(sql[i + len(m[0]):j])} ; ")                               # a function's body is SQL too
            i = j + len(m[0])
        else:
            out.append(sql[i])
            i += 1
    return "".join(out)


def _table(name: str) -> str:
    return re.sub(r"^public\.", "", name.replace('"', "").lower())


def _parts(text: str) -> List[str]:
    """Return an ALTER TABLE's actions, split at the commas that are not inside brackets."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    return parts + [text[start:]]


def sql_findings(sql: str) -> List[str]:
    """Return what in this SQL the version running now could not live with, in plain words."""
    found: List[str] = []
    bare = _bare(sql)
    # no running version knows a table that this same file makes, so nothing done to it can hurt
    fresh = {_table(m[1]) for m in re.finditer(rf"\bCREATE\s+(?:UNLOGGED\s+|TEMP\s+|TEMPORARY\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?{NAME}", bare, re.I)}
    for raw in bare.split(";"):
        s = " ".join(raw.split())
        if not s:
            continue
        if "UNREADABLE_TEXT" in s:
            found.append("has a text or comment that never ends, so this check cannot read the rest")
        if (m := re.search(rf"\bDELETE FROM (?:ONLY )?{NAME}", s, re.I)) and _table(m[1]) not in fresh:
            found.append(f"deletes rows of table {m[1]}")
        if (m := re.search(rf"\bUPDATE (?:ONLY )?{NAME} .*?\bSET .*?= ?NULL\b", s, re.I)) and _table(m[1]) not in fresh:
            found.append(f"empties values in table {m[1]}")
        if (m := re.search(rf"\bCREATE UNIQUE INDEX .*?\bON (?:ONLY )?{NAME}", s, re.I)) and _table(m[1]) not in fresh:
            found.append(f"forbids doubles in table {m[1]}, which the old version may still write")
        for m in re.finditer(rf"\bDROP (TABLE|SCHEMA|VIEW|MATERIALIZED VIEW|TYPE|FUNCTION|PROCEDURE|SEQUENCE|DATABASE) (?:IF EXISTS )?{NAME}", s, re.I):
            if _table(m[2]) not in fresh:
                found.append(f"drops {m[1].lower()} {m[2]}")
        if m := re.search(rf"\bTRUNCATE (?:TABLE )?(?:ONLY )?{NAME}", s, re.I):
            found.append(f"empties table {m[1]}")
        if re.search(r"\bEXECUTE\s+(?!FUNCTION|PROCEDURE|ON\b)", s, re.I):
            found.append("runs SQL it builds itself, which this check cannot read")
        if m := re.search(r"\bALTER (VIEW|MATERIALIZED VIEW|TYPE|SCHEMA|SEQUENCE|FUNCTION) (?:IF EXISTS )?(.*?) RENAME\b", s, re.I):
            found.append(f"renames something in {m[1].lower()} {m[2]}")
        m = re.search(rf"\bALTER TABLE (?:IF EXISTS )?(?:ONLY )?{NAME} (.*)", s, re.I)
        if not m or _table(m[1]) in fresh:
            continue
        table = m[1]
        for a in (p.strip() for p in _parts(m[2])):
            if c := re.match(rf"DROP (?!CONSTRAINT\b)(?:COLUMN )?(?:IF EXISTS )?{NAME}", a, re.I):
                found.append(f"drops column {table}.{c[1]}")
            elif re.match(r"RENAME CONSTRAINT\b", a, re.I):
                pass
            elif re.match(r"SET SCHEMA\b", a, re.I):
                found.append(f"moves table {table} to another schema")
            elif c := re.match(r"ADD (?:CONSTRAINT \S+ )?(UNIQUE|CHECK|EXCLUDE|PRIMARY KEY|FOREIGN KEY)\b", a, re.I):
                found.append(f"adds a {c[1].lower()} rule to table {table}, which the old version may break")
            elif c := re.match(rf"RENAME TO {NAME}", a, re.I):
                found.append(f"renames table {table} to {c[1]}")
            elif c := re.match(rf"RENAME (?:COLUMN )?{NAME}", a, re.I):
                found.append(f"renames column {table}.{c[1]}")
            elif c := re.match(rf"ALTER (?:COLUMN )?{NAME} (?:SET DATA )?TYPE\b", a, re.I):
                found.append(f"changes the type of column {table}.{c[1]}")
            elif c := re.match(rf"ALTER (?:COLUMN )?{NAME} SET NOT NULL", a, re.I):
                found.append(f"makes column {table}.{c[1]} mandatory")
            elif c := re.match(rf"ALTER (?:COLUMN )?{NAME} DROP DEFAULT", a, re.I):
                found.append(f"removes the default of column {table}.{c[1]}")
            elif (c := re.match(rf"ADD (?!CONSTRAINT\b|PRIMARY\b|UNIQUE\b|FOREIGN\b|CHECK\b|EXCLUDE\b)(?:COLUMN )?(?:IF NOT EXISTS )?{NAME}", a, re.I)) \
                    and re.search(r"\bNOT NULL\b", a, re.I) and not re.search(r"\b(DEFAULT|GENERATED)\b", a, re.I):
                found.append(f"adds mandatory column {table}.{c[1]} without a default, so the old version cannot insert")
    return found


def _const(node: Optional[ast.AST]) -> Optional[object]:
    return node.value if isinstance(node, ast.Constant) else None


def alembic_findings(text: str) -> List[str]:
    """Return the same for an Alembic file. Reads everything but downgrade(), which is meant to undo: upgrade() may call
    a helper."""
    body = [n for n in ast.parse(text).body if getattr(n, "name", "") != "downgrade"]
    if not any(getattr(n, "name", "") == "upgrade" for n in body):
        return ["has no upgrade() function, so this check cannot read it"]
    found: List[str] = []
    calls = [(n, n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""), [_const(a) for a in n.args])
             for part in body for n in ast.walk(part) if isinstance(n, ast.Call)]
    fresh = {a[0] for _, name, a in calls if name == "create_table" and a}
    for call, name, args in calls:
        if args and args[1 if name in ("create_index", "create_unique_constraint", "create_check_constraint") and len(args) > 1 else 0] in fresh:
            continue
        kw = {k.arg: k.value for k in call.keywords}
        label = ".".join(str(a) for a in args if isinstance(a, str))
        if name in ("drop_column", "drop_table", "rename_table"):
            found.append(f"{name.replace('_', 's ', 1)} {label}")
        elif name == "alter_column":
            if "new_column_name" in kw:
                found.append(f"renames column {label}")
            if "type_" in kw:
                found.append(f"changes the type of column {label}")
            if _const(kw.get("nullable")) is False:
                found.append(f"makes column {label} mandatory")
        elif name in ("create_unique_constraint", "create_check_constraint"):
            found.append(f"adds a rule the old version may break: {label}")
        elif name == "create_index" and _const(kw.get("unique")) is True:
            found.append(f"forbids doubles the old version may still write: {label}")
        elif name == "add_column":
            col = next((a for a in call.args if isinstance(a, ast.Call)), None)
            ck = {k.arg: k.value for k in col.keywords} if col else {}
            if _const(ck.get("nullable")) is False and "server_default" not in ck:
                found.append(f"adds mandatory column {label or _const(col.args[0])} without a server_default")
        elif name == "execute":
            arg = call.args[0] if call.args else None
            if isinstance(arg, ast.Call) and arg.args:                       # op.execute(sa.text("..."))
                arg = arg.args[0]
            sql = _const(arg)
            found += sql_findings(sql) if isinstance(sql, str) else ["runs SQL it builds itself, which this check cannot read"]
    return found


def liquibase_findings(text: str) -> List[str]:
    """Return the same for a Liquibase change log. Its rollback sections are left out where they can be told apart."""
    body = re.sub(r"<!--.*?-->", " ", re.sub(r"<rollback>.*?</rollback>", " ", text, flags=re.S), flags=re.S)
    found = [f"{words}: {tag}" for tag, words in LIQUIBASE.items() if words and re.search(rf"[<\"\s-]{tag}\b", body)]
    adds = re.findall(r"<addColumn\b.*?</addColumn>", body, re.S) or ([body] if re.search(r"\baddColumn\b", body) and "<addColumn" not in body else [])
    if any(re.search(r"nullable\"?\s*[=:]\s*\"?false", a) and not re.search(r"\bdefaultValue|valueComputed", a) for a in adds):
        found.append("adds a mandatory column without a default, so the old version cannot insert")
    if re.search(r"<delete\b|^\s*-\s*delete:|\"delete\"\s*:", body, re.M):
        found.append("deletes rows")
    for m in re.finditer(r"<sql\b[^>]*>(.*?)</sql>", body, re.S):
        found += sql_findings(m[1])
    if re.search(r"(<sqlFile\b|\bsqlFile:|\"sqlFile\"|^\s*-?\s*sql:|\"sql\")", body, re.M):
        found.append("runs SQL kept elsewhere or in YAML, which this check cannot read")
    return found


def read(path: Path, folder: Path) -> Dict[str, object]:
    """Return {file: its place in the folder, findings, allowed}: allowed is the person's reason, or None."""
    text = path.read_text(encoding="utf-8", errors="replace")
    kind = path.suffix.lower()
    try:
        if kind == ".sql":
            found = [] if re.match(r"(?i)U\d", path.name) else sql_findings(text)          # Flyway's undo files
        elif kind == ".py":
            found = alembic_findings(text)
        elif kind in (".xml", ".yaml", ".yml", ".json"):
            found = liquibase_findings(text)
        else:
            found = [f"is a {kind or 'nameless'} file, which this check cannot read"]
    except (SyntaxError, ValueError) as e:
        found = [f"could not be read: {e}"]
    allow = ALLOW.search(text)
    return {"file": path.relative_to(folder).as_posix(), "findings": found, "allowed": allow[1].strip() if allow and found else None}


def files(folder: Path) -> List[Path]:
    """Return the migration files of a folder, oldest name first."""
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.name.lower() not in NOT_MIGRATIONS
                  and "__pycache__" not in p.parts)


def check(folder: Path, base: Optional[str] = None) -> List[Dict[str, object]]:
    """Return one entry per file with a finding. folder: the migrations. base: read only what changed since."""
    if not folder.is_dir():
        raise ValueError(f"no migrations folder at {folder}")
    if not base:
        return [r for r in (read(p, folder) for p in files(folder)) if r["findings"]]
    git = lambda *a: subprocess.run(["git", "-C", str(folder), *a], capture_output=True, text=True)      # noqa: E731
    diff = git("diff", "--name-status", "--no-renames", "--relative", f"{base}...HEAD", "--", ".")
    if diff.returncode:
        raise ValueError(f"git could not compare with {base}: {diff.stderr.strip()}")
    out: List[Dict[str, object]] = []
    for line in diff.stdout.splitlines():
        state, name = line.split("\t", 1)
        p = folder / name
        if p.name.lower() in NOT_MIGRATIONS:
            continue
        if state == "A":
            r = read(p, folder)
        else:
            text = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
            allow = ALLOW.search(text)
            r = {"file": name, "allowed": allow[1].strip() if allow else None, "findings":
                 ["was deleted after it was released" if state == "D" else "was changed after it was released: add a new file instead"]}
        if r["findings"]:
            out.append(r)
    return out


def main(argv: List[str]) -> int:
    base = argv[argv.index("--base") + 1] if "--base" in argv[:-1] else None
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    try:
        found = check(Path(argv[0]), base)
    except ValueError as e:
        print(e)
        return 2
    for r in found:
        for f in r["findings"]:                                                              # type: ignore[union-attr]
            print(f"{'ALLOWED' if r['allowed'] else 'NOT SAFE'}  {r['file']}: {f}" + (f"  ({r['allowed']})" if r["allowed"] else ""))
    bad = [r for r in found if not r["allowed"]]
    print("Safe to go back after this release." if not found else f"{len(bad)} file(s) stop this release." if bad
          else "Allowed by a person. This release cannot simply be undone.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
