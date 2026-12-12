"""Merge every tests/<group>.json of a prototype into tests/assertions.json (the runner's file).

    python3 merge_tests.py <prototype folder>
"""
import json
import sys
from pathlib import Path

folder = Path(sys.argv[1])
tests, seen = [], set()
for p in sorted((folder / "tests").glob("*.json")):
    if p.name == "assertions.json":
        continue
    try:
        for t in json.loads(p.read_text()):
            if t.get("id") and t["id"] not in seen:
                seen.add(t["id"])
                tests.append(t)
    except json.JSONDecodeError as e:
        print(f"BAD {p.name}: {e}")
groups = [p for p in (folder / "tests").glob("*.json") if p.name != "assertions.json"]
if not groups:
    print("KEPT no group files; tests/assertions.json left as it is")
    sys.exit(0)
(folder / "tests" / "assertions.json").write_text(json.dumps(tests, indent=1, ensure_ascii=False) + "\n")
print(f"OK {len(tests)} tests merged")
