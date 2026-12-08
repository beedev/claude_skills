#!/usr/bin/env python3
"""Pack the register's stories into sprints: the "## Sprints" section of the delivery plan, written by a script.

Why (Elixa docs/elixa/LEAN-BUILD-DESIGN-2026-12-08.md section 2.1). A slice is a story; the demo is the increment's
pull request, so the plan no longer cuts thin demoable slices. Until 2026-12-08 the planner hand-cut slices of one to
seven stories and each was one sprint, so a small increment paid a sprint's fixed cost (session, sprint test,
approval) many times over. Packing is arithmetic, not judgment: the planner states each story's dependencies; this
script fills sprints of up to the sprint size (Setup, "Sprints and testing"), dependencies first, stories of one
area together.

    python3 pack_sprints.py [order] [plan] [board] [profile]

order:   default docs/deliverables/story-order.json, written by the planner (prompts/delivery-plan.md):
         {"stories": [{"id": "DR-004", "needs": ["DR-001"], "area": "EP-02"}, ...]} in the order to build them when
         nothing else decides; "area" is the epic (or module) the story belongs to.
plan:    default docs/deliverables/delivery-plan.md. Its "## Sprints" section is replaced (added when missing); the
         rest of the file is kept.
board:   default .elixa/board-slices.json (/planner run step 2). A sprint the board has approved or started keeps its
         number and its rows; new sprints are numbered after the highest key there and in the plan. Stories of a
         planned sprint not started yet are packed again (the sprint-size dial says so when changed).
profile: default .elixa/planner.json; "sprints".sprintSize (1 to 12, default 12) is written there by Elixa.

Each sprint is a `### SL-nn` section with the three contract lines Elixa reads (prompts/delivery-plan.md; the
parser is codeloom/core/planner/requirements.py `parse_plan`, checked by scripts/plan_check.py). The key keeps its
old name: Elixa's board, gate and builder treat SL-nn as the sprint.

Exit 0 written, 1 a story's dependency cannot be met (a cycle, or a need on an unknown story: named), 2 the inputs
could not be read. Prints one JSON line {sprints, stories, size}.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ORDER = "docs/deliverables/story-order.json"
PLAN = "docs/deliverables/delivery-plan.md"
BOARD = ".elixa/board-slices.json"
PROFILE = ".elixa/planner.json"
REGISTER = "docs/requirements/register.json"     # the stories' titles, for the sprint headings
MAX_SIZE = 12
_SL = re.compile(r"^SL-(\d+)$")


def _num(key: str) -> int:
    m = _SL.match(key or "")
    return int(m.group(1)) if m else 0


def sprint_size(profile: dict) -> int:
    try:
        return max(1, min(MAX_SIZE, int(((profile or {}).get("sprints") or {}).get("sprintSize") or MAX_SIZE)))
    except (TypeError, ValueError):
        return MAX_SIZE


def build_order(stories: list) -> list:
    """The stories in an order where every story comes after what it needs; among the ready ones the given order
    wins, with a story of the area just placed first (stories of one area stay together). Raises ValueError naming a
    cycle or an unknown need."""
    ids = [s["id"] for s in stories]
    known = set(ids)
    needs = {s["id"]: [n for n in dict.fromkeys(s.get("needs") or []) if n != s["id"]] for s in stories}
    bad = [f"{k} needs {n}" for k, ns in needs.items() for n in ns if n not in known]
    if bad:
        raise ValueError("a need names a story the order does not hold: " + "; ".join(bad))
    area = {s["id"]: s.get("area") or "" for s in stories}
    done: list = []
    placed: set = set()
    last_area = None
    while len(done) < len(ids):
        ready = [k for k in ids if k not in placed and all(n in placed for n in needs[k])]
        if not ready:
            raise ValueError("these stories need each other (a cycle): "
                             + ", ".join(k for k in ids if k not in placed))
        pick = next((k for k in ready if area[k] == last_area), ready[0])
        done.append(pick)
        placed.add(pick)
        last_area = area[pick]
    return done


def pack(stories: list, board: dict, size: int) -> list:
    """[{key, stories, needs: [earlier sprint keys], kept}] for the plan: kept sprints first (as the board has them),
    then the remaining stories in build order, `size` to a sprint. A story's sprint never comes before the sprint of a
    story it needs (a need inside the same sprint is built first: the order within a sprint is the build order)."""
    kept = [s for s in (board.get("slices") or []) if (s.get("approved") or s.get("started")) and s.get("rows")]
    kept_of = {r: s["key"] for s in kept for r in s["rows"]}
    order = [k for k in build_order(stories) if k not in kept_of]
    needs = {s["id"]: list(s.get("needs") or []) for s in stories}
    top = max([_num(s.get("key")) for s in board.get("slices") or []] + [0])
    out = [{"key": s["key"], "stories": list(s["rows"]), "kept": True} for s in sorted(kept, key=lambda s: _num(s["key"]))]
    current: list = []
    for k in order:
        if len(current) >= size:
            out.append({"key": f"SL-{top + 1:02d}", "stories": current, "kept": False})
            top += 1
            current = []
        current.append(k)
    if current:
        out.append({"key": f"SL-{top + 1:02d}", "stories": current, "kept": False})
    where = {k: sp["key"] for sp in out for k in sp["stories"]}
    for sp in out:
        sp["needs"] = sorted({where[n] for k in sp["stories"] for n in needs.get(k, []) if n in where
                              and where[n] != sp["key"]}, key=_num)
    return out


def section(sprints: list, titles: dict) -> str:
    lines = ["## Sprints", "",
             "Packed by scripts/pack_sprints.py from docs/deliverables/story-order.json: up to the sprint size set in "
             "Elixa (Setup, Sprints and testing), dependencies first, stories of one area together. A sprint already "
             "approved or started keeps its stories. The demo is the increment's pull request.", ""]
    for sp in sprints:
        first = [titles.get(k) or k for k in sp["stories"][:3]]
        lines += [f"### {sp['key']} {first[0] if first else 'Sprint'}" + (" and more" if len(sp["stories"]) > 1 else ""),
                  f"- **Stories:** {', '.join(sp['stories'])}",
                  f"- **Needs first:** {', '.join(sp['needs']) + '.' if sp['needs'] else 'nothing.'}",
                  f"- **Shown at the end:** {len(sp['stories'])} stories built and tested: "
                  + "; ".join(first) + ("; …" if len(sp["stories"]) > 3 else "") + ".",
                  ""]
    return "\n".join(lines)


def write_plan(plan_text: str, new_section: str) -> str:
    """Replace the "## Sprints" section (to the next "## " heading), or add it at the end."""
    m = re.search(r"^## Sprints\s*$", plan_text, re.M)
    if not m:
        return plan_text.rstrip() + "\n\n" + new_section.rstrip() + "\n"
    end = re.search(r"^## (?!#)", plan_text[m.end():], re.M)
    tail = plan_text[m.end() + end.start():] if end else ""
    return plan_text[:m.start()] + new_section.rstrip() + "\n" + ("\n" + tail if tail else "")


def main(argv: list) -> int:
    order_p, plan_p, board_p, prof_p = (Path(a) for a in (argv + [ORDER, PLAN, BOARD, PROFILE][len(argv):]))
    try:
        order = json.loads(order_p.read_text())
        stories = order["stories"]
        assert isinstance(stories, list) and all(isinstance(s, dict) and s.get("id") for s in stories)
        board = json.loads(board_p.read_text()) if board_p.is_file() else {}
        profile = json.loads(prof_p.read_text()) if prof_p.is_file() else {}
        plan_text = plan_p.read_text() if plan_p.is_file() else "# Delivery plan\n"
    except (OSError, ValueError, KeyError, AssertionError) as e:
        print(f"the inputs could not be read: {e}", file=sys.stderr)
        return 2
    size = sprint_size(profile)
    try:
        sprints = pack(stories, board, size)
    except ValueError as e:
        print(f"FAIL {e}")
        return 1
    titles = {s["id"]: s.get("title") for s in stories}
    try:                                    # the register's titles when the order has none
        reg = json.loads(Path(REGISTER).read_text())
        for it in (reg.get("items") if isinstance(reg, dict) else reg) or []:
            if isinstance(it, dict) and it.get("id") and not titles.get(it["id"]):
                titles[it["id"]] = it.get("title")
    except (OSError, ValueError):
        pass
    plan_p.write_text(write_plan(plan_text, section(sprints, titles)))
    print(json.dumps({"sprints": len(sprints), "stories": sum(len(s["stories"]) for s in sprints), "size": size}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
