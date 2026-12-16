"""Scenario test of the prototype stage's scripts, from a fresh planning folder, in a real browser.

A supplied prototype holds a screen no requirement asks for (Team chat), a dead button (Export), a broken link,
and misses one requirement's screen (ORD-03). The stage must: refuse to start without people; take a working copy
and leave the original untouched; find all four problems; after the update (here written by the test, as a fixer
would), pass coverage and crawl, prove the rule, and log every decision.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent / "scripts"


def run(*args, cwd=None):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=cwd)


def test_supplied_prototype_is_checked_updated_in_a_copy_and_logged(tmp_path):
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    people = root / ".prototype" / "people.json"
    saved = people.read_text()
    people.unlink()

    assert run(S / "requirements.py", "collect", "--root", root).returncode == 0
    r = run(S / "requirements.py", "check", "--root", root)
    assert r.returncode == 1 and "no kinds of people" in r.stdout
    people.write_text(saved)
    assert run(S / "requirements.py", "check", "--root", root).returncode == 0

    original = {p: p.read_bytes() for p in (root / "supplied").rglob("*") if p.is_file()}
    proto = root / "prototype-updated"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0

    crawl = run(S / "crawl.py", proto)
    assert crawl.returncode == 1
    c = json.loads((proto / "results" / "crawl-clerk.json").read_text())
    assert any(d["control"] == "Export" for d in c["dead"]) and c["notFound"] == ["#/nowhere"]
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "before")
    assert cov.returncode == 1
    before = json.loads((root / ".prototype" / "coverage-before.json").read_text())
    assert before["missing"] == ["ORD-03"] and before["screens_without_requirement"] == ["Team chat"]

    # the update a fixer makes: add the report, remove the chat, fix the dead button and the broken link
    (proto / "screens" / "extra.js").unlink()
    orders = (proto / "screens" / "orders.js").read_text()
    orders = orders.replace('<button class="btn secondary">Export</button>', '')
    orders = orders.replace(' <a href="#/nowhere">Broken link</a>', '')
    (proto / "screens" / "orders.js").write_text(orders)
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Approved this week', route: '/report',
  roles: ['manager'], reqs: ['ORD-03'], nav: {group: 'Work', label: 'Weekly report'}, home: true,
  render() { const a = P.store.get('orders').filter(o => o.status === 'approved');
    return `<h1>Approved this week</h1><p>${a.length} orders, total ${a.reduce((n, o) => n + o.total, 0)}</p>`; }});
""")
    dec = root / ".prototype" / "decisions"
    dec.mkdir()
    (dec / "orders.json").write_text(json.dumps([
        {"id": "orders-PD-01", "action": "add", "item": "Weekly report screen", "requirement": "ORD-03",
         "why": "ORD-03 had no screen", "screens": ["Approved this week"]},
        {"id": "orders-PD-02", "action": "remove", "item": "Team chat screen and its menu link", "requirement": "",
         "why": "No requirement asks for a chat", "screens": ["Team chat"]},
        {"id": "orders-PD-03", "action": "remove", "item": "Export button on Orders", "requirement": "",
         "why": "No requirement asks for an export, and it did nothing", "screens": ["Orders"]}]))
    (proto / "tests").mkdir(exist_ok=True)
    shutil.copy(root / "supplied" / "tests" / "assertions.json", proto / "tests" / "orders.json")
    (proto / "tests" / "assertions.json").unlink()
    (proto / "tests" / "orders.json").write_text((proto / "tests" / "orders.json").read_text().replace(
        '"start": "#/chat"', '"start": "#/orders"').replace('see:Not available for Manager', 'see:Orders'))

    # the lead's frame: each persona's device and menu (the MENU check fails a role without one)
    dj = proto / "data.js"
    dj.write_text(dj.read_text().replace('{id: "clerk", name: "Clerk"}', '{id: "clerk", name: "Clerk", menu: [{label: "Orders", to: "orders"}]}')
                  .replace('{id: "manager", name: "Manager"}', '{id: "manager", name: "Manager", menu: [{label: "Orders", to: "orders"}, {label: "Weekly report", to: "report"}]}'))
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    assert run(S / "merge_tests.py", proto).returncode == 0
    assert run(S / "crawl.py", proto).returncode == 0, "crawl after the update"
    a = run(S / "assertions.py", proto)
    assert a.returncode == 0, a.stdout + a.stderr[-1500:]
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "after")
    assert cov.returncode == 0, cov.stdout
    after = json.loads((root / ".prototype" / "coverage-after.json").read_text())
    assert after["counts"].get("Rule proven") == 1 and not after["missing"]
    assert run(S / "finish.py", "log", "--root", root, "--proto", proto).returncode == 0
    log = (proto / "prototype-decisions.md").read_text()
    assert "Team chat" in log and "ORD-03" in log
    assert run(S / "build.py", "bundle", "--out", proto).returncode == 0
    assert run(S / "finish.py", "manifest", "--root", root, "--proto", proto, "--mode", "updated",
               "--supplied", "supplied").returncode == 0
    assert run(S / "finish.py", "stale", "--root", root).returncode == 0

    # the original is exactly as it was given
    assert {p: p.read_bytes() for p in (root / "supplied").rglob("*") if p.is_file()} == original
    # a changed input makes it stale
    req = root / "inputs" / "requirements.json"
    req.write_text(req.read_text().replace("this week", "this month"))
    assert run(S / "finish.py", "stale", "--root", root).returncode == 1


