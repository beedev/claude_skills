#!/usr/bin/env python3
"""Parse every Mermaid diagram in the given documents with the Mermaid version Elixa renders with, so a diagram that
shows "Syntax error in text" in Elixa can never pass a review.

Why (2026-11-27, CRM App run 2026-11-27-2): two diagrams of the generated architecture failed in Elixa because a
semicolon inside a sequence-diagram message ends the statement in Mermaid. Two review rounds passed them: a reviewer
reads text, and the sentence reads fine. Only parsing finds it.

    python3 diagram_check.py <file or folder> [...]

Mermaid comes from ELIXA_MERMAID_JS (a path to mermaid.min.js), else the Elixa checkout next to this machine's
skills (~/Desktop/codeloom/frontend/node_modules/mermaid/dist/mermaid.min.js), else the CDN at the same version
(11.4.1). Prints one line per diagram (file, line, OK or the parser's message). Exit 0 all parse, 1 one or more fail,
2 the check could not run (say so; never count it as a pass).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

VERSION = "11.4.1"
LOCAL = Path.home() / "Desktop" / "codeloom" / "frontend" / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"
CDN = f"https://cdn.jsdelivr.net/npm/mermaid@{VERSION}/dist/mermaid.min.js"
BLOCK = re.compile(r"```mermaid[ \t]*\n(.*?)```", re.S)


def files(args) -> list:
    out = []
    for a in args:
        p = Path(a)
        out += sorted(p.rglob("*.md")) if p.is_dir() else [p] if p.is_file() else []
    return out


def main(argv: list) -> int:
    docs = files(argv)
    blocks = []
    for f in docs:
        text = f.read_text(errors="replace")
        blocks += [(f, text[:m.start()].count("\n") + 2, m.group(1)) for m in BLOCK.finditer(text)]
    if not blocks:
        print(f"no Mermaid diagrams in {len(docs)} document(s)")
        return 0
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("CANNOT CHECK: playwright is not installed (pip install playwright && playwright install chromium)")
        return 2
    lib = os.environ.get("ELIXA_MERMAID_JS") or (str(LOCAL) if LOCAL.is_file() else None)
    failed = 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.set_content("<html><body></body></html>")
            page.add_script_tag(path=lib) if lib else page.add_script_tag(url=CDN)
            page.evaluate("mermaid.initialize({startOnLoad: false})")
            for f, line, code in blocks:
                msg = page.evaluate("async c => { try { await mermaid.parse(c); return 'OK' }"
                                    " catch (e) { return String(e.message || e) } }", code)
                ok = msg == "OK"
                failed += 0 if ok else 1
                first = " ".join(msg.split())[:300]
                print(f"{'OK  ' if ok else 'FAIL'} {f}:{line} {code.splitlines()[0] if code.strip() else ''}"
                      + ("" if ok else f"\n     {first}"))
            browser.close()
    except Exception as e:  # noqa: BLE001 - a check that cannot run is not a pass
        print(f"CANNOT CHECK: {str(e)[:300]}")
        return 2
    print(f"{len(blocks) - failed} of {len(blocks)} diagrams parse")
    if failed:
        print("Common causes: a ';' inside a message or label (Mermaid reads it as the end of a statement); brackets, "
              "quotes or ':' in a flowchart label that is not in double quotes; the word 'end' as a node name.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
