"""Requirement coverage in both directions: what the requirements need that the prototype does not show, and what
the prototype shows that no requirement asks for.

    python3 coverage.py --root <planning folder> --proto <prototype folder> [--label before|after]

Reads .prototype/requirements.json, the screens as the prototype registers them (each screen's `reqs`), the
assertion results (results/assertions.json) and .prototype/coverage-notes.json ({"REQ-ID": {"status":
"backend|post-mvp|out-of-scope|pending-decision", "reason": "..."}}: why a requirement has no screen).
Writes <proto>/COVERAGE.md, <proto>/coverage.json and <proto>/coverage.xlsx (Req → Screen, Screen → Req), and a copy
of coverage.json as .prototype/coverage-<label>.json.

Status of each requirement, best first: Rule proven (a passing rule test maps it "full"), Rule partly tested,
Journey tested, Shown, then the notes: Back end only, Pending decision, Post-MVP, Out of scope; else MISSING.
FAILING: a check that maps the requirement failed (it is never "Shown" while its check fails). A requirement the
lead lists in window.EVERYWHERE holds across the whole app (mobile first, white label, menus by permission): a screen
naming it proves nothing, so it is proven by a passing check or it is MISSING.
NEEDS A PLACE: priorities M, S, D and A: each must be shown or noted. Exit 1 when one is MISSING, a screen names an
id no requirement has, or a screen names no requirement (something no requirement asks for).
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import folder_sha, registry, serve, write_json  # noqa: E402

NEEDS_PLACE = {"M", "S", "D", "A"}
NOTE = {"backend": "Back end only", "pending-decision": "Pending decision", "post-mvp": "Post-MVP",
        "out-of-scope": "Out of scope"}
ORDER = ["Rule proven", "Rule partly tested", "Journey tested", "Shown", "Back end only", "Pending decision",
         "Post-MVP", "Out of scope", "Not needed (priority)", "FAILING", "MISSING"]


def read_registry(proto: Path, root: Path):
    """The kit's own registry; for a supplied prototype not built on the kit, .prototype/screen-map.json."""
    if not (proto / "core.js").is_file() or "window.P" not in (proto / "core.js").read_text():
        sm = root / ".prototype" / "screen-map.json"
        if not sm.is_file():
            raise SystemExit("NO SCREEN MAP: a prototype not built on the kit needs .prototype/screen-map.json")
        return [{"decisions": [], "roles": [], **s} for s in json.loads(sm.read_text())], []
    from playwright.sync_api import sync_playwright
    base, srv = serve(proto)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.goto(base)
        p.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=10000)
        reg = [s for s in registry(p) if not s["id"].startswith("__")]   # the kit's own pages (the menu list)
        everywhere = p.evaluate("window.EVERYWHERE || []")
        b.close()
    srv.shutdown()
    return reg, everywhere


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--proto", required=True)
    ap.add_argument("--label", default="now")
    a = ap.parse_args()
    root = Path(a.root)
    proto = Path(a.proto) if Path(a.proto).is_absolute() else root / a.proto
    data = json.loads((root / ".prototype" / "requirements.json").read_text())
    reqs = data["requirements"]
    by_id = {r["id"]: r for r in reqs}
    np_ = root / ".prototype" / "coverage-notes.json"
    notes = json.loads(np_.read_text()) if np_.is_file() else {}
    ap_ = proto / "results" / "assertions.json"
    tests = json.loads(ap_.read_text()).get("tests", []) if ap_.is_file() else []
    screens, everywhere = read_registry(proto, root)
    everywhere = set(everywhere)

    on_screens = {}
    for s in screens:
        for r in s["reqs"]:
            on_screens.setdefault(r, []).append(s)
    tested, failed = {}, {}
    for t in tests:
        if not t.get("pass"):
            for rid in (t.get("maps") or {}):
                failed.setdefault(rid, []).append((t["id"], (t.get("detail") or "")[:300]))
            continue
        for rid, how in (t.get("maps") or {}).items():
            tested.setdefault(rid, []).append((t["id"], t.get("kind"), how))

    rows = []
    for r in reqs:
        rid = r["id"]
        tl = tested.get(rid, [])
        status, detail = None, ""
        if rid in failed:
            status = "FAILING"
            detail = "; ".join(f"{t}: {d}" for t, d in failed[rid])
        elif any(k == "rule" and h == "full" for _, k, h in tl):
            status = "Rule proven"
        elif any(k == "rule" for _, k, _h in tl):
            status = "Rule partly tested"
            detail = "; ".join(h for _, k, h in tl if k == "rule" and h != "full")
        elif any(k == "workflow" for _, k, _h in tl):
            status = "Journey tested"
        elif rid in everywhere:
            status = "MISSING"
            detail = "holds across the whole app: needs a check that proves it (LAYOUT, MENU or NEVER_SHOW), not a screen"
        elif rid in on_screens:
            status = "Shown"
        elif rid in notes:
            status = NOTE.get(notes[rid].get("status"), "Back end only")
            detail = notes[rid].get("reason", "")
        elif r["priority"] not in NEEDS_PLACE:
            status = "Not needed (priority)"
        else:
            status = "MISSING"
        rows.append({"id": rid, "priority": r["priority"], "module": r["module"], "title": r["title"], "status": status,
                     "screens": [s["title"] for s in on_screens.get(rid, [])],
                     "routes": [s["route"] for s in on_screens.get(rid, [])],
                     "tests": [t for t, _, _ in tl], "detail": detail})

    unknown = sorted({(rid, s["title"]) for s in screens for rid in s["reqs"] if rid not in by_id})
    no_req = [s["title"] for s in screens if not s["reqs"]]
    missing = [x for x in rows if x["status"] == "MISSING"]
    failing = [x for x in rows if x["status"] == "FAILING" and x["priority"] in NEEDS_PLACE]
    counts = Counter(x["status"] for x in rows)
    must = [x for x in rows if x["priority"] == "M"]
    must_counts = Counter(x["status"] for x in must)
    result = {"label": a.label, "sha256": folder_sha(proto), "screens": len(screens), "requirements": len(rows),
              "counts": {k: counts[k] for k in ORDER if counts[k]}, "must": {k: must_counts[k] for k in ORDER if must_counts[k]},
              "missing": [x["id"] for x in missing], "failing": [x["id"] for x in failing], "unknown_ids": [list(u) for u in unknown], "screens_without_requirement": no_req,
              "rows": rows, "screen_rows": [{"id": s.get("id"), "title": s["title"], "route": s["route"], "roles": s["roles"], "reqs": s["reqs"],
                                             "decisions": s["decisions"]} for s in screens]}
    write_json(proto / "coverage.json", result)
    write_json(root / ".prototype" / f"coverage-{a.label}.json", result)

    md = [f"# Requirement coverage ({a.label})", "",
          f"{len(screens)} screens; {len(rows)} requirements. A requirement is **Shown** when a screen names it, "
          "**Rule proven** when a passing rule test proves it in full; a requirement with no screen carries the reason.", "",
          "| Status | All | Must |", "|---|---|---|"]
    md += [f"| {k} | {counts[k]} | {must_counts[k]} |" for k in ORDER if counts[k]]
    md += ["", "## Failing (a check that proves it failed)", ""]
    md += [f"- {x['id']} ({x['priority']}) {x['title']}: {x['detail']}" for x in failing] or ["None."]
    md += ["", "## Missing (must be shown or given a reason)", ""]
    md += [f"- {x['id']} ({x['priority']}) {x['title']}" for x in missing] or ["None."]
    md += ["", "## Screens naming an id no requirement has", ""]
    md += [f"- {s}: {rid}" for rid, s in unknown] or ["None."]
    md += ["", "## Screens no requirement asks for", ""]
    md += [f"- {s}" for s in no_req] or ["None."]
    md += ["", "## Requirement → screen", "", "| Id | Pri | Title | Status | Screens | Tests | Note |", "|---|---|---|---|---|---|---|"]
    md += [f"| {x['id']} | {x['priority']} | {x['title']} | {x['status']} | {', '.join(x['screens'])} | {', '.join(x['tests'])} | {x['detail']} |" for x in rows]
    md += ["", "## Screen → requirement", "", "| Screen | Route | Roles | Requirements |", "|---|---|---|---|"]
    md += [f"| {s['title']} | `{s['route']}` | {', '.join(s['roles']) or 'all'} | {', '.join(s['reqs'])} |" for s in screens]
    (proto / "COVERAGE.md").write_text("\n".join(md) + "\n")

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = "Req → Screen"
        hdr = ["Id", "Priority", "Module", "Title", "Status", "Screens", "Routes", "Tests", "Note"]
        ws.append(hdr)
        for x in rows:
            ws.append([x["id"], x["priority"], x["module"], x["title"], x["status"], ", ".join(x["screens"]),
                       ", ".join(x["routes"]), ", ".join(x["tests"]), x["detail"]])
        s2 = wb.create_sheet("Screen → Req")
        s2.append(["Screen", "Route", "Roles", "Requirements", "Decisions"])
        for s in screens:
            s2.append([s["title"], s["route"], ", ".join(s["roles"]) or "all", ", ".join(s["reqs"]), ", ".join(s["decisions"])])
        fill = PatternFill("solid", fgColor="13294B")
        for sh, widths in ((ws, [10, 9, 9, 48, 18, 40, 30, 14, 40]), (s2, [34, 30, 20, 60, 20])):
            for c in sh[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = fill
            for i, w in enumerate(widths):
                sh.column_dimensions[chr(65 + i)].width = w
            for row in sh.iter_rows(min_row=2):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
            sh.freeze_panes = "A2"
            sh.auto_filter.ref = sh.dimensions
        wb.save(proto / "coverage.xlsx")
    except ImportError:
        pass

    line = ", ".join(f"{k} {v}" for k, v in result["counts"].items())
    bad = missing or failing or unknown or no_req
    print(f"{'OK' if not bad else 'GAPS'} {len(screens)} screens; {line}; {len(failing)} failing, "
          f"{len(missing)} missing, {len(unknown)} unknown ids, {len(no_req)} screens without a requirement")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