def test_no_requirements_means_no_prototype(tmp_path):
    r = run(S / "requirements.py", "collect", "--root", tmp_path)
    assert r.returncode == 2 and "discovery" in r.stdout


def test_scoped_crawl_brand_menu_order_and_never_shown_rule(tmp_path):
    """A builder's crawl stays inside its routes; the bar shows the company's brand, never the vendor's; the menu
    follows the lead's order; a NEVER_SHOW rule is checked on every screen and fails when one screen breaks it."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    data = (proto / "data.js").read_text()
    data = data.replace('window.APP_NAME = "Orders";', 'window.APP_NAME = "VendorCo Orders";\n'
                        'window.NAV_ORDER = ["Reports", "Work"];\n'
                        'window.brandName = (P) => P.role().id === "manager" ? "Acme Orders" : "Acme Desk";\n'
                        'window.NEVER_SHOW = [{id: "NS-01", words: "VendorCo", roles: ["clerk", "manager"], req: "ORD-01", why: "white label"}];')
    (proto / "data.js").write_text(data)
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Weekly report', route: '/report', roles: ['clerk', 'manager'],
  reqs: ['ORD-03'], nav: {group: 'Reports', label: 'Weekly report'}, render() { return '<h1>Weekly report</h1>'; }});
""")
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0

    r = run(S / "crawl.py", proto, "--routes", "/report", "--role", "clerk")
    part = json.loads((proto / "results" / "crawl-clerk-part.json").read_text())
    assert part["pages"] == 1 and part["notFound"] == [] and not part["dead"], r.stdout
    assert not (proto / "results" / "crawl-clerk.json").exists()          # a part never replaces the whole crawl

    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(S))
    from common import serve, set_role
    base, srv = serve(proto)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page()
        set_role(page, base, "clerk")
        assert page.inner_text(".bar .brand") == "Acme Desk" and "VendorCo" not in page.title()
        assert page.eval_on_selector_all("nav .nav-title", "els => els.map(e => e.innerText)")[:2] == ["REPORTS", "WORK"] or \
            page.eval_on_selector_all("nav .nav-title", "els => els.map(e => e.textContent)")[:2] == ["Reports", "Work"]
        b.close()
    srv.shutdown()

    a = run(S / "assertions.py", proto)
    res = {t["id"]: t for t in json.loads((proto / "results" / "assertions.json").read_text())["tests"]}
    assert res["NS-01"]["pass"], a.stdout
    # one screen that breaks it is found
    (proto / "screens" / "report.js").write_text((proto / "screens" / "report.js").read_text().replace(
        "<h1>Weekly report</h1>", "<h1>Weekly report</h1><p>Powered by VendorCo</p>"))
    a = run(S / "assertions.py", proto)
    res = {t["id"]: t for t in json.loads((proto / "results" / "assertions.json").read_text())["tests"]}
    assert not res["NS-01"]["pass"] and "Weekly report (clerk)" in res["NS-01"]["detail"]


