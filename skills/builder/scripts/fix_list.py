#!/usr/bin/env python3
"""The fix list of a build: every cause of a failing test, who acts on it, what was done, and why not when nothing was done.

    fix_list.py                       the list, and what still holds the next test
    fix_list.py done ID "what"        the session did it (a test-setup cause, or a test correction the tester could not put in)
    fix_list.py leave ID "why"        not fixed, with a reason a person can read
    fix_list.py park ID "why"         it depends on something outside our control: its tests are not run until that is there (builder.json parkedTests)

What is fixed and what is parked (Bharath, 26 Dec 2026): a failure that code can put right, functional or not, is fixed. A failure that neither the
code nor the test setup can change is parked with its reason: a browser this computer does not have, an account only the customer can open, the real
production. A fault of the app is never parked: when the app itself does wrong, it is `open`, `changed` or `left`.

Why (the CRM, 15 Dec 2026): Ask not finding a new contact failed in round 1. The fixes between rounds 2 and 3 were a hand-written list of 12 of
the 25 failing requirements; nobody saw that 13 were missing. A test correction the tester had worked out was "not applied (blocked)" and lost.
So crew.py writes this list in every fix cycle, and no test starts while an item is open (full_test.py, sprint_test.py).

An item: {id "2-C1", cycle, at, kind app|test|setup, row, cause, where, do, requirement, size, sure, tests, state, note}. States:
  open      nothing was done and nobody said why: it holds the next test
  changed   something went in: the next test shows whether it helps
  left      not fixed, the reason is in `note`
  parked    outside our control; shown as "not proven", never as failed and never as met
Kept in .elixa/sprints/<SPRINT>/fix-list.json, from the first cycle to the last.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

NAME = "fix-list.json"


def load(sdir: Path) -> list:
    try:
        got = json.loads((sdir / NAME).read_text()).get("items")
    except (OSError, ValueError, AttributeError):
        return []
    return [i for i in got or [] if isinstance(i, dict) and i.get("id")]


def save(sdir: Path, items: list) -> None:
    (sdir / NAME).write_text(json.dumps({"items": items}, indent=1) + "\n")


def add(sdir: Path, causes: list) -> list:
    """Adds one cycle's causes ({..., state, note}) and returns its items."""
    old = load(sdir)
    cycle = max((i.get("cycle") or 0 for i in old), default=0) + 1
    new = [{"id": f"{cycle}-{c['id']}", "cycle": cycle, "at": datetime.now().isoformat(timespec="seconds"),
            **{k: c.get(k) for k in ("kind", "row", "cause", "where", "do", "requirement", "size", "sure", "tests", "state", "note")}} for c in causes]
    save(sdir, old + new)
    return new


def holding(sdir: Path) -> list:
    """The items of the newest cycle that nobody acted on or explained: no test starts before they are settled."""
    items = load(sdir)
    last = max((i.get("cycle") or 0 for i in items), default=0)
    return [i for i in items if i.get("cycle") == last and i.get("state") == "open"]


def refusal(sdir: Path) -> str:
    """The words with which a test script refuses to start, or ''."""
    got = holding(sdir)
    me = Path(__file__).resolve()
    return (f"No test is started: {len(got)} cause(s) of the last failures have no result yet. Do each one, or give a reason a person can read:\n"
            + "".join(f"  {i['id']} ({i.get('kind')}{', ' + i['row'] if i.get('row') else ''}): {i.get('cause')}" + (f" [{i['note']}]" if i.get("note") else "")
                      + (f"\n      Do: {i['do']}" if i.get("do") else "") + "\n" for i in got)
            + f"Then: python3 {me} done ID \"what you did\"   or   python3 {me} leave ID \"why not\"\n"
              f"Or, when it depends on something outside our control: python3 {me} park ID \"what is missing\"") if got else ""


def main(argv: list) -> int:
    dirs = sorted((Path.cwd() / ".elixa" / "sprints").glob(f"*/{NAME}"), key=lambda p: p.stat().st_mtime)
    if not dirs:
        print("There is no fix list: no fix cycle has run.")
        return 2
    sdir = dirs[-1].parent
    items = load(sdir)
    if not argv:
        for i in items:
            print(f"{i['id']} {i.get('state')} ({i.get('kind')}{', ' + i['row'] if i.get('row') else ''}): {i.get('cause')}" + (f" [{i['note']}]" if i.get("note") else ""))
        print(refusal(sdir) or "Nothing holds the next test.")
        return 0
    if len(argv) != 3 or argv[0] not in ("done", "leave", "park"):
        print(__doc__)
        return 2
    mine = next((i for i in items if i["id"] == argv[1]), None)
    if mine is None or len(argv[2].split()) < 3:
        print(f"No item {argv[1]} in the list." if mine is None else "Say it in a sentence a person understands.")
        return 2
    if argv[0] == "park":
        keys = {f"{m[1]} {m[2]}" for t in mine.get("tests") or [] if (m := re.match(r"([A-Z]{2,3}-\d{1,4})\.spec\.\w+::(AC-\d+)", t))}
        if mine.get("kind") == "app" or not keys:
            print("A fault of the app is not parked: fix it, or leave it with the reason." if keys else "Its tests name no requirement's criterion: leave it with the reason.")
            return 2
        f = Path.cwd() / ".elixa" / "builder.json"
        profile = json.loads(f.read_text())
        profile.setdefault("parkedTests", {}).update({k: argv[2].strip() for k in sorted(keys)})
        f.write_text(json.dumps(profile, indent=1, ensure_ascii=False) + "\n")
        print(f"Not run from now on: {', '.join(sorted(keys))}. Take it out of builder.json parkedTests when what it needs is there.")
    mine.update(state={"done": "changed", "leave": "left", "park": "parked"}[argv[0]], note=argv[2].strip())
    save(sdir, items)
    print(f"{mine['id']}: {mine['state']}. {len(holding(sdir))} still hold the next test.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
