#!/usr/bin/env python3
"""Render the architecture overview (Markdown, one `##` heading per slide) as ONE self-contained HTML slide deck.

    cd <project> && python3 <skill>/scripts/overview_deck.py
        [--in docs/deliverables/architecture-overview.md] [--out docs/deliverables/architecture-overview.html]

Why a script (todo 5c item 16, 2026-11-28): the Markdown is the source people review and the planner keeps stable
ids in; the deck is only a way to present it. A script makes the same deck from the same Markdown every time, so the
deck never says something its source does not, and nobody hand-edits it.

The slide rules, which the prompt prompts/architecture-overview.md writes to:
- the lines before the first `# ` heading (the "Written by" and "Inputs used" lines) and the `# ` title make the
  title slide, with everything up to the first `## `;
- every `## ` heading starts a new slide; `###` and `####` are headings inside a slide;
- paragraphs, bullet and numbered lists (nested by indenting), tables, block quotes, code blocks, **bold**, *italic*,
  `code` and [links](url) are supported; a Mermaid block is shown as its text (no network, so no diagram library);
- ids such as RK-004, ADR-019, TM-012, NFR-003, SL-01, B-04, EP-02, DR-013 are marked, so a reader can spot them.

The page needs no network: styles and the script are inside it, fonts are the system's. Arrow keys, Page Up/Down,
Space, Home and End move between slides; "i" opens the list of slides; "p" prints (one slide per page, landscape).
The output is deterministic (no date inside it): the same Markdown gives the same bytes. Standard library only.
Prints one JSON line {ok, slides, out}; exits 1 when the Markdown has no title or no slide.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

ID_RE = re.compile(r"\b[A-Z]{1,4}-\d{2,4}\b")   # RK-004, ADR-019, TM-012, NFR-003, SL-01, B-04, EP-02, DR-013, LB-001
INLINE_RE = re.compile(r"(`[^`]+`)|(\*\*[^*]+\*\*)|(\[[^\]]+\]\([^)\s]+\))|(\*[^*\s][^*]*\*|_[^_\s][^_]*_)")


def esc(t: str) -> str:
    return html.escape(t, quote=True)


def mark_ids(escaped: str) -> str:
    return ID_RE.sub(lambda m: f'<span class="id">{m.group(0)}</span>', escaped)


def inline(text: str) -> str:
    """Markdown inline marks to HTML; ids are marked only in plain text, never inside code or a link target."""
    out, pos = [], 0
    for m in INLINE_RE.finditer(text):
        out.append(mark_ids(esc(text[pos:m.start()])))
        tok = m.group(0)
        if m.group(1):
            out.append(f"<code>{esc(tok[1:-1])}</code>")
        elif m.group(2):
            out.append(f"<strong>{inline(tok[2:-2])}</strong>")
        elif m.group(3):
            label, url = re.match(r"\[([^\]]+)\]\(([^)\s]+)\)", tok).groups()
            safe = url if re.match(r"^(https?:|#|\.{0,2}/|[\w./-]+$)", url) else "#"
            out.append(f'<a href="{esc(safe)}">{inline(label)}</a>')
        else:
            out.append(f"<em>{inline(tok[1:-1])}</em>")
        pos = m.end()
    out.append(mark_ids(esc(text[pos:])))
    return "".join(out)


def split_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if s[i] == "|":
            cells.append(cur.strip())
            cur = ""
        else:
            cur += s[i]
        i += 1
    cells.append(cur.strip())
    return cells


LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def render_list(lines: List[str]) -> str:
    """Nested lists from indentation: a deeper item opens a sub-list of the item above it."""
    items: List[Tuple[int, bool, str]] = []
    for ln in lines:
        m = LIST_RE.match(ln)
        if m:
            items.append((len(m.group(1).expandtabs(4)), m.group(2)[0].isdigit(), m.group(3)))
        elif items:                                   # a continuation line of the item above
            ind, ordered, txt = items[-1]
            items[-1] = (ind, ordered, txt + " " + ln.strip())
    out: List[str] = []
    stack: List[Tuple[int, str]] = []                 # (indent, tag)
    for ind, ordered, txt in items:
        tag = "ol" if ordered else "ul"
        while stack and ind < stack[-1][0]:
            out.append(f"</li></{stack.pop()[1]}>")
        if not stack or ind > stack[-1][0]:
            stack.append((ind, tag))
            out.append(f"<{tag}><li>")
        else:
            out.append("</li><li>")
        out.append(inline(txt))
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out)


def render_blocks(lines: List[str]) -> str:
    out: List[str] = []
    i, n = 0, len(lines)
    para: List[str] = []

    def flush_para() -> None:
        if para:
            out.append(f"<p>{inline(' '.join(p.strip() for p in para))}</p>")
            para.clear()

    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            flush_para()
            i += 1
            continue
        fence = re.match(r"^\s*(```|~~~)\s*([\w-]*)", line)
        if fence:
            flush_para()
            mark, lang = fence.group(1), fence.group(2).lower()
            i += 1
            body = []
            while i < n and not lines[i].strip().startswith(mark):
                body.append(lines[i])
                i += 1
            i += 1
            note = '<div class="note">Diagram source (Mermaid); the Markdown viewer in Elixa draws it.</div>' \
                if lang == "mermaid" else ""
            out.append(f'<pre class="code{" mermaid" if lang == "mermaid" else ""}">{esc(chr(10).join(body))}</pre>{note}')
            continue
        h = re.match(r"^(#{3,6})\s+(.*?)\s*#*\s*$", line)
        if h:
            flush_para()
            level = min(len(h.group(1)), 4)
            out.append(f"<h{level}>{inline(h.group(2))}</h{level}>")
            i += 1
            continue
        if re.match(r"^\s*([-*_])\s*(\1\s*){2,}$", line):
            flush_para()
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("|") and i + 1 < n and SEP_RE.match(lines[i + 1]):
            flush_para()
            head = split_row(lines[i])
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in (r + [""] * len(head))[:len(head)])
                           + "</tr>" for r in rows)
            out.append(f'<div class="table"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')
            continue
        if s.startswith(">"):
            flush_para()
            quote = []
            while i < n and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{render_blocks(quote)}</blockquote>")
            continue
        if LIST_RE.match(line):
            flush_para()
            block = []
            while i < n and lines[i].strip() and (LIST_RE.match(lines[i]) or lines[i].startswith((" ", "\t"))):
                block.append(lines[i])
                i += 1
            out.append(render_list(block))
            continue
        para.append(line)
        i += 1
    flush_para()
    return "".join(out)


def split_slides(md: str) -> Tuple[Optional[str], List[str], List[Tuple[str, List[str]]]]:
    """(title, the lines before the title, [(slide heading, slide lines)]); the title slide is the first slide."""
    lines = md.splitlines()
    title, meta, slides = None, [], []
    cur: Optional[Tuple[str, List[str]]] = None
    in_fence = False
    for ln in lines:
        if re.match(r"^\s*(```|~~~)", ln):
            in_fence = not in_fence
        if not in_fence and title is None and re.match(r"^#\s+", ln):
            title = re.sub(r"^#\s+", "", ln).strip()
            cur = (title, [])
            slides.append(cur)
            continue
        if not in_fence and title is not None and re.match(r"^##\s+", ln):
            cur = (re.sub(r"^##\s+", "", ln).strip().rstrip("#").strip(), [])
            slides.append(cur)
            continue
        if title is None:
            meta.append(ln)
        else:
            cur[1].append(ln)
    return title, meta, slides


CSS = r"""
:root{--bg:#f6f7f9;--card:#ffffff;--ink:#16202c;--muted:#566476;--line:#dde2e8;--accent:#0f766e;--accent-soft:#e3f3f1;
--id:#7c3aed;--id-soft:#f1ebfe;--code:#f1f3f5;--shadow:0 1px 2px rgba(16,24,40,.06),0 8px 24px rgba(16,24,40,.06)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f141a;--card:#161d25;--ink:#e6ebf0;
--muted:#9aa7b4;--line:#27313c;--accent:#2dd4bf;--accent-soft:#12302d;--id:#c4b5fd;--id-soft:#2a2340;--code:#1d2630;
--shadow:none}}
:root[data-theme="dark"]{--bg:#0f141a;--card:#161d25;--ink:#e6ebf0;--muted:#9aa7b4;--line:#27313c;--accent:#2dd4bf;
--accent-soft:#12302d;--id:#c4b5fd;--id-soft:#2a2340;--code:#1d2630;--shadow:none}
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{background:var(--bg);color:var(--ink);font:17px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,
"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
.deck{height:100%;display:flex;flex-direction:column}
.stage{flex:1;min-height:0;display:flex;justify-content:center;padding:28px 16px 12px}
.slide{display:none;width:100%;max-width:1120px;background:var(--card);border:1px solid var(--line);border-radius:14px;
box-shadow:var(--shadow);padding:40px 52px;overflow:auto}
.slide.on{display:block}
.slide h2{font-size:30px;line-height:1.2;margin:0 0 18px;letter-spacing:-.01em}
.slide h2::before{content:"";display:block;width:44px;height:4px;border-radius:2px;background:var(--accent);margin-bottom:16px}
.slide h3{font-size:19px;margin:22px 0 6px;color:var(--accent)}
.slide h4{font-size:16px;margin:16px 0 4px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.slide p{margin:8px 0}.slide ul,.slide ol{margin:6px 0 10px;padding-left:26px}.slide li{margin:3px 0}
.slide li>ul,.slide li>ol{margin:2px 0}
.title{display:none;flex-direction:column;justify-content:center}
.title.on{display:flex}
.title h1{font-size:44px;line-height:1.12;margin:0 0 18px;letter-spacing:-.02em}
.title .meta{color:var(--muted);font-size:14px;border-top:1px solid var(--line);margin-top:22px;padding-top:12px}
.title .meta p{margin:3px 0}
.table{overflow-x:auto;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{border-bottom:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}
th{background:var(--accent-soft);font-weight:600}
code{background:var(--code);border-radius:4px;padding:1px 5px;font:14px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
pre.code{background:var(--code);border-radius:8px;padding:14px 16px;overflow:auto;font:13px/1.45 ui-monospace,
SFMono-Regular,Menlo,Consolas,monospace;white-space:pre}
.note{font-size:12px;color:var(--muted);margin:-4px 0 10px}
blockquote{margin:10px 0;padding:6px 16px;border-left:4px solid var(--accent);background:var(--accent-soft);border-radius:0 8px 8px 0}
.id{color:var(--id);background:var(--id-soft);border-radius:4px;padding:0 4px;font-weight:600;font-size:.92em;white-space:nowrap}
a{color:var(--accent)}hr{border:0;border-top:1px solid var(--line);margin:18px 0}
.bar{display:flex;align-items:center;gap:10px;padding:8px 16px 14px;max-width:1152px;width:100%;margin:0 auto;color:var(--muted);font-size:13px}
.bar .name{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar button{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:5px 11px;font:inherit;cursor:pointer}
.bar button:hover{border-color:var(--accent);color:var(--accent)}
.progress{height:3px;background:var(--line)}.progress i{display:block;height:100%;background:var(--accent);width:0;transition:width .2s}
.index{position:fixed;inset:0;background:rgba(10,14,20,.45);display:none;align-items:flex-start;justify-content:center;padding:40px 16px}
.index.on{display:flex}
.index ol{background:var(--card);border:1px solid var(--line);border-radius:12px;max-width:720px;width:100%;max-height:80vh;
overflow:auto;margin:0;padding:18px 18px 18px 46px;box-shadow:var(--shadow)}
.index li{padding:4px 0;cursor:pointer}.index li:hover{color:var(--accent)}
@media (max-width:700px){.slide{padding:24px 20px}.slide h2{font-size:24px}.title h1{font-size:32px}body{font-size:16px}}
@media print{@page{size:A4 landscape;margin:12mm}body{background:#fff;color:#000;font-size:12.5pt}
.bar,.progress,.index{display:none!important}.stage{display:block;padding:0}
.slide,.title{display:block!important;box-shadow:none;border:0;border-radius:0;padding:0;max-width:none;overflow:visible;
page-break-after:always;break-after:page}.slide:last-child{page-break-after:auto;break-after:auto}
.title h1{margin-top:30mm}pre.code{white-space:pre-wrap}}
"""

JS = r"""
(function(){
var s=[].slice.call(document.querySelectorAll('.slide')),n=s.length,k=0,
num=document.getElementById('num'),bar=document.querySelector('.progress i'),idx=document.querySelector('.index');
function show(i,push){k=Math.max(0,Math.min(n-1,i));for(var j=0;j<n;j++)s[j].classList.toggle('on',j===k);
num.textContent=(k+1)+' / '+n;bar.style.width=(100*(k+1)/n)+'%';s[k].scrollTop=0;
if(push!==false){try{history.replaceState(null,'','#'+(k+1));}catch(e){}}}
function fromHash(){var m=/^#(\d+)$/.exec(location.hash);return m?parseInt(m[1],10)-1:0;}
document.getElementById('prev').onclick=function(){show(k-1);};
document.getElementById('next').onclick=function(){show(k+1);};
document.getElementById('print').onclick=function(){window.print();};
document.getElementById('list').onclick=function(){idx.classList.toggle('on');};
idx.onclick=function(e){var li=e.target.closest('li');if(li){show(parseInt(li.getAttribute('data-i'),10));}idx.classList.remove('on');};
document.addEventListener('keydown',function(e){if(e.metaKey||e.ctrlKey||e.altKey)return;var c=e.key;
if(c==='ArrowRight'||c==='PageDown'||c===' '){e.preventDefault();show(k+1);}
else if(c==='ArrowLeft'||c==='PageUp'){e.preventDefault();show(k-1);}
else if(c==='Home'){show(0);}else if(c==='End'){show(n-1);}
else if(c==='i'||c==='I'){idx.classList.toggle('on');}else if(c==='Escape'){idx.classList.remove('on');}
else if(c==='p'||c==='P'){window.print();}});
window.addEventListener('hashchange',function(){show(fromHash(),false);});
show(fromHash(),false);
})();
"""


def render(md: str) -> Tuple[str, int]:
    title, meta, slides = split_slides(md)
    if not title or len(slides) < 2:
        raise ValueError("the Markdown needs a '# ' title and at least one '## ' slide")
    meta_html = "".join(f"<p>{inline(m.strip())}</p>" for m in meta if m.strip())
    parts, names = [], []
    for i, (head, body) in enumerate(slides):
        names.append(head)
        if i == 0:
            parts.append(f'<section class="slide title" aria-label="{esc(head)}"><h1>{inline(head)}</h1>'
                         f'{render_blocks(body)}{f"<div class=meta>{meta_html}</div>" if meta_html else ""}</section>')
        else:
            parts.append(f'<section class="slide" aria-label="{esc(head)}"><h2>{inline(head)}</h2>'
                         f'{render_blocks(body)}</section>')
    digest = hashlib.sha256(md.encode("utf-8")).hexdigest()[:12]
    index = "".join(f'<li data-i="{i}">{esc(h)}</li>' for i, h in enumerate(names))
    page = (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<meta name=\"generator\" content=\"planner overview_deck.py; source sha256 {digest}\">"
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body>"
        f"<div class=\"deck\"><div class=\"progress\"><i></i></div><main class=\"stage\">{''.join(parts)}</main>"
        f"<nav class=\"bar\"><span class=\"name\">{esc(title)}</span><span id=\"num\"></span>"
        "<button id=\"prev\" title=\"Previous slide (left arrow)\">&larr;</button>"
        "<button id=\"next\" title=\"Next slide (right arrow)\">&rarr;</button>"
        "<button id=\"list\" title=\"All slides (i)\">Slides</button>"
        "<button id=\"print\" title=\"Print, one slide per page (p)\">Print</button></nav></div>"
        f"<div class=\"index\" role=\"dialog\" aria-label=\"All slides\"><ol>{index}</ol></div>"
        f"<script>{JS}</script></body></html>\n")
    return page, len(slides)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--in", dest="src", default="docs/deliverables/architecture-overview.md")
    ap.add_argument("--out", default=None, help="default: the source with .html")
    a = ap.parse_args()
    root = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()
    src = (root / a.src).resolve()
    out = (root / a.out).resolve() if a.out else src.with_suffix(".html")
    if not src.is_file():
        print(json.dumps({"ok": False, "error": f"{a.src} not found"}))
        sys.exit(1)
    try:
        page, count = render(src.read_text(encoding="utf-8"))
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        sys.exit(1)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    shown = str(out.relative_to(root)) if out.is_relative_to(root) else str(out)
    print(json.dumps({"ok": True, "slides": count, "out": shown, "bytes": len(page.encode("utf-8"))}))


if __name__ == "__main__":
    main()
