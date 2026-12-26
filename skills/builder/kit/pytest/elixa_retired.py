"""A pytest plugin: leaves out the tests named by $RETIRED_GREP (Elixa's builder; sprint_test.py and full_test.py set it).

The pattern is one regular expression over a test's title: "<file> ... AC-n ... @needs-production". Playwright takes it as
--grep-invert; pytest's -k takes no regular expression, so a first test round once ran no acceptance test at all (26 Dec
2026). Used by the project's acceptance and regression commands:

    PYTHONPATH="$ELIXA_PYTEST${PYTHONPATH:+:$PYTHONPATH}" python -m pytest -p elixa_retired tests/acceptance/$SPRINT

A test's title here is its file, class, name and docstring. A Python name cannot hold "-", so test_AC_1_... reads as AC-1.
"""
import os
import re


def title(item) -> str:
    words = f"{item.nodeid} {getattr(getattr(item, 'obj', None), '__doc__', '') or ''}".replace("_", " ")
    words = re.sub(r"\b(AC|[A-Z]{2,3}) (\d+)\b", r"\1-\2", words)
    return " ".join(words.split())


def pytest_collection_modifyitems(config, items):
    pattern = os.environ.get("RETIRED_GREP")
    if not pattern:
        return
    out = [i for i in items if re.search(pattern, title(i))]
    if out:
        config.hook.pytest_deselected(items=out)
        gone = {id(i) for i in out}
        items[:] = [i for i in items if id(i) not in gone]
