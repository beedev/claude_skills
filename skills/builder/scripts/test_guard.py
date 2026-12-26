#!/usr/bin/env python3
"""The no-loosening guard: a change to the acceptance tests may fix a wrong test, never weaken one.

Why (Bharath 2026-12-13, for full auto: the blind tester may fix a wrong test without waiting for him, "a script
would block any change that removes or loosens an assertion"). The last CRM run spent 658 minutes waiting for a person
to record test changes. Here the script, not a person, refuses the one thing a test change must never do: make the
suite check less. It compares each changed test file before and after:

- the number of assertions in it may not drop (assert, expect(, assertThat, Assert., .should, toBe/toEqual/...);
- no test may disappear (def test_, test(/it(, @Test, [Fact]/[Test]/[TestMethod]);
- no skip, fixme or xfail may be added;
- no test file may be deleted.

A changed expected VALUE is not loosening (the blind tester changes one only when the requirement gives a different
value, and quotes it); the guard counts what is checked, not what it is checked against.

    python3 test_guard.py --code <folder> --range <a>..<b>     (or --commit <sha>: that one commit)
                          [--scope <.elixa/sprints/BUILD/blind-scope.json>]
Exit 0 when nothing was loosened, 1 with one `LOOSENED <file>: <what>` line per problem.

In an increment (scripts/increment.py, Bharath 15 Dec 2026) the blind tester writes tests only for the rows in
blind-scope.json; the earlier rows' tests are kept as they are. With --scope, a commit that changes or deletes an
existing `tests/acceptance/BUILD/<KEY>.*` of a row outside the scope, or changes or deletes an existing key-flow test
in `tests/acceptance/regression/` (it may only gain new flows), fails with one `OUT OF SCOPE <file>: <what>` line.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import titles  # noqa: E402 - which requirement a test file is for

GUARDED = ("tests/acceptance", ".elixa/sprints")
TEST_FILE = re.compile(r"(^|/)tests/acceptance/|expected\.json$")
ASSERT = re.compile(r"\bassert\b|\bexpect\s*\(|\bassertThat\s*\(|\bAssert\.\w+|\.should\b|\bassert_\w+\s*\(|"
                    r"\.to(?:Be|Equal|StrictEqual|Contain|Match|Have\w*|Throw\w*)\b|\bverify\s*\(")
TEST = re.compile(r"^\s*(?:async\s+)?def\s+test_\w+|\b(?:test|it)\s*\(\s*['\"`]|@Test\b|\[(?:Fact|Theory|Test|TestMethod)\b",
                  re.M)
SKIP = re.compile(r"(\b(?:test|it|describe)\.(?:skip|fixme)\b|\bx(?:it|describe|test)\s*\(|"
                  r"@pytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.skip\s*\(|@Disabled\b|@Ignore\b|\[Ignore\b|\bSkip\s*=)")


def git(code, *a):
    p = subprocess.run(["git", "-C", code, *a], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def show(code, rev, path):
    return git(code, "show", f"{rev}:{path}") if rev else None


def counts(text):
    if text is None:
        return None
    if text.lstrip().startswith("{") or text.lstrip().startswith("["):      # expected.json: its checks are its keys
        return {"asserts": len(re.findall(r'"\w[^"]*"\s*:', text)), "tests": 0, "skips": len(SKIP.findall(text))}
    return {"asserts": len(ASSERT.findall(text)), "tests": len(TEST.findall(text)), "skips": len(SKIP.findall(text))}


def problems(code, a, b):
    out = []
    names = (git(code, "diff", "--name-status", a, b, "--", *GUARDED) or "").splitlines()
    for line in names:
        parts = line.split("\t")
        status, path = parts[0], parts[-1]
        if not TEST_FILE.search(path):
            continue
        before, after = counts(show(code, a, parts[1] if len(parts) > 2 else path)), counts(show(code, b, path))
        if status.startswith("D") or after is None:
            out.append(f"{path}: the test file was deleted")
            continue
        if before is None:                      # a new file adds checks: nothing to loosen
            continue
        if after["asserts"] < before["asserts"]:
            out.append(f"{path}: assertions {before['asserts']} -> {after['asserts']}")
        if after["tests"] < before["tests"]:
            out.append(f"{path}: tests {before['tests']} -> {after['tests']}")
        if after["skips"] > before["skips"]:
            out.append(f"{path}: skip/fixme/xfail {before['skips']} -> {after['skips']}")
    return out


OF_THE_BUILD = "tests/acceptance/BUILD/"


def scope_problems(code, a, b, rows):
    """The changes between a and b to test files the increment's blind tester may not touch (rows: the scope)."""
    out = []
    keep = set(rows or [])
    for line in (git(code, "diff", "--name-status", "--no-renames", a, b, "--", "tests/acceptance") or "").splitlines():
        parts = line.split("\t")
        status, path = parts[0], parts[-1]
        if status.startswith("A"):
            continue                            # a new file: a new row's tests or a new key flow
        what = "deleted" if status.startswith("D") else "changed"
        row = titles.row_of(path[len(OF_THE_BUILD):]) if path.startswith(OF_THE_BUILD) else ""
        if row and row not in keep:
            out.append(f"{path}: {what}, and {row} is not in this increment's blind scope")
        elif path.startswith("tests/acceptance/regression/"):
            out.append(f"{path}: {what}; in an increment the key-flow tests may only gain new flows")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default=".")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--range")
    g.add_argument("--commit")
    ap.add_argument("--scope")
    x = ap.parse_args()
    if x.commit:
        a, b = f"{x.commit}^", x.commit
    else:
        a, _, b = x.range.partition("..")
        b = b or "HEAD"
    found = problems(x.code, a, b)
    for p in found:
        print("LOOSENED " + p)
    outside = []
    if x.scope:
        import json
        try:
            rows = json.loads(open(x.scope).read()).get("rows") or []
        except (OSError, ValueError):
            rows = []
        outside = scope_problems(x.code, a, b, rows)
        for p in outside:
            print("OUT OF SCOPE " + p)
    print("test guard: " + ("FAIL" if found or outside else "pass"))
    return 1 if found or outside else 0


if __name__ == "__main__":
    sys.exit(main())
