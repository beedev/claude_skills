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
Added automatically: a layout test (no sideways scroll on any screen at 390, 768 and 1360 pixels wide), and one
"never shown" test per entry of window.NEVER_SHOW in data.js ([{id, words, roles, req, why}]: a requirement that holds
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


def layout(page, base):
    """No sideways scroll on any screen at three widths (Chromium only)."""
    problems = []
    set_role(page, base, page.evaluate("P.role().id"))
    screens = registry(page)
    for role in page.evaluate("(window.ROLES||[]).map(r=>r.id)"):
        page.evaluate("(r) => P.setRole(r)", role)
        for s in screens:
            if s["roles"] and role not in s["roles"]:
                continue
            route = "#" + re.sub(r":\w+", "1", s["route"])
            for w in (390, 768, 1360):
                page.set_viewport_size({"width": w, "height": 900})
                page.evaluate("(h) => { location.hash = h; P.rerender(); }", route)
                page.wait_for_timeout(30)
                if page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"):
                    problems.append(f"{s['title']} ({role}) at {w}px")
    page.set_viewport_size({"width": 1360, "height": 900})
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
            lp = layout(page, base)
            results.append({"id": "LAYOUT", "name": "No sideways scroll at 390, 768 and 1360 pixels", "kind": "layout",
                            "verifies": "every screen, every role, three widths, Chromium only", "maps": {},
                            "pass": not lp, "detail": "; ".join(lp[:20]) + (f" (+{len(lp) - 20} more)" if len(lp) > 20 else "")})
            print(f"{'PASS' if not lp else 'FAIL'} LAYOUT" + (f": {len(lp)} screen widths scroll sideways" if lp else ""))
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
