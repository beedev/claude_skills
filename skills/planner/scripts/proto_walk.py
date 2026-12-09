"""Use a static prototype the way a person does: open a screen, read it, click, type, choose, look at it.

    python3 proto_walk.py look <prototype folder> "<route>" [--do "<actions>"] [--width 1440]
    python3 proto_walk.py shot <prototype folder> "<route>" <png> [--do "<actions>"] [--width 1440]

`look` prints where the screen ended up, its visible words (shortened), its links (words and where they go), its
buttons, and its fields (with their labels, and a list's choices). `shot` saves a picture of the screen.
`--do` runs actions in order before looking, separated by " ; ":
    click:<words>              the link or button whose visible words (or label) contain <words>
    type:<label>=<text>        type into the field whose label or placeholder contains <label>
    press:<key>                a key, e.g. press:Enter
    choose:<label>=<option>    pick <option> in the list labelled <label>
    scroll:<words>             bring the text <words> into view
A step that cannot be done prints "CANNOT: ..." and stops: that is a finding for the walker, never a reason to read the
prototype's code. Used by the blind walk (prompts/blind-walk.md) and the prototype step's verify.

The folder is served on a free local address (some screens draw nothing from file://: the Study Anchors reader on
2026-12-09), and a picture that is one colour is reported as FAIL: three of the generator's own screenshots that day
were blank and nobody noticed. Needs Playwright with its Chromium (pip install playwright; playwright install chromium).
"""
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

TEXT_JS = """() => {
  const vis = (e) => { const s = getComputedStyle(e); const r = e.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && (r.width > 0 || r.height > 0); };
  const words = (e) => (e.getAttribute('aria-label') || e.innerText || e.value || '').replace(/\\s+/g, ' ').trim();
  const label = (e) => { if (e.labels && e.labels[0]) return e.labels[0].innerText.replace(/\\s+/g, ' ').trim();
    return e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.name || ''; };
  const links = [...document.querySelectorAll('a[href]')].filter(vis).map((a) => [words(a).slice(0, 90), a.getAttribute('href')]);
  const buttons = [...document.querySelectorAll('button, [role=button], summary')].filter(vis).map((b) => words(b).slice(0, 90));
  const fields = [...document.querySelectorAll('input, textarea, select')].filter((e) => vis(e) && e.type !== 'hidden').map((e) =>
    e.tagName === 'SELECT' ? `list "${label(e)}" = ${e.options[e.selectedIndex]?.text || ''} (choices: ${[...e.options].map((o) => o.text).join(' | ')})`
      : e.type === 'checkbox' || e.type === 'radio' ? `${e.type} "${label(e)}" ${e.checked ? 'on' : 'off'}`
      : `field "${label(e)}"${e.value ? ` = ${e.value}` : ''}`);
  return { route: location.hash || '#/', text: document.body.innerText, links, buttons, fields };
}"""


class _Served:
    def __init__(self, folder: str):
        self.folder = str(Path(folder).resolve())

    def __enter__(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.proc = subprocess.Popen([sys.executable, "-m", "http.server", str(self.port), "--bind", "127.0.0.1",
                                      "--directory", self.folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/index.html", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        return self

    def url(self, route: str, noscroll: bool = False) -> str:
        return (f"http://127.0.0.1:{self.port}/index.html" + ("?noscroll" if noscroll else "")
                + (route if route.startswith("#") else "#" + route))

    def __exit__(self, *exc):
        self.proc.terminate()


def _act(page, step: str) -> str:
    """One action; returns '' or the reason it could not be done."""
    kind, _, arg = step.strip().partition(":")
    kind = kind.strip().lower()
    try:
        if kind == "click":
            for loc in (page.get_by_role("button", name=arg), page.get_by_role("link", name=arg),
                        page.get_by_label(arg), page.get_by_text(arg)):
                loc = loc.filter(visible=True) if hasattr(loc, "filter") else loc
                if loc.count():
                    loc.first.click(timeout=3000)
                    return ""
            return f"nothing visible to click with the words {arg!r}"
        if kind in ("type", "choose"):
            lab, _, val = arg.partition("=")
            for loc in (page.get_by_label(lab), page.get_by_placeholder(lab), page.get_by_role("combobox", name=lab)):
                if loc.count():
                    if kind == "type":
                        loc.first.fill(val, timeout=3000)
                    else:
                        loc.first.select_option(label=val, timeout=3000)
                    return ""
            return f"no visible field or list labelled {lab!r}"
        if kind == "press":
            page.keyboard.press(arg.strip())
            return ""
        if kind == "scroll":
            loc = page.get_by_text(arg)
            if loc.count():
                loc.first.scroll_into_view_if_needed(timeout=3000)
                return ""
            return f"no text {arg!r} on the screen"
        return f"unknown action {kind!r}"
    except Exception as e:  # noqa: BLE001 - a step a person could not do is a finding, not a crash
        return f"{step.strip()} failed: {str(e).splitlines()[0][:160]}"


def _blank(png: str) -> bool:
    try:
        from PIL import Image
    except ImportError:
        return False
    return all(lo == hi for lo, hi in Image.open(png).convert("RGB").getextrema())


def run(cmd: str, folder: str, route: str, png: str = "", do: str = "", width: int = 1440) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "FAIL: Playwright is not installed (pip install playwright; playwright install chromium)"
    out = []
    with _Served(folder) as srv, sync_playwright() as pw:
        browser = pw.chromium.launch()
        for attempt in (0, 1):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.goto(srv.url(route, noscroll=bool(attempt)))
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(300)
            stopped = ""
            for step in [s for s in do.split(" ; ") if s.strip()]:
                stopped = _act(page, step)
                page.wait_for_timeout(300)
                if stopped:
                    break
            if cmd == "shot":
                page.screenshot(path=png)
                if _blank(png) and attempt == 0:
                    page.close()      # a screen that scrolls itself is pictured where nothing was painted: once more,
                    continue          # with "?noscroll" (planner prototypes honour it, prompts/prototype-generate.md)
                out.append(f"FAIL: {png} is blank (one colour): the screen drew nothing; report it, never judge a "
                           "blank picture" if _blank(png) else png)
            else:
                d = page.evaluate(TEXT_JS)
                text = "\n".join(l.strip() for l in d["text"].splitlines() if l.strip())
                out += [f"SCREEN {d['route']}", text[:6000] + (" …(shortened)" if len(text) > 6000 else ""), "",
                        "LINKS (words -> where)"]
                out += [f"  {w or '(no words)'} -> {h}" for w, h in dict.fromkeys(map(tuple, d["links"]))]
                out += ["", "BUTTONS"] + [f"  {w or '(no words)'}" for w in dict.fromkeys(d["buttons"])]
                out += ["", "FIELDS"] + [f"  {f}" for f in d["fields"]]
            if stopped:
                out.insert(0, f"CANNOT: {stopped}")
            break
        browser.close()
    return "\n".join(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d="": a[a.index(k) + 1] if k in a else d  # noqa: E731
    if len(a) >= 3 and a[0] == "look":
        print(run("look", a[1], a[2], do=opt("--do"), width=int(opt("--width", "1440"))))
    elif len(a) >= 4 and a[0] == "shot":
        print(run("shot", a[1], a[2], png=a[3], do=opt("--do"), width=int(opt("--width", "1440"))))
    else:
        print(__doc__)
        sys.exit(2)