def test_form_factor_per_persona_menu_rules_and_everywhere_requirements(tmp_path):
    """A clerk on a phone and a manager on a desktop. The clerk's prototype opens as a phone (bottom tabs, no side
    menu, drawn in a frame on a laptop window, full screen on a phone); the manager's as a desktop with a side menu.
    A badly designed menu fails MENU; a screen too wide for a phone fails LAYOUT, and the mobile-first requirement it
    proves shows FAILING, never Shown; an everywhere requirement with no check is MISSING even though a screen names it."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    reqs = json.loads((root / "inputs" / "requirements.json").read_text())
    reqs += [{"id": "ORD-04", "module": "ORD", "who": "Clerk", "need": "mobile first: works on the clerk's phone with no sideways scrolling", "priority": "M"},
             {"id": "ORD-05", "module": "ORD", "who": "Clerk", "need": "a menu in the clerk's own words", "priority": "S"},
             {"id": "ORD-06", "module": "ORD", "who": "Everyone", "need": "the company's own name everywhere", "priority": "S"}]
    (root / "inputs" / "requirements.json").write_text(json.dumps(reqs))
    assert run(S / "requirements.py", "collect", "--root", root).returncode == 0
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    for f in ("chat.js",):
        (proto / "screens" / f).unlink(missing_ok=True)
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Weekly report', route: '/report', roles: ['manager'],
  reqs: ['ORD-03', 'ORD-06'], render() { return '<h1>Weekly report</h1>'; }});
""")
    good = '''window.ROLES = [
  {id: "clerk", name: "Clerk", device: "phone", devices: ["phone", "desktop"],
   menu: [{label: "Orders", icon: "#", to: "orders"}, {label: "Work", icon: "task", items: ["orders", {screen: "order", label: "An order"}]}, {label: "More", icon: "=", items: ["orders", {screen: "order", label: "An order"}]}]},
  {id: "manager", name: "Manager", device: "desktop",
   menu: [{label: "Orders", to: "orders"}, {label: "Weekly report", to: "report"}]}];
window.EVERYWHERE = ["ORD-04", "ORD-05", "ORD-06"]; window.LAYOUT_REQS = ["ORD-04"]; window.MENU_REQS = ["ORD-05"];'''
    data = (proto / "data.js").read_text()
    data = data[:data.index("window.ROLES")] + good + data[data.index("window.SEED"):]
    (proto / "data.js").write_text(data)
    (proto / "screens" / "order.js").write_text("")   # the fixture's broken link is not this test's subject
    src = (proto / "screens")
    orders = next(p for p in src.glob("*.js") if "id: 'orders'" in p.read_text())
    orders.write_text(orders.read_text().replace('<button class="btn secondary">Export</button>', '').replace(
        "P.screen({id: 'order',", "P.screen({id: 'order-old',"))
    (src / "order2.js").write_text("""P.screen({id: 'order', title: 'Order', route: '/orders/:id', roles: ['clerk', 'manager'], reqs: ['ORD-01'],
  render(p) { return '<h1>Order ' + P.esc(p.id) + '</h1><a href="#/orders">Back to orders</a>'; }});
""")
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0

    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(S))
    from common import serve, set_role
    base, srv = serve(proto)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1360, "height": 900})
        set_role(page, base, "clerk")
        st = page.evaluate("() => ({d: document.body.dataset.device, f: document.body.dataset.framed, w: document.querySelector('.app').getBoundingClientRect().width, "
                           "tabs: getComputedStyle(document.getElementById('tabs')).display, side: getComputedStyle(document.getElementById('nav')).display, "
                           "labels: [...document.querySelectorAll('#tabs a')].map(a => a.innerText.replace(/\\s+/g, ' ').trim())})")
        assert st["d"] == "phone" and st["f"] == "1" and st["w"] == 410, st      # a phone in its frame on a laptop
        assert st["tabs"] == "flex" and st["side"] == "none" and st["labels"] == ["Orders", "Work", "More"], st
        assert page.locator("#tabs a svg.icon").count() == 3                   # the menu's emoji map to the one icon set
        page.click("#tabs a >> nth=1")                                          # a grouped tab opens its first screen
        page.wait_for_timeout(150)
        assert page.evaluate("document.querySelector('main section').dataset.screenId") == "orders"
        assert page.locator(".subtabs a").all_inner_texts() == ["Orders", "An order"]   # with its sister screens on top
        assert page.locator("#tabs a.on").all_inner_texts()[0].strip() == "Work"
        page.click("#tabs a >> nth=2")                                          # More opens the kit's list page
        page.wait_for_timeout(150)
        assert "An order" in page.inner_text("main")
        page.click("[data-act=__device][data-device=desktop]")                  # the clerk also uses a desktop
        page.wait_for_timeout(150)
        assert page.evaluate("document.body.dataset.device") == "desktop" and page.is_visible("#nav")
        set_role(page, base, "manager")
        assert page.evaluate("document.body.dataset.device") == "desktop"
        assert page.locator("[data-act=__device]").count() == 0                 # only the role's own devices
        phone = b.new_page(viewport={"width": 390, "height": 800})
        set_role(phone, base, "manager")
        assert phone.evaluate("document.body.dataset.device + document.body.dataset.framed") == "phone0"  # a real phone
        b.close()
    srv.shutdown()

    crawl = run(S / "crawl.py", proto, "--role", "clerk")
    assert json.loads((proto / "results" / "crawl-clerk.json").read_text())["device"] == "phone", crawl.stdout

    a = run(S / "assertions.py", proto)
    res = {t["id"]: t for t in json.loads((proto / "results" / "assertions.json").read_text())["tests"]}
    assert res["MENU"]["pass"] and res["LAYOUT"]["pass"], a.stdout
    assert res["PHONE"]["pass"], res["PHONE"]
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "good")
    rows = {r["id"]: r for r in json.loads((proto / "coverage.json").read_text())["rows"]}
    assert rows["ORD-04"]["status"] == "Rule proven" and rows["ORD-05"]["status"] == "Rule proven"
    assert rows["ORD-06"]["status"] == "MISSING", rows["ORD-06"]              # a screen names it: proves nothing

    # a bad menu and a screen too wide for a phone
    bad = data.replace(good.split("\n")[2], '''   menu: [{label: "Work", items: ["orders"]}, {label: "Sign out", to: "orders"}, {label: "A", to: "orders"}, {label: "B", to: "orders"}, {label: "C", to: "orders"}, {label: "D", to: "report"}]},''')
    (proto / "data.js").write_text(bad)
    orders.write_text(orders.read_text().replace("<h1>Orders</h1>", '<h1>Orders</h1><div style="width:900px">wide</div>'
        '<div>\U0001F4C4 Docs</div><a href="#/orders">One</a><a href="#/orders">Two</a><a href="#/orders">Three</a>'))
    a = run(S / "assertions.py", proto)
    res = {t["id"]: t for t in json.loads((proto / "results" / "assertions.json").read_text())["tests"]}
    d = res["MENU"]["detail"]
    assert not res["MENU"]["pass"] and "6 top entries on a phone" in d and "one item" in d and "Sign out" in d and "may not open" in d, d
    assert not res["LAYOUT"]["pass"] and "Orders (clerk, phone)" in res["LAYOUT"]["detail"], res["LAYOUT"]
    pd = res["PHONE"]["detail"]
    assert not res["PHONE"]["pass"] and "emoji used as icons" in pd and "underlined links used as a list" in pd, pd
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "bad")
    rows = {r["id"]: r for r in json.loads((proto / "coverage.json").read_text())["rows"]}
    assert cov.returncode == 1 and rows["ORD-04"]["status"] == "FAILING" and rows["ORD-05"]["status"] == "FAILING", cov.stdout


