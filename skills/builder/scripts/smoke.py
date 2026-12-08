#!/usr/bin/env python3
"""The key-flow smoke test at the start of an increment, on the code people merged (Elixa
docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.5).

Why. People enhanced Elixa's last increment by hand and merged it. Before a sprint is built on their version, one
question: is the ground firm? Not every test (that was the full run Bharath dropped: "1 line of code, 33 tests"),
only the 3 to 5 key flows the app exists for: `tests/acceptance/regression/`, one test per key flow of the design
index. A failure is ambiguous (people broke the flow, or changed it on purpose) and only they know which, so Elixa
holds the increment and asks them, with two answers: "Fixed" (they pushed a fix: run this again) and "Changed on
purpose" (the flow's smoke test is set aside and updated in the sprint, from their words).

    python3 smoke.py S-n          run it; writes .elixa/intake/<S-n>-smoke.json

Run from the code folder. The commands are the project's own, in `.elixa/builder.json` "sprintTest": `start` (the
stack is up and answers) then `regression` (the key flows). Retired tests are skipped as in the sprint test
(RETIRED_GREP), and so are the key flows people said they changed on purpose (`.elixa/smoke-stale.json`, a list of
test names, until the blind tester has rewritten them). The result keeps each command's exit code, seconds and the
last 60 lines of its log, and keeps a person's answer already given for this sprint ("answer"). Exit 0 pass, 1 fail,
2 it could not run.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_test  # noqa: E402  (run, retired_env: the same runner and the same retired-test rule)


def stale(code: Path) -> list:
    """The key-flow tests people said they changed on purpose, set aside until rewritten."""
    try:
        items = json.loads((code / ".elixa" / "smoke-stale.json").read_text())
    except (OSError, ValueError):
        return []
    return [str(t) for t in items if str(t).strip()] if isinstance(items, list) else []


def main(argv: list) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    sprint, code = argv[0], Path.cwd()
    try:
        profile = json.loads((code / ".elixa" / "builder.json").read_text())
    except (OSError, ValueError) as e:
        print(f"the code folder's .elixa/builder.json could not be read: {e}")
        return 2
    st = profile.get("sprintTest") or {}
    if not st.get("regression"):
        print("builder.json sprintTest has no regression command: there is no key-flow smoke test to run")
        return 2
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    extra, gone = sprint_test.retired_env(sdir)
    aside = stale(code)
    if aside:
        pats = [p for p in [extra["RETIRED_GREP"]] if p != sprint_test.NOTHING] + [re.escape(t) for t in aside]
        extra["RETIRED_GREP"] = "|".join(pats)
    env = {**os.environ, "SPRINT": sprint, "SPRINT_DIR": str(sdir), **extra}
    timeout = int(st.get("timeoutSec", 1800))
    results = []
    for kind in ("start", "regression"):
        if not st.get(kind):
            continue
        results.append(sprint_test.run(kind, st[kind], sdir, 0, env, timeout))
        if results[-1]["status"] != "pass":
            break
    out_dir = code / ".elixa" / "intake"
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / f"{sprint}-smoke.json"
    try:
        before = json.loads(f.read_text())
    except (OSError, ValueError):
        before = {}
    ok = all(r["status"] == "pass" for r in results)
    data = {"sprint": sprint, "at": datetime.now().isoformat(timespec="seconds"), "ok": ok, "results": results,
            "set_aside": aside, "retired": len(gone), "runs": int(before.get("runs") or 0) + 1,
            "answer": before.get("answer")}
    f.write_text(json.dumps(data, indent=2) + "\n")
    for r in results:
        print(f"{r['status'].upper():8s}{r['kind']:12s}{r['seconds']}s")
    print(f"key-flow smoke for {sprint}: {'PASS' if ok else 'FAIL'}" + (f" ({len(aside)} set aside)" if aside else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
