#!/usr/bin/env python3
"""The prototype check: each screen of the app beside its prototype screen, compared by script, never by eye.

Why (Elixa tasks/todo.md 5a item 13; lessons 2026-11-20): v3's admin web ignored the prototype and the design system;
the only guard was a manual item the Product Owner agent marked "assumed". This check can fail.

    python3 screen_check.py S-n N        (sprint_test.py runs it; N is the round)

Reads "screens" in `.elixa/builder.json`: [{"name", "prototype": URL, "app": URL, "maxDiff": 0.10, "mask": [css
selectors hidden on both before the shot, e.g. dates or ids], "waitMs": 500, "storageState": path to a signed-in
browser state for the app, "viewport": [w, h] for this screen only, "prototypeSteps" / "appSteps": actions that
reach a screen inside a flow, e.g. [{"fill": "input", "value": "committee-demo"}, {"clickText": "Open lead form"}]
(fill, click by selector, clickText, wait), "prototypeState": a saved signed-in state for the prototype}] and
optional "viewport": [1440, 900] for every screen without its own. For each screen: a shot of the prototype and of the
app at the same size, a pixel comparison (a pixel differs when a colour channel differs by more than 24), the share of
differing pixels, the prototype's main colours that the app lacks, and three images (prototype, app, diff) in `.elixa/sprints/<S-n>/screens/` for a person to see.
A screen passes when its share is at most maxDiff and no main colour of the prototype is missing. A screen that cannot be opened fails. Exit 0 all pass, 1 not.
Limit, said plainly: pixels catch layout, colour, logo, spacing and missing parts; they do not judge wording, so
different sample data must be masked or seeded the same.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

TOLERANCE = 24


def step(page, s: dict) -> None:
    """One action to reach a screen inside a flow (2026-11-27: a wizard's later steps have no URL of their own).
    {"fill": selector, "value": text} | {"click": selector} | {"clickText": text} | {"wait": ms}."""
    if "fill" in s:
        page.locator(s["fill"]).first.fill(str(s.get("value", "")))
    elif "click" in s:
        page.locator(s["click"]).first.click()
    elif "clickText" in s:
        page.get_by_text(s["clickText"]).first.click()
    if "wait" in s or "fill" not in s:
        page.wait_for_timeout(int(s.get("wait", 600)))


def shot(browser, url: str, path: Path, viewport, mask, wait_ms: int, state=None, steps=None) -> None:
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]},
                              storage_state=state if state and Path(state).is_file() else None)
    page = ctx.new_page()
    page.goto(url, wait_until="networkidle", timeout=60000)
    for s in steps or []:
        step(page, s)
    for sel in mask or []:
        page.add_style_tag(content=f"{sel} {{ visibility: hidden !important; }}")
    page.wait_for_timeout(wait_ms)
    page.screenshot(path=str(path), full_page=False)
    ctx.close()


def compare(a: Path, b: Path, diff: Path) -> float:
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if ia.size != ib.size:
        ib = ib.resize(ia.size)
    d = ImageChops.difference(ia, ib)
    mask = d.point(lambda v: 255 if v > TOLERANCE else 0).convert("L")
    bad = sum(1 for v in mask.getdata() if v)
    Image.composite(Image.new("RGB", ia.size, (255, 0, 80)), ia.point(lambda v: v // 3), mask).save(diff)
    return bad / (ia.size[0] * ia.size[1])


def palette(img: Image.Image) -> dict:
    """The image's main colours: {(r, g, b) rounded to steps of 16: share of pixels}."""
    small = img.convert("RGB").resize((max(1, img.width // 4), max(1, img.height // 4)))
    counts: dict = {}
    for px in small.getdata():
        k = tuple(v // 16 * 16 for v in px)
        counts[k] = counts.get(k, 0) + 1
    n = small.width * small.height
    return {k: c / n for k, c in counts.items()}


def missing_colours(a: Path, b: Path, min_share: float = 0.005) -> list:
    """Colours that cover at least min_share of the prototype but less than a third of that in the app (within one
    rounding step): a changed brand colour, a missing logo or button colour. Pixel share alone misses these when the
    area is small (a test with the header bar recoloured differed in only 6 percent of pixels)."""
    pa, pb = palette(Image.open(a)), palette(Image.open(b))
    out = []
    for col, share in sorted(pa.items(), key=lambda x: -x[1]):
        if share < min_share:
            continue
        near = sum(v for k, v in pb.items() if all(abs(k[i] - col[i]) <= 16 for i in range(3)))
        if near < share / 3:
            out.append({"colour": "#%02x%02x%02x" % col, "prototype": round(share, 4), "app": round(near, 4)})
    return out


def main(argv: list) -> int:
    sprint, rnd = argv[0], argv[1] if len(argv) > 1 else "x"
    profile = json.loads((Path.cwd() / ".elixa" / "builder.json").read_text())
    screens = profile.get("screens") or []
    viewport = profile.get("viewport") or [1440, 900]
    out_dir = Path.cwd() / ".elixa" / "sprints" / sprint / "screens"
    out_dir.mkdir(parents=True, exist_ok=True)
    results, failed = [], 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for s in screens:
            name = s["name"].replace("/", "-")
            pa, aa, da = (out_dir / f"r{rnd}-{name}-{k}.png" for k in ("prototype", "app", "diff"))
            try:
                vp = s.get("viewport") or viewport          # a screen may have its own size (phone and desktop)
                shot(browser, s["prototype"], pa, vp, s.get("mask"), s.get("waitMs", 500), s.get("prototypeState"),
                     s.get("prototypeSteps"))
                shot(browser, s["app"], aa, vp, s.get("mask"), s.get("waitMs", 500), s.get("storageState"),
                     s.get("appSteps"))
                share = compare(pa, aa, da)
                gone = missing_colours(pa, aa)
                ok = share <= float(s.get("maxDiff", 0.10)) and not gone
                results.append({"screen": s["name"], "ok": ok, "diff": round(share, 4), "missing_colours": gone,
                                "images": [str(pa), str(aa), str(da)]})
            except Exception as e:  # noqa: BLE001 — a screen that cannot be opened fails, with the reason
                ok = False
                results.append({"screen": s["name"], "ok": False, "error": str(e)[:300]})
            failed += 0 if ok else 1
            r = results[-1]
            print(f"{'PASS' if ok else 'FAIL'}  {s['name']:30s} " + (f"diff {r['diff']:.1%}" + (f", colours missing {[c['colour'] for c in r['missing_colours']]}"
                                               if r.get("missing_colours") else "") if "diff" in r else r.get("error", "")))
        browser.close()
    (out_dir / f"r{rnd}-results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if not failed and screens else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