def test_design_page_patterns_are_checked_when_the_design_tags_them(tmp_path):
    """LMS (13 Dec): the Figma design system's screens showed KPI cards, charts and a menu that collapses; the
    prototype took the colours and missed the patterns, and no check said so. A design input that tags its patterns
    gets one DESIGN check each: missing ones fail with the role, present ones pass; a design with no tag adds none."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0

    def design():
        run(S / "assertions.py", proto)
        return {t["id"]: t for t in json.loads((proto / "results" / "assertions.json").read_text())["tests"]
                if t["id"].startswith("DESIGN-")}

    assert design() == {}                                   # no design input: nothing more is checked
    (root / "inputs" / "design-system").mkdir(parents=True)
    (root / "inputs" / "design-system" / "DESIGN.md").write_text(
        "# Design\n\n- **Dashboard** with KPI cards and a bar chart. [check: kpi, chart]\n"
        "- **Side menu** that collapses to icons. [check: menu-collapse]\n")
    res = design()
    assert set(res) == {"DESIGN-kpi", "DESIGN-chart", "DESIGN-menu-collapse"}
    assert not any(r["pass"] for r in res.values())
    assert "clerk: the home page has 0 KPI cards" in res["DESIGN-kpi"]["detail"]
    assert "no menu toggle" in res["DESIGN-menu-collapse"]["detail"]

    # the patterns built: a home with three KPI cards and a drawn chart, a toggle that really shrinks the menu
    (proto / "screens" / "dash.js").write_text("""P.screen({id: 'dash', title: 'Home', route: '/dash', home: true,
  roles: ['clerk', 'manager'], reqs: ['ORD-01'], nav: {group: 'Work', label: 'Home'}, render() {
  const k = (l, v) => `<div data-pattern="kpi"><span>${l}</span><b>${v}</b></div>`;
  return '<h1>Home</h1>' + k('Open', 2) + k('Closed', 5) + k('Late', 1) +
    '<div data-pattern="chart"><svg width="90" height="40"><rect x="0" y="10" width="20" height="30"/>' +
    '<rect x="30" y="5" width="20" height="35"/><rect x="60" y="0" width="20" height="40"/></svg></div>'; }});
