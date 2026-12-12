"""Smoke test, per role: open every screen the role can reach, click every control, submit every form.

    python3 crawl.py <prototype folder> [--role <id> ...] [--routes <prefix> ...] [--max-pages 1500]

--routes limits the crawl to addresses starting with one of the prefixes (a builder crawls its own screens only:
`--routes /reviews --routes /goals`); it starts from those screens and follows only their links. A whole-prototype
crawl of 70 screens and 7 roles takes a long time: never run it to check one group. While it runs it writes
results/crawl-<role>.progress.json every 25 pages, so a long crawl is never mistaken for a stuck session.

Writes <prototype folder>/results/crawl-<role>.json and prints one line per role. It shows that links resolve,
controls do something and nothing crashes. It does not prove a business rule (that is assertions.py).
On one page, at most 3 controls with the same action are clicked (a tick box per row is one handler), and a page
gets 60 seconds; one that needs longer is reported as too big to check, never left to hang.
Each screen is visited for at most --per-screen records (default 3): a crawl proves every kind of screen works, and
the 40th course's page proves nothing the first three did not. The pages left out are counted in "skippedSame".
A control is DEAD when clicking it runs nothing: no handler (the kit marks it), a plain button with no action, or a
click that neither ran an action nor changed the address. A page is NOT FOUND when a link leads nowhere.
Exit 1 when any role has a dead control, a not-found page or a script error.
"""
import argparse
import datetime
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import folder_sha, roles as all_roles, serve, set_role, write_json  # noqa: E402

CONTROLS = """() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
  const inModal = (e) => !!e.closest('#modal');
  const bar = (e) => !!e.closest('header.bar, .proto-bar');
  const out = [];
  document.querySelectorAll('[data-act]').forEach((e, i) => { if (vis(e) && !bar(e) && !inModal(e)) out.push({kind: 'act', key: e.getAttribute('data-act'), i,
      text: (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 60)}); });
  const plain = [...document.querySelectorAll('main button, main [role=button]')].filter(e => vis(e) && !e.hasAttribute('data-act')
      && !(e.closest('form[data-form]') && (e.type === 'submit' || !e.type)) && !e.closest('[data-act]'))
      .map(e => (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 60));
  const forms = [...document.querySelectorAll('main form[data-form]')].filter(vis).map((f, i) => ({i, key: f.getAttribute('data-form')}));
  const changes = [...document.querySelectorAll('main [data-change]')].filter(vis).map((e, i) => ({i, key: e.getAttribute('data-change')}));
  const links = [...document.querySelectorAll('main a[href^="#"], nav a[href^="#"]')].map(a => a.getAttribute('href'));
  const screen = document.querySelector('main section[data-screen]');
  return {out, plain, forms, changes, links, screen: screen ? screen.getAttribute('data-screen') : '', denied: !!document.querySelector('main .state.denied')};
}"""

FILL = """(i) => { const f = [...document.querySelectorAll('main form[data-form]')][i]; if (!f) return false;
  f.querySelectorAll('input, select, textarea').forEach(e => {
    if (e.type === 'hidden' || e.disabled || e.readOnly) return;
    if (e.tagName === 'SELECT') { if (e.options.length > 1) e.selectedIndex = 1; return; }
    if (e.type === 'checkbox' || e.type === 'radio') { e.checked = true; return; }
    if (e.value) return;
    e.value = e.type === 'number' ? '3' : e.type === 'date' ? '2026-12-12' : e.type === 'email' ? 'sample@example.com'
      : e.type === 'time' ? '09:30' : e.type === 'file' ? '' : 'Sample text';
  });
  const b = f.querySelector('button[type=submit], button:not([type]), input[type=submit]');
  if (b) b.click(); else f.requestSubmit(); return true; }"""


def visit(page, hash_):
    page.evaluate("(h) => { if (location.hash === h) P.rerender(); else location.hash = h; }", hash_)
    page.wait_for_timeout(40)


WIDTH = {"phone": 390, "tablet": 820, "desktop": 1360}

