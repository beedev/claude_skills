"""DESIGN: the page patterns a supplied design asks for, proven on the prototype in the browser.

A design input (a standards pack's DESIGN.md, the design-system DESIGN.md, the prototype's own DESIGN.md) names the
patterns to check with tags such as `[check: menu-collapse, kpi]` on its pattern lines. No tag, no check: a design
that defines only tokens is checked by the eye at the walkthrough, as before. Each probe looks for the pattern's
marker (`data-pattern="…"`, rule 7 of prompts/_rules.md) AND for the thing really being there (a chart with drawn
shapes, a menu that really shrinks), so a marker on an empty box does not pass.

Found by the LMS prototype (13 Dec): the Figma design system's screens showed a collapsing icon menu, KPI cards
and charts; the prototype took the colours, missed the patterns, and no check said so.
"""
import re
from pathlib import Path

from common import set_role

TAG = re.compile(r"\[check:\s*([a-z0-9 ,-]+)\]", re.I)
KNOWN = ("menu-icons", "menu-collapse", "top-search", "kpi", "chart", "list-details", "signin-scene")


def design_files(proto: Path):
    """The design documents that may ask for patterns: the prototype's own, then the inputs of its planning folder."""
    out = [proto / "DESIGN.md"]
    for root in (proto.parent, proto.parent.parent):
        out += [root / "inputs" / "standards" / "DESIGN.md", root / "inputs" / "design-system" / "DESIGN.md"]
    return [p for p in dict.fromkeys(out) if p.is_file()]


def wanted(proto: Path):
    """{check: the design file that asks for it}; an unknown check name is returned so it is reported, never skipped."""
    want = {}
    for p in design_files(proto):
        for m in TAG.finditer(p.read_text(errors="replace")):
            for c in (x.strip().lower() for x in m.group(1).split(",")):
                if c:
                    want.setdefault(c, str(p))
    return want


BIG = """() => { const roles = (window.ROLES || []).filter(r => (r.device || 'desktop') !== 'phone'); return roles.map(r => r.id); }"""

ICONS = """() => [...document.querySelectorAll('#nav a')].filter(a => a.offsetParent !== null && !a.closest('[data-level="2"], .nav-sub'))
  .filter(a => !a.querySelector('svg, img, [data-icon], .ico:not(:empty)')).map(a => a.innerText.trim().slice(0, 40))"""

CHART = """(sel) => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null)
  .map(e => e.querySelectorAll('svg rect, svg path, svg circle, svg polyline, svg line').length)"""


def _home(page, base, role, width=1360):
    set_role(page, base, role)
    page.set_viewport_size({"width": width, "height": 900})
    page.evaluate("(h) => { location.hash = h; P.rerender(); }", page.evaluate("P.home()"))
    page.wait_for_timeout(60)


