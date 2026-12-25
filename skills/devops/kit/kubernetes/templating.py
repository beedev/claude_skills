"""Fill a customer's file shapes with facts. Small on purpose: a value, a loop, a condition, and a refusal when a fact is not there.

    [[ host ]]                      the fact. Alone after "key:" or "- " it is written as a safe YAML value; inside other text it may
                                    hold only letters, digits and . _ : / @ -
    [[ each s in secrets ]] ... [[ end ]]
    [[ if migrate ]] ... [[ end ]]      a fact that may be absent, false or empty ([[ if not x ]] too)

A fact that is missing, empty or OPEN is never written: Open says which one. Python's own library only.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

TAG = re.compile(r"\[\[\s*(.*?)\s*\]\]")
PLAIN = re.compile(r"[A-Za-z0-9._:/@-]*")
MISSING = object()


class Open(Exception):
    """A fact the template needs and nobody gave."""

    def __init__(self, name: str):
        super().__init__(name)
        self.name = name


def look(facts: Dict[str, Any], name: str) -> Any:
    v: Any = facts
    for k in name.split("."):
        v = v.get(k, MISSING) if isinstance(v, dict) else MISSING
        if v is MISSING:
            return MISSING
    return v


def is_open(v: Any) -> bool:
    return v is MISSING or v is None or v == "" or (isinstance(v, str) and v.strip().upper() == "OPEN")


def _parse(text: str) -> List[Any]:
    """[text | ("value", name) | ("each", var, name, [...]) | ("if", not, name, [...])]"""
    root: List[Any] = []
    stack: List[Tuple[Any, List[Any]]] = [(None, root)]
    at = 0
    for m in TAG.finditer(text):
        word = m.group(1)
        a, b = m.start(), m.end()
        block = re.match(r"(each|if|end)\b", word)
        if block:                                            # a line that holds only a block mark leaves no empty line
            ls = text.rfind("\n", 0, a) + 1
            le = text.find("\n", b)
            le = len(text) if le < 0 else le + 1
            if not text[ls:a].strip() and not text[b:le].strip():
                a, b = ls, le
        stack[-1][1].append(text[at:a])
        at = b
        each, cond = re.fullmatch(r"each (\w+) in ([\w.]+)", word), re.fullmatch(r"if (not )?([\w.]+)", word)
        if each or cond:
            inner: List[Any] = []
            node = ("each", each.group(1), each.group(2), inner) if each else ("if", bool(cond.group(1)), cond.group(2), inner)
            stack[-1][1].append(node)
            stack.append((node, inner))
        elif word == "end":
            if len(stack) == 1:
                raise ValueError("an [[ end ]] without its beginning")
            stack.pop()
        elif re.fullmatch(r"[\w.]+", word):
            stack[-1][1].append(("value", word))
        else:
            raise ValueError(f"[[ {word} ]] is not understood")
    if len(stack) > 1:
        raise ValueError(f"[[ {stack[-1][0][0]} … ]] has no [[ end ]]")
    root.append(text[at:])
    return root


def _write(nodes: List[Any], facts: Dict[str, Any], out: List[str]) -> None:
    for i, n in enumerate(nodes):
        if isinstance(n, str):
            out.append(n)
        elif n[0] == "each":
            rows = look(facts, n[2])
            if rows is MISSING:
                raise Open(n[2])
            for r in ([{"name": k, "value": v} for k, v in rows.items()] if isinstance(rows, dict) else rows or []):
                _write(n[3], {**facts, n[1]: r}, out)
        elif n[0] == "if":
            v = look(facts, n[2])
            if (v is MISSING or not v) == n[1]:
                _write(n[3], facts, out)
        else:
            v = look(facts, n[1])
            if is_open(v):
                raise Open(n[1])
            before = "".join(out)[-200:].rsplit("\n", 1)[-1]
            after = nodes[i + 1] if i + 1 < len(nodes) else ""
            alone = re.search(r"(:|^\s*-|- \w[\w.-]*:)\s*$", before) and isinstance(after, str) and re.match(r"[ \t]*(\n|$)", after)
            if alone:
                out.append(json.dumps(v, ensure_ascii=False))            # JSON is YAML: no value can break out of its place
            elif isinstance(v, (dict, list)) or not PLAIN.fullmatch(str(v)):
                raise ValueError(f"{n[1]} is {str(v)[:80]!r}: inside other text only letters, digits and . _ : / @ - are safe")
            else:
                out.append(str(v))


def fill(text: str, facts: Dict[str, Any]) -> str:
    out: List[str] = []
    _write(_parse(text), facts, out)
    return "".join(out)


def names(text: str) -> List[str]:
    """The facts a template asks for, without the loop's own."""
    found: List[str] = []

    def walk(nodes: List[Any], own: tuple) -> None:
        for n in nodes:
            if isinstance(n, tuple):
                name = n[1] if n[0] == "value" else n[2]
                if name.split(".")[0] not in own and name not in found:
                    found.append(name)
                if n[0] != "value":
                    walk(n[3], own + ((n[1],) if n[0] == "each" else ()))
    walk(_parse(text), ())
    return found
