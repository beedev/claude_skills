#!/usr/bin/env python3
"""Every prototype screen is checked: the prototype's screens against builder.json "screens", by script.

Why (Bharath, 14 Dec 2026: "final design should match the prototype"): the November CRM run mapped all 26 screens;
reruns 3 and 6 mapped 2 and 1, because "fill in the screens list" was a sentence in the foundation step and how many
to list was the session's judgement. Rerun 6's app passed with every filter stacked full width. Now a screen the
prototype has and builder.json does not is a failure, not a choice.

    python3 screen_map.py list  [--code DIR]   the prototype's screens (id, route, personas, device)
    python3 screen_map.py draft [--code DIR]   builder.json "screens" entries for every prototype screen, "app" empty
    python3 screen_map.py check [--code DIR]   exit 1 and name each screen that is not mapped

Reads the code folder's `.elixa/builder.json` and serves the prototype (screen_check.prototype_folder: builder.json
"prototypeFolder", else <planningRoot>/prototype-generated or prototype/). The prototype's screens are its own
registry (P.screens, the Elixa prototype's format; kit screens left out) and its personas (window.ROLES, with the
device each uses). A prototype in another format lists its screens in <prototype>/screens.json:
[{"id", "route", "roles": [..]}].

A prototype screen is mapped when a builder.json screen names it ("prototypeScreen": id) with the "layout" (or
"pixels") check and an "app" address, or when builder.json "screensNotBuilt" lists it with a reason:
[{"screen": id, "why": "the requirement or decision that drops it"}]. A screen mapped with "tokens" fails: tokens
are for screens the prototype does not have.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from screen_check import DEVICES, prototype_folder  # noqa: E402

REGISTRY_JS = """() => ({screens: (window.P && P.screens || []).filter(s => !s.kit).map(s => ({id: s.id, route: s.route,
  roles: s.roles || []})), roles: (window.ROLES || []).map(r => ({id: r.id, device: r.device || 'desktop'}))})"""


def prototype_screens(profile: dict) -> tuple:
    """([{id, route, roles}], {role: device}) or raises with the reason."""
    folder = prototype_folder(profile)
    if not folder:
        raise RuntimeError("no prototype folder (builder.json \"prototypeFolder\", or <planningRoot>/prototype-for-build, "
                           "prototype-generated or prototype/ with an index.html)")
    listed = folder / "screens.json"
    if listed.is_file():
        return json.loads(listed.read_text()), {}
    sys.path.insert(0, str(HERE.parent.parent / "prototype" / "scripts"))
    from common import serve  # noqa: E402
    from playwright.sync_api import sync_playwright
    base, srv = serve(folder)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page()
            page.goto(base, wait_until="networkidle", timeout=60000)
            try:
                page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=15000)
            except Exception:  # noqa: BLE001
                raise RuntimeError(f"{folder} has no screen registry (P.screens): list its screens in "
                                   f"{listed} as [{{\"id\", \"route\", \"roles\"}}]")
            d = page.evaluate(REGISTRY_JS)
            d["routes"] = record_routes(page, base, d)
            b.close()
    finally:
        srv.shutdown()
    for sc in d["screens"]:
        if sc["id"] in d["routes"]:
            sc["example"] = d["routes"][sc["id"]]
    return d["screens"], {r["id"]: r["device"] for r in d["roles"]}


LINKS_JS = """(ids) => { const out = {}; const links = [...document.querySelectorAll('a[href^="#/"]')].map(a =>
  a.getAttribute('href').slice(1).split('?')[0]);
  for (const sc of P.screens.filter(x => ids.includes(x.id))) { const h = links.find(l => sc.rx && sc.rx.test(l));
    if (h) out[sc.id] = h; } return out; }"""


def record_routes(page, base: str, d: dict) -> dict:
    """{screen id: an address with a real record id}, from the links the prototype itself draws: its ids are C-001
    or L-101, so "/contacts/1" would open a not-found page and compare nothing (decision agent, 14 Dec)."""
    want = [s["id"] for s in d["screens"] if ":" in s["route"]]
    found: dict = {}
    for role in [r["id"] for r in d["roles"]] or [""]:
        if len(found) == len(want):
            break
        page.evaluate("(r) => { localStorage.clear(); if (P.store && P.store.reset) P.store.reset(); if (r) P.setRole(r); }", role)
        for sc in d["screens"]:
            if ":" in sc["route"] or (sc["roles"] and role not in sc["roles"]):
                continue
            page.goto(base + "#" + sc["route"])
            page.wait_for_timeout(250)
            for k, v in page.evaluate(LINKS_JS, [w for w in want if w not in found]).items():
                found[k] = v
    return found


def problems(profile: dict, screens: list) -> list:
    entries = profile.get("screens") or []
    by = {}
    for e in entries:
        if e.get("prototypeScreen"):
            by.setdefault(e["prototypeScreen"], []).append(e)
    dropped = {d.get("screen"): d for d in profile.get("screensNotBuilt") or []}
    ids = {s["id"] for s in screens}
    out = []
    for s in screens:
        if s["id"] in dropped:
            if not re.search(r"\b[A-Z]{2,5}-\d+\b", str(dropped[s["id"]].get("why") or "")):
                out.append(f"{s['id']}: in screensNotBuilt with no reason that names the requirement or decision "
                           "(DR-012, ADR-004, ...)")
            continue
        es = by.get(s["id"])
        if not es:
            out.append(f"{s['id']} ({s['route']}): the prototype has this screen and builder.json \"screens\" does not "
                       "map it (\"prototypeScreen\"), nor does \"screensNotBuilt\" say why it is not built")
            continue
        for e in es:
            check = e.get("check") or "layout"
            if check == "tokens":
                out.append(f"{e.get('name')}: maps prototype screen {s['id']} but uses the tokens check; a screen the "
                           "prototype has is compared by \"layout\"")
            if ":" in str(e.get("prototypeRoute") or ""):
                out.append(f"{e.get('name')}: \"prototypeRoute\" {e['prototypeRoute']} still has a placeholder; use a "
                           "record the prototype has (open its list screen and follow a record)")
            if not e.get("app") or str(e.get("app")).startswith("<"):
                out.append(f"{e.get('name')}: maps prototype screen {s['id']} with no \"app\" address")
    for k in by:
        if k not in ids:
            out.append(f"\"prototypeScreen\": {k!r} is not a screen of the prototype")
    return out


def draft(screens: list, devices: dict) -> list:
    out = []
    for s in screens:
        role = (s.get("roles") or [""])[0]
        out.append({"name": s["id"], "check": "layout", "prototypeScreen": s["id"], "prototypeRole": role,
                    "prototypeRoute": s.get("example") or s["route"],
                    "app": "" if ":" not in s["route"] else "<the list page; appSteps click its first record>",
                    "storageState": "",
                    "viewport": DEVICES.get(devices.get(role, "desktop"), DEVICES["desktop"])})
    return out


def main(argv: list) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "draft", "check"])
    ap.add_argument("--code", default=".")
    a = ap.parse_args(argv)
    profile = json.loads((Path(a.code) / ".elixa" / "builder.json").read_text())
    try:
        screens, devices = prototype_screens(profile)
    except Exception as e:  # noqa: BLE001
        print(f"FAIL  the prototype's screens could not be read: {e}")
        return 1
    if a.cmd == "list":
        for s in screens:
            print(f"{s['id']:20s} {s['route']:28s} {','.join(s.get('roles') or [])}")
        return 0
    if a.cmd == "draft":
        print(json.dumps(draft(screens, devices), indent=1))
        return 0
    probs = problems(profile, screens)
    for p in probs:
        print(f"FAIL  {p}")
    print(f"screens: {len(screens) - len([p for p in probs if 'does not map' in p])} of {len(screens)} prototype "
          f"screens mapped" + ("" if not probs else f", {len(probs)} problem(s)"))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