def probe(page, base, check):
    """Problems for one check, across the roles that use a desktop or a tablet (the phone has its own tab bar)."""
    bad = []
    roles = page.evaluate(BIG)
    if check in ("menu-icons", "menu-collapse", "top-search", "kpi", "chart"):
        for r in roles:
            _home(page, base, r)
            if check == "menu-icons":
                miss = page.evaluate(ICONS)
                if miss:
                    bad.append(f"{r}: menu items without an icon: {', '.join(miss[:5])}")
            elif check == "menu-collapse":
                t = page.query_selector('[data-pattern="menu-toggle"]')
                page.wait_for_timeout(400)  # the menu's 300 ms width animation, as after each click below
                w0 = page.evaluate("(document.querySelector('#nav') || {}).offsetWidth || 0")
                if not t:
                    bad.append(f"{r}: no menu toggle (data-pattern=\"menu-toggle\")")
                    continue
                t.click()
                page.wait_for_timeout(400)
                w1 = page.evaluate("(document.querySelector('#nav') || {}).offsetWidth || 0")
                t = page.query_selector('[data-pattern="menu-toggle"]')
                if t:
                    t.click()
                    page.wait_for_timeout(400)
                w2 = page.evaluate("(document.querySelector('#nav') || {}).offsetWidth || 0")
                # the choice is remembered (P1), so a page may open folded (a tablet) or open (a desktop): from either
                # state the control must switch between a full menu and a rail, and back
                full, rail = (w0, w1) if w0 >= w1 else (w1, w0)
                if not (full >= 180 and rail <= 96 and abs(w2 - w0) <= 4):
                    bad.append(f"{r}: the menu does not collapse to an icon rail and back (widths {w0}, {w1}, {w2})")
            elif check == "top-search":
                if not page.query_selector('header input[type=search], header [data-pattern="search"] input, '
                                           '.bar input[type=search], .bar [data-pattern="search"] input'):
                    bad.append(f"{r}: no search field in the top bar")
            elif check == "kpi":
                n = page.evaluate("""() => [...document.querySelectorAll('main [data-pattern="kpi"]')]
                  .filter(e => e.offsetParent !== null && /\\d/.test(e.innerText)).length""")
                if n < 3:
                    bad.append(f"{r}: the home page has {n} KPI cards with a figure (at least 3)")
            elif check == "chart":
                drawn = [n for n in page.evaluate(CHART, 'main [data-pattern="chart"]') if n >= 3]
                if not drawn:
                    bad.append(f"{r}: the home page draws no chart (data-pattern=\"chart\" with an SVG)")
    elif check == "list-details":
        for r in roles:
            set_role(page, base, r)
            page.set_viewport_size({"width": 1360, "height": 900})
            tables = lists = opened = 0
            for s in page.evaluate("(r) => P.screens.filter(s => !s.roles || !s.roles.length || s.roles.includes(r)).map(s => s.route)", r):
                if ":" in s:
                    continue
                page.evaluate("(h) => { location.hash = h; P.rerender(); }", "#" + s)
                page.wait_for_timeout(30)
                if page.query_selector("main table tbody tr"):
                    tables += 1
                row = page.query_selector('main [data-pattern="list"] tbody tr')
                if not row:
                    continue
                lists += 1
                try:
                    (row.query_selector("[data-act], a, td") or row).click()
                    page.wait_for_timeout(120)
                except Exception:  # noqa: BLE001 - a row that cannot be clicked opens nothing
                    pass
                if page.query_selector('[data-pattern="details"]:visible'):
                    opened += 1
            if tables and not lists:
                bad.append(f"{r}: {tables} pages with tables, none laid out as a list page (data-pattern=\"list\")")
            elif lists and not opened:
                bad.append(f"{r}: {lists} list pages, none opens a details panel (data-pattern=\"details\")")
    elif check == "signin-scene":
        ok = False
        for s in page.evaluate("() => P.screens.map(s => s.route)"):
            if re.search(r"sign-?in", s, re.I) and ":" not in s:
                page.evaluate("(h) => { location.hash = h; P.rerender(); }", "#" + s)
                page.wait_for_timeout(60)
                if page.query_selector('[data-pattern="signin-scene"] svg'):
                    ok = True
                    break
        if not ok:
            bad.append("no sign-in page shows the drawn scene (data-pattern=\"signin-scene\" with an SVG)")
    else:
        bad.append(f"unknown check '{check}' (known: {', '.join(KNOWN)})")
    return bad


def design_results(page, base, proto: Path):
    """One DESIGN-<check> result per check the design asks for; none when it asks for none."""
    out = []
    for check, src in wanted(proto).items():
        try:
            bad = probe(page, base, check)
        except Exception as e:  # noqa: BLE001 - a probe that crashes is a failing check, never a skipped one
            bad = [f"script error: {str(e)[:200]}"]
        out.append({"id": f"DESIGN-{check}", "name": f"The design's '{check}' pattern is on the prototype", "kind": "layout",
                    "verifies": f"asked for by {src}", "maps": {}, "pass": not bad,
                    "detail": "; ".join(bad[:20]) + (f" (+{len(bad) - 20} more)" if len(bad) > 20 else "")})
    return out