""")
    (proto / "data.js").write_text((proto / "data.js").read_text() + """
document.addEventListener('DOMContentLoaded', () => {
  const st = document.createElement('style'); st.textContent = '#nav{width:240px;flex:none} body.mini #nav{width:72px;overflow:hidden}';
  document.head.appendChild(st);
  const b = document.createElement('button'); b.setAttribute('data-pattern', 'menu-toggle'); b.textContent = 'Menu';
  b.onclick = () => document.body.classList.toggle('mini'); (document.querySelector('header') || document.body).prepend(b); });
""")
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    res = design()
    assert all(r["pass"] for r in res.values()), {k: r["detail"] for k, r in res.items()}

    # a menu that starts as the rail (a tablet) and opens on the click is the same pattern
    (proto / "data.js").write_text((proto / "data.js").read_text().replace(
        "b.onclick =", "document.body.classList.add('mini'); b.onclick ="))
    res = design()
    assert res["DESIGN-menu-collapse"]["pass"], res["DESIGN-menu-collapse"]["detail"]


def test_the_menu_is_plain_unless_the_design_asks_for_the_fold_out_accordion(tmp_path):
    """Bharath, 13 Dec: the LMS Figma's fold-out menu is a design choice, not every prototype's. With no FRAME the
    menu keeps its titled sections and the brand stays in the top bar; FRAME.fold turns on the accordion, whose
    group closes again on a second click even while it holds the current page."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    base_data = (proto / "data.js").read_text().replace(
        'window.ROLES = [{id: "clerk", name: "Clerk"}',
        'window.ROLES = [{id: "clerk", name: "Clerk", menu: [{label: "Work", icon: "task", items: ["orders", "report"]}]}')
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Weekly report', route: '/report',
  roles: ['clerk', 'manager'], reqs: ['ORD-03'], render() { return '<h1>Weekly report</h1>'; }});
