#!/usr/bin/env python3
"""Each amendment of a slice as a record Elixa can show without trusting anyone's prose: what was proposed and
decided, what the commits that applied it actually changed, and the comparison of the two.

    python3 amend_record.py <slice-dir> [--planning PLANNING_ROOT]      (run from the code folder root; prints JSON)

Why: an agent's "applied as decided" is not evidence (lesson L3). On SL-02, A-5 was decided as "run SL-01 DOD-01
and DOD-02 before any SL-02 item" and applied by editing SL-01's approved dod.json instead; only the commit showed
it. So:
- the amendment's own text comes from amendments.md (the builder's words, labelled as such by Elixa);
- the decision comes from gates.json (amendment:A-n);
- "applied" comes from the git commits whose subject names the amendment and says "applied" (the rule is one
  commit per amendment, `SL-02 A-5: applied`; an older shared commit is attributed by the files and items the
  amendment names, and says so): for a dod.json the item, field, before and after; for a frozen.json the files that
  got a new fingerprint; for any other file its changed lines;
- the comparison is computed: a changed file the decision does not name ("extra"), an edit to another slice's record
  ("approved-slice": approved slices are never edited), no applying commit ("unknown"), a shared commit ("shared").
Standard library only.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

FIELDS = ("Item", "Problem", "Evidence", "Proposed change", "Options", "Builder's position")
MAX_DIFF_LINES = 40


def git(repo: Path, *args: str) -> str:
    """Run git in repo and return its output, or "" when git fails (no repo, unknown commit)."""
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def parse(md: str) -> List[Dict[str, Any]]:
    """Return the amendments of amendments.md: id, title, found, each field verbatim, and the Applied note."""
    out = []
    for block in re.split(r"(?m)^## (?=A-\d+)", md or "")[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"(A-\d+):?\s*(.*?)(?:\s*\(found ([^)]*)\))?(?:\s+-\s+.*)?$", head.strip())
        rec: Dict[str, Any] = {"id": m.group(1) if m else head.split(":")[0], "title": (m.group(2) if m else head).strip(),
                               "found": m.group(3) if m else None}
        for f in FIELDS:
            fm = re.search(rf"^- \*\*{re.escape(f)}:\*\*\s*(.+)$", body, re.M)
            rec[f] = fm.group(1).strip() if fm else ""
        ap = re.search(r"^Applied [^:]*:\s*(.+)$", body, re.M)
        rec["applied_note"] = ap.group(1).strip() if ap else ""
        out.append(rec)
    return out


def ids_in(text: str) -> List[str]:
    """Amendment ids a commit subject names, expanding ranges such as 'A-5 to A-8'."""
    found = set()
    for a, b in re.findall(r"A-(\d+) to A-(\d+)", text):
        found.update(range(int(a), int(b) + 1))
    found.update(int(x) for x in re.findall(r"A-(\d+)", text))
    return [f"A-{n}" for n in sorted(found)]


def json_at(repo: Path, rev: str, path: str) -> Optional[Any]:
    """A JSON file as it was at a revision, or None."""
    text = git(repo, "show", f"{rev}:{path}")
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def dod_changes(repo: Path, rev: str, path: str) -> List[Dict[str, Any]]:
    """Field-level changes a commit made to a dod.json: [{item, field, before, after}]."""
    before, after = json_at(repo, rev + "^", path), json_at(repo, rev, path)
    if before is None or after is None:
        return []
    items = lambda d: {i["id"]: i for i in (d["items"] if isinstance(d, dict) else d)}  # noqa: E731
    b, a = items(before), items(after)
    out = []
    for iid in sorted(set(b) | set(a)):
        x, y = b.get(iid, {}), a.get(iid, {})
        for k in sorted(set(x) | set(y)):
            if k == "check":
                for ck in sorted(set(x.get("check", {})) | set(y.get("check", {}))):
                    if x.get("check", {}).get(ck) != y.get("check", {}).get(ck):
                        out.append({"item": iid, "field": "check." + ck, "before": x.get("check", {}).get(ck),
                                    "after": y.get("check", {}).get(ck)})
            elif x.get(k) != y.get(k):
                out.append({"item": iid, "field": k, "before": x.get(k), "after": y.get(k)})
    return out


def frozen_changes(repo: Path, rev: str, path: str) -> List[Dict[str, str]]:
    """Files whose frozen fingerprint a commit changed in a frozen.json."""
    before, after = json_at(repo, rev + "^", path), json_at(repo, rev, path)
    if before is None or after is None:
        return []
    b, a = before.get("files", {}), after.get("files", {})
    return [{"file": f, "change": "added" if f not in b else "removed" if f not in a else "new fingerprint"}
            for f in sorted(set(b) | set(a)) if b.get(f) != a.get(f)]


def file_diff(repo: Path, rev: str, path: str) -> List[str]:
    """The changed lines (+ and -) a commit made to one file, at most MAX_DIFF_LINES."""
    lines = git(repo, "show", "--format=", "--unified=0", rev, "--", path).splitlines()
    return [l for l in lines if l[:1] in "+-" and not l.startswith(("+++", "---"))][:MAX_DIFF_LINES]


def mentioned(path: str, text: str) -> bool:
    return path in text or Path(path).name in text


def applied(repos: List[tuple], slice_id: str, a: Dict[str, Any]) -> Dict[str, Any]:
    """What the commits that applied one amendment changed, and the comparison with its decision.

    repos: [(path, label)], the code folder and the planning folder. slice_id: e.g. SL-02. a: the amendment record
    with its decision.
    """
    text = " ".join(str(a.get(f) or "") for f in FIELDS) + " " + str(a.get("applied_note") or "")
    named_text = " ".join([str(a.get("Proposed change") or ""), str(a.get("Item") or ""),
                           str((a.get("decision") or {}).get("note") or "")])
    freeze_expected = re.search(r"refreeze|re-freeze|frozen", named_text, re.I) is not None
    commits = []
    for repo, label in repos:
        for line in git(repo, "log", "--all", "--format=%h|%ad|%s", "--date=format:%Y-%m-%d %H:%M").splitlines():
            h, at, subj = line.split("|", 2)
            # the commit that applied it says so ("SL-02 A-5: applied", or "(SL-02 amendment A-1)" in the planning
            # folder); a story commit that only raised it, or a fix round naming it, is not where it was applied
            says_applied = ("applied" in subj or (label == "planning" and re.search(r"\bamendment\s+A-\d", subj))) \
                and not re.search(r"\b(raised|pending)\b", subj)
            if slice_id not in subj or a["id"] not in ids_in(subj) or "fix round" in subj or not says_applied:
                continue
            shared = len(ids_in(subj)) > 1
            changes = []
            for f in [x for x in git(repo, "show", "--name-only", "--format=", h).splitlines() if x.strip()]:
                if f.endswith("dod.json"):
                    ch = [c for c in dod_changes(repo, h, f) if re.search(rf"\b{c['item']}\b", text)]
                    if ch:
                        changes.append({"file": f, "kind": "dod", "items": ch})
                elif f.endswith("frozen.json"):
                    # every changed fingerprint is kept: one the amendment never mentions is the quiet way to change
                    # a frozen test, so it must show (it used to be filtered out, and the file then raised nothing)
                    all_ch = frozen_changes(repo, h, f)
                    if all_ch:
                        changes.append({"file": f, "kind": "frozen", "files": all_ch})
                elif f.endswith(("amendments.md", "gates.json")) or "/changes/" in f:
                    continue
                elif not shared or mentioned(f, text):
                    changes.append({"file": f, "kind": "file", "diff": file_diff(repo, h, f)})
            commits.append({"repo": label, "hash": h, "at": at, "subject": subj,
                            "shared_with": [x for x in ids_in(subj) if x != a["id"]], "changes": changes})
    touched = {c["file"] for cm in commits for c in cm["changes"]}

    def dod_named(f: str) -> bool:          # named when the decision names both the item and the field it changed
        chs = [c for cm in commits for ch in cm["changes"] if ch["file"] == f and ch["kind"] == "dod" for c in ch["items"]]
        return bool(chs) and all(re.search(rf"\b{c['item']}\b", named_text) and c["field"] in named_text for c in chs)

    def names_test(path: str) -> bool:      # by path, file name, or class name (GoldenCartsTest#case is how tests are named)
        stem = Path(path).stem
        return mentioned(path, named_text) or (len(stem) >= 6 and re.search(rf"\b{re.escape(stem)}\b", named_text) is not None)

    def frozen_named(f: str) -> bool:       # every fingerprint it changed is of a file the decision names
        fs = [c["file"] for cm in commits for ch in cm["changes"] if ch["file"] == f and ch["kind"] == "frozen"
              for c in ch["files"]]
        return bool(fs) and all(names_test(x) for x in fs)

    def bookkeeping(f: str) -> Optional[str]:
        """Why a changed file the decision does not name is bookkeeping that follows from it, or None.

        Bharath, 2026-11-18: all five acknowledgements of SL-01..SL-03 were such files, and each stopped the slice.
        These are shown but need no person: the change log; this slice's own dod.behaviour.json; a frozen.json whose
        changed fingerprints are all of files the decision names; a test file (a frozen one cannot change unseen,
        since refreshing an unnamed fingerprint is not bookkeeping; an unfrozen one is a developer's own unit test).
        Production code, another slice's dod.json and anything else still need a person.
        """
        name = Path(f).name
        if re.match(r"CHANGES(-[\d-]+)?\.md$", name) or "/changes/" in f:
            return "the change log"
        if f == f"epics/{slice_id}/dod.behaviour.json":
            return "this slice's own copy of its DoD"
        if re.match(rf"epics/{re.escape(slice_id)}/(results(-\d+)?\.json|running\.json|report\.md|evidence/)", f):
            return "this slice's own check output"
        if f.endswith("frozen.json") and frozen_named(f):
            return "fingerprints refreshed only for the files the decision names"
        if re.search(r"(^|/)(src/test|tests?)/", f) and not f.endswith(("dod.json", "frozen.json")):
            return "a test file (a frozen test cannot change unseen; its fingerprint refresh is judged on its own)"
        return None

    named = {f for f in touched if mentioned(f, named_text) or (freeze_expected and frozen_named(f)) or dod_named(f)}
    findings = []
    for f in sorted(touched - named):
        why = bookkeeping(f)
        findings.append({"level": "bookkeeping", "text": f"also changed {f}: {why}"} if why else
                        {"level": "extra", "text": f"also changed {f}, which the decision does not name"})
    for f in sorted(touched):
        m = re.match(r"epics/(SL-\d+)/", f)
        if m and m.group(1) != slice_id:
            why = bookkeeping(f) if f.endswith("frozen.json") else None
            findings.append({"level": "bookkeeping", "text": f"edited {f}, the record of {m.group(1)}: {why}"} if why else
                            {"level": "approved-slice", "text": f"edited {f}, the record of {m.group(1)}, an approved slice"})
    decided = (a.get("decision") or {}).get("decision") in ("approved", "auto-approved")
    if decided and not commits:
        findings.append({"level": "unknown", "text": "decided, but no commit names it as applied yet"})
    shared_with = sorted({x for cm in commits for x in cm["shared_with"]})
    if shared_with:
        findings.append({"level": "shared", "text": "applied in one commit together with " + ", ".join(shared_with)
                         + "; changes were attributed to it by the files and items it names"})
    return {"commits": commits, "findings": findings}


def records(root: Path, sdir: Path, planning: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Every amendment of the slice as a record: its text, its decision from gates.json, applied and findings."""
    md_file = sdir / "amendments.md"
    if not md_file.is_file():
        return []
    gates = json.loads((sdir / "gates.json").read_text()) if (sdir / "gates.json").is_file() else []
    repos = [(root, "code")] + ([(planning, "planning")] if planning and planning.is_dir() else [])
    out = []
    for a in parse(md_file.read_text()):
        g = next((x for x in reversed(gates) if x.get("gate") == f"amendment:{a['id']}"), None)
        a["decision"] = {k: g.get(k) for k in ("decision", "by", "at", "note")} if g else None
        res = applied(repos, sdir.name, a)
        a["applied"] = {"commits": res["commits"]}
        a["findings"] = res["findings"]
        out.append(a)
    return out


def main(argv: List[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    planning = None
    if "--planning" in argv:
        planning = Path(argv[argv.index("--planning") + 1])
        args = [a for a in args if a != str(planning)]
    print(json.dumps(records(Path.cwd(), (Path.cwd() / args[0]).resolve(), planning), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
