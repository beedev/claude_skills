#!/usr/bin/env python3
"""Prove that a change touched comments only: the code with every comment removed is the same before and after.

    python3 scripts/same_code.py [--base REV]      run from the code folder; REV defaults to HEAD

For every changed Java, Python, TypeScript/JavaScript or shell file (working tree against REV), the comments are
removed and what is left is compared: Java and JS/TS as a stream of tokens (so spacing does not matter), Python as
its syntax tree without docstrings, shell line by line without comment lines. Prints one line per file
(`same` or `CODE CHANGED`) and exits 0 only when every file is `same`. Used when a documentation pass must not
change behaviour. Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_check import java_tokens  # noqa: E402  (the same Java reader the documentation check uses)


def code_of_java(src: str) -> list[str]:
    """Return a Java source's tokens without its comments, as text; strings count as one token each.

    src: the whole file. java_tokens already drops ordinary comments; /** comments are dropped here.
    """
    return [t.kind + ":" + t.text for t in java_tokens(src) if t.kind != "doc"]


def code_of_python(src: str) -> str:
    """Return a Python source's syntax tree, without docstrings, as text (comments are never in the tree).

    src: the whole file.
    """
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def code_of_js(src: str) -> list[str]:
    """Return a TypeScript/JavaScript source without its comments, split into words and symbols.

    src: the whole file. A rough reader: it removes /* */ and // comments outside strings, which is enough to show
    that only comments changed.
    """
    out, i, n = [], 0, len(src)
    while i < n:
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src[i] in "\"'`":
            q, j = src[i], i + 1
            while j < n and src[j] != q:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        else:
            out.append(src[i])
            i += 1
    return re.findall(r"\w+|\S", "".join(out))


def code_of_shell(src: str) -> list[str]:
    """Return a shell script's lines without comment lines and blank lines (the #! line is kept).

    src: the whole file.
    """
    return [ln.rstrip() for k, ln in enumerate(src.splitlines())
            if ln.strip() and (k == 0 and ln.startswith("#!") or not ln.lstrip().startswith("#"))]


READERS = {".java": code_of_java, ".py": code_of_python, ".sh": code_of_shell,
           ".ts": code_of_js, ".tsx": code_of_js, ".js": code_of_js, ".jsx": code_of_js, ".mjs": code_of_js}


def main(argv: list[str]) -> int:
    """Compare every changed source file with REV and return 0 when only comments changed, else 1.

    argv: the command-line arguments after the script name (--base REV).
    A file that is new or deleted counts as a code change; other file types are listed and not compared.
    """
    ap = argparse.ArgumentParser(description="Did a change touch comments only?")
    ap.add_argument("--base", default="HEAD")
    args = ap.parse_args(argv)
    names = subprocess.run(["git", "diff", "--name-only", args.base], capture_output=True, text=True,
                           check=True).stdout.split()
    bad = 0
    for name in names:
        reader = READERS.get(Path(name).suffix)
        if reader is None:
            print(f"not compared  {name}")
            continue
        old = subprocess.run(["git", "show", f"{args.base}:{name}"], capture_output=True, text=True)
        if old.returncode != 0 or not Path(name).is_file():
            print(f"CODE CHANGED  {name} (added or deleted)")
            bad += 1
            continue
        same = reader(old.stdout) == reader(Path(name).read_text())
        print(f"{'same' if same else 'CODE CHANGED'}  {name}")
        bad += not same
    print(f"same_code: {len(names) - bad} of {len(names)} files changed comments only")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
