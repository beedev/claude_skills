#!/usr/bin/env python3
"""The customer's review of the BRD workbook (brd.xlsx), returned and applied to the BRD. Uses no model.
Elixa docs/elixa/PROTOTYPING-DESIGN-2026-12-16.md section 3.3.

    python3 review.py changes --root <planning folder> --file <returned workbook>
    python3 review.py apply   --root <planning folder> --file <returned workbook> --by <who>

Only Elixa's own BRD workbook is read (the Requirements and Technical requirements tabs, matched by Id). Per row:
  - Requirement text or Priority edited   -> changed
  - Status "Rejected"                     -> priority X (not needed): the id and its history stay
  - Status "Agreed"                       -> recorded as agreed
  - a Customer comment                    -> recorded; with Status "Open" it is a question for the analyst
  - a row with no Id and a known Module   -> a new requirement (next id of that module, priority as given, else A)
  - a row missing from the upload         -> reported, never applied (to drop one, mark it Rejected)
`changes` prints the list as JSON and writes nothing. `apply` keeps the workbook and its record for good
(inputs/discovery/reviews/review-<n>.xlsx and .json), writes each change into the master markdown
(inputs/discovery/groups/*.md: only the Requirement and Priority cells of that row; the Sources cell and its citations
are kept, with "customer review <n>" added) and into the group index assemble.py reads the priority and title from
(.discovery/groups/<group>.json; a new requirement is added there too), then runs assemble.py, which makes brd.json,
brd.md and the workbook again.
"""
import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbook import plain, split_name  # noqa: E402

TABS = ("Requirements", "Technical requirements")
PRIORITIES = {"M", "S", "C", "A", "D", "X", "P"}
ROW = re.compile(r"^\|\s*([A-Z][A-Z0-9]{1,5}-\d{2,3})\s*\|(.*)\|\s*$")
REVIEWS = "inputs/discovery/reviews"


def read_upload(path: Path) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    rows, missing_tabs = [], [t for t in TABS if t not in wb.sheetnames]
    for tab in TABS:
        if tab not in wb.sheetnames:
            continue
        ws = wb[tab]
        head = {str(ws.cell(1, c).value).strip(): c for c in range(1, ws.max_column + 1) if ws.cell(1, c).value}
        for r in range(2, ws.max_row + 1):
            get = lambda h: ws.cell(r, head[h]).value if h in head else None  # noqa: E731
            text = str(get("Requirement") or "").strip()
            rid = str(get("Id") or "").strip()
            if not rid and not text:
                continue
            rows.append({"tab": tab, "row": r, "id": rid, "module": str(get("Module") or "").strip(), "text": text,
                         "priority": str(get("Priority") or "").strip().upper(),
                         "status": str(get("Status") or "").strip(), "comment": str(get("Customer comment") or "").strip()})
    return {"rows": rows, "missing_tabs": missing_tabs}


