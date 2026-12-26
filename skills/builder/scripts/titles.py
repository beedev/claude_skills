"""How an acceptance test says what it tests, one rule for every script: its file names the requirement, its name the
criterion. `DR-001.spec.ts` with "AC-2 ..." in JavaScript; `test_DR-001.py` or `test_DR_001.py` with `test_AC_2_...` in Python, where
pytest wants "test_" first and a name cannot hold "-" (26 Dec 2026: a Python build's seven tested criteria read as untested)."""
import re

CRITERION = re.compile(r"(?<![A-Za-z0-9])AC[-_](\d+)(?!\d)")
ROW = re.compile(r"^(?:test_)?([A-Z]{2,3})[-_](\d{1,4})(?![A-Za-z0-9])")


def row_of(file_name: str) -> str:
    """The requirement a test file is for, "" when it names none."""
    m = ROW.match(file_name)
    return f"{m[1]}-{m[2]}" if m else ""