""")
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(S))
    from common import serve, set_role

    def look(extra):
        (proto / "data.js").write_text(base_data + extra)
        assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
        base, srv = serve(proto)
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                page = b.new_page(viewport={"width": 1360, "height": 900})
                set_role(page, base, "clerk")
                page.evaluate("location.hash = '#/report'; P.rerender()")
                page.wait_for_timeout(100)
                out = {"titles": page.eval_on_selector_all("#nav .nav-title", "els => els.length"),
                       "heads": page.eval_on_selector_all("#nav .nav-head", "els => els.length"),
                       "bar_brand": page.is_visible(".bar .brand")}
                if out["heads"]:
                    opened = lambda: page.evaluate("document.querySelector('#nav .nav-group.fold').classList.contains('open')")
                    out["clicks"] = [opened()]
                    for _ in range(2):
                        page.click("#nav .nav-head")
                        page.wait_for_timeout(100)
                        out["clicks"].append(opened())
                b.close()
        finally:
            srv.shutdown()
        return out

    plain = look("")
    assert plain["titles"] == 1 and plain["heads"] == 0 and plain["bar_brand"], plain
    fold = look("\nwindow.FRAME = {fold: true};")
    assert fold["titles"] == 0 and fold["heads"] == 1 and not fold["bar_brand"], fold
    assert fold["clicks"] == [True, False, True], fold          # holds the current page, and still closes


def test_the_bar_toggles_take_you_to_what_they_show(tmp_path):
    """Bharath, 16 Dec, on LMS version 2: "Changes and Requirement ids are not clickable". They worked, out of sight:
    the footer they show is at the end of a tall screen. On: it scrolls into view and the button shows pressed; off:
    unpressed and hidden; a screen with nothing to show says so."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Weekly report', route: '/report',
  roles: ['clerk', 'manager'], reqs: ['ORD-03'],
  render() { return '<h1>Weekly report</h1>' + '<p>row</p>'.repeat(120); }});
P.screen({id: 'blank', title: 'Blank', route: '/blank', roles: ['clerk', 'manager'], reqs: [],
  render() { return '<h1>Blank</h1>'; }});
""")
    (proto / "changes.js").write_text('window.CHANGES = [{"n": 2, "label": "Version 2", "at": "2026-12-16", "items": '
                                      '[{"id": "D-2.1", "source": "design", "what": "Axis numbers", "screens": ["report"], "scope": "shared"}]}];\n')
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(S))
    from common import serve, set_role
    in_view = """s => { const f = [...document.querySelectorAll(s)].find((x) => x.offsetParent !== null); if (!f) return null;
                 const r = f.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }"""
    base, srv = serve(proto)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page(viewport={"width": 1360, "height": 700})
            set_role(page, base, "clerk")
            page.evaluate("location.hash = '#/report'; P.rerender()")
            page.wait_for_timeout(150)
            for name, sel in (("Changes", ".chg-footer"), ("Requirement ids", ".req-footer")):
                btn = page.get_by_role("button", name=name, exact=True)
                page.evaluate("window.scrollTo(0, 0)")
                assert page.evaluate(in_view, sel) is None                      # hidden until asked for
                btn.click()
                page.wait_for_timeout(900)                                      # the smooth scroll
                assert btn.get_attribute("aria-pressed") == "true" and page.evaluate(in_view, sel) is True, name
                btn.click()
                assert btn.get_attribute("aria-pressed") == "false" and page.evaluate(in_view, sel) is None, name
            page.evaluate("location.hash = '#/blank'; P.rerender()")
            page.wait_for_timeout(150)
            page.get_by_role("button", name="Changes", exact=True).click()
            page.wait_for_timeout(200)
            assert "No changes on this screen yet" in page.inner_text("body")
            b.close()
    finally:
        srv.shutdown()


def test_the_footer_folds_shared_changes_and_whats_new_lists_each_once(tmp_path):
    """Bharath, 16 Dec, on LMS version 2: "the changes are listed on all pages". A screen's own change shows in full;
    changes made once to a shared part fold into one line; "What's new" lists every change once, grouped by source,
    with links to the screens it touched."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Weekly report', route: '/report',
  roles: ['clerk', 'manager'], reqs: ['ORD-03'], render() { return '<h1>Weekly report</h1>'; }});
