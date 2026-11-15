#!/usr/bin/env python3
"""Run every check of a slice's definition of done and record the evidence. A script, not an agent, decides
"done" (lesson L3 in Elixa's docs/planner/BUILDER-DESIGN.md: an agent's claim is not evidence).

    check.py <slice-dir>            e.g. check.py epics/SL-01      (run from the code repository root)

Reads <slice-dir>/dod.json and <slice-dir>/frozen.json. Writes <slice-dir>/results.json (latest), a numbered copy
results-<n>.json (the history the report counts rounds from) and one evidence log per item in <slice-dir>/evidence/.
Prints one JSON line with the counts; exits 0 only when every automated item passes.

Frozen tests: a test file whose sha256 differs from frozen.json fails every item that names it, as "tampered".
Only a person-approved DoD amendment may change a frozen test (the amendment refreezes it).
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

TAIL = 60


def sha(path: Path) -> str:
    """Return the sha256 of a file as hex, or "missing" when it does not exist.

    path: the file to fingerprint (a frozen test, compared with frozen.json to catch an edited test).
    """
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def run(cmd: str, cwd: Path, timeout: int, log: Path) -> tuple[int, float, str]:
    """Run one check command and return (exit code, seconds taken, the last lines of its output).

    cmd: the shell command from dod.json. cwd: the folder it runs in. timeout: seconds before the whole process
    group is killed (the code is then 124). log: the evidence file; the command and all its output are written there.
    """
    start = time.monotonic()
    with open(log, "w") as out:
        out.write(f"$ {cmd}\n(cwd {cwd})\n\n")
        out.flush()
        try:
            # own process group + output to a file: a stuck child cannot hang the check (lesson L6)
            p = subprocess.Popen(cmd, shell=True, cwd=cwd, stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
            code = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, 9)
            code = 124
            out.write(f"\n[check.py] timed out after {timeout}s\n")
    took = time.monotonic() - start
    tail = "\n".join(log.read_text(errors="replace").splitlines()[-TAIL:])
    return code, round(took, 1), tail


def main() -> None:
    """Run every item of one slice's DoD, write results.json, results-NN.json and the evidence logs.

    Takes the slice folder from the command line. Exits 0 only when every automated item passes; prints the counts
    as one JSON line. Setup steps run first and teardown steps always run last.
    """
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = Path.cwd()
    sdir = (root / sys.argv[1]).resolve()
    dod = json.loads((sdir / "dod.json").read_text())
    frozen_file = sdir / "frozen.json"
    frozen = json.loads(frozen_file.read_text()).get("files", {}) if frozen_file.is_file() else {}
    tampered = {f for f, h in frozen.items() if sha(root / f) != h}
    ev = sdir / "evidence"
    ev.mkdir(exist_ok=True)

    results, setup_failed = [], None
    for i, step in enumerate(dod.get("setup") or []):
        code, took, tail = run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 900)),
                               ev / f"_setup-{i + 1}.log")
        if code != 0:
            setup_failed = f"setup step {i + 1} failed (exit {code}): {step['run']}"
            break

    for item in dod["items"]:
        chk = item.get("check") or {}
        rec = {"id": item["id"], "kind": item.get("kind"), "statement": item.get("statement"),
               "evidence": str((ev / f"{item['id']}.log").relative_to(root))}
        names = set(chk.get("tests") or [])
        if chk.get("type") == "manual":
            rec.update(status="manual", note=chk.get("how") or "a person checks this at the approval gate")
        elif names & tampered:
            rec.update(status="tampered", note=f"frozen test changed without an approved amendment: {sorted(names & tampered)}")
        elif setup_failed:
            rec.update(status="blocked", note=setup_failed)
        elif not chk.get("run"):
            rec.update(status="fail", note="no check command: an item without a check cannot be done")
        else:
            code, took, tail = run(chk["run"], root / chk.get("cwd", "."), int(chk.get("timeoutSec", 600)),
                                   ev / f"{item['id']}.log")
            rec.update(status="pass" if code == 0 else "fail", exit=code, seconds=took)
            if code != 0:
                rec["tail"] = tail[-1500:]
        results.append(rec)

    for i, step in enumerate(dod.get("teardown") or []):
        run(step["run"], root / step.get("cwd", "."), int(step.get("timeoutSec", 300)), ev / f"_teardown-{i + 1}.log")

    counts: dict = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    history = sorted(sdir.glob("results-*.json"))
    out = {"slice": dod.get("slice"), "round": len(history) + 1, "at": datetime.now().isoformat(timespec="seconds"),
           "counts": counts, "setup_failed": setup_failed, "tampered": sorted(tampered), "items": results}
    (sdir / "results.json").write_text(json.dumps(out, indent=1))
    (sdir / f"results-{out['round']:02d}.json").write_text(json.dumps(out, indent=1))
    automated_ok = all(r["status"] in ("pass", "manual") for r in results)
    print(json.dumps({"round": out["round"], "counts": counts, "setup_failed": setup_failed,
                      "all_automated_pass": automated_ok}))
    sys.exit(0 if automated_ok else 1)


if __name__ == "__main__":
    main()
