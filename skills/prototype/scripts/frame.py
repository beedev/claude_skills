#!/usr/bin/env python3
"""The prototype's frame, and the rule that it does not move unless a change asks for it (Bharath, 16 Dec: "this
confuses the reference. We are not comparing change in the same place").

The frame is what a reviewer uses to find the same place in two versions: every role's menu (its groups, entries and
their order), each role's home page, and every screen's title and address. An update may change it only when an item
of its change list says so explicitly (`frame: true`, written only for a requirement edit, a typed change or a review
item that names the navigation change); a vague item ("restructure the menu") is a question, never a frame change.

    python3 frame.py read  --proto <prototype folder>                      the frame, as JSON
    python3 frame.py check --root <planning folder> --v <N> [--proto P]   the frame of P (default prototype-generated)
                                                                           against version N-1's; exit 1 on a change
                                                                           no explicit item covers

Allowed without an item (Bharath, 16 Dec: "any addition to menu can happen - reorg should not happen"): any new menu
entry and any new menu group, wherever placed, and the removal of an entry whose screen no longer exists. Moving,
renaming, reordering or removing an existing entry or group, a home page, a screen's title or address need `frame: true`.
`changes.py freeze --kind update` runs this check and refuses to keep a version that fails it.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import serve  # noqa: E402

READ = """() => {
  const screens = P.screens.filter((s) => !s.kit).map((s) => ({ id: s.id, title: s.title || '', route: s.route || '' }));
  const roles = P.roles().map((r) => {
    P.setRole(r.id);
    const menu = [];
    for (const e of (r.menu || [])) {
      if (e.items) e.items.forEach((i, n) => menu.push({ group: e.label, label: i.label || '', screen: i.screen || i.to || i, pos: n }));
      else menu.push({ group: '', label: e.label || '', screen: e.screen || e.to || '', pos: 0 });
    }
    return { id: r.id, home: P.home(), groups: (r.menu || []).map((e) => e.label), menu };
  });
  return { screens, roles };
}"""


def read(proto: Path) -> dict:
    from playwright.sync_api import sync_playwright
    base, srv = serve(proto)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page()
            page.goto(base)
            page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=15000)
            page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
            out = page.evaluate(READ)
            b.close()
    finally:
        srv.shutdown()
    return out


def differences(before: dict, after: dict) -> list:
    """Every way the frame moved, as plain sentences, with whether a rule allows it without an item."""
    out = []
    old_ids = {s["id"] for s in before["screens"]}
    new_ids = {s["id"] for s in after["screens"]}
    olds = {s["id"]: s for s in before["screens"]}
    for s in after["screens"]:
        o = olds.get(s["id"])
        if o and o["title"] != s["title"]:
            out.append({"free": False, "what": f"screen {s['id']} renamed: '{o['title']}' -> '{s['title']}'"})
        if o and o["route"] != s["route"]:
            out.append({"free": False, "what": f"screen {s['id']} moved address: {o['route']} -> {s['route']}"})
    for sid in sorted(old_ids - new_ids):
        out.append({"free": False, "what": f"screen {sid} removed"})
    before_roles = {r["id"]: r for r in before["roles"]}
    for r in after["roles"]:
        b = before_roles.get(r["id"])
        if not b:
            continue
        if b["home"] != r["home"]:
            out.append({"free": False, "what": f"{r['id']}: home page {b['home']} -> {r['home']}"})
        if b["groups"] != r["groups"]:
            # an addition is free (Bharath, 16 Dec: "any addition to menu can happen - reorg should not"): the old
            # groups all still there, in the same order, with new ones anywhere between them
            kept = [g for g in r["groups"] if g in b["groups"]]
            out.append({"free": kept == b["groups"], "what": f"{r['id']}: menu groups {b['groups']} -> {r['groups']}"
                        + (" - groups added only" if kept == b["groups"] else "")})
        place = lambda e: (e["group"], e["label"])                                     # noqa: E731
        was = {e["screen"]: e for e in b["menu"]}
        now = {e["screen"]: e for e in r["menu"]}
        for sid, e in now.items():
            if sid not in was:
                out.append({"free": True, "what": f"{r['id']}: menu entry added: {e['group'] or '(top)'} / "
                            f"{e['label']} ({sid})" + (" - a new screen" if sid not in old_ids else "")})
            elif place(was[sid]) != place(e):
                out.append({"free": False, "what": f"{r['id']}: {sid} moved in the menu: {was[sid]['group'] or '(top)'} / "
                            f"{was[sid]['label']} -> {e['group'] or '(top)'} / {e['label']}"})
        for sid, e in was.items():
            if sid not in now:
                out.append({"free": sid not in new_ids, "what": f"{r['id']}: menu entry removed: {e['group'] or '(top)'} / "
                            f"{e['label']} ({sid})" + (" - its screen is gone" if sid not in new_ids else "")})
        order_was = [e["screen"] for e in b["menu"] if e["screen"] in now]
        order_now = [e["screen"] for e in r["menu"] if e["screen"] in was]
        if order_was != order_now and not any("moved in the menu" in d["what"] and d["what"].startswith(r["id"]) for d in out):
            out.append({"free": False, "what": f"{r['id']}: menu order changed"})
    return out


def check(root: Path, v: int, proto: Path) -> int:
    prev = root / ".prototype" / "versions" / str(v - 1) / "prototype"
    if not (prev / "index.html").is_file():
        print(f"NO version {v - 1} to compare with")
        return 2
    diffs = differences(read(prev), read(proto))
    lst = json.loads((root / ".prototype" / "changes" / f"{v}.json").read_text()) \
        if (root / ".prototype" / "changes" / f"{v}.json").is_file() else {}
    explicit = [i.get("id") for i in lst.get("items", []) if i.get("frame") is True
                and (i.get("action") or "apply") == "apply"]
    loose = [d for d in diffs if not d["free"]]
    if not loose:
        print(f"OK frame unchanged since version {v - 1}" + (f" ({len(diffs)} entries for new or removed screens)" if diffs else ""))
        return 0
    if explicit:
        print(f"OK frame changed, as asked by {', '.join(explicit)}:")
        for d in loose:
            print("  - " + d["what"])
        return 0
    print(f"FAIL the frame moved and no change asked for it (put it back as in version {v - 1}, or make the item a "
          "question for the person):")
    for d in loose:
        print("  - " + d["what"])
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["read", "check"])
    ap.add_argument("--root")
    ap.add_argument("--proto")
    ap.add_argument("--v", type=int)
    a = ap.parse_args()
    if a.cmd == "read":
        print(json.dumps(read(Path(a.proto).resolve()), indent=1, ensure_ascii=False))
        return 0
    if not a.root or a.v is None:
        ap.error("check needs --root and --v (the version being made; it is compared with version v-1)")
    root = Path(a.root).resolve()
    return check(root, a.v, Path(a.proto).resolve() if a.proto else root / "prototype-generated")


if __name__ == "__main__":
    sys.exit(main())
