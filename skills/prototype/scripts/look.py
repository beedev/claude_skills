"""What a person sees on every screen of a prototype, per role and device: the visible text, and pictures of chosen
screens. Read-only: the folder is served, never changed. Used by `changes.py verify` and `changes.py compare` (Elixa
docs/elixa/PROTOTYPE-REVIEW-COMMENTS-DESIGN-2026-12-20.md); first written for the LMS trial of 20 Dec 2026.

A page is one screen as one role on one device. 'hidden' is how many pixels the widest box that scrolls sideways
hides (a table wider than its frame): a column pushed out of sight shows there, though no text changed. Screens whose address needs a record id (/reviews/:id) are not
opened: their text is not here, so a check about them is for a person.
"""
from pathlib import Path

from common import serve, set_role

WIDTH = {"phone": 390, "tablet": 820, "desktop": 1360}

GRAB = """() => {
  const main = document.querySelector('main') || document.body;
  const menu = document.querySelector('nav, aside, .side, .menu');
  const h1 = document.querySelector('main h1');
  return { main: main.innerText, menu: menu ? menu.innerText : '', h1: h1 ? h1.innerText : '',
           sideways: document.documentElement.scrollWidth > window.innerWidth + 2,
           hidden: Math.max(0, ...[...main.querySelectorAll('*')].filter(el => {
             const o = getComputedStyle(el).overflowX; return (o === 'auto' || o === 'scroll') && el.clientWidth > 0;
           }).map(el => el.scrollWidth - el.clientWidth)) };
}"""


def _open(page, base: str):
    page.goto(base)
    page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=15000)
    roles = page.evaluate("() => (window.ROLES || []).map(r => ({id: r.id, devices: r.devices || [r.device || 'desktop']}))")
    screens = page.evaluate("() => P.screens.filter(s => !s.kit).map(s => ({id: s.id, title: s.title, "
                            "route: s.route || '', roles: s.roles || []}))")
    return roles, screens


def _as(page, base: str, role: str, device: str) -> None:
    page.set_viewport_size({"width": WIDTH.get(device, 1360), "height": 900})
    set_role(page, base, role)
    page.evaluate("(d) => { try { P.setDevice && P.setDevice(d) } catch (e) {} }", device)


def text(folder: Path) -> dict:
    """{'role|device|screen': {title, main, menu, h1, sideways} or {title, error}} for every page that opens
    without a record id."""
    from playwright.sync_api import sync_playwright
    base, srv = serve(folder)
    out = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            roles, screens = _open(page, base)
            for r in roles:
                for dev in r["devices"]:
                    _as(page, base, r["id"], dev)
                    for s in screens:
                        if ":" in s["route"] or (s["roles"] and r["id"] not in s["roles"]):
                            continue
                        try:
                            page.goto(base + "#" + s["route"])
                            page.wait_for_timeout(250)
                            out[f"{r['id']}|{dev}|{s['id']}"] = {"title": s["title"], **page.evaluate(GRAB)}
                        except Exception as e:  # noqa: BLE001 - a page that fails is recorded, never skipped
                            out[f"{r['id']}|{dev}|{s['id']}"] = {"title": s["title"], "error": str(e)[:200]}
            browser.close()
    finally:
        srv.shutdown()
    return out


def pictures(folder: Path, pages: list, out: Path, tag: str) -> list:
    """A full-page picture of each 'role|device|screen' into out/<screen>.<role>.<device>.<tag>.png; the names written."""
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True, exist_ok=True)
    base, srv = serve(folder)
    done = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            _, screens = _open(page, base)
            route = {s["id"]: s["route"] for s in screens}
            for k in pages:
                role, dev, sid = k.split("|")
                if sid not in route:
                    continue
                _as(page, base, role, dev)
                page.goto(base + "#" + route[sid])
                page.wait_for_timeout(500)
                name = f"{sid}.{role}.{dev}.{tag}.png"
                page.screenshot(path=str(out / name), full_page=True)
                done.append(name)
            browser.close()
    finally:
        srv.shutdown()
    return done
