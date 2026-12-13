#!/usr/bin/env python3
"""The standards gate: the project's standards pack, run on the code, failing on a breach in what this work changed.

Why (Elixa standards design 2026-12-12 section 4.3 rule 4; build plan 13 Dec section H item 3). CRM's end review found
9 HFN leaks (native buttons, ten `<Link className="btn">`, an unused HFNCard, unwired gates) that every row had walked
past, because nothing ran the customer's rules while the code was written. Here the pack's own checks
(`<planning>/inputs/standards/checks/run.py`, copied with the pack) run at the end of every row, and a FAIL in a file
the row created or changed blocks the row until it is fixed. A breach in a file the row did not touch is reported,
not blocked: it belongs to the row that made it, and the end review (`--all`) blocks on every one.

    python3 standards_gate.py --code <code folder> --planning <planning folder> [--base <git sha>] [--all] [--json out]

`--base`: the commit the row started from (row.json `base`); the changed files are `git diff --name-only <base>` plus
untracked files. Without a base, the working tree's changes against HEAD. `--all`: block on every finding (the end
review). Exit 0 clean (or no pack), 1 a blocking breach, 2 the runner could not run.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def changed(code: Path, base: str | None) -> set[str]:
    def git(*a):
        p = subprocess.run(["git", "-C", str(code), *a], capture_output=True, text=True)
        return p.stdout.splitlines() if p.returncode == 0 else []
    files = set(git("diff", "--name-only", base or "HEAD")) | set(git("ls-files", "--others", "--exclude-standard"))
    return {f.strip() for f in files if f.strip()}


def file_of(finding: str) -> str:
    """`frontend/src/A.tsx:12 a native <button>` -> `frontend/src/A.tsx`."""
    head = finding.split(" ", 1)[0]
    path, _, line = head.rpartition(":")
    return path if path and line.replace("-", "").isdigit() else head


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True)
    ap.add_argument("--planning", required=True)
    ap.add_argument("--base")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    code, pack = Path(a.code).resolve(), Path(a.planning).expanduser().resolve() / "inputs" / "standards"
    runner = pack / "checks" / "run.py"
    if not runner.exists():
        print("no standards pack in the planning folder: nothing to gate")
        return 0
    out = code / ".elixa" / "standards-last.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([sys.executable, str(runner), "--code", str(code), "--pack", str(pack), "--json", str(out)],
                       capture_output=True, text=True, timeout=1800)
    try:
        res = json.loads(out.read_text())
    except (OSError, ValueError):
        print("the standards runner wrote no results:\n" + (p.stdout + p.stderr)[-1500:])
        return 2
    mine = None if a.all else changed(code, a.base)
    blocking, elsewhere, errors = [], [], []
    for r in res["results"]:
        if r["status"] == "ERROR":
            errors.append(f"{r['id']}: {r['notes'][:200]}")
        for f in r["findings"]:
            line = f"{r['id']} ({r['rule'][:80]}): {f}"
            (blocking if mine is None or file_of(f) in mine else elsewhere).append(line)
    summary = {"blocking": blocking, "elsewhere": elsewhere, "errors": errors, "counts": res.get("counts")}
    if a.json:
        Path(a.json).write_text(json.dumps(summary, indent=1))
    for b in blocking:
        print("BREACH " + b)
    if elsewhere:
        print(f"{len(elsewhere)} finding(s) in files this work did not touch (the end review blocks on them)")
    for e in errors:
        print("CHECK ERROR " + e)
    print("standards gate: " + ("FAIL" if blocking else "pass") + f" ({len(blocking)} breach(es) in the changed files)")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