def changes(root: Path, upload: Path) -> dict:
    brd = json.loads((root / "inputs" / "discovery" / "brd.json").read_text())
    ids = [r["id"] for r in brd.get("requirements", [])]
    twice = sorted({i for i in ids if ids.count(i) > 1})     # an id two requirements share cannot be matched
    cur = {r["id"]: r for r in brd.get("requirements", []) if r["id"] not in twice}
    modules = {m.get("id") or m.get("code") for m in brd.get("modules", [])} | {r.get("module") for r in cur.values()}
    up = read_upload(upload)
    out, problems, seen = [], [f"the {t} tab is missing" for t in up["missing_tabs"]], set()
    for x in up["rows"]:
        if not x["id"]:
            if x["module"] not in modules:
                problems.append(f"{x['tab']} row {x['row']}: a new requirement needs a Module this BRD has ({x['module'] or 'none'})")
            elif x["priority"] and x["priority"] not in PRIORITIES:
                problems.append(f"{x['tab']} row {x['row']}: priority {x['priority']} is not one of {', '.join(sorted(PRIORITIES))}")
            else:
                out.append({"id": None, "kind": "added", "module": x["module"], "text": x["text"],
                            "priority": x["priority"] or "A", "comment": x["comment"], "row": x["row"], "tab": x["tab"]})
            continue
        if x["id"] in twice:
            continue
        if x["id"] not in cur:
            problems.append(f"{x['tab']} row {x['row']}: {x['id']} is not in this BRD (a new one is written with an empty Id)")
            continue
        seen.add(x["id"])
        r = cur[x["id"]]
        if x["priority"] and x["priority"] not in PRIORITIES:
            problems.append(f"{x['id']}: priority {x['priority']} is not one of {', '.join(sorted(PRIORITIES))}")
            continue
        before_text, before_pri = cell_text(r), (r.get("priority") or "").upper()
        item = {"id": x["id"], "module": r.get("module"), "status": x["status"], "comment": x["comment"]}
        if x["status"].lower() == "rejected" and before_pri != "X":
            out.append({**item, "kind": "rejected", "before": {"priority": before_pri}, "after": {"priority": "X"}})
            continue
        diff = {}
        if x["text"] and _norm(x["text"]) != _norm(before_text):
            diff["text"] = (before_text, x["text"])
        if x["priority"] and x["priority"] != before_pri:
            diff["priority"] = (before_pri, x["priority"])
        if diff:
            out.append({**item, "kind": "changed", "fields": sorted(diff),
                        "before": {k: v[0] for k, v in diff.items()}, "after": {k: v[1] for k, v in diff.items()}})
        elif x["status"].lower() == "agreed":
            out.append({**item, "kind": "agreed"})
        elif x["comment"]:
            out.append({**item, "kind": "question" if x["status"].lower() == "open" else "comment"})
    missing = sorted(k for k in cur if k not in seen and _tab_of(cur[k]) in {t for t in TABS if t not in up["missing_tabs"]})
    return {"changes": out, "problems": problems, "missing": missing, "duplicate_ids": twice,
            "counts": {k: sum(1 for c in out if c["kind"] == k) for k in ("changed", "added", "rejected", "agreed", "question", "comment")}}


def cell_text(r: dict) -> str:
    """The Requirement cell exactly as workbook.py writes it, so an untouched row never reads as changed."""
    name, text = split_name(r.get("text", ""), r.get("title", ""))
    return f"{name}. {text}" if name and text else (name or text)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _tab_of(r: dict) -> str:
    return "Technical requirements" if r.get("group") == "technical" or r.get("technical") else "Requirements"


def md_text(old_md: str, new_plain: str) -> str:
    """The new text in the markdown's form: the title stays bold when the customer kept it; else the first
    sentence becomes the title."""
    m = re.match(r"\*\*(.+?)\*\*\s*(.*)$", old_md.strip(), flags=re.S)
    new_plain = new_plain.replace("|", "/").replace("\n", " ").strip()
    if m:
        title = plain(m.group(1)).strip()
        if new_plain.startswith(title):
            return f"**{title}** {new_plain[len(title):].strip()}".strip()
    head, _, rest = new_plain.partition(". ")
    return f"**{head.rstrip('.')}.** {rest}".strip() if rest else new_plain


