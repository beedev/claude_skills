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
- "layout" (Bharath, 14 Dec 2026: "final design should match the prototype"; CRM rerun 6 stacked every filter full
  width, gave every menu item the same icon and showed raw grant codes, and passed, because only one of 27 screens
  was mapped and only by its tokens): the default for a screen the prototype has. The entry names the prototype's
  own screen ("prototypeScreen": its id in P.screens, "prototypeRole": the persona, "prototypeRoute": the address
  with real ids), and the script serves the planning folder's prototype itself (builder.json "prototypeFolder", else
  <planningRoot>/prototype-generated or prototype/). Both pages are opened at the persona's device size and read as
  a layout skeleton, which sample data cannot move: fields side by side or stacked, a table, a search box, tabs,
  the prototype's heading, the menu's icons and its one-line descriptions, and words, not codes (an UPPER_CASE or
  ALL-CAPS code the prototype never shows). Then the tokens rules run on the app page. Every difference is named.
  `screen_map.py` fails sprint zero when a prototype screen has no entry.
Fresh sign-in (CRM rerun 6: the saved state expired, so the "signed-in" screens were the sign-in page): builder.json
"signIn": [{"state": path, "url": sign-in page, "steps": [screen_check steps]}] runs before the screens and saves
each state anew. It fails when, after the steps, the last control clicked is still on screen (signing in left the
person on the sign-in page). `--only <name>` checks one screen (a helper checks the screen its story builds).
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
    {"fill": selector, "value": text} | {"click": selector} | {"clickText": text} | {"upload": selector, "file": path}
    | {"wait": ms}. (upload, 2026-11-28: puts a file into a file input, for a screen reached only after a file is chosen.)"""
    if "upload" in s:
        page.locator(s["upload"]).first.set_input_files(str(s["file"]))
    elif "fill" in s:
        page.locator(s["fill"]).first.fill(str(s.get("value", "")))
    elif "click" in s:
        page.locator(s["click"]).first.click()
    elif "clickText" in s:
        page.get_by_text(s["clickText"]).first.click()
    if "wait" in s or "fill" not in s:
        page.wait_for_timeout(int(s.get("wait", 600 if "upload" not in s else 1500)))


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
    m = ERROR_TEXT.search(page.inner_text("body") or "")
    found = m.group(0) if m else None       # an error box fails a screen whatever its colours (RQ-059)
    ctx.close()
    return found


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
                        r"internal server error|bad request|something went wrong|unexpected application error|bad gateway|"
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
    return [float(x) for x in re.findall(r"(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)px", str(v or ""))]   # 3.35544e+07px


def load_tokens(profile: dict, s: dict) -> tuple:
    """(tokens, path). The screen's "designTokens", else builder.json's, else <planningRoot>/prototype/tokens.json."""
    rel = s.get("designTokens") or profile.get("designTokens") or "prototype/tokens.json"
    p = Path(rel).expanduser()
    if not p.is_absolute():
        here = Path.cwd() / p          # a tokens file the foundation wrote into the code folder (rerun 6)
        p = here if here.is_file() else Path(profile.get("planningRoot") or ".").expanduser() / p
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
    """The font asked for first: the fallbacks after it differ between a kit and a page and decide nothing."""
    return re.sub(r"[\s\"']", "", f.split(",")[0]).lower()


def _box(v: str) -> tuple:
    """A padding as (top, right, bottom, left) px, from 1 to 4 values."""
    n = _px(v) or [0.0]
    n = (n * 4)[:4] if len(n) == 1 else (n + n)[:4] if len(n) == 2 else (n + [n[1]])[:4] if len(n) == 3 else n[:4]
    return tuple(n)


def _in_palette(c, palette) -> bool:
    return any(all(abs(c[i] - p[i]) <= COLOUR_TOL for i in range(3)) for p in palette)


PILL = 500.0     # px: any corner this round is a pill; Chrome reports Tailwind's rounded-full as 3.35544e+07px


def _radius_ok(v: str, radii: set) -> bool:
    if v in ("", "0px"):
        return True
    allowed_px = {min(x, PILL) for r in radii for x in _px(r)}
    v = " ".join(f"{PILL:g}px" if part.endswith("px") and _px(part) and _px(part)[0] >= PILL else part
                 for part in v.split())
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


def page_values(page: dict) -> dict:
    """What a page itself uses, read by PAGE_JS: in the layout check, anything the prototype screen uses is allowed."""
    pal, sizes, fonts, radii = set(), set(), set(), set()
    for e in page["elements"]:
        for c in [e["color"], e["bg"], e["outline"], e["fill"], e["stroke"]] + e["borders"] + \
                COLOUR_RE.findall(e["bgImage"] or "") + COLOUR_RE.findall(e["shadow"] or ""):
            pc = parse_colour(c) if c and c not in ("none", "transparent") else None
            if pc:
                pal.add(pc[:3])
        sizes |= set(_px(e["size"]))
        fonts.add(_font(e["font"]))
        radii |= {r for r in str(e["radius"] or "").split() if r}
    return {"palette": pal, "sizes": sizes, "fonts": fonts, "radii": radii}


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


def tokens_screen(browser, s: dict, profile: dict, viewport, shot_path: Path, keep_text: bool = False,
                  allow: dict = None) -> dict:
    """One screen of the tokens check; a screen that cannot be opened or read fails with the reason."""
    res = {"screen": s["name"], "check": "tokens", "ok": False}
    try:
        try:
            tok, tpath = load_tokens(profile, s)
            res["tokens"] = str(tpath)
            ds = design_system(tok)
        except (OSError, ValueError):
            if allow is None:
                raise
            ds = {"palette": set(), "sizes": set(), "fonts": set(), "radii": set(), "pads": {}}
            res["tokens"] = "the prototype screen's own values"
        if allow:
            for k in ("palette", "sizes", "fonts", "radii"):
                ds[k] = set(ds[k]) | set(allow[k])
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
        first = page.goto(s["app"], wait_until="load", timeout=60000)   # an app that polls never goes idle
        page.wait_for_timeout(1500)
        for st in s.get("appSteps") or []:
            step(page, st)
        page.wait_for_timeout(int(s.get("waitMs", 500)))
        roles = {**ROLES, **(profile.get("tokenRoles") or {}), **(s.get("tokenRoles") or {})}
        read = page.evaluate(PAGE_JS, [s.get("mask") or [], roles])
        if keep_text:
            res["skeleton"] = page.evaluate(SKELETON_JS)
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


# ---- the layout check (14 Dec 2026) -------------------------------------------------------------------------------

DEVICES = {"phone": [390, 844], "tablet": [820, 1180], "desktop": [1440, 900]}
CODE_RE = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b|\b[A-Z]{5,}\b")

# what a page is made of, read in the browser; the prototype's own bar (.proto-bar) is not part of the design
SKELETON_JS = r"""() => {
  const skip = e => !!e.closest('.proto-bar');
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !skip(e); };
  const main = document.querySelector('main') || document.body;
  const ctrls = [...main.querySelectorAll('input, select, textarea, [role=combobox]')].filter(e => vis(e) &&
    !['hidden', 'checkbox', 'radio', 'submit', 'button', 'file', 'reset', 'image', 'range', 'color'].includes(e.type));
  const rows = {};
  ctrls.forEach(e => { const k = Math.round((e.getBoundingClientRect().top + window.scrollY) / 12); rows[k] = (rows[k] || 0) + 1; });
  const has = sel => [...main.querySelectorAll(sel)].some(vis);
  // the menu: the largest column (same left edge) of three or more links or buttons outside main
  // (in nav or aside first; else outside main; else at the left edge of the page, as a sidebar inside main is)
  const all = [...document.querySelectorAll('a, button, [role=menuitem], [role=link]')]
    .filter(e => vis(e) && !e.closest('header') && !e.closest('table') && (e.innerText || '').trim());
  const column = list => { const cols = {};
    list.forEach(e => { const k = Math.round(e.getBoundingClientRect().left / 8); (cols[k] = cols[k] || []).push(e); });
    return Object.values(cols).filter(c => c.length >= 3).sort((a, b) => b.length - a.length)[0] || []; };
  let menu = column(all.filter(e => e.closest('nav, aside, [role=navigation]')));
  if (!menu.length) menu = column(all.filter(e => !main.contains(e)));
  if (!menu.length) menu = column(all.filter(e => e.getBoundingClientRect().left < window.innerWidth * 0.15));
  const icon = e => { const s = e.querySelector('svg, img, [class*=icon]'); if (!s) return '';
    return s.tagName === 'IMG' ? s.getAttribute('src') || '' :
      [...s.querySelectorAll('path, use, circle, rect, line, polyline')].map(x => x.getAttribute('d') || x.getAttribute('href')
        || x.getAttribute('xlink:href') || x.outerHTML.slice(0, 80)).join('|') || (s.className && s.className.baseVal !== undefined ? s.className.baseVal : String(s.className)); };
  const icons = menu.map(icon);
  // the words as written (innerText applies text-transform: a kit badge "Pending" would read PENDING)
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {acceptNode: n => {
    const e = n.parentElement; if (!e || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE'].includes(e.tagName) || skip(e)) return 2;
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' ? 1 : 2; }});
  const parts = []; for (let n = tw.nextNode(); n; n = tw.nextNode()) parts.push(n.nodeValue);
  const text = parts.join(' ');
  const heads = [...document.querySelectorAll('h1, h2')].filter(vis).length;
  const record = !!(window.P && P.screens && (() => { const h = (location.hash || '').slice(1).split('?')[0];
    const sc = P.screens.find(x => x.rx && x.rx.test(h)); return sc && sc.keys && sc.keys.length; })());
  return { controls: ctrls.length, maxPerRow: Math.max(0, ...Object.values(rows)),
    table: has('table, [role=table], [role=grid]'), search: has('input[type=search], [role=search], input[placeholder*="earch" i]'),
    tabs: has('[role=tablist]'),
    h1: [...document.querySelectorAll('h1')].filter(vis).map(h => h.innerText.trim()).filter(Boolean)[0] || '',
    menu: menu.length, menuIcons: icons.filter(Boolean).length, menuIconsDistinct: new Set(icons.filter(Boolean)).size,
    menuDescribed: menu.filter(e => (e.innerText || '').trim().split(/\n+/).filter(x => x.trim()).length >= 2).length,
    text, heads, record };
}"""


EMPTY_RE = re.compile(r"\bno\b[^.\n]{0,60}\b(?:yet|found|to show|here|match)|nothing (?:to|here|yet)|no results|"
                      r"is empty|are empty|all caught up|you're all done", re.I)


# the prototype update record, also when bundled into prototype.html (prototype changes.py)
CHANGES_RE = re.compile(r"window\.CHANGES\s*=.*?\];", re.S)


def source_words(folder) -> set:
    """Every code-like word the prototype's own source holds (its data and screens): an acronym in the sample data
    (SCERT) is a word, not a leaked code."""
    words = set()
    if folder:
        for f in list(folder.glob("*.js")) + list(folder.glob("screens/*.js")) + list(folder.glob("*.html")):
            try:
                if f.name == "changes.js":       # the prototype's update record (its footer), never shown in the product
                    continue
                words |= set(CODE_RE.findall(CHANGES_RE.sub("", f.read_text(errors="ignore"))))
            except OSError:
                pass
    return words


def layout_problems(proto: dict, app: dict, allowed: set = frozenset()) -> list:
    """The differences that make a screen look unlike its prototype, whatever the sample data."""
    out = []
    if proto["maxPerRow"] >= 2 and app["controls"] >= 2 and app["maxPerRow"] < 2:
        out.append(f"the fields are stacked one per row; the prototype puts up to {proto['maxPerRow']} side by side")
    empty = bool(EMPTY_RE.search(app["text"] or ""))       # an empty list shows no table, correctly
    for k, what in (("table", "a table"), ("search", "a search box"), ("tabs", "tabs")):
        if proto[k] and not app[k] and not (k == "table" and empty):
            out.append(f"the prototype shows {what} here; the app does not")
    if proto.get("record"):                                    # a record's page: its heading is the record's name
        if proto["h1"] and not app.get("heads"):
            out.append("the prototype's record page has a heading; the app's page has none")
    elif proto["h1"] and proto["h1"].lower() not in (app["text"] or "").lower():
        out.append(f"the prototype's heading \"{proto['h1']}\" is not on the page (a different screen, or the "
                   "sign-in page)")
    if proto["menu"] >= 3 and proto["menuIconsDistinct"] >= 0.75 * proto["menu"]:
        if app["menu"] < 3:
            out.append("the prototype has a menu with an icon per item; the app shows no menu")
        elif app["menuIconsDistinct"] < 0.75 * app["menu"]:
            out.append(f"the menu's {app['menu']} items share {app['menuIconsDistinct']} icon(s); the prototype gives "
                       "each item its own")
    if proto["menu"] >= 3 and proto["menuDescribed"] >= 0.75 * proto["menu"] and app["menu"] >= 3 \
            and app["menuDescribed"] < 0.5 * app["menu"]:
        out.append("the menu items have no one-line description; the prototype's have (\"Search and filter contacts\")")
    shown = set(CODE_RE.findall(proto["text"] or "")) | set(allowed)
    codes = sorted({c for c in CODE_RE.findall(app["text"] or "") if c not in shown})
    if codes:
        out.append(f"the page shows codes, not words: {', '.join(codes[:6])} (the prototype never shows them)")
    return out


def prototype_folder(profile: dict):
    pf = profile.get("prototypeFolder")
    root = Path(profile.get("planningRoot") or ".").expanduser()
    cands = [Path(pf).expanduser() if pf and Path(pf).is_absolute() else root / pf] if pf else \
        [root / "prototype-for-build", root / "prototype-generated", root / "prototype"]   # for-build: the version
    # a person chose for the build (Elixa PROTOTYPING-DESIGN-2026-12-16), else the working prototype as before
    return next((c for c in cands if (c / "index.html").is_file()), None)


def open_prototype(browser, base: str, s: dict, vp):
    """The prototype at the persona and the address; returns (context, page)."""
    ctx = browser.new_context(viewport={"width": vp[0], "height": vp[1]})
    page = ctx.new_page()
    page.goto(base, wait_until="networkidle", timeout=60000)
    page.wait_for_function("() => window.P && P.screens && P.screens.length > 0", timeout=15000)
    page.evaluate("(r) => { localStorage.clear(); sessionStorage.clear(); if (P.store && P.store.reset) P.store.reset();"
                  " if (r) P.setRole(r); }", s.get("prototypeRole") or "")
    page.goto(base + "#" + (s.get("prototypeRoute") or "/"), wait_until="networkidle", timeout=60000)
    for st in s.get("prototypeSteps") or []:
        step(page, st)
    page.wait_for_timeout(int(s.get("waitMs", 700)))
    return ctx, page


CSS_SIZE = re.compile(r"font-size\s*:\s*([\d.]+)(px|rem)", re.I)
CSS_RADIUS = re.compile(r"border(?:-[a-z]+)*-radius\s*:\s*([^;}]+)", re.I)
STANDIN_MASK = [".standin-banner", "[data-standin]"]     # the test-only login notice: gone once the real login is on


def design_css_values(profile: dict) -> dict:
    """What the design system itself allows, read from its CSS: the standards pack's kit (inputs/standards/**/assets)
    and the whole prototype's CSS. CRM rerun 7, round 2: every colour the check flagged (#f5f5f5 a kit table header,
    #003a3a the prototype's own primary) was in both; the check read one prototype screen's computed values only, so
    it failed the mandated kit and pushed fixers to override it (decision agent, 15 Dec)."""
    root = Path(profile.get("planningRoot") or ".").expanduser()
    files = list((root / "inputs" / "standards").rglob("assets/*.css")) if (root / "inputs" / "standards").is_dir() else []
    pf = prototype_folder(profile)
    if pf:
        files += list(pf.glob("*.css")) + list(pf.glob("**/*.css"))
    pal, sizes, radii = set(), set(), set()
    for f in set(files):
        try:
            t = f.read_text(errors="ignore")
        except OSError:
            continue
        for c in COLOUR_RE.findall(t):
            pc = parse_colour(c)
            if pc:
                pal.add(pc[:3])
        for v, unit in CSS_SIZE.findall(t):
            sizes.add(float(v) * (16 if unit.lower() == "rem" else 1))
        for v in CSS_RADIUS.findall(t):
            if "infinity" in v or "9999" in v:
                radii.add(f"{PILL:g}px")
            for x, unit in re.findall(r"([\d.]+)(px|rem)", v):
                radii.add(f"{float(x) * (16 if unit == 'rem' else 1):g}px")
    return {"palette": pal, "sizes": sizes, "fonts": set(), "radii": radii}


def layout_screen(browser, s: dict, profile: dict, base, out_dir: Path, rnd: str, viewport) -> dict:
    name = s["name"].replace("/", "-")
    pa, aa = out_dir / f"r{rnd}-{name}-prototype.png", out_dir / f"r{rnd}-{name}-app.png"
    res = {"screen": s["name"], "check": "layout", "ok": False, "images": [str(pa), str(aa)]}
    try:
        if not base:
            res["problems"] = ["no prototype folder to compare with (builder.json \"prototypeFolder\", or "
                               "<planningRoot>/prototype-generated or prototype/ with an index.html)"]
            return res
        vp = s.get("viewport") or viewport
        pctx, ppage = open_prototype(browser, base, s, vp)
        proto = ppage.evaluate(SKELETON_JS)
        roles = {**ROLES, **(profile.get("tokenRoles") or {}), **(s.get("tokenRoles") or {})}
        allow = page_values(ppage.evaluate(PAGE_JS, [s.get("mask") or [], roles]))
        css = design_css_values(profile)
        for k in ("palette", "sizes", "radii"):
            allow[k] = set(allow[k]) | css[k]
        s = {**s, "mask": list(s.get("mask") or []) + STANDIN_MASK}
        ppage.screenshot(path=str(pa), full_page=False)
        pctx.close()
        tok = tokens_screen(browser, s, profile, vp, aa, keep_text=True, allow=allow)
        app = tok.pop("skeleton", None)
        probs = []
        if app is None:
            probs = tok.get("problems") or ["the app page could not be read"]
        else:
            probs = layout_problems(proto, app, source_words(prototype_folder(profile))) + \
                [p for p in tok.get("problems") or []]
        res.update(ok=not probs, problems=probs, prototype=proto | {"text": None}, app=(app or {}) | {"text": None})
    except Exception as e:  # noqa: BLE001 - a screen that cannot be opened fails, with the reason
        res["problems"] = [f"could not be checked: {str(e)[:300]}"]
    return res


def sign_in(browser, entries: list, viewport) -> list:
    """Each sign-in run fresh, its state saved; a sign-in that leaves the person on the sign-in page fails."""
    out = []
    for e in entries:
        ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
        page = ctx.new_page()
        try:
            page.goto(e["url"], wait_until="load", timeout=60000)
            page.wait_for_timeout(1000)
            steps = e.get("steps") or []
            last_i = max((i for i, st in enumerate(steps) if "click" in st or "clickText" in st), default=None)
            handle, start_url = None, None
            for i, st in enumerate(steps):
                if i == last_i:                 # the control itself, not its words: other pages say "sign in" too
                    loc = page.get_by_text(st["clickText"]) if "clickText" in st else page.locator(st["click"])
                    handle, start_url = loc.first.element_handle(), page.url
                step(page, st)
            page.wait_for_timeout(1500)
            still = bool(handle) and page.url == start_url and handle.evaluate(
                "e => e.isConnected && !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length)")
            Path(e["state"]).parent.mkdir(parents=True, exist_ok=True)
            ctx.storage_state(path=e["state"])
            if still:
                out.append({"screen": f"sign-in {e['state']}", "check": "sign-in", "ok": False, "problems": [
                    "after signing in, the sign-in page is still on screen (the control clicked last is still "
                    "visible): signing in must take the person into the app"]})
        except Exception as ex:  # noqa: BLE001
            out.append({"screen": f"sign-in {e.get('state')}", "check": "sign-in", "ok": False,
                        "problems": [f"could not sign in: {str(ex)[:300]}"]})
        finally:
            ctx.close()
    return out


def main(argv: list) -> int:
    only = None
    if "--only" in argv:
        i = argv.index("--only")
        only, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    sprint, rnd = argv[0], argv[1] if len(argv) > 1 else "x"
    profile = json.loads((Path.cwd() / ".elixa" / "builder.json").read_text())
    screens = [s for s in profile.get("screens") or [] if not only or s["name"] == only]
    if only and not screens:
        print(f"FAIL  no screen named {only!r} in builder.json screens")
        return 1
    viewport = profile.get("viewport") or [1440, 900]
    out_dir = Path.cwd() / ".elixa" / "sprints" / sprint / "screens"
    out_dir.mkdir(parents=True, exist_ok=True)
    results, failed = [], 0
    pfolder, srv, base = prototype_folder(profile), None, None
    if pfolder and any(s.get("prototypeScreen") for s in screens):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "prototype" / "scripts"))
        from common import serve  # noqa: E402 - the prototype stage serves its folder the same way
        base, srv = serve(pfolder)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for r in sign_in(browser, profile.get("signIn") or [], viewport):
            results.append(r)
            failed += 1
            print(f"FAIL  {r['screen']:30s} " + "; ".join(r["problems"]))
        for s in screens:
            (out_dir / f"r{rnd}-results.json").write_text(json.dumps(results, indent=2) + "\n")  # so far
            name = s["name"].replace("/", "-")
            pa, aa, da = (out_dir / f"r{rnd}-{name}-{k}.png" for k in ("prototype", "app", "diff"))
            kind = s.get("check") or ("layout" if s.get("prototypeScreen") else "pixels" if s.get("prototype") else "tokens?")
            if kind == "layout":
                r = layout_screen(browser, s, profile, base, out_dir, rnd, viewport)
                results.append(r)
                failed += 0 if r["ok"] else 1
                print(f"{'PASS' if r['ok'] else 'FAIL'}  {s['name']:30s} layout" + ("" if r["ok"] else ": " + "; ".join(r["problems"][:5])))
                continue
            if kind == "tokens":
                r = tokens_screen(browser, s, profile, viewport, aa)
                ok = r["ok"]
                results.append(r)
                failed += 0 if ok else 1
                print(f"{'PASS' if ok else 'FAIL'}  {s['name']:30s} tokens" + ("" if ok else ": " + "; ".join(r["problems"][:4])))
                continue
            if kind != "pixels":
                why = ("has no \"prototype\" and does not say \"check\": \"tokens\"" if kind == "tokens?" else
                       f"has \"check\": {kind!r} (\"layout\", \"pixels\" or \"tokens\")")
                results.append({"screen": s["name"], "check": kind, "ok": False, "error": f"builder.json screen {why}"})
                failed += 1
                print(f"FAIL  {s['name']:30s} {results[-1]['error']}")
                continue
            try:
                vp = s.get("viewport") or viewport          # a screen may have its own size (phone and desktop)
                shot(browser, s["prototype"], pa, vp, s.get("mask"), s.get("waitMs", 500), s.get("prototypeState"),
                     s.get("prototypeSteps"))
                err = shot(browser, s["app"], aa, vp, s.get("mask"), s.get("waitMs", 500), s.get("storageState"),
                           s.get("appSteps"))
                share = compare(pa, aa, da)
                gone = missing_colours(pa, aa)
                ok = share <= float(s.get("maxDiff", 0.10)) and not gone and not err
                results.append({"screen": s["name"], "check": "pixels", "ok": ok, "diff": round(share, 4), "missing_colours": gone,
                                "images": [str(pa), str(aa), str(da)],
                                **({"error": f"the page shows an error: {err!r}"} if err else {})})
            except Exception as e:  # noqa: BLE001 — a screen that cannot be opened fails, with the reason
                ok = False
                results.append({"screen": s["name"], "check": "pixels", "ok": False, "error": str(e)[:300]})
            failed += 0 if ok else 1
            r = results[-1]
            print(f"{'PASS' if ok else 'FAIL'}  {s['name']:30s} " + (f"diff {r['diff']:.1%}" + (f", {r['error']}" if r.get("error") else "") + (f", colours missing {[c['colour'] for c in r['missing_colours']]}"
                                               if r.get("missing_colours") else "") if "diff" in r else r.get("error", "")))
        browser.close()
    if srv:
        srv.shutdown()
    (out_dir / f"r{rnd}-results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if not failed and (screens or only) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
