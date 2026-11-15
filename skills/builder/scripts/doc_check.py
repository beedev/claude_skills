#!/usr/bin/env python3
"""Documentation check: is every class and every method of the production code documented?

A script decides it, not an agent (lesson L3 in Elixa's docs/planner/BUILDER-DESIGN.md): an agent that says "I
documented everything" has not proved it. The standard the comments must meet is in the builder skill's
`prompts/doc-standard.md`. This script checks what a machine can check; a person judges whether the words are good.

    python3 scripts/doc_check.py [ROOT] [--exclude GLOB ...] [--list N]

ROOT is the code folder (default: the current folder). Exit code 0 when nothing is missing, 1 when something is,
2 when the check could not run (for example ROOT does not exist). It prints one line per problem
(`path:line  kind name: problem`), then a count per language.

What is checked, per language:

- **Java** (`src/main/java/**.java`): every class, interface, enum, record and annotation type, and every method and
  constructor declared in a type's body (any visibility, overrides included), has a `/** ... */` comment with a
  sentence of at least three words; an `@param` with a description for every parameter (a record's components on
  the record's comment); an `@return` with a description unless it returns `void` or is a constructor; an `@throws`
  for every exception in its `throws` clause. Fields, enum constants and code inside method bodies (lambdas,
  anonymous classes) are not checked.
- **Python** (`*.py` outside test folders): a module docstring; a docstring on every class and on every function
  defined in a module or a class, which names each parameter (except self and cls) and, when the function returns
  a value, says what it returns ("Return" / "Returns" / ":return").
- **TypeScript / JavaScript** (`*.ts *.tsx *.js *.jsx *.mjs`, not tests): a `/** ... */` comment on every named
  function, every function assigned to a top-level `const`, and every class and class method.
- **Shell** (`*.sh`): a comment at the top saying what the script does, and a comment above every function.

Test code is not checked: a test's name and its assertions say what it proves, and the builder freezes tests, so
an edit for comments alone would break the freeze. Folders never read: .git, target, build, dist, node_modules,
.venv, venv, __pycache__, .next, coverage, and every folder named test, tests, __tests__, e2e-tests or src/test.
Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", "target", "build", "dist", "node_modules", ".venv", "venv", "__pycache__", ".next", "coverage",
             "test", "tests", "__tests__", "e2e-tests", ".elixa", "epics"}
JS_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs"}
MIN_WORDS = 3


@dataclass
class Problem:
    """One thing missing from the documentation.

    Attributes: path (the file, relative to the root), line (1-based line of the declaration), kind (class, method,
    function, script ...), name (the declaration's name) and problem (what is missing, in plain words).
    """

    path: str
    line: int
    kind: str
    name: str
    problem: str

    def text(self) -> str:
        """Return the problem as one line: `path:line  kind name: problem`."""
        return f"{self.path}:{self.line}  {self.kind} {self.name}: {self.problem}"


# ---------------------------------------------------------------------------------------------------------- files

def is_test_file(path: Path) -> bool:
    """Return True when the file is test code by its name (test_x.py, x_test.py, x.test.ts, x.spec.ts, XTest.java).

    path: the file to judge; only its name is read.
    """
    n = path.name
    return (n.startswith("test_") or n.endswith("_test.py") or ".test." in n or ".spec." in n
            or n == "conftest.py" or re.search(r"(Test|Tests|IT)\.java$", n) is not None)


def production_files(root: Path, excludes: list[str]) -> list[Path]:
    """Return the production source files under root, sorted, that this check reads.

    root: the code folder. excludes: glob patterns (matched against the path relative to root) to leave out.
    A Java file counts only under src/main/java; test folders and build output are never read (see SKIP_DIRS).
    """
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        parts = rel.parts[:-1]
        if any(d in SKIP_DIRS for d in parts) or "/src/test/" in f"/{rel.as_posix()}":
            continue
        if any(fnmatch.fnmatch(rel.as_posix(), g) for g in excludes) or is_test_file(p):
            continue
        if p.suffix == ".java" and "src/main/java" not in rel.as_posix():
            continue
        if p.suffix in {".java", ".py", ".sh"} | JS_SUFFIXES:
            out.append(p)
    return out


# ----------------------------------------------------------------------------------------------------------- Java

@dataclass
class Tok:
    """One Java token: kind is 'doc' (a /** comment), 'id' (a word), 'str' (a string or char literal) or 'sym'
    (one symbol character); text is its source text; line is its 1-based line."""

    kind: str
    text: str
    line: int


JAVA_TYPE_WORDS = {"class", "interface", "enum", "record"}
JAVA_MODIFIERS = {"public", "protected", "private", "static", "final", "abstract", "synchronized", "native",
                  "default", "strictfp", "transient", "volatile", "sealed", "non-sealed"}


def java_tokens(src: str) -> list[Tok]:
    """Return the tokens of a Java source, keeping only /** comments (other comments are dropped).

    src: the whole file. Strings, text blocks and char literals become single 'str' tokens, so a brace or a
    keyword inside a string never counts.
    """
    toks: list[Tok] = []
    i, line, n = 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif c.isspace():
            i += 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            text = src[i:j]
            if text.startswith("/**") and text != "/**/":
                toks.append(Tok("doc", text, line))
            line += text.count("\n")
            i = j
        elif src.startswith('"""', i):
            j = src.find('"""', i + 3)
            j = n if j < 0 else j + 3
            line += src[i:j].count("\n")
            toks.append(Tok("str", "", line))
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            toks.append(Tok("str", "", line))
            i = j + 1
        elif c.isalpha() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            # `non-sealed` is one modifier
            if src[i:j] == "non" and src.startswith("-sealed", j):
                j += 7
            toks.append(Tok("id", src[i:j], line))
            i = j
        elif c.isdigit():
            j = i
            while j < n and (src[j].isalnum() or src[j] in "._"):
                j += 1
            toks.append(Tok("sym", "0", line))
            i = j
        else:
            toks.append(Tok("sym", c, line))
            i += 1
    return toks


def strip_annotations(head: list[Tok]) -> list[Tok]:
    """Return a declaration's tokens without its annotations (`@Name`, `@a.b.Name(...)`), keeping `@interface`.

    head: the tokens of one declaration, from its first word to just before its `{` or `;`.
    """
    out, i = [], 0
    while i < len(head):
        t = head[i]
        if t.text == "@" and i + 1 < len(head) and head[i + 1].text != "interface":
            i += 2
            while i + 1 < len(head) and head[i].text == "." and head[i + 1].kind == "id":
                i += 2
            if i < len(head) and head[i].text == "(":
                depth = 0
                while i < len(head):
                    depth += head[i].text == "("
                    depth -= head[i].text == ")"
                    i += 1
                    if depth == 0:
                        break
            continue
        out.append(t)
        i += 1
    return out


def split_params(toks: list[Tok]) -> list[str]:
    """Return the parameter names of a parameter list.

    toks: the tokens between a declaration's outer parentheses. Commas inside generics (`Map<K, V>`) or annotation
    arguments do not split; a receiver parameter (`Type this`) is not a parameter.
    """
    names, part, angle, paren = [], [], 0, 0
    for t in toks + [Tok("sym", ",", 0)]:
        if t.text == "<":
            angle += 1
        elif t.text == ">":
            angle -= 1
        elif t.text == "(":
            paren += 1
        elif t.text == ")":
            paren -= 1
        if t.text == "," and angle == 0 and paren == 0:
            ids = [x.text for x in strip_annotations(part) if x.kind == "id"]
            if ids and ids[-1] != "this":
                names.append(ids[-1])
            part = []
        else:
            part.append(t)
    return names


def paren_span(toks: list[Tok], start: int) -> int:
    """Return the index of the `)` that closes the `(` at toks[start].

    toks: a declaration's tokens. start: the index of an opening parenthesis.
    """
    depth = 0
    for k in range(start, len(toks)):
        depth += toks[k].text == "("
        depth -= toks[k].text == ")"
        if depth == 0:
            return k
    return len(toks) - 1


@dataclass
class JavaDoc:
    """What a /** comment says: its sentence text (tags removed), the @param names that have a description, whether
    an @return has one, and the exception names under @throws / @exception."""

    summary: str
    params: set[str]
    has_return: bool
    throws: set[str]


def parse_javadoc(text: str) -> JavaDoc:
    """Return what a /** ... */ comment documents.

    text: the comment as written, with its /** and */ and leading asterisks.
    """
    body = re.sub(r"^\s*/\*\*|\*/\s*$", "", text)
    lines = [re.sub(r"^\s*\*\s?", "", ln) for ln in body.splitlines()]
    joined = "\n".join(lines)
    parts = re.split(r"\n\s*(?=@\w)|^(?=@\w)", joined)
    summary, params, has_return, throws = parts[0] if parts and not parts[0].lstrip().startswith("@") else "", set(), False, set()
    for p in parts:
        p = p.strip()
        m = re.match(r"@param\s+(<?\w+>?)\s+(\S.*)", p, re.S)
        if m:
            params.add(m.group(1))
        elif re.match(r"@return\s+\S", p):
            has_return = True
        m = re.match(r"@(?:throws|exception)\s+([\w.]+)", p)
        if m:
            throws.add(m.group(1).split(".")[-1])
    # an inline {@return ...} counts as the return description
    if re.search(r"\{@return\s+\S", joined):
        has_return = True
    return JavaDoc(summary, params, has_return, throws)


def words(text: str) -> int:
    """Return how many words a comment's sentence has, ignoring {@code ...}-style markup braces.

    text: the sentence part of a comment.
    """
    return len(re.findall(r"[A-Za-z]{2,}", re.sub(r"[{}@]", " ", text)))


def check_java(path: Path, rel: str) -> list[Problem]:
    """Return the documentation problems of one Java file.

    path: the file to read. rel: its path as the report prints it.
    The file is walked as tokens with a stack of brace contexts, so only declarations that sit directly in a
    type's body are judged; anything inside a method body is skipped.
    """
    toks = java_tokens(path.read_text(errors="replace"))
    problems: list[Problem] = []
    # stack entries: ("type", kind) for a type body, ("other", "") for any other block
    stack: list[tuple[str, str]] = [("type", "file")]
    head: list[Tok] = []
    doc: Tok | None = None
    enum_constants = False
    paren = 0

    def judge(head_toks: list[Tok], doc_tok: Tok | None, opens_body: bool) -> str:
        """Judge one declaration found in a type body and return 'type:<kind>' or 'other' for the block it opens."""
        bare = strip_annotations(head_toks)
        ids = [t.text for t in bare if t.kind == "id"]
        if not bare:
            return "other"
        # a type keyword counts only when a name follows it: `record` and `enum` are also legal method names
        # (`ResponseEntity<Void> record()`), and `Foo.class` is an expression
        kw = next((t for k, t in enumerate(bare) if t.kind == "id" and t.text in JAVA_TYPE_WORDS
                   and k + 1 < len(bare) and bare[k + 1].kind == "id"
                   and not (k > 0 and bare[k - 1].text == ".")), None)
        is_annotation_type = any(t.text == "interface" for t in bare) and any(t.text == "@" for t in bare)
        first_paren = next((k for k, t in enumerate(bare) if t.text == "("), None)
        has_assign = any(t.text == "=" for t in bare[: first_paren if first_paren is not None else len(bare)])
        if kw is not None and (first_paren is None or bare.index(kw) < first_paren) and not has_assign:
            k = bare.index(kw)
            name = bare[k + 1].text if k + 1 < len(bare) else "?"
            kind = "annotation" if is_annotation_type else kw.text
            d = parse_javadoc(doc_tok.text) if doc_tok else None
            line = kw.line
            if d is None:
                problems.append(Problem(rel, line, kind, name, "no /** */ comment"))
            elif words(d.summary) < MIN_WORDS:
                problems.append(Problem(rel, line, kind, name, "the comment has no sentence saying what it is"))
            if kw.text == "record" and d is not None:
                j = k + 2
                if j < len(bare) and bare[j].text == "<":
                    depth = 0
                    while j < len(bare):
                        depth += bare[j].text == "<"
                        depth -= bare[j].text == ">"
                        j += 1
                        if depth == 0:
                            break
                if j < len(bare) and bare[j].text == "(":
                    comps = split_params(bare[j + 1: paren_span(bare, j)])
                    missing = [c for c in comps if c not in d.params]
                    if missing:
                        problems.append(Problem(rel, line, kind, name, "no @param for component(s) " + ", ".join(missing)))
            return f"type:{kw.text}"
        if first_paren is None or has_assign:
            if opens_body and ids and ids[-1] in {"static"} and len(ids) == 1:
                return "other"          # static initializer
            plain = [x for x in ids if x not in JAVA_MODIFIERS]
            if opens_body and len(plain) == 1 and stack[-1][1] == "record":
                # compact canonical constructor `Name { ... }`
                name_tok = next(t for t in bare if t.kind == "id")
                if doc_tok is None:
                    problems.append(Problem(rel, name_tok.line, "constructor", name_tok.text, "no /** */ comment"))
                return "other"
            return "other"              # a field, or an initializer block
        name_tok = bare[first_paren - 1] if first_paren > 0 else None
        if name_tok is None or name_tok.kind != "id":
            return "other"
        before = [t for t in bare[: first_paren - 1] if not (t.kind == "id" and t.text in JAVA_MODIFIERS)]
        # drop a leading type-parameter list <T extends X>
        if before and before[0].text == "<":
            depth, j = 0, 0
            while j < len(before):
                depth += before[j].text == "<"
                depth -= before[j].text == ">"
                j += 1
                if depth == 0:
                    break
            before = before[j:]
        is_ctor = not before
        returns_void = [t.text for t in before] == ["void"]
        close = paren_span(bare, first_paren)
        params = split_params(bare[first_paren + 1: close])
        after = bare[close + 1:]
        thrown = []
        if any(t.text == "throws" for t in after):
            k = next(i for i, t in enumerate(after) if t.text == "throws")
            seg, cur = after[k + 1:], []
            for t in seg + [Tok("sym", ",", 0)]:
                if t.text == ",":
                    if cur:
                        thrown.append(cur[-1])
                    cur = []
                elif t.kind == "id":
                    cur.append(t.text)
        kind = "constructor" if is_ctor else "method"
        name = name_tok.text
        if doc_tok is None:
            problems.append(Problem(rel, name_tok.line, kind, name, "no /** */ comment"))
            return "other"
        d = parse_javadoc(doc_tok.text)
        if words(d.summary) < MIN_WORDS and not re.search(r"\{@return\s+\S", doc_tok.text):
            problems.append(Problem(rel, name_tok.line, kind, name, "the comment has no sentence saying what it does"))
        missing = [p for p in params if p not in d.params]
        if missing:
            problems.append(Problem(rel, name_tok.line, kind, name, "no @param for " + ", ".join(missing)))
        if not is_ctor and not returns_void and not d.has_return:
            problems.append(Problem(rel, name_tok.line, kind, name, "no @return saying what it gives back"))
        undeclared = [x for x in thrown if x not in d.throws]
        if undeclared:
            problems.append(Problem(rel, name_tok.line, kind, name, "no @throws for " + ", ".join(undeclared)))
        return "other"

    for t in toks:
        in_type = stack[-1][0] == "type"
        if t.kind == "doc":
            if in_type and paren == 0:
                doc = t
            continue
        if not in_type:
            if t.text == "{":
                stack.append(("other", ""))
            elif t.text == "}":
                stack.pop()
            continue
        # directly inside a type body (or the file)
        if t.text == "(":
            paren += 1
        elif t.text == ")":
            paren -= 1
        if paren > 0:
            head.append(t)
            continue
        if t.text == "{":
            if stack[-1][1] == "enum" and not enum_constants:
                # an enum constant with a body: its methods are not the enum's own
                stack.append(("other", ""))
                head = []
                continue
            ctx = judge(head, doc, True) if stack[-1][1] != "file" or head else "other"
            if ctx.startswith("type:"):
                stack.append(("type", ctx.split(":", 1)[1]))
                enum_constants = False
            else:
                stack.append(("other", ""))
            head, doc = [], None
        elif t.text == ";":
            if stack[-1][1] == "enum" and not enum_constants:
                enum_constants = True
            elif stack[-1][1] != "file":
                judge(head, doc, False)
            head, doc = [], None
        elif t.text == "}":
            stack.pop()
            if stack and stack[-1][1] == "enum":
                enum_constants = True
            head, doc = [], None
        elif t.text == "," and stack[-1][1] == "enum" and not enum_constants:
            head, doc = [], None
        else:
            if stack[-1][1] == "file" and t.kind == "id" and t.text in {"package", "import"}:
                head = [t]
                continue
            head.append(t)
    return problems


# --------------------------------------------------------------------------------------------------------- Python

def returns_value(fn: ast.AST) -> bool:
    """Return True when a function returns something other than None in its own body (nested functions ignored).

    fn: an ast.FunctionDef or ast.AsyncFunctionDef.
    """
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Return) and node.value is not None and not (
                isinstance(node.value, ast.Constant) and node.value.value is None):
            return True
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
        stack.extend(ast.iter_child_nodes(node))
    return False


def check_python(path: Path, rel: str) -> list[Problem]:
    """Return the documentation problems of one Python file.

    path: the file to read. rel: its path as the report prints it.
    A file that does not parse is reported as one problem rather than stopping the check.
    """
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError as e:
        return [Problem(rel, e.lineno or 1, "module", path.stem, f"does not parse: {e.msg}")]
    problems = []
    if not ast.get_docstring(tree):
        problems.append(Problem(rel, 1, "module", path.stem, "no module docstring saying what the file is for"))

    def visit(body: list[ast.stmt]) -> None:
        """Check every class and function directly in `body`, then the bodies of classes."""
        for node in body:
            if isinstance(node, ast.ClassDef):
                doc = ast.get_docstring(node)
                if not doc or words(doc) < MIN_WORDS:
                    problems.append(Problem(rel, node.lineno, "class", node.name, "no docstring saying what it is"))
                visit(node.body)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if not doc or words(doc) < MIN_WORDS:
                    problems.append(Problem(rel, node.lineno, "function", node.name, "no docstring saying what it does"))
                    continue
                a = node.args
                names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
                names += [x.arg for x in (a.vararg, a.kwarg) if x is not None]
                missing = [p for p in names if p not in {"self", "cls"} and not re.search(rf"\b{re.escape(p)}\b", doc)]
                if missing:
                    problems.append(Problem(rel, node.lineno, "function", node.name,
                                            "the docstring does not explain " + ", ".join(missing)))
                if returns_value(node) and not re.search(r"\b[Rr]eturns?\b|:return|\byields?\b|\bYields?\b", doc):
                    problems.append(Problem(rel, node.lineno, "function", node.name,
                                            "the docstring does not say what it returns"))

    visit(tree.body)
    return problems


# ------------------------------------------------------------------------------------------------- TS / JS, shell

JS_DECL = [
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*[<(]"),
    re.compile(r"^(?:export\s+)?(?:const|let)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>"),
    re.compile(r"^(?:export\s+)?(?:const|let)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?function\b"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"),
]
JS_METHOD = re.compile(r"^\s+(?:(?:public|private|protected|static|async|readonly|override|get|set)\s+)*"
                       r"([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\([^;]*\)\s*(?::\s*[^={;]+)?\{\s*$")
JS_NOT_METHODS = {"if", "for", "while", "switch", "catch", "return", "function", "else", "do", "try", "with"}


def has_doc_above(lines: list[str], i: int, block: str = "js") -> bool:
    """Return True when the declaration on line i has a comment directly above it (decorators may sit between).

    lines: the file's lines. i: the 0-based line of the declaration. block: 'js' wants a /** ... */ comment ending
    just above; 'sh' wants a line starting with #.
    """
    j = i - 1
    while j >= 0 and (lines[j].strip().startswith("@") or not lines[j].strip()):
        if not lines[j].strip() and block == "js":
            return False
        j -= 1
    if j < 0:
        return False
    s = lines[j].strip()
    if block == "sh":
        return s.startswith("#")
    if not s.endswith("*/"):
        return False
    while j >= 0 and "/*" not in lines[j]:
        j -= 1
    return j >= 0 and "/**" in lines[j]


def check_js(path: Path, rel: str) -> list[Problem]:
    """Return the documentation problems of one TypeScript or JavaScript file, read line by line.

    path: the file to read. rel: its path as the report prints it.
    Class methods are recognised only inside a `class` block, by a line that starts a method body.
    """
    lines = path.read_text(errors="replace").splitlines()
    problems, depth, class_depths = [], 0, []
    for i, ln in enumerate(lines):
        code = re.sub(r"//.*$", "", ln)
        matched = False
        for rx in JS_DECL:
            m = rx.match(code)
            if m:
                matched = True
                kind = "class" if "class" in rx.pattern[:60] and re.search(r"\bclass\s", code) else "function"
                if not has_doc_above(lines, i):
                    problems.append(Problem(rel, i + 1, kind, m.group(1), "no /** */ comment"))
                if kind == "class":
                    class_depths.append(depth)
                break
        if not matched and class_depths and depth == class_depths[-1] + 1:
            m = JS_METHOD.match(code)
            if m and m.group(1) not in JS_NOT_METHODS and not has_doc_above(lines, i):
                problems.append(Problem(rel, i + 1, "method", m.group(1), "no /** */ comment"))
        depth += code.count("{") - code.count("}")
        while class_depths and depth <= class_depths[-1]:
            class_depths.pop()
    return problems


def check_shell(path: Path, rel: str) -> list[Problem]:
    """Return the documentation problems of one shell script: a header comment and a comment above every function.

    path: the file to read. rel: its path as the report prints it.
    """
    lines = path.read_text(errors="replace").splitlines()
    problems = []
    start = 1 if lines and lines[0].startswith("#!") else 0
    head = [ln for ln in lines[start:start + 6] if ln.strip()]
    if not head or not head[0].startswith("#") or words(" ".join(h for h in head if h.startswith("#"))) < MIN_WORDS:
        problems.append(Problem(rel, 1, "script", path.name, "no comment at the top saying what the script does"))
    for i, ln in enumerate(lines):
        m = re.match(r"^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{?", ln)
        if m and not has_doc_above(lines, i, "sh"):
            problems.append(Problem(rel, i + 1, "function", m.group(1), "no comment above it"))
    return problems


# ----------------------------------------------------------------------------------------------------------- main

CHECKERS = {".java": ("java", check_java), ".py": ("python", check_python), ".sh": ("shell", check_shell)}


def main(argv: list[str]) -> int:
    """Run the check over a code folder, print the problems and the counts, and return the exit code.

    argv: the command-line arguments after the script name (see the module docstring).
    Returns 0 when nothing is missing, 1 when something is, 2 when the root does not exist.
    """
    ap = argparse.ArgumentParser(description="Is every class and method of the production code documented?")
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--exclude", action="append", default=[], help="glob (relative path) to leave out; repeatable")
    ap.add_argument("--list", type=int, default=400, help="print at most this many problems (default 400)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"doc_check: {root} is not a folder", file=sys.stderr)
        return 2
    problems: list[Problem] = []
    counted: dict[str, list[int]] = {}
    for p in production_files(root, args.exclude):
        rel = p.relative_to(root).as_posix()
        lang, fn = CHECKERS.get(p.suffix, ("js", check_js))
        found = fn(p, rel)
        c = counted.setdefault(lang, [0, 0])
        c[0] += 1
        c[1] += len(found)
        problems.extend(found)
    for pr in problems[: args.list]:
        print(pr.text())
    if len(problems) > args.list:
        print(f"... and {len(problems) - args.list} more")
    summary = ", ".join(f"{lang}: {n} files, {k} problems" for lang, (n, k) in sorted(counted.items())) or "no files"
    verdict = "PASS" if not problems else "FAIL"
    print(f"doc_check: {verdict} — {summary}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