SCREEN_OF = """(h) => { const p = h.slice(1).split('?')[0]; const s = P.screens.find(s => s.rx.test(p));
  return s ? s.id + (h.includes('state=') ? ':state' : '') : 'none:' + p; }"""


def crawl_role(page, base, role, max_pages, routes=None, progress=None, per_screen=3, page_seconds=60):
    errors = []
    page.on("pageerror", lambda e: errors.append({"page": page.evaluate("location.hash"), "message": str(e)[:300]}))
    set_role(page, base, role)
    # crawl as the persona uses it: in its own device (phone people get the bottom tabs, not the side menu)
    device = page.evaluate("P.role().device || 'desktop'")
    page.set_viewport_size({"width": WIDTH.get(device, 1360), "height": 900})
    page.evaluate("P.rerender()")
    home = page.evaluate("P.home()")
    prefixes = ["#" + r if not r.startswith("#") else r for r in (routes or [])]
    inside = (lambda h: any(h.startswith(p) for p in prefixes)) if prefixes else (lambda h: True)
    starts = [home] if not prefixes else [s for s in page.evaluate(
        "() => P.screens.filter(s => P.can(s.roles) && !s.route.includes(':')).map(s => '#' + s.route)") if inside(s)]
    queue, seen, after_action = deque(starts), set(starts), set()
    per, skipped, same_skipped = {}, [0], [0]
    pages = clicks = submits = 0
    dead, not_found, denied = [], [], []

    def enqueue(h, from_action=False):
        h = h.split("&state=")[0]
        if not inside(h):
            return
        if h not in seen and len(seen) < max_pages:
            sid = page.evaluate(SCREEN_OF, h)
            if per.get(sid, 0) >= per_screen:
                skipped[0] += 1
                seen.add(h)
                return
            per[sid] = per.get(sid, 0) + 1
            seen.add(h)
            queue.append(h)
            if from_action:
                after_action.add(h)

    while queue:
        h = queue.popleft()
        visit(page, h)
        info = page.evaluate(CONTROLS)
        pages += 1
        if progress:   # every page: a long crawl is never mistaken for a stuck session
            write_json(progress, {"role": role, "pages": pages, "clicks": clicks, "dead": len(dead), "queue": len(queue)})
        started, per_key, too_big = time.monotonic(), {}, None
        if info["screen"] == "Not found":
            not_found.append(h)
            continue
        if info["denied"]:
            denied.append(h)
        for link in info["links"]:
            enqueue(link)
        for text in info["plain"]:
            dead.append({"page": h, "control": text or "(button with no words)", "why": "a button with no action"})
        for c in info["out"]:
            # the same action on one page (a tick box per learner row) is one handler: three clicks prove it
            per_key[c["key"]] = per_key.get(c["key"], 0) + 1
            if per_key[c["key"]] > 3:
                same_skipped[0] += 1
                continue
            if time.monotonic() - started > page_seconds:
                too_big = len(info["out"])
                break
            visit(page, h)
            before = page.evaluate("[P.acted, location.hash]")
            loc = page.locator("[data-act]").nth(c["i"])
            try:
                loc.click(timeout=500)
            except Exception:
                continue
            clicks += 1
            page.wait_for_timeout(30)
            after = page.evaluate("[P.acted, location.hash, !!document.querySelector('[data-dead]'), !document.getElementById('modal').hidden]")
            if after[2] or (after[0] == before[0] and after[1] == before[1]):
                dead.append({"page": h, "control": c["text"] or c["key"], "why": "no handler" if after[2] else "nothing happened"})
            elif after[1] != before[1]:
                enqueue(after[1], True)
            if after[3]:  # a dialog opened: its controls count too
                n = page.locator("#modal [data-act]:not([data-act=__close])").count()
                for j in range(min(n, 12)):
                    if j:
                        visit(page, h)
                        try:
                            page.locator("[data-act]").nth(c["i"]).click(timeout=500)
                        except Exception:
                            break
                    b0 = page.evaluate("P.acted")
                    try:
                        page.locator("#modal [data-act]:not([data-act=__close])").nth(j).click(timeout=500)
                    except Exception:
                        continue
                    clicks += 1
                    page.wait_for_timeout(30)
                    if page.evaluate("P.acted") == b0 or page.evaluate("!!document.querySelector('[data-dead]')"):
                        dead.append({"page": h, "control": "dialog: " + page.evaluate("(j) => (document.querySelectorAll('#modal [data-act]:not([data-act=__close])')[j]||{}).innerText||''", j)[:60], "why": "nothing happened"})
                page.evaluate("P.close()")
        if too_big is not None:
            dead.append({"page": h, "control": f"(the page: {too_big} controls)", "why": f"too big to check in {page_seconds} seconds; split it or page the list"})
            continue
        for f in info["forms"]:
            visit(page, h)
            b0 = page.evaluate("[P.acted, location.hash]")
            if page.evaluate(FILL, f["i"]):
                submits += 1
                page.wait_for_timeout(40)
                a = page.evaluate("[P.acted, location.hash, !!document.querySelector('[data-dead]')]")
                if a[2] or a[0] == b0[0]:
                    dead.append({"page": h, "control": "form " + f["key"], "why": "submitting ran nothing"})
                elif a[1] != b0[1]:
                    enqueue(a[1], True)
        for ch in info["changes"]:
            visit(page, h)
            b0 = page.evaluate("P.acted")
            page.evaluate("""(i) => { const e = [...document.querySelectorAll('main [data-change]')][i]; if (!e) return;
                if (e.tagName === 'SELECT' && e.options.length > 1) e.selectedIndex = (e.selectedIndex + 1) % e.options.length;
                else if (e.type === 'checkbox') e.checked = !e.checked; else e.value = 'Sample';
                e.dispatchEvent(new Event('change', {bubbles: true})); }""", ch["i"])
            clicks += 1
            if page.evaluate("P.acted") == b0:
                dead.append({"page": h, "control": "field " + ch["key"], "why": "changing it ran nothing"})
    return {"device": device, "pages": pages, "screens": len(per), "skippedSame": skipped[0], "sameActionSkipped": same_skipped[0], "pagesFoundOnlyAfterActions": len(after_action), "clicks": clicks, "formSubmits": submits,
            "notFound": not_found, "dead": dead, "errors": errors, "denied": denied}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--role", action="append")
    ap.add_argument("--routes", action="append")
    ap.add_argument("--max-pages", type=int, default=1500)
    ap.add_argument("--per-screen", type=int, default=3)
    a = ap.parse_args()
    folder = Path(a.folder).resolve()
    from playwright.sync_api import sync_playwright
    base, srv = serve(folder)
    sha = folder_sha(folder)
    bad = False
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1360, "height": 900})
        page.goto(base)
        page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=10000)
        for role in a.role or all_roles(page):
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            r = crawl_role(page, base, role, a.max_pages, a.routes, folder / "results" / f"crawl-{role}.progress.json", a.per_screen)
            out = {"kind": "smoke test (links resolve, controls act, no crash); not a business-rule test", "role": role,
                   "date": datetime.datetime.now().isoformat(timespec="seconds"), "sha256": sha,
                   "browser": f"Chromium (Playwright), the persona's device ({r['device']})", **r}
            name = f"crawl-{role}.json" if not a.routes else f"crawl-{role}-part.json"   # a part never replaces the whole
            write_json(folder / "results" / name, out)
            (folder / "results" / f"crawl-{role}.progress.json").unlink(missing_ok=True)
            per = len(r["dead"]) / max(r["pages"], 1)
            print(f"{role}: {r['pages']} pages of {r['screens']} screens ({r['skippedSame']} more records of the same screens "
                  f"left out; {r['pagesFoundOnlyAfterActions']} found after actions), {r['clicks']} clicks, "
                  f"{r['formSubmits']} forms, {len(r['notFound'])} not found, {len(r['dead'])} dead ({per:.2f} a page), "
                  f"{len(r['errors'])} script errors")
            bad = bad or bool(r["dead"] or r["notFound"] or r["errors"])
        browser.close()
    srv.shutdown()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
