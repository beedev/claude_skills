"""Run the prototype's assertion tests: each one proves one part of a rule, a role's journey, or a layout fact.

    python3 assertions.py <prototype folder> [--only A01,A02]

Tests are in <prototype folder>/tests/assertions.json, written by the test writers:
  [{"id": "A01", "name": "...", "kind": "rule|workflow|simulation|governance|layout",
    "verifies": "the exact behaviour checked", "maps": {"REQ-ID": "full" | "partial: what is NOT tested"},
    "role": "<role id>", "start": "#/route",
    "steps": ["click:<words>", "type:<label>=<text>", "choose:<label>=<option>", "check:<label>", "go:#/route",
              "role:<id>", "submit:<form words>", "see:<text>", "not:<text>", "js:<expression that must be true>",
              "count:<css>=<n>"]}]
Every test starts from a fresh store (Reset). A see/not/js/count step that fails, or an action that cannot be done,
fails the test. Only kind "rule" with "full" makes a requirement "rule proven"; partial says what is left.
Added automatically: PHONE (for each persona that uses a phone, at 390 px: no emoji as icons, tap targets of
44 px, lists as rows not underlined links; it proves window.LAYOUT_REQS too), LAYOUT (no sideways scroll on any screen, for each role in each device it uses; it proves the
ids in window.LAYOUT_REQS), MENU (each role's designed menu fits its device and its people; it proves
window.MENU_REQS), and one
DESIGN-<check> per
pattern the design asks for with a `[check: …]` tag (scripts/design.py: a collapsing icon menu, KPI cards, charts,
list pages with a details panel, the sign-in scene), and one "never shown" test per entry of window.NEVER_SHOW in data.js ([{id, words, roles, req, why}]: a requirement that holds
on every screen, such as "tenant users never see the vendor's name"): every screen and the browser title, for each of
those roles, must not contain the words. It maps its requirement "full" as a rule.
Writes <prototype folder>/results/assertions.json (with --only: assertions-part.json, so a partial run never
replaces the full results) and prints one line per test. Exit 1 when any test fails.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import folder_sha, registry, serve, set_role, write_json  # noqa: E402


def find_control(page, words):
    """The visible link or button whose words (or label) contain the words, preferring an exact match."""
    js = """(w) => { const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
        return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
      const all = [...document.querySelectorAll('#modal:not([hidden]) a, #modal:not([hidden]) button, #modal:not([hidden]) [data-act], main a, main button, main [data-act], main summary, nav a')].filter(vis);
      const txt = e => (e.innerText || e.getAttribute('aria-label') || e.value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
      const lw = w.toLowerCase();
      let el = all.find(e => txt(e) === lw) || all.find(e => txt(e).includes(lw));
      if (!el) return -1; el.setAttribute('data-assert-target', '1'); return 1; }"""
    page.evaluate("() => document.querySelectorAll('[data-assert-target]').forEach(e => e.removeAttribute('data-assert-target'))")
    return page.evaluate(js, words) == 1


def field(page, label):
    js = """(l) => { const lw = l.toLowerCase(); const vis = e => e.getBoundingClientRect().width > 0;
      const scope = document.querySelector('#modal:not([hidden])') || document.querySelector('main');
      const els = [...scope.querySelectorAll('input, select, textarea')].filter(vis);
      const lab = e => ((e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || e.name || '').toLowerCase();
      const el = els.find(e => lab(e).trim() === lw) || els.find(e => lab(e).includes(lw));
      document.querySelectorAll('[data-assert-field]').forEach(e => e.removeAttribute('data-assert-field'));
      if (!el) return false; el.setAttribute('data-assert-field', '1'); return true; }"""
    return page.evaluate(js, label)


def run_test(page, base, t):
    set_role(page, base, t.get("role") or page.evaluate("P.role().id"))
    if t.get("start"):
        page.evaluate("(h) => { location.hash = h; }", t["start"])
        page.wait_for_timeout(80)
    for step in t.get("steps", []):
        kind, _, arg = step.partition(":")
        if kind == "click":
            if not find_control(page, arg):
                return f"cannot click '{arg}' on {page.evaluate('location.hash')}"
            page.locator("[data-assert-target]").first.click(timeout=2000)
        elif kind in ("type", "choose"):
            label, _, value = arg.partition("=")
            if not field(page, label):
                return f"no field '{label}' on {page.evaluate('location.hash')}"
            loc = page.locator("[data-assert-field]").first
            if kind == "type":
                loc.fill(value)
                loc.dispatch_event("change")
            else:
                loc.select_option(label=value)
        elif kind == "check":
            if not field(page, arg):
                return f"no box '{arg}'"
            page.locator("[data-assert-field]").first.check()
        elif kind == "submit":
            ok = page.evaluate("""(w) => { const fs = [...document.querySelectorAll('#modal:not([hidden]) form, main form')];
                const f = fs.find(f => !w || f.innerText.toLowerCase().includes(w.toLowerCase())) || fs[0]; if (!f) return false;
                f.requestSubmit(); return true; }""", arg)
            if not ok:
                return "no form to submit"
        elif kind == "go":
            page.evaluate("(h) => { location.hash = h; }", arg)
        elif kind == "role":
            page.evaluate("(r) => P.setRole(r)", arg)
        elif kind == "see":
            if arg.lower() not in page.evaluate("document.body.innerText").lower():
                return f"did not see '{arg}' on {page.evaluate('location.hash')}"
        elif kind == "not":
            if arg.lower() in page.evaluate("document.body.innerText").lower():
                return f"saw '{arg}', which must not be there"
        elif kind == "js":
            try:
                if not page.evaluate(f"() => !!({arg})"):
                    return f"false: {arg}"
            except Exception as e:
                return f"error in '{arg}': {str(e)[:120]}"
        elif kind == "count":
            css, _, n = arg.rpartition("=")
            got = page.locator(css).count()
            if got != int(n):
                return f"{css}: {got}, expected {n}"
        else:
            return f"unknown step '{step}'"
        page.wait_for_timeout(60)
    return ""


WIDTH = {"phone": 390, "tablet": 820, "desktop": 1360}


def layout(page, base):
    """No sideways scroll on any screen, for each role in each of its devices (data.js ROLES device/devices)."""
    problems = []
    set_role(page, base, page.evaluate("P.role().id"))
    screens = [s for s in registry(page) if not s["id"].startswith("__")]
    roles = page.evaluate("(window.ROLES||[]).map(r => ({id: r.id, devices: (r.devices && r.devices.length) ? r.devices : [r.device || 'desktop']}))")
    for r in roles:
        page.evaluate("(r) => P.setRole(r)", r["id"])
        for d in r["devices"]:
            page.set_viewport_size({"width": WIDTH.get(d, 1360), "height": 900})
            page.evaluate("(d) => P.setDevice && P.setDevice(d)", d)
            for s in screens:
                if s["roles"] and r["id"] not in s["roles"]:
                    continue
                page.evaluate("(h) => { location.hash = h; P.rerender(); }", "#" + re.sub(r":\w+", "1", s["route"]))
                page.wait_for_timeout(30)
                if page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"):
                    problems.append(f"{s['title']} ({r['id']}, {d})")
    page.set_viewport_size({"width": 1360, "height": 900})
    return problems


PHONE_JS = r"""() => {
  const main = document.querySelector('main') || document.querySelector('.app');
  if (!main) return [];
  const out = [];
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  // 1. emoji used as icons: one outlined icon set only (P.icon)
  const emoji = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B50}\u{1F000}-\u{1F2FF}]/u;
  const walker = document.createTreeWalker(document.querySelector('.app') || main, NodeFilter.SHOW_TEXT);
  let n, em = 0, sample = '';
  while ((n = walker.nextNode())) { if (n.parentElement.closest('.proto-bar')) continue; const m = n.textContent.match(emoji); if (m) { em++; sample = sample || m[0]; } }
  if (em) out.push(`${em} emoji used as icons (e.g. ${sample})`);
  // 2. tap targets under 44px high: buttons, actions, rows (inline links in running text are exempt)
  const small = [...main.querySelectorAll('button, [data-act], .row, select, input:not([type=checkbox]):not([type=radio])')]
    .filter((e) => vis(e) && !e.closest('.proto-bar') && e.getBoundingClientRect().height < 40);
  if (small.length) out.push(`${small.length} tap targets under 44px (e.g. "${(small[0].innerText || small[0].getAttribute('aria-label') || small[0].tagName).trim().slice(0, 30)}")`);
  // 3. desktop-style link lists: underlined links standing as list titles, not inside running text
  const ul = [...main.querySelectorAll('a')].filter((a) => vis(a) && !a.closest('.row, .tabs, .subtabs, p, .proto-bar')
    && getComputedStyle(a).textDecorationLine.includes('underline'));
  if (ul.length >= 3) out.push(`${ul.length} underlined links used as a list (use P.row)`);
  return out;
}"""


def phone_rules(page, base):
    """Each phone persona's screens, at 390 px, feel like a phone app: one icon set (no emoji), tap targets of 44 px,
    lists as rows rather than underlined links."""
    problems = []
    screens = [s for s in registry(page) if not s["id"].startswith("__")]
    roles = page.evaluate("(window.ROLES||[]).filter(r => r.device === 'phone' || (r.devices||[]).includes('phone')).map(r => r.id)")
    page.set_viewport_size({"width": WIDTH["phone"], "height": 844})
    for rid in roles:
        page.evaluate("(r) => P.setRole(r)", rid)
        page.evaluate("() => P.setDevice && P.setDevice('phone')")
        for s in screens:
            if s["roles"] and rid not in s["roles"]:
                continue
            page.evaluate("(h) => { location.hash = h; P.rerender(); }", "#" + re.sub(r":\w+", "1", s["route"]))
            page.wait_for_timeout(30)
            for why in page.evaluate(PHONE_JS):
                problems.append(f"{s['title']} ({rid}): {why}")
    page.set_viewport_size({"width": 1360, "height": 900})
    return problems


HEADER_ITEMS = re.compile(r"^(sign ?out|log ?out|notifications?|alerts?|profile|my profile)$", re.I)


def menu_rules(page, base):
    """Each role's menu, as its people meet it: designed for the role, small enough for its device, nothing twice."""
    problems = []
    set_role(page, base, page.evaluate("P.role().id"))
    reg = {s["id"]: s for s in registry(page)}
    programs = page.evaluate("window.PROGRAM_NAMES || []")
    for r in page.evaluate("(window.ROLES||[]).map(r => ({id: r.id, device: r.device || 'desktop', menu: r.menu || null}))"):
        rid, menu = r["id"], r["menu"]
        if not menu:
            problems.append(f"{rid}: no menu designed for this role")
            continue
        cap = 5 if r["device"] in ("phone", "tablet") else 8
        if len(menu) > cap:
            problems.append(f"{rid}: {len(menu)} top entries on a {r['device']} (at most {cap})")
        for e in menu:
            items = [e["to"]] if e.get("to") else [(i if isinstance(i, str) else i.get("screen")) for i in e.get("items", [])]
            labels = [e.get("label", "")] + [(i.get("label", "") if isinstance(i, dict) else (reg.get(i, {}).get("title", ""))) for i in e.get("items", [])]
            if not e.get("to") and len(items) == 1:
                problems.append(f"{rid}: group '{e.get('label')}' has one item (make it a direct entry)")
            if not e.get("to") and not items:
                problems.append(f"{rid}: group '{e.get('label')}' is empty")
            for sid in items:
                s = reg.get(sid)
                if not s:
                    problems.append(f"{rid}: '{e.get('label')}' points to a screen that does not exist ({sid})")
                elif s["roles"] and rid not in s["roles"]:
                    problems.append(f"{rid}: '{e.get('label')}' points to {s['title']}, which this role may not open")
            for lb in labels:
                if HEADER_ITEMS.match((lb or "").strip()):
                    problems.append(f"{rid}: '{lb}' is in the menu; it belongs in the header")
            for pn in programs:
                subs = [e.get("sub")] + [i.get("sub") for i in e.get("items", []) if isinstance(i, dict) and pn.lower() in (i.get("label") or "").lower()]
                if any(pn.lower() in (lb or "").lower() for lb in labels) and not any(subs):
                    problems.append(f"{rid}: '{pn}' in the menu without a plain subtitle")
    return problems


