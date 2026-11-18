#!/usr/bin/env python3
"""Send a slice's state to Elixa as the code folder's files say it is, and read back people's decisions.

    elixa_sync.py <slice-dir>                      send the build order and this slice (run from the code folder root)
    elixa_sync.py <slice-dir> --pull               print the decisions people made in Elixa that are not applied yet
    elixa_sync.py <slice-dir> --applied <id,id>    send, and mark those decisions applied (after writing them to gates.json)

The project is `.elixa/builder.json` elixaProjectId; the server is the `codeloom` MCP server configured for this
folder (or ELIXA_MCP_CONFIG), the same way the planner's upload script finds it (its client is reused). The
state is worked out from the files only: gates.json, dod.json, frozen.json, results-NN.json, report.md. Prints
one JSON line. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent.parent / "planner" / "scripts"))
try:
    from elixa_upload import Client, server_config  # noqa: E402  (the planner skill's MCP client)
except ImportError:  # pragma: no cover
    sys.exit(json.dumps({"ok": False, "error": "the planner skill's scripts/elixa_upload.py is needed next to this skill"}))

TAIL_LINES = 40


def git(*args: str) -> str:
    """Run git with args in the current folder and return its output, or "" when git fails or is missing.

    args: the git arguments, e.g. ("rev-parse", "HEAD").
    """
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def read_json(p: Path, default: Any) -> Any:
    """Return the parsed JSON of file p, or default when it is missing or not valid JSON.

    p: the file. default: what to return instead (None, [] or {} as the caller needs).
    """
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def design_docs(root: Path, sdir: Path) -> list:
    """The slice's design documents for Elixa's Design tab, read from the files the run wrote: the DoD with its
    design (dod.md), the Tech Lead's briefs (briefs/*.md) and the code reviews (reviews/*.md, code-review.md).

    root: the code folder. sdir: the slice folder.
    @return [{kind: dod | brief | review, name, path, text}], dod first, then briefs and reviews by name
    """
    out = []
    def add(kind: str, p: Path) -> None:
        text = read_text(p)
        if text is not None:
            out.append({"kind": kind, "name": p.stem, "path": str(p.relative_to(root)), "text": text})
    if (sdir / "dod.md").is_file():
        add("dod", sdir / "dod.md")
    for p in sorted((sdir / "briefs").glob("*.md")):
        add("brief", p)
    for p in sorted((sdir / "reviews").glob("*.md")) + ([sdir / "code-review.md"] if (sdir / "code-review.md").is_file() else []):
        add("review", p)
    return out


def read_text(p: Path) -> Optional[str]:
    """Return the text of file p, or None when it cannot be read.

    p: the file (a report, the amendments, the ready check).
    """
    try:
        return p.read_text(errors="replace")
    except OSError:
        return None


def last_decision(gates: List[Dict[str, Any]], gate: str) -> Optional[str]:
    """Return the latest decision recorded for one gate, or None when the gate has none.

    gates: the entries of gates.json, oldest first. gate: the gate name (dod, slice, amendment:A-1, ...).
    """
    for g in reversed(gates):
        if g.get("gate") == gate:
            return str(g.get("decision") or "")
    return None


def state_of(sdir: Path, gates: List[Dict[str, Any]]) -> str:
    """Return the slice's state: the furthest step its files show (waiting, ready, dod-review, ... approved).

    sdir: the slice folder. gates: the entries of gates.json. A slice sent back is building again until its next
    report; the state never comes from what an agent says, only from which files and gate decisions exist.
    """
    sl = last_decision(gates, "slice")
    if sl in ("approved", "auto-approved"):
        return "approved"
    if sl == "sent-back":
        return "sent-back"
    if (sdir / "report.md").is_file():
        return "report"
    if (sdir / "results.json").is_file():
        return "verifying"
    if (sdir / "frozen.json").is_file():
        return "building"
    if last_decision(gates, "dod") in ("approved", "auto-approved"):
        return "dod-approved"
    if (sdir / "dod.json").is_file():
        return "dod-review"
    if (sdir / "ready.md").is_file():
        return "ready"
    return "waiting"


def tail(root: Path, rel: Optional[str]) -> Optional[str]:
    """Return the last lines of an evidence log, or None when there is no log or it cannot be read.

    root: the code folder. rel: the log's path relative to it, as results.json records it (may be None).
    """
    if not rel:
        return None
    text = read_text(root / rel)
    return None if text is None else "\n".join(text.splitlines()[-TAIL_LINES:])


def rounds_of(root: Path, sdir: Path) -> List[Dict[str, Any]]:
    """Return one entry per check round (results-NN.json), oldest first, as Elixa stores rounds.

    root: the code folder. sdir: the slice folder. Each round holds every item's status, time and note; only items
    that did not pass carry the end of their evidence log, which is what a person reads to see why.
    """
    out = []
    for f in sorted(sdir.glob("results-*.json")):
        m = re.match(r"results-(\d+)\.json$", f.name)
        res = read_json(f, None)
        if not m or not res:
            continue
        items = []
        for it in res.get("items") or []:
            st = it.get("status")
            items.append({"item_id": it.get("id"), "status": st, "seconds": it.get("seconds"), "note": it.get("note"),
                          "evidence_path": it.get("evidence"),
                          # only what a person reads to see why: the end of a failing item's log
                          "evidence_tail": tail(root, it.get("evidence")) if st not in ("pass", "manual") else None})
        # earlier slices' items run again in this round (regression), so the Build view shows them per round
        regression = [{"slice": it.get("slice"), "id": it.get("id"), "status": it.get("status"), "note": it.get("note"),
                       "alone": it.get("alone"), "drift": it.get("drift"), "seconds": it.get("seconds"),
                       "evidence_tail": tail(root, it.get("evidence")) if it.get("status") not in ("pass", "superseded") else None}
                      for it in res.get("regression") or []]
        out.append({"round": int(m.group(1)), "at": res.get("at"), "items": items, "regression": regression})
    return out


def titles_from_plan(planning: Optional[str]) -> Dict[str, str]:
    """Return the slice titles, {slice id: title}, from the planning folder's delivery plan (`### SL-01. Title`).

    planning: the planning folder, or None (then the answer is empty).
    """
    text = read_text(Path(planning) / "docs" / "deliverables" / "delivery-plan.md") if planning else None
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^###\s+(SL-\d+)\.?\s+(.+)$", text or "", re.M)}


def verdict_of(report: Optional[str]) -> Optional[str]:
    """Return the verdict line of a report (the text in **Verdict: ...**), or None when there is none.

    report: the text of report.md, or None.
    """
    m = re.search(r"\*\*Verdict:\s*(.+?)\*\*", report or "")
    return m.group(1).strip() if m else None


def payload(root: Path, sdir: Path, profile: Dict[str, Any], applied: List[str]) -> Dict[str, Any]:
    """Return the sync message for Elixa: the build order and one slice as its files say it is.

    root: the code folder. sdir: the slice folder. profile: .elixa/builder.json. applied: ids of people's
    decisions this run has applied, so Elixa marks them applied. Nothing is invented: every field comes from a file
    or from git.
    """
    gates = read_json(sdir / "gates.json", [])
    dod = read_json(sdir / "dod.json", None)
    frozen = (read_json(sdir / "frozen.json", {}) or {}).get("files") or {}
    results = read_json(sdir / "results.json", None)
    report = read_text(sdir / "report.md")
    rounds = rounds_of(root, sdir)
    sid = sdir.name
    titles = titles_from_plan(profile.get("planningRoot"))
    tag = f"{sid}-approved"
    s: Dict[str, Any] = {
        "slice_id": sid, "title": (dod or {}).get("title") or titles.get(sid), "state": state_of(sdir, gates),
        "fix_rounds": max(0, len(rounds) - 1), "counts": (results or {}).get("counts") or {}, "gates": gates,
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"), "code_commit": git("rev-parse", "--short", "HEAD"),
        "planning_commit": (dod or {}).get("planningCommit") or profile.get("planningCommit"),
        "git_tag": tag if git("tag", "-l", tag) == tag else None,
        "verdict": verdict_of(report), "report_md": report, "amendments_md": read_text(sdir / "amendments.md"),
        "ready_md": read_text(sdir / "ready.md"), "rounds": rounds, "applied_decisions": applied,
        "design_docs": design_docs(root, sdir),
    }
    s["supersedes"] = (dod or {}).get("supersedes") or []   # earlier promises this slice replaces (gate 2)
    running = read_json(sdir / "running.json", None)      # written by check.py while a round runs
    s["running"] = running or None
    if running:
        s["state"] = "verifying"
    try:                                                   # each amendment as a record: decided vs applied
        from amend_record import records as amendment_records
        planning = Path(profile["planningRoot"]) if profile.get("planningRoot") else None
        s["amendments"] = amendment_records(root, sdir, planning)
    except Exception as e:                                 # noqa: BLE001 - reported, never hides the sync
        s["amendments_error"] = f"amendment records not computed: {e}"
    if dod:
        s["dod_items"] = [{"item_id": it["id"], "name": it.get("name"), "kind": it.get("kind"), "statement": it.get("statement"),
                           "source": it.get("source") or [], "check": it.get("check") or {},
                           "test_checksums": {t: frozen.get(t) for t in ((it.get("check") or {}).get("tests") or [])}}
                          for it in dod.get("items") or []]
    order = [{"slice_id": x, "order_no": i + 1, "title": titles.get(x)} for i, x in enumerate(profile.get("sliceOrder") or [])]
    return {"project_id": profile["elixaProjectId"], "order": order, "slice": s}


def main() -> None:
    """Send the slice to Elixa (or, with --pull, read people's pending decisions) and print the answer as JSON.

    Reads the command line: the slice folder, --pull, --applied id,id and --server (the MCP server's name).
    Exits with a JSON error when the folder has no .elixa/builder.json.
    """
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("slice_dir")
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--applied", default="")
    ap.add_argument("--server", default="codeloom")
    a = ap.parse_args()
    root = Path.cwd()
    sdir = (root / a.slice_dir).resolve()
    profile = read_json(root / ".elixa" / "builder.json", None)
    if not profile or not profile.get("elixaProjectId"):
        sys.exit(json.dumps({"ok": False, "error": "no .elixa/builder.json with elixaProjectId here; run from the code folder"}))
    client = Client(server_config(root, a.server), root)
    try:
        if a.pull:
            out = client.call("codeloom_builder_get", {"project_id": profile["elixaProjectId"], "slice_id": sdir.name})
            print(json.dumps({"ok": "error" not in out, "pending": out.get("pending", []), **({"error": out} if "error" in out else {})}))
            return
        applied = [x for x in a.applied.split(",") if x.strip()]
        out = client.call("codeloom_builder_sync", payload(root, sdir, profile, applied))
        print(json.dumps({"ok": "error" not in out, **out}))
    finally:
        client.close()


if __name__ == "__main__":
    main()
