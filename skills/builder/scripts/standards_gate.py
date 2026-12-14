#!/usr/bin/env python3
"""The standards gate: the project's standards pack, run on the whole code, failing on any breach not accepted.

Why (Elixa standards design 2026-12-12 section 4.3 rule 4). CRM's end review found 9 HFN leaks that every row had
walked past. The first gate (13 Dec) blocked a row only for findings in files the row changed; CRM rerun 5 (14 Dec)
showed why that is not enough: sprint zero laid the whole foundation off the pack (no HFN component library, the
prototype's own CSS, the stack file's coverage floor and image), and every later row passed because the breaches
sat in files it had not touched. Rules that report `package.json`, `pom.xml` or `application.yml` can never be
pinned to "the row's files" either. So the gate now judges the whole code every time: a project starts clean
(sprint zero cannot end with a breach), and from then on any breach is new and blocks whoever made it. The pack's
runner takes seconds, so this costs nothing.

    python3 standards_gate.py --code <code folder> --planning <planning folder> [--json out] [--report]

Accepted breaches: `<planning>/.elixa/standards/<code folder name>-baseline.json`, `[{"rule", "file", "what", "why",
"decidedBy"}]`, only for code that existed before Elixa built on it (a Companion or enhancement project), written by a
person's decision; a new build has none. A finding matches by rule, file and text (not line, which moves). It lives
in the planning folder for the same reason as the results: it quotes the findings, and inside the code the pack
would find them again.

The locked architecture answers with a scripted check (arch_checks.py, e.g. N2: model calls through an OpenAI-compatible
gateway, base URL, key and model from configuration) are judged with the pack, as rules `arch-<id>`, pack or no pack.

A check that crashed (ERROR) blocks too: a rule nobody could check is not a rule that passed.
`--report`: print every finding, never block (exit 0), as the end review does (it reports, it fixes nothing).
The runner's full results go to `<planning>/.elixa/standards/<code folder name>-last.json`, never into the code
folder: a results file inside the code would be scanned by the pack (its quoted values tripped the secrets check)
and shipped to the customer. `--base` and `--all` are accepted and ignored (older callers).
Exit 0 clean (or no pack), 1 a blocking breach, 2 the runner could not run.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def file_of(finding: str) -> str:
    """`frontend/src/A.tsx:12 a native <button>` -> `frontend/src/A.tsx`."""
    head = finding.split(" ", 1)[0]
    path, _, line = head.rpartition(":")
    return path if path and line.replace("-", "").isdigit() else head


def what_of(finding: str) -> str:
    """The finding's text without its place: what stays the same when lines move."""
    return finding.split(" ", 1)[1].strip() if " " in finding else ""


def accepted(where: Path) -> set:
    try:
        rows = json.loads(where.read_text())
    except (OSError, ValueError):
        return set()
    return {(r.get("rule"), r.get("file"), r.get("what")) for r in rows if isinstance(r, dict)}


def _committed(code: Path, a) -> int:
    """Run the gate on the committed code: HEAD exported to a folder of the same name (results keep that name)."""
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="standards-gate-"))
    try:
        exp = tmp / (a.name or code.name)
        exp.mkdir()
        # checkout-index from HEAD's tree, not `git archive`: .gitattributes export-ignore cannot hide a file from the
        # gate (submodules are not exported; LFS files arrive as pointers)
        env = dict(os.environ, GIT_INDEX_FILE=str(tmp / "index"))
        for cmd in (["read-tree", "HEAD"], ["checkout-index", "-a", f"--prefix={exp}/"]):
            r = subprocess.run(["git", "-C", str(code)] + cmd, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                print(f"the committed code could not be read (git {cmd[0]}): {r.stderr[-400:]}")
                return 2
        argv = [sys.argv[0], "--code", str(exp), "--planning", a.planning] + (["--json", a.json] if a.json else []) \
            + (["--name", a.name] if a.name else []) \
            + (["--report"] if a.report else [])
        old = sys.argv
        sys.argv = argv
        try:
            return main()
        finally:
            sys.argv = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True)
    ap.add_argument("--planning", required=True)
    ap.add_argument("--json")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--base")                       # ignored: the gate judges the whole code (14 Dec)
    ap.add_argument("--all", action="store_true")   # ignored: the same
    # what ships, not what is on disk (CRM rerun 6, 14 Dec): sprint zero left an empty dto/ folder, which git cannot
    # hold; the gate passed the folder while the committed code broke hfn-java-skeleton, and each helper's copy
    # passed or failed depending on whether it had the empty folder. --committed judges `git archive HEAD` only
    ap.add_argument("--committed", action="store_true")
    ap.add_argument("--name")       # the code folder's name for the results and baseline (a worktree passes main's)
    a = ap.parse_args()
    code = Path(a.code).resolve()
    if a.committed:
        return _committed(code, a)
    planning = Path(a.planning).expanduser().resolve()
    pack = planning / "inputs" / "standards"
    runner = pack / "checks" / "run.py"
    # the locked architecture answers with a scripted check (arch_checks.py; CRM rerun 6: N2 was broken unnoticed)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import arch_checks
    arch = [{"id": rid, "rule": rule, "status": "FAIL" if fs else "PASS", "findings": fs}
            for rid, rule, fs in arch_checks.run(code, planning)]
    name = a.name or code.name
    out = planning / ".elixa" / "standards" / f"{name}-last.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not runner.exists():
        if not arch:
            print("no standards pack in the planning folder: nothing to gate")
            return 0
        res = {"results": [], "counts": {}}
    else:
        p = subprocess.run([sys.executable, str(runner), "--code", str(code), "--pack", str(pack), "--json",
                            str(out)], capture_output=True, text=True, timeout=1800)
        try:
            res = json.loads(out.read_text())
        except (OSError, ValueError):
            print("the standards runner wrote no results:\n" + (p.stdout + p.stderr)[-1500:])
            return 2
    res["results"] = list(res.get("results") or []) + arch
    ok = accepted(out.parent / f"{name}-baseline.json")
    blocking, kept, errors, review = [], [], [], []
    for r in res["results"]:
        if r["status"] == "ERROR":
            errors.append(f"{r['id']}: {(r.get('notes') or '')[:200]}")
        if r["status"] == "REVIEW":
            review.append(f"{r['id']}: {r['rule'][:120]}")
        for f in r["findings"]:
            line = f"{r['id']} ({r['rule'][:80]}): {f}"
            (kept if (r["id"], file_of(f), what_of(f)) in ok else blocking).append(line)
    summary = {"blocking": blocking, "accepted": kept, "errors": errors, "review": review,
               "counts": res.get("counts"), "results": str(out)}
    if a.json:
        Path(a.json).write_text(json.dumps(summary, indent=1))
    for b in blocking:
        print("BREACH " + b)
    for e in errors:
        print("CHECK ERROR " + e)
    if kept:
        print(f"{len(kept)} accepted finding(s) ({out.parent.name}/{name}-baseline.json)")
    if a.report:
        print(f"standards: {len(blocking)} breach(es), {len(errors)} check error(s), {len(review)} rule(s) for a "
              f"person to judge (REVIEW)")
        return 0
    bad = blocking or errors
    print("standards gate: " + ("FAIL" if bad else "pass") + f" ({len(blocking)} breach(es) in the code, "
          f"{len(errors)} check error(s))")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