def apply(root: Path, upload: Path, by: str) -> int:
    res = changes(root, upload)
    if res["problems"]:
        print("REFUSED: " + "; ".join(res["problems"]))
        return 1
    rdir = root / REVIEWS
    rdir.mkdir(parents=True, exist_ok=True)
    n = max([0, *(int(p.stem.split("-")[1]) for p in rdir.glob("review-*.json") if p.stem.split("-")[1].isdigit())]) + 1
    today = datetime.date.today().isoformat()
    note = f"customer review {n} ({today})"
    groups = sorted((root / "inputs" / "discovery" / "groups").glob("*.md"))
    texts = {g: g.read_text() for g in groups}
    by_id = {c["id"]: c for c in res["changes"] if c["id"] and c["kind"] in ("changed", "rejected")}
    written = set()
    for g, t in texts.items():
        lines = t.split("\n")
        for i, line in enumerate(lines):
            m = ROW.match(line)
            if not m or m.group(1) not in by_id:
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 4:
                continue
            c = by_id[m.group(1)]
            if "text" in c.get("after", {}):
                cells[1] = md_text(cells[1], c["after"]["text"])
            if "priority" in c.get("after", {}):
                cells[2] = c["after"]["priority"]
            cells[3] = (cells[3] + "; " if cells[3] else "") + note
            lines[i] = "| " + " | ".join(cells) + " |"
            written.add(m.group(1))
        texts[g] = "\n".join(lines)
    for c in [c for c in res["changes"] if c["kind"] == "added"]:
        c["id"] = _add_row(texts, c, note)
    # the group index: assemble.py takes each requirement's priority and title from it (the text from the markdown)
    plan = json.loads((root / ".discovery" / "plan.json").read_text())
    idx = {g["id"]: (root / ".discovery" / "groups" / f"{g['id']}.json") for g in plan.get("groups", [])}
    index = {gid: json.loads(f.read_text()) for gid, f in idx.items() if f.is_file()}
    group_of = {m.get("code") or m.get("id"): g["id"] for g in plan.get("groups", []) for m in g.get("modules", [])}
    for gid, d in index.items():
        for r in d.get("requirements", []):
            c = by_id.get(r.get("id"))
            if not c:
                continue
            if "priority" in c.get("after", {}):
                r["priority"] = c["after"]["priority"]
            if "text" in c.get("after", {}):
                m = re.match(r"\*\*(.+?)\*\*", md_text("", c["after"]["text"]))
                if m:
                    r["title"] = m.group(1).rstrip(".")
    for c in [c for c in res["changes"] if c["kind"] == "added"]:
        gid = group_of.get(c["module"])
        if gid in index:
            m = re.match(r"\*\*(.+?)\*\*", md_text("", c["text"]))
            index[gid].setdefault("requirements", []).append(
                {"id": c["id"], "module": c["module"], "title": (m.group(1) if m else c["text"][:60]).rstrip("."),
                 "priority": c["priority"]})
    not_written = sorted(set(by_id) - written)
    if not_written:
        print(f"REFUSED: no row in the markdown for {', '.join(not_written)}; nothing was written")
        return 1
    shutil.copy2(upload, rdir / f"review-{n}.xlsx")
    (rdir / f"review-{n}.json").write_text(json.dumps({"n": n, "at": datetime.datetime.now().isoformat(timespec="seconds"),
                                                       "by": by, "file": upload.name, **res}, indent=2, ensure_ascii=False) + "\n")
    for g, t in texts.items():
        g.write_text(t)
    for gid, d in index.items():
        idx[gid].write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    a = subprocess.run([sys.executable, str(Path(__file__).with_name("assemble.py")), "--root", str(root)],
                       capture_output=True, text=True)
    if a.returncode != 0:
        print(f"APPLIED to the markdown, but assemble.py failed: {(a.stdout + a.stderr).strip()[-400:]}")
        return 2
    c = res["counts"]
    print(f"OK review {n} applied: {c['changed']} changed, {c['added']} added, {c['rejected']} rejected, "
          f"{c['agreed']} agreed, {c['question']} questions, {c['comment']} comments; "
          f"{len(res['missing'])} rows missing from the upload (not applied)"
          + (f"; ids used twice in the BRD, not applied: {', '.join(res['duplicate_ids'])}" if res["duplicate_ids"] else ""))
    return 0


def _add_row(texts: dict, c: dict, note: str) -> str:
    """A new requirement goes after the last row of its module, with that module's next number."""
    mod = c["module"]
    best, nums = None, []
    for g, t in texts.items():
        for i, line in enumerate(t.split("\n")):
            m = ROW.match(line)
            if m and m.group(1).startswith(mod + "-") and m.group(1)[len(mod) + 1:].isdigit():
                nums.append(int(m.group(1)[len(mod) + 1:]))
                best = (g, i)
    rid = f"{mod}-{max(nums or [0]) + 1:02d}"
    if best:
        g, i = best
        lines = texts[g].split("\n")
        lines.insert(i + 1, f"| {rid} | {md_text('', c['text'])} | {c['priority']} | {note} |")
        texts[g] = "\n".join(lines)
    return rid


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["changes", "apply"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--by", default="")
    a = ap.parse_args()
    root, f = Path(a.root).resolve(), Path(a.file).resolve()
    if a.cmd == "changes":
        print(json.dumps(changes(root, f), ensure_ascii=False))
        return 0
    return apply(root, f, a.by)


if __name__ == "__main__":
    sys.exit(main())
