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

Two checks, chosen per screen by "check" (5c item 23, product owner decision RQ-017, 2026-11-28):
- "pixels" (the default): the comparison above, for a screen the prototype has.
- "tokens": for a screen with no mapped prototype screen (a staff screen behind the prototype's sign-in, a screen the
  requirements add). It is never compared with another prototype screen by pixels or by the area of a colour. The
  app's page is opened (signed in with "storageState" as a user allowed to see it; a named state file that does not
  exist fails the screen) and its computed styles are checked against the prototype's design tokens: the planning
  folder's `prototype/tokens.json`, or builder.json "designTokens" (a path) for all screens or for one. It passes
  when (1) every colour on the page (text, background, border, outline, shadow, SVG fill and stroke, gradients) is
  in the palette (the tokens' colour variables and every colour the tokens list), (2) every text size is in the type
  scale (the tokens' "sizes" and the sizes of h1, body, button, input, link, card) and every font is the tokens'
  font, (3) spacing matches: every rounded corner is one of the tokens' radii, and buttons and inputs have the
  tokens' button and input padding ("tokenRoles": {"primary": css, "input": css, "card": css} narrows or adds the
  elements each role covers), and (4) the page shows no error: no error page text, no sign-in form when signed in,
  no script error, no 401, 403 or 5xx answer while loading, not empty. A screen with no "prototype" must say
  "tokens". Area plays no part, so a decorative block of a prototype colour cannot make a screen pass; images are
  not looked inside.
"""
from __future__ import annotations

import json
import re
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


# ---- the tokens check (5c item 23) ---------------------------------------------------------------------------------

COLOUR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)")
COLOUR_TOL = 4          # per channel: computed styles are exact, this only absorbs rounding of #rrggbbaa values
SIZE_TOL = 0.25         # px
PAD_TOL = 0.5           # px
ROLES = {"primary": "button, input[type=submit], input[type=button]",
         "input": "input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=submit]):"
                  "not([type=button]):not([type=file]):not([type=range]):not([type=color]), select, textarea"}
ERROR_TEXT = re.compile(r"page not found|\bnot found\b|\bforbidden\b|access denied|not authori[sz]ed|unauthori[sz]ed|"
                        r"internal server error|something went wrong|unexpected application error|bad gateway|"
                        r"service unavailable|you do not have (?:permission|access)|"
                        r"\berror\s*:?\s*(?:401|403|404|500|502|503)\b|\b(?:401|403|404|500|502|503)\s*[-:|]?\s*error",
                        re.I)  # a bare number is not an error (a count, a postal code); one next to "error" is


def parse_colour(text: str):
    """(r, g, b, a) from "#039", "#0033990c", "rgb(0, 51, 153)" or "rgba(0, 51, 153, 0.05)"; None otherwise."""
    t = text.strip()
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            return None
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a
    m = re.match(r"rgba?\(([^)]*)\)", t)
    if not m:
        return None
    parts = [p for p in re.split(r"[\s,/]+", m.group(1).strip()) if p]
    try:
        r, g, b = (float(x) for x in parts[:3])
        a = float(parts[3].rstrip("%")) / (100 if parts[3].endswith("%") else 1) if len(parts) > 3 else 1.0
    except (ValueError, IndexError):
        return None
    return round(r), round(g), round(b), a


def _px(v) -> list:
    return [float(x) for x in re.findall(r"(-?\d+(?:\.\d+)?)px", str(v or ""))]


def load_tokens(profile: dict, s: dict) -> tuple:
    """(tokens, path). The screen's "designTokens", else builder.json's, else <planningRoot>/prototype/tokens.json."""
    rel = s.get("designTokens") or profile.get("designTokens") or "prototype/tokens.json"
    p = Path(rel).expanduser()
    if not p.is_absolute():
        p = Path(profile.get("planningRoot") or ".").expanduser() / p
    return json.loads(p.read_text()), p


def design_system(tok: dict) -> dict:
    """What the tokens allow: palette, type scale, fonts, radii, and the padding of each role."""
    roles = {k: v for k, v in tok.items() if isinstance(v, dict) and k != "vars"}
    texts = [str(v) for v in (tok.get("vars") or {}).values()]
    for k in ("colours", "backgrounds", "borders", "shadows"):
        texts += [str(e[0] if isinstance(e, list) else e) for e in tok.get(k) or []]
    for r in roles.values():
        texts += [str(r.get(k) or "") for k in ("color", "bg", "border", "shadow")]
    palette = set()
    for t in texts:
        for c in COLOUR_RE.findall(t):
            pc = parse_colour(c)
            if pc and pc[3] > 0:
                palette.add(pc[:3])
    sizes = {float(x) for e in tok.get("sizes") or [] for x in _px(e[0] if isinstance(e, list) else e)}
    sizes |= {x for r in roles.values() for x in _px(r.get("size"))}
    fonts = {str(e[0] if isinstance(e, list) else e) for e in tok.get("fonts") or []}
    fonts |= {r["font"] for r in roles.values() if r.get("font")}
    radii = {str(e[0] if isinstance(e, list) else e) for e in tok.get("radii") or []}
    radii |= {str(r["radius"]) for r in roles.values() if r.get("radius")}
    radii |= {str(v) for k, v in (tok.get("vars") or {}).items() if "radius" in k}
    pads = {k: str(r["pad"]) for k, r in roles.items() if r.get("pad")}
    return {"palette": palette, "sizes": sizes, "fonts": {_font(f) for f in fonts}, "radii": radii, "pads": pads}


def _font(f: str) -> str:
    return re.sub(r"[\s\"']", "", f).lower()


def _box(v: str) -> tuple:
    """A padding as (top, right, bottom, left) px, from 1 to 4 values."""
    n = _px(v) or [0.0]
    n = (n * 4)[:4] if len(n) == 1 else (n + n)[:4] if len(n) == 2 else (n + [n[1]])[:4] if len(n) == 3 else n[:4]
    return tuple(n)


def _in_palette(c, palette) -> bool:
    return any(all(abs(c[i] - p[i]) <= COLOUR_TOL for i in range(3)) for p in palette)


def _radius_ok(v: str, radii: set) -> bool:
    if v in ("", "0px"):
        return True
    allowed_px = {x for r in radii for x in _px(r)}
    for part in v.split():
        if part.endswith("%"):
            if part not in radii:
                return False
        elif part != "0px" and not any(abs(x - a) <= PAD_TOL for x in _px(part) for a in allowed_px):
            return False
    return True


# what the page shows, read in the browser from computed styles of visible elements outside the masks
PAGE_JS = """([masks, roles]) => {
  const masked = el => masks.some(m => { try { return el.closest(m); } catch (e) { return false; } });
  const seen = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0; };
  const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
    (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.') : '');
  const out = [];
  for (const el of document.querySelectorAll('body, body *')) {
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'META', 'LINK'].includes(el.tagName)) continue;
    if (masked(el) || !seen(el)) continue;
    const cs = getComputedStyle(el);
    const text = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) ||
      (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(el.tagName));
    const e = {el: name(el), text, color: cs.color, bg: cs.backgroundColor, bgImage: cs.backgroundImage,
      shadow: cs.boxShadow, size: cs.fontSize, font: cs.fontFamily, radius: cs.borderRadius, pad: cs.padding,
      fill: el instanceof SVGElement ? cs.fill : '', stroke: el instanceof SVGElement ? cs.stroke : '',
      borders: ['Top', 'Right', 'Bottom', 'Left'].filter(s => parseFloat(cs['border' + s + 'Width']) > 0 &&
        cs['border' + s + 'Style'] !== 'none').map(s => cs['border' + s + 'Color']),
      outline: parseFloat(cs.outlineWidth) > 0 && cs.outlineStyle !== 'none' ? cs.outlineColor : '',
      roles: Object.entries(roles).filter(([k, sel]) => { try { return el.matches(sel); } catch (x) { return false; } }).map(([k]) => k)};
    out.push(e);
  }
  return {elements: out, text: document.body ? document.body.innerText : '',
          password: !!document.querySelector('input[type=password]'), url: location.href};
}"""


def tokens_problems(page: dict, ds: dict, signed_in: bool) -> list:
    """The rules of the tokens check, on what PAGE_JS read. Each problem names the value and up to three elements."""
    found: dict = {}

    def bad(rule: str, value: str, el: str) -> None:
        found.setdefault((rule, value), []).append(el)

    for e in page["elements"]:
        used = []
        if e["text"]:
            used.append(e["color"])
        used += [e["bg"], e["outline"], e["fill"], e["stroke"]] + e["borders"]
        used += COLOUR_RE.findall(e["bgImage"] or "") + COLOUR_RE.findall(e["shadow"] or "")
        for c in used:
            pc = parse_colour(c) if c and c not in ("none", "transparent") else None
            if pc and pc[3] > 0 and not _in_palette(pc, ds["palette"]):
                bad("colour not in the palette", "#%02x%02x%02x" % pc[:3], e["el"])
        if e["text"]:
            sz = _px(e["size"])
            if sz and ds["sizes"] and not any(abs(sz[0] - a) <= SIZE_TOL for a in ds["sizes"]):
                bad("text size not in the type scale", e["size"], e["el"])
            if ds["fonts"] and _font(e["font"]) not in ds["fonts"]:
                bad("font not the design font", e["font"], e["el"])
        if ds["radii"] and not _radius_ok(e["radius"], ds["radii"]):
            bad("corner radius not in the tokens", e["radius"], e["el"])
        for role in e["roles"]:
            want = ds["pads"].get(role)
            if want and not all(abs(a - b) <= PAD_TOL for a, b in zip(_box(e["pad"]), _box(want))):
                bad(f"{role} padding is not the tokens' {want}", e["pad"], e["el"])
    out = [f"{rule}: {value} ({len(els)} elements, e.g. {', '.join(list(dict.fromkeys(els))[:3])})"
           for (rule, value), els in found.items()]
    text = (page.get("text") or "").strip()
    if not text and not page["elements"]:
        out.append("the page is empty (nothing visible)")
    m = ERROR_TEXT.search(text)
    if m:
        out.append(f"the page shows an error: {text[max(0, m.start() - 40):m.end() + 40].strip()!r}")
    if signed_in and page.get("password"):
        out.append("the page shows a sign-in form although the screen is opened signed in (the saved sign-in did not "
                   "work, or this user may not see the page)")
    return out


def tokens_screen(browser, s: dict, profile: dict, viewport, shot_path: Path) -> dict:
    """One screen of the tokens check; a screen that cannot be opened or read fails with the reason."""
    res = {"screen": s["name"], "check": "tokens", "ok": False}
    try:
        tok, tpath = load_tokens(profile, s)
        res["tokens"] = str(tpath)
        ds = design_system(tok)
        state = s.get("storageState")
        if state and not Path(state).is_file():
            res["problems"] = [f"storageState {state} does not exist (the screen must be opened signed in as a user "
                               "allowed to see it)"]
            return res
        vp = s.get("viewport") or viewport
        ctx = browser.new_context(viewport={"width": vp[0], "height": vp[1]}, storage_state=state or None)
        page = ctx.new_page()
        errors, answers = [], []
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        page.on("response", lambda r: answers.append(f"{r.status} {r.url[:120]}")
                if r.status in (401, 403) or r.status >= 500 else None)
        first = page.goto(s["app"], wait_until="networkidle", timeout=60000)
        for st in s.get("appSteps") or []:
            step(page, st)
        page.wait_for_timeout(int(s.get("waitMs", 500)))
        roles = {**ROLES, **(profile.get("tokenRoles") or {}), **(s.get("tokenRoles") or {})}
        read = page.evaluate(PAGE_JS, [s.get("mask") or [], roles])
        page.screenshot(path=str(shot_path), full_page=False)
        ctx.close()
        probs = tokens_problems(read, ds, bool(state))
        if first is not None and first.status >= 400:
            probs.append(f"the page answered {first.status}")
        probs += [f"script error on the page: {e}" for e in errors[:3]]
        probs += [f"answer while loading: {a}" for a in answers[:3]]
        res.update(ok=not probs, problems=probs, elements=len(read["elements"]), images=[str(shot_path)])
    except Exception as e:  # noqa: BLE001 - a screen that cannot be opened fails, with the reason
        res["problems"] = [f"could not be checked: {str(e)[:300]}"]
    return res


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
            kind = s.get("check") or ("pixels" if s.get("prototype") else "tokens?")
            if kind == "tokens":
                r = tokens_screen(browser, s, profile, viewport, aa)
                ok = r["ok"]
                results.append(r)
                failed += 0 if ok else 1
                print(f"{'PASS' if ok else 'FAIL'}  {s['name']:30s} tokens" + ("" if ok else ": " + "; ".join(r["problems"][:4])))
                continue
            if kind != "pixels":
                why = ("has no \"prototype\" and does not say \"check\": \"tokens\"" if kind == "tokens?" else
                       f"has \"check\": {kind!r} (\"pixels\" or \"tokens\")")
                results.append({"screen": s["name"], "check": kind, "ok": False, "error": f"builder.json screen {why}"})
                failed += 1
                print(f"FAIL  {s['name']:30s} {results[-1]['error']}")
                continue
            try:
                vp = s.get("viewport") or viewport          # a screen may have its own size (phone and desktop)
                shot(browser, s["prototype"], pa, vp, s.get("mask"), s.get("waitMs", 500), s.get("prototypeState"),
                     s.get("prototypeSteps"))
                shot(browser, s["app"], aa, vp, s.get("mask"), s.get("waitMs", 500), s.get("storageState"),
                     s.get("appSteps"))
                share = compare(pa, aa, da)
                gone = missing_colours(pa, aa)
                ok = share <= float(s.get("maxDiff", 0.10)) and not gone
                results.append({"screen": s["name"], "check": "pixels", "ok": ok, "diff": round(share, 4), "missing_colours": gone,
                                "images": [str(pa), str(aa), str(da)]})
            except Exception as e:  # noqa: BLE001 — a screen that cannot be opened fails, with the reason
                ok = False
                results.append({"screen": s["name"], "check": "pixels", "ok": False, "error": str(e)[:300]})
            failed += 0 if ok else 1
            r = results[-1]
            print(f"{'PASS' if ok else 'FAIL'}  {s['name']:30s} " + (f"diff {r['diff']:.1%}" + (f", colours missing {[c['colour'] for c in r['missing_colours']]}"
                                               if r.get("missing_colours") else "") if "diff" in r else r.get("error", "")))
        browser.close()
    (out_dir / f"r{rnd}-results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if not failed and screens else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