P.screen({id: 'trend', title: 'Trend', route: '/trend', roles: ['clerk', 'manager'], reqs: [],
  render() { return '<h1>Trend</h1>'; }});
""")
    items = [{"id": "D-2.1", "source": "design", "what": "Axis numbers", "screens": ["report", "trend"], "scope": "shared"},
             {"id": "D-2.2", "source": "design", "what": "Hover values", "screens": ["report", "trend"], "scope": "shared"},
             {"id": "D-2.3", "source": "design", "what": "Top bar help", "screens": ["*"], "scope": "shared"},
             {"id": "F-1.1", "source": "review", "what": "Neutral card notes", "screens": ["report"], "scope": "screen"}]
    (proto / "changes.js").write_text("window.CHANGES = " + json.dumps(
        [{"n": 2, "label": "Version 2", "at": "2026-12-16", "items": items}]) + ";\n")
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(S))
    from common import serve, set_role
    base, srv = serve(proto)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page(viewport={"width": 1360, "height": 800})
            set_role(page, base, "clerk")
            page.get_by_role("button", name="Changes", exact=True).click()

            def footer(route):
                page.evaluate(f"location.hash = '#{route}'; P.rerender()")
                page.wait_for_timeout(150)
                f = page.locator("#main .chg-footer").first
                own = f.locator(":scope > .chg-up > ul > li").all_inner_texts()
                fold = f.locator("details.chg-shared summary").all_inner_texts()
                return own, fold
            own, fold = footer("/report")
            assert len(own) == 1 and "F-1.1" in own[0], own
            assert fold == ["Also here: 3 changes to shared parts (D-2.1 to D-2.3)"], fold
            own, fold = footer("/trend")
            assert own == [] and fold == ["3 changes to shared parts (D-2.1 to D-2.3)"], fold     # D-2.3 is everywhere
            page.get_by_role("button", name="What's new", exact=True).click()
            page.wait_for_timeout(150)
            panel = page.locator(".modal-body")
            assert panel.locator(".wn-list li").count() == 4                                   # each change once
            assert panel.locator("h4").all_inner_texts() == ["Design", "Review"]
            assert "every screen" in panel.inner_text()
            panel.locator("a", has_text="Trend").first.click()
            page.wait_for_timeout(150)
            assert page.evaluate("location.hash") == "#/trend" and page.evaluate("document.getElementById('modal').hidden")
            b.close()
    finally:
        srv.shutdown()


def test_the_frame_moves_only_when_asked_and_a_version_can_be_rolled_back(tmp_path):
    """Bharath, 16 Dec, after LMS version 2 moved the admins' Dashboards: the menu, home pages and screen names stay
    as in the version before unless an item asks (frame: true); freezing refuses otherwise. The newest version, when
    neither approved nor the build's, is rolled back: kept aside, the working prototype back to the version before."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    data = proto / "data.js"
    menu_v1 = data.read_text().replace('window.ROLES = [{id: "clerk", name: "Clerk"}',
        'window.ROLES = [{id: "clerk", name: "Clerk", menu: [{label: "Work", icon: "task", items: [{screen: "orders", label: "Orders"}]}]}')
    data.write_text(menu_v1)
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    assert run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "1", "--kind", "baseline").returncode == 0
    (root / ".prototype" / "changes").mkdir(parents=True, exist_ok=True)
    lst = root / ".prototype" / "changes" / "2.json"

    # version 2 moves Orders into a new group, asked by nobody: refused, nothing kept
    data.write_text(menu_v1.replace('label: "Work"', 'label: "Sales"'))
    lst.write_text(json.dumps({"n": 2, "items": [{"id": "F-1.1", "source": "review", "what": "restructure the menu",
                                                  "screens": ["orders"], "action": "apply"}]}))
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "2", "--kind", "update")
    assert r.returncode == 1 and "REFUSED" in r.stdout and "menu groups ['Work'] -> ['Sales']" in r.stdout, r.stdout
    assert not (root / ".prototype" / "versions" / "2").exists()

    # the same move, named by a typed change marked frame: true, is kept, and says who asked
    lst.write_text(json.dumps({"n": 2, "items": [{"id": "C-1", "source": "change", "what": "Rename the Work group to Sales",
                                                  "screens": ["*"], "action": "apply", "frame": True}]}))
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "2", "--kind", "update")
    assert r.returncode == 0 and "as asked by C-1" in r.stdout, r.stdout

    # rollback: refused while approved, then version 2 is kept aside and the working prototype is version 1 again
    approvals = root / ".prototype" / "versions" / "approvals.json"
    approvals.write_text(json.dumps({"2": {"by": "B", "at": "now"}}))
    assert "REFUSED" in run(S / "changes.py", "rollback", "--root", root, "--v", "2").stdout
    approvals.write_text("{}")
    (root / ".prototype" / "manifest.json").write_text(json.dumps({"prototype": "p"}))
    (root / ".prototype" / "changes" / "2").mkdir()                           # what update 2's fixers left
    (root / ".prototype" / "changes" / "2" / "fix-ord.json").write_text('[{"id": "C-1", "status": "done"}]')
    (root / ".prototype" / "decisions").mkdir(exist_ok=True)
    (root / ".prototype" / "decisions" / "u2-ord.json").write_text("[]")
    r = run(S / "changes.py", "rollback", "--root", root, "--v", "2")
    assert r.returncode == 0 and "rolled back to version 1" in r.stdout, r.stdout
    assert not (root / ".prototype" / "changes" / "2").exists() and not (root / ".prototype" / "decisions" / "u2-ord.json").exists()
    assert not (root / ".prototype" / "versions" / "2").exists() and not lst.exists()
    aside = list((root / ".prototype" / "rolled-back").glob("2-*"))
    assert len(aside) == 1 and (aside[0] / "version" / "version.json").is_file() and (aside[0] / "changes-2.json").is_file()
    assert 'label: "Work"' in data.read_text()                                   # the working prototype is version 1
    assert "REFUSED" in run(S / "changes.py", "rollback", "--root", root, "--v", "1").stdout    # never the baseline


