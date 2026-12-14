#!/usr/bin/env python3
"""The accessibility check: every form control and button on the app's screens has a name a screen reader reads out,
and every <label for=...> points at a control (Bharath approved, 14 Dec 2026).

Why: in CRM rerun 6 the standards pack's select component took no id, so its `<label htmlFor>` pointed at nothing and
the dropdowns had no name. A person with a screen reader could not tell them apart, and 10 acceptance tests failed at
the full test, late. The check is narrow on purpose: only names of form controls and buttons, and labels that point
at nothing; not all of WCAG.

    python3 a11y_check.py SPRINT N        (sprint_test.py runs it after the screens; N is the round)

Reads "screens" in `.elixa/builder.json` (the app side only: "app", "storageState", "appSteps", "waitMs",
"viewport"; screen_check.py's format) and is on for a project with screens unless builder.json says
"accessibility": false (a customer whose standards do not ask for it; sprint zero sets it from the pack). Writes
`.elixa/sprints/<SPRINT>/a11y-N.json`. Exit 0 every screen passes, 1 not (a screen that cannot be opened fails).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# the roles a person operates: each needs a name
ROLES = {"textbox", "searchbox", "combobox", "listbox", "checkbox", "radio", "switch", "spinbutton", "slider", "button"}
DANGLING = """() => [...document.querySelectorAll('label[for]')]
  .filter(l => l.htmlFor && !document.getElementById(l.htmlFor))
  .map(l => ({for: l.htmlFor, text: (l.textContent || '').trim().slice(0, 60)}))"""


def problems_on(page) -> list:
    out = []
    tree = page.context.new_cdp_session(page).send("Accessibility.getFullAXTree")
    unnamed = {}
    for n in tree.get("nodes") or []:
        role = (n.get("role") or {}).get("value")
        if role in ROLES and not n.get("ignored") and not str((n.get("name") or {}).get("value") or "").strip():
            unnamed[role] = unnamed.get(role, 0) + 1
    out += [f"{k} {r} with no name" for r, k in sorted(unnamed.items())]
    out += [f"label \"{d['text']}\" points at no control (for=\"{d['for']}\")" for d in page.evaluate(DANGLING)]
    return out


def check(profile: dict) -> list:
    from screen_check import step          # the same actions that reach a screen inside a flow
    results = []
    vp_all = profile.get("viewport") or [1440, 900]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for s in profile.get("screens") or []:
            if not s.get("app"):
                continue
            vp, state = s.get("viewport") or vp_all, s.get("storageState")
            ctx = browser.new_context(viewport={"width": vp[0], "height": vp[1]},
                                      storage_state=state if state and Path(state).is_file() else None)
            page = ctx.new_page()
            try:
                page.goto(s["app"], wait_until="networkidle", timeout=30000)
                for a in s.get("appSteps") or []:
                    step(page, a)
                page.wait_for_timeout(int(s.get("waitMs", 500)))
                found = problems_on(page)
                results.append({"name": s.get("name") or s["app"], "url": s["app"], "ok": not found, "problems": found})
            except Exception as e:  # noqa: BLE001 - a screen that cannot be opened fails
                results.append({"name": s.get("name") or s["app"], "url": s["app"], "ok": False,
                                "problems": [f"could not open the screen: {str(e)[:200]}"]})
            finally:
                ctx.close()
        browser.close()
    return results


def main(argv: list) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    sprint, n = argv
    code = Path.cwd()
    profile = json.loads((code / ".elixa" / "builder.json").read_text())
    results = check(profile)
    ok = all(r["ok"] for r in results)
    sdir = code / ".elixa" / "sprints" / sprint
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / f"a11y-{n}.json").write_text(json.dumps({"sprint": sprint, "round": int(n), "ok": ok,
                                                     "at": datetime.now().isoformat(timespec="seconds"),
                                                     "screens": results}, indent=2) + "\n")
    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'} {r['name']}" + "".join(f"\n  - {x}" for x in r["problems"]))
    print(f"accessibility: {sum(r['ok'] for r in results)} of {len(results)} screens pass")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
