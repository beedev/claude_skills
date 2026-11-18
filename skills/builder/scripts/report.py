#!/usr/bin/env python3
"""Build a slice's report from results, never from what agents said (lessons L3/L4).

    report.py <slice-dir> [--base <git ref>]      (run from the code repository root)

Reads dod.json, results.json, results-*.json, ready.md, gates.json and frozen.json in <slice-dir>, plus the git log
since --base (default: the merge base with main). Writes <slice-dir>/report.md: verdict first, then anything failing,
the DoD table with evidence links, manual items, commits, how to run it, numbers. Standard library only.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> str:
    """Run git with args in the current folder and return its output, or "" when git fails or is missing.

    args: the git arguments.
    """
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def main() -> None:
    """Write report.md for one slice from results.json, the DoD, the gates and the amendments only.

    Reads the command line: the slice folder. Failing items come first; the verdict says DONE only when every
    automated item passes.
    """
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = Path.cwd()
    sdir = root / sys.argv[1]
    dod = json.loads((sdir / "dod.json").read_text())
    res = json.loads((sdir / "results.json").read_text())
    rounds = len(list(sdir.glob("results-*.json")))
    gates = json.loads((sdir / "gates.json").read_text()) if (sdir / "gates.json").is_file() else []
    frozen = json.loads((sdir / "frozen.json").read_text()) if (sdir / "frozen.json").is_file() else {}
    by_id = {r["id"]: r for r in res["items"]}
    counts = res.get("counts", {})
    failing = [r for r in res["items"] if r["status"] not in ("pass", "manual")]
    manual = [r for r in res["items"] if r["status"] == "manual"]
    regression = res.get("regression") or []
    broke = [r for r in regression if r["status"] not in ("pass", "manual", "superseded")]
    # the planning documents the design rests on, compared with now (Part E.6); a person confirms with a 'basis' gate
    changed = []
    planning = (dod.get("design") or {}).get("planning")
    if planning and (dod.get("design") or {}).get("sources"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from sources import stale
        changed = stale(sdir, Path(planning))
        made = (dod.get("design") or {}).get("madeAt") or ""
        if any(g.get("gate") == "basis" and g.get("decision") == "approved" and str(g.get("at", "")) >= made for g in gates):
            changed = [dict(c, confirmed=True) for c in changed]
    unconfirmed = [c for c in changed if not c.get("confirmed")]
    if failing or broke or unconfirmed:
        parts = [f"{len(failing)} of {len(res['items'])} items do not pass"] if failing else []
        parts += [f"{len(broke)} check{'s' if len(broke) != 1 else ''} of earlier slices broke"] if broke else []
        parts += [f"{len(unconfirmed)} planning document{'s' if len(unconfirmed) != 1 else ''} changed after the design"] if unconfirmed else []
        verdict = "NOT DONE: " + "; ".join(parts)
    elif manual:
        verdict = f"DONE, with {len(manual)} manual item(s) for a person to tick"
    else:
        verdict = "DONE: every item passes"
    base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else (git("merge-base", "HEAD", "main") or "")
    log = git("log", "--oneline", f"{base}..HEAD") if base else git("log", "--oneline", "-30")

    L = [f"# {dod.get('slice')}: {dod.get('title', '')}", "",
         f"**Verdict: {verdict}.** Checked by `check.py` in round {res.get('round')} at {res.get('at')}"
         f" ({rounds} check round(s) in all). Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ".", ""]
    if res.get("setup_failed"):
        L += [f"> Setup failed: {res['setup_failed']}", ""]
    if failing:
        L += ["## Not passing (first)", ""]
        for r in failing:
            halves = (f" (behaviour {r['behaviour']}, design {r['design']})" if r.get("design") else "")
            L += [f"- **{r['id']}** ({r['status']}{halves}): {r.get('statement', '')}",
                  f"  - {r.get('note') or ''} evidence: `{r['evidence']}`" + (f", design: `{r['design_evidence']}`" if r.get("design_evidence") else "")]
            if r.get("tail"):
                L += ["  ```", *["  " + x for x in r["tail"].splitlines()[-12:]], "  ```"]
        L.append("")
    if regression:
        rc = res.get("regression_counts") or {}
        L += ["## Earlier slices still pass (regression)", "",
              f"Every automated check of the slices approved before this one ran again: "
              + ", ".join(f"{k} {v}" for k, v in sorted(rc.items())) + ".", ""]
        for r in broke:
            L += [f"- **{r['slice']} {r['id']}** ({r['status']}): {r.get('statement', '')}",
                  f"  - {r.get('note') or ''} evidence: `{r['evidence']}`"]
        L.append("")
    elif res.get("regression_skipped"):
        # check.py runs earlier slices only in a round whose own items are all green: say so, never imply "nothing broke"
        L += ["## Earlier slices (regression): NOT RUN in this round", "",
              f"Not run because {res['regression_skipped']}. Nothing is known about earlier slices from this round.", ""]
    if changed:
        L += ["## Planning documents changed after the design", "",
              "The design was made on these documents; they have changed since. Look at the items that cite them, then "
              "redo the design or record a 'basis' gate approved by a person.", ""]
        L += [f"- `{c['path']}` ({c['source']}){' (deleted)' if c.get('missing') else ''}: items "
              f"{', '.join(c['items']) or 'none cite it'}{' — confirmed by a person' if c.get('confirmed') else ''}" for c in changed]
        L.append("")
    L += ["## Definition of done", "", "| id | kind | statement | source | check | result |", "|---|---|---|---|---|---|"]
    for it in dod["items"]:
        r = by_id.get(it["id"], {})
        chk = it.get("check") or {}
        how = "manual" if chk.get("type") == "manual" else f"`{chk.get('run', '')}`"
        d = it.get("design") or {}
        statement = it.get('statement', '').replace('|', '/')
        src = list(it.get('source') or [])
        if d:
            statement += f"<br>**Design:** {d.get('statement', '').replace('|', '/')}"
            src += [x for x in d.get("source") or [] if x not in src]
        result = f"**{r.get('status', 'not run')}**"
        if r.get("design"):
            result += f" (behaviour {r.get('behaviour')}, design {r.get('design')})"
        L.append(f"| {it['id']} | {it.get('kind', '')} | {statement} | {', '.join(src)} | {how} | {result} [log]({r.get('evidence', '')}) |")
    L.append("")
    if manual:
        L += ["## For a person to tick", ""] + [f"- **{r['id']}**: {r.get('statement')}: {r.get('note')}" for r in manual] + [""]
    if gates:
        L += ["## Gates", ""] + [f"- {g.get('gate')}: **{g.get('decision')}** by {g.get('by')} at {g.get('at')}: {g.get('note', '')}"
                                 for g in gates] + [""]
    if frozen:
        L += [f"Tests frozen at {frozen.get('frozenAt')} ({len(frozen.get('files', {}))} files); "
              f"tampered in the last round: {res.get('tampered') or 'none'}.", ""]
    L += ["## Commits", "", "```", log or "(none)", "```", ""]
    if (sdir / "ready.md").is_file():
        L += ["## Readiness and assumptions", "", f"See [ready.md](ready.md).", ""]
    if dod.get("howToRun"):
        L += ["## How to see it running", ""] + [f"1. `{c}`" for c in dod["howToRun"]] + [""]
    (sdir / "report.md").write_text("\n".join(L))
    print(json.dumps({"ok": True, "verdict": verdict}))


if __name__ == "__main__":
    main()