def test_adding_to_the_menu_is_free_but_reorganising_it_is_refused(tmp_path):
    """Bharath, 16 Dec: "Any addition to menu can happen - reorg should not happen". A new group, and an existing
    screen newly put in the menu, need no frame: true item; renaming the old group, or putting it after the new one,
    is refused."""
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    proto = root / "p"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "refresh-kit", "--out", proto).returncode == 0
    data = proto / "data.js"
    base = data.read_text()
    work = '{label: "Work", icon: "task", items: [{screen: "orders", label: "Orders"}]}'
    more = '{label: "More", icon: "task", items: [{screen: "extra", label: "Extra"}]}'
    menu = lambda groups: base.replace('window.ROLES = [{id: "clerk", name: "Clerk"}',            # noqa: E731
                                       'window.ROLES = [{id: "clerk", name: "Clerk", menu: [' + ", ".join(groups) + ']}')
    data.write_text(menu([work]))
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    assert run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "1", "--kind", "baseline").returncode == 0
    (root / ".prototype" / "changes").mkdir(parents=True, exist_ok=True)
    (root / ".prototype" / "changes" / "2.json").write_text(json.dumps({"n": 2, "items": [
        {"id": "R-1", "source": "requirement", "what": "Extra screen for the clerk", "screens": ["extra"], "action": "apply"}]}))

    # the old group first, then a new one: refused only if the old group moved
    data.write_text(menu([more, work]))
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "2", "--kind", "update")
    assert r.returncode == 0, r.stdout                     # order of OLD groups unchanged: Work is still the only old one
    shutil.rmtree(root / ".prototype" / "versions" / "2")

    data.write_text(menu([work.replace('"Work"', '"Sales"'), more]))
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "2", "--kind", "update")
    assert r.returncode == 1 and "REFUSED" in r.stdout and "'Work'" in r.stdout, r.stdout

    data.write_text(menu([work, more]))
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", "2", "--kind", "update")
    assert r.returncode == 0 and "REFUSED" not in r.stdout, r.stdout