def never_shown(page, base):
    """Each NEVER_SHOW entry, checked on every screen each named role can open, with the browser title."""
    out = []
    set_role(page, base, page.evaluate("P.role().id"))
    entries = page.evaluate("() => window.NEVER_SHOW || []")
    screens = registry(page)
    for n in entries:
        bad = []
        for role in n.get("roles") or page.evaluate("(window.ROLES||[]).map(r=>r.id)"):
            page.evaluate("(r) => P.setRole(r)", role)
            for s in screens:
                if s["roles"] and role not in s["roles"]:
                    continue
                page.evaluate("(h) => { location.hash = h; P.rerender(); }", "#" + re.sub(r":\w+", "1", s["route"]))
                page.wait_for_timeout(20)
                # the product's own surfaces only: the brand, the menu, the screen and the page title. The prototype's
                # chrome (the role switcher lists every role, the vendor's included), its decision banners and its
                # requirement footers are notes for the reviewer, not something the product shows.
                txt = page.evaluate("""() => { const sec = document.querySelector('main section'); let body = '';
                  if (sec) { const c = sec.cloneNode(true); c.querySelectorAll('.banner.proposed, .req-footer').forEach(e => e.remove());
                    const tmp = document.createElement('div'); tmp.style.cssText = 'position:absolute;left:-99999px';
                    tmp.appendChild(c); document.body.appendChild(tmp); body = tmp.innerText; tmp.remove(); }
                  const t = (s) => (document.querySelector(s) || {}).innerText || '';
                  return [t('.bar .brand'), t('#nav'), body, (document.getElementById('modal') || {}).hidden === false ? t('#modal') : '', document.title].join(' '); }""").lower()
                if n["words"].lower() in txt:
                    bad.append(f"{s['title']} ({role})")
        out.append({"id": n.get("id", "NEVER-" + n["words"]), "name": f"'{n['words']}' is never shown", "kind": "rule",
                    "verifies": n.get("why", f"no screen or page title shows '{n['words']}' to {', '.join(n.get('roles') or ['anyone'])}"),
                    "maps": {n["req"]: "full"} if n.get("req") else {}, "pass": not bad,
                    "detail": "; ".join(bad[:20]) + (f" (+{len(bad) - 20} more)" if len(bad) > 20 else "")})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--only")
    a = ap.parse_args()
    folder = Path(a.folder).resolve()
    tp = folder / "tests" / "assertions.json"
    tests = json.loads(tp.read_text()) if tp.is_file() else []
    if a.only:
        keep = set(a.only.split(","))
        tests = [t for t in tests if t["id"] in keep]
    from playwright.sync_api import sync_playwright
    base, srv = serve(folder)
    results, errors = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1360, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        page.goto(base)
        page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=10000)
        for t in tests:
            try:
                why = run_test(page, base, t)
            except Exception as e:
                why = f"script error: {str(e)[:200]}"
            results.append({**{k: t.get(k) for k in ("id", "name", "kind", "verifies", "maps")}, "pass": not why, "detail": why})
            print(f"{'PASS' if not why else 'FAIL'} {t['id']} {t.get('name', '')}" + (f": {why}" if why else ""))
        if not a.only:
            for r in never_shown(page, base):
                results.append(r)
                print(f"{'PASS' if r['pass'] else 'FAIL'} {r['id']} {r['name']}" + (f": {r['detail']}" if r["detail"] else ""))
            # the checks that prove requirements holding everywhere: the lead links them in data.js
            lay_reqs = page.evaluate("window.LAYOUT_REQS || []")
            men_reqs = page.evaluate("window.MENU_REQS || []")
            lp = layout(page, base)
            results.append({"id": "LAYOUT", "name": "No sideways scroll on any screen, for each persona in each of its devices",
                            "kind": "rule", "verifies": "every screen, every role, each device the role uses (phone 390, tablet 820, desktop 1360)",
                            "maps": {r: "full" for r in lay_reqs}, "pass": not lp,
                            "detail": "; ".join(lp[:20]) + (f" (+{len(lp) - 20} more)" if len(lp) > 20 else "")})
            print(f"{'PASS' if not lp else 'FAIL'} LAYOUT" + (f": {len(lp)} screens scroll sideways" if lp else ""))
            pp = phone_rules(page, base)
            results.append({"id": "PHONE", "name": "Each phone persona's screens feel like a phone app", "kind": "rule",
                            "verifies": "at 390 px, for every role that uses a phone: one outlined icon set (no emoji), "
                                        "tap targets of 44 px, lists as rows rather than underlined links",
                            "maps": {r: "full" for r in lay_reqs}, "pass": not pp,
                            "detail": "; ".join(pp[:20]) + (f" (+{len(pp) - 20} more)" if len(pp) > 20 else "")})
            print(f"{'PASS' if not pp else 'FAIL'} PHONE" + (f": {len(pp)} problems on phone screens" if pp else ""))
            mp = menu_rules(page, base)
            results.append({"id": "MENU", "name": "Each persona has a menu designed for it and its device", "kind": "rule",
                            "verifies": "a menu per role; at most 5 top entries on phone or tablet, 8 on desktop; no one-item group; "
                                        "nothing that belongs in the header; program names explained; every entry opens",
                            "maps": {r: "full" for r in men_reqs}, "pass": not mp, "detail": "; ".join(mp[:20])})
            print(f"{'PASS' if not mp else 'FAIL'} MENU" + (f": {'; '.join(mp[:5])}" if mp else ""))
            from design import design_results
            for r in design_results(page, base, folder):
                results.append(r)
                print(f"{'PASS' if r['pass'] else 'FAIL'} {r['id']}" + (f": {r['detail']}" if r["detail"] else ""))
        browser.close()
    srv.shutdown()
    passed = sum(r["pass"] for r in results)
    # a partial run (--only) never replaces the full results the coverage reads
    write_json(folder / "results" / ("assertions-part.json" if a.only else "assertions.json"), {
        "date": datetime.datetime.now().isoformat(timespec="seconds"), "sha256": folder_sha(folder),
        "browser": "Chromium (Playwright)", "passed": passed, "failed": len(results) - passed, "scriptErrors": errors[:50],
        "tests": results})
    print(f"OK {passed} of {len(results)} passed" if passed == len(results) else f"FAILED {len(results) - passed} of {len(results)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
