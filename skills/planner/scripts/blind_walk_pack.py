"""Copy what a blind walker may see into a folder of its own, outside the project.

The review's blind walk (prompts/blind-walk.md) is only blind if the walker cannot read how the prototype was meant
to work. On 2026-12-09 a reviewer told to walk "before reading DESIGN-BRIEF.md" read it first anyway and re-ran the
generator's own walk script. So the walker gets this folder and nothing else: the prototype's own files (the page,
its scripts, styles, content and assets) and the people (PERSONAS.md, SCENARIOS.md). Not the design brief, the trace,
the directions, the build tools or logs.

    python3 blind_walk_pack.py <project root> [<out folder>]     prints the folder it made
"""
import shutil
import sys
import tempfile
from pathlib import Path

KEEP_DOCS = ("PERSONAS.md", "SCENARIOS.md")
NOT_FOR_THE_WALKER = ("*.md", "tools", "directions", ".build-logs", "__pycache__", ".*", "*.png", "QUESTIONS*")


def pack(root: Path, out: Path) -> Path:
    src = root / "prototype-generated"
    if not (src / "index.html").is_file():
        raise SystemExit(f"FAIL: {src} has no index.html")
    missing = [d for d in KEEP_DOCS if not (src / d).is_file()]
    if missing:
        raise SystemExit(f"FAIL: {', '.join(missing)} missing in {src}: there is nothing to walk")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src, out / "prototype", ignore=shutil.ignore_patterns(*NOT_FOR_THE_WALKER))
    for d in KEEP_DOCS:
        shutil.copy2(src / d, out / d)
    return out


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix="blind-walk-"))
    print(pack(root, out.resolve()))
