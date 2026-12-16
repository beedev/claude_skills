"""Lay down, index and bundle a prototype made on the kit.

    python3 build.py init --root <planning folder> --out <prototype folder> --name "<app name>"
    python3 build.py copy --from <supplied prototype> --out <prototype folder>
    python3 build.py index --root <planning folder> --out <prototype folder>
    python3 build.py bundle --out <prototype folder>
    python3 build.py refresh-kit --out <prototype folder>

init copies the kit (index.html, core.js, kit.css) into a new folder with empty data.js, tokens.css, app.css and
screens/; an existing folder is never overwritten. copy makes the working copy of a supplied prototype (the original
is never touched). index writes the screens' script tags into index.html and decisions.js from the requirements'
decision register (the "Proposed - not approved" banners read it). bundle writes prototype.html, one self-contained
file anybody can open from an e-mail. refresh-kit copies the skill's current core.js, kit.css and page structure over a prototype's
(nobody edits them; a resumed run takes the kit's fixes this way).
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "kit"


def init(root: Path, out: Path, name: str) -> int:
    if out.exists() and any(out.iterdir()):
        print(f"KEPT {out} exists; nothing overwritten")
        return 0
    (out / "screens").mkdir(parents=True, exist_ok=True)
    for f in ("core.js", "kit.css"):
        shutil.copy(KIT / f, out / f)
    (out / "index.html").write_text((KIT / "index.html").read_text().replace("{{APP_NAME}}", name))
    (out / "data.js").write_text(f"window.APP_NAME = {json.dumps(name)};\nwindow.ROLES = [];\nwindow.SEED = {{}};\n")
    (out / "tokens.css").write_text(":root{}\n")
    (out / "app.css").write_text("/* project-specific components */\n")
    (out / "changes.js").write_text("window.CHANGES = [];\n")   # the footer of prototype updates (changes.py)
    print(f"OK kit laid down in {out}")
    return 0


def copy(src: Path, out: Path) -> int:
    if not src.is_dir():
        print(f"NO {src}")
        return 2
    if out.exists():
        print(f"KEPT {out} exists (an earlier update); work in it")
        return 0
    shutil.copytree(src, out)
    print(f"OK copied {src} to {out}; the original is untouched")
    return 0


def index(root: Path, out: Path) -> int:
    screens = sorted(p.relative_to(out).as_posix() for p in (out / "screens").glob("*.js"))
    html = (out / "index.html").read_text()
    tags = "\n".join(f'<script src="{s}"></script>' for s in screens)
    block = f"<!--SCREENS-->\n{tags}\n<!--/SCREENS-->"
    if "<!--/SCREENS-->" in html:
        html = re.sub(r"<!--SCREENS-->.*?<!--/SCREENS-->", lambda m: block, html, flags=re.S)
    else:
        html = html.replace("<!--SCREENS-->", block)
    if 'src="decisions.js"' not in html:
        html = html.replace('<script src="data.js"></script>', '<script src="data.js"></script>\n<script src="decisions.js"></script>')
    (out / "index.html").write_text(html)
    rp = root / ".prototype" / "requirements.json"
    decisions = json.loads(rp.read_text()).get("decisions", []) if rp.is_file() else []
    (out / "decisions.js").write_text("window.DECISIONS = " + json.dumps(
        [{"id": d["id"], "title": d["title"], "status": d.get("status", "open")} for d in decisions], ensure_ascii=False) + ";\n")
    print(f"OK {len(screens)} screen files indexed, {len(decisions)} decisions for the banners")
    return 0


def refresh_kit(out: Path) -> int:
    if not (out / "core.js").is_file():
        print(f"NO KIT in {out} (not a prototype built on the kit)")
        return 2
    for f in ("core.js", "kit.css"):
        shutil.copy(KIT / f, out / f)
    # the kit's page structure too (the prototype controls, the app frame, the tab bar), keeping this prototype's
    # list of screens and its decisions
    old = (out / "index.html").read_text() if (out / "index.html").is_file() else ""
    new = (KIT / "index.html").read_text()
    m = re.search(r"<!--SCREENS-->.*?<!--/SCREENS-->", old, flags=re.S)
    if m:
        new = new.replace("<!--SCREENS-->", m.group(0))
    if 'src="decisions.js"' in old:
        new = new.replace('<script src="data.js"></script>', '<script src="data.js"></script>\n<script src="decisions.js"></script>')
    (out / "index.html").write_text(new)
    if not (out / "changes.js").is_file():           # the kit's page loads it (prototype updates)
        (out / "changes.js").write_text("window.CHANGES = [];\n")
    print(f"OK kit refreshed in {out} (core.js, kit.css, the page structure; screens kept)")
    return 0


def bundle(out: Path) -> int:
    html = (out / "index.html").read_text()

    def css(m):
        p = out / m.group(1)
        return f"<style>\n{p.read_text()}\n</style>" if p.is_file() else ""

    def js(m):
        p = out / m.group(1)
        if not p.is_file():
            return ""
        code = p.read_text().replace("</script>", "<" + "\\/script>")
        return "<script>\n" + code + "\n</script>"

    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', css, html)
    html = re.sub(r'<script src="([^"]+)"></script>', js, html)
    (out / "prototype.html").write_text(html)
    print(f"OK {out / 'prototype.html'} ({len(html) // 1024} KB, one file)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["init", "copy", "index", "bundle", "refresh-kit"])
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="Prototype")
    ap.add_argument("--from", dest="src")
    a = ap.parse_args()
    root, out = Path(a.root), Path(a.out)
    if not out.is_absolute():
        out = root / out
    sys.exit({"init": lambda: init(root, out, a.name), "copy": lambda: copy(Path(a.src), out),
              "index": lambda: index(root, out), "bundle": lambda: bundle(out),
              "refresh-kit": lambda: refresh_kit(out)}[a.cmd]())
