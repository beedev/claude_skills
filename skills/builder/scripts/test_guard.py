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
Exit 0 when nothing was loosened, 1 with one `LOOSENED <file>: <what>` line per problem.
"""
import argparse
import re
import subprocess
import sys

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default=".")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--range")
    g.add_argument("--commit")
    x = ap.parse_args()
    if x.commit:
        a, b = f"{x.commit}^", x.commit
    else:
        a, _, b = x.range.partition("..")
        b = b or "HEAD"
    found = problems(x.code, a, b)
    for p in found:
        print("LOOSENED " + p)
    print("test guard: " + ("FAIL" if found else "pass"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
