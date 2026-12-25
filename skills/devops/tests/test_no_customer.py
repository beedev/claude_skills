"""No customer's name in what we give to every customer (Elixa INTEGRATIONS-AND-DEPLOYMENT-DESIGN-2026-12-25.md section 4): the release kits,
the stand-ins, and the /devops skill. The names are kept as fingerprints, so this list tells nobody who our customers are.
Add one: python3 -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].lower().encode()).hexdigest()[:16])" <name>"""
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {
    "f05e4c480c3d75fc",
    "59550ef8cccf0b88",
    "19200ae0c120f0b5",
    "6faf182b0d87595b",
    "59f56786192d8b04",
    "efba78d9a0cd197f",
    "79aef691d962a98c",
    "8b88887e1e354217",
    "4fac4ed5dfc73619",
}
WHERE = [HERE.parent, HERE.parents[1] / "builder/kit", HERE.parents[1] / "builder/prompts/stub-writer.md", HERE.parents[1] / "builder/scripts/stubs.py"]


def found(text):
    return {w for w in set(re.findall(r"[a-z0-9]+", text.lower())) if hashlib.sha256(w.encode()).hexdigest()[:16] in NAMES}


def test_no_customers_name():
    bad = []
    for top in WHERE:
        for f in ([top] if top.is_file() else sorted(top.rglob("*"))):
            if f.is_file() and not {"__pycache__", ".terraform", "results"} & set(f.parts) and f.suffix not in (".pyc", ".png"):
                bad += [f"{f}: {w}" for w in found(f.read_text(encoding="utf-8", errors="ignore") + " " + f.name)]
    assert not bad, bad
