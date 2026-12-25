#!/usr/bin/env python3
"""The text of every standards source, so the lead reads plain text and the pack check can find each quote.

    python3 text.py <draft folder>        (inputs/standards-draft: reads sources/, writes text/)

PDF via pdftotext (else pypdf), Word via python-docx, HTML stripped of tags, Markdown and text as they are. Images,
fonts and archives are listed as assets (copied into the pack's assets/ by the lead when they belong there).
Prints one line per source: `TEXT <file> <characters>` or `ASSET <file>`. Exit 0, or 2 when nothing could be read.
"""
import html
import re
import shutil
import subprocess
import sys
from pathlib import Path

TEXT = {".md", ".txt", ".markdown", ".rst", ".json", ".yaml", ".yml", ".csv", ".css", ".java", ".ts", ".tsx", ".js",
        ".mjs", ".py", ".xml", ".properties", ".gradle", ".kts", ".sql", ".ini", ".conf", ".cfg", ".toml", ".tf", ".tfvars", ".env"}


def pdf(f: Path) -> str:
    if shutil.which("pdftotext"):
        p = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True, timeout=300)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout
    try:
        import pypdf
        return "\n".join(pg.extract_text() or "" for pg in pypdf.PdfReader(str(f)).pages)
    except Exception:  # noqa: BLE001
        return ""


def docx(f: Path) -> str:
    try:
        import docx as d
        doc = d.Document(str(f))
        out = [p.text for p in doc.paragraphs]
        for t in doc.tables:
            out += [" | ".join(c.text for c in row.cells) for row in t.rows]
        return "\n".join(out)
    except Exception:  # noqa: BLE001
        return ""


def text_of(f: Path) -> str | None:
    s = f.suffix.lower()
    if s == ".pdf":
        return pdf(f)
    if s == ".docx":
        return docx(f)
    if s in (".html", ".htm"):
        t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", f.read_text(errors="replace"), flags=re.S | re.I)
        return html.unescape(re.sub(r"<[^>]+>", " ", t))
    if s in TEXT or f.name.lower().startswith((".env", "dockerfile")):
        return f.read_text(errors="replace")
    return None


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    d = Path(sys.argv[1])
    src, out = d / "sources", d / "text"
    if not src.is_dir():
        print(f"no {src}")
        return 2
    out.mkdir(exist_ok=True)
    read = 0
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = f.relative_to(src)
        t = text_of(f)
        if t is None:
            print(f"ASSET {rel}")
            continue
        dest = out / (str(rel).replace("/", "__") + ".txt")
        dest.write_text(t)
        read += bool(t.strip())
        print(f"TEXT {rel} {len(t)}" + ("  (no text: a scanned PDF? read the file itself)" if not t.strip() else ""))
    return 0 if read else 2


if __name__ == "__main__":
    sys.exit(main())
