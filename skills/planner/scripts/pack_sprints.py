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

Built at the same time (Bharath 2026-12-14, Elixa docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md). The builder no
longer builds one sprint after another: several helpers build stories at once, each story as soon as everything it
needs is built. The plan says which, so a person sees and approves it: a "## Build waves" section (each story's
wave: 1 + the highest wave of what it needs; the longest chain, the floor no number of helpers beats) and
docs/deliverables/build-waves.json for the builder.

Outside services last (Bharath 2026-12-14: "you cannot develop login first; a dummy login, finish everything, then
integrate the enterprise login"). A story the order marks `"outside": true` (it connects an enterprise sign-in, a
payment or an AI provider) is built LAST: the foundation gives the app a stand-in behind the same interface, so a
story that needs it is built against the stand-in (the need is kept in build-waves.json as `stand_in`, not as an
order). It goes in the last sprint.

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


def _outside(stories: list) -> set:
    return {s["id"] for s in stories if s.get("outside")}


def ordering_needs(stories: list) -> dict:
    """The needs that order the build: a need on an outside story is met by the foundation's stand-in."""
    out = _outside(stories)
    return {s["id"]: [n for n in dict.fromkeys(s.get("needs") or []) if n != s["id"] and n not in out]
            for s in stories}


def waves(stories: list) -> dict:
    """{wave: [ids]}: a story's wave is 1 + the highest wave of the stories it needs (outside stories: one wave after
    every other). Call after build_order has checked the needs."""
    needs = ordering_needs(stories)
    out = _outside(stories)
    w: dict = {}

    def of(k):
        if k not in w:
            w[k] = 1 + max([of(n) for n in needs[k]], default=0)
        return w[k]
    for s in stories:
        if s["id"] not in out:
            of(s["id"])
    last = max(w.values(), default=0)
    for s in stories:
        if s["id"] in out:
            w[s["id"]] = max([last] + [w[n] for n in needs[s["id"]] if n in w]) + 1
    by: dict = {}
    for s in stories:
        by.setdefault(w[s["id"]], []).append(s["id"])
    return dict(sorted(by.items()))


def longest_chain(stories: list) -> list:
    """The longest chain of needs, first to last (outside stories excluded): the critical path."""
    needs = ordering_needs(stories)
    out = _outside(stories)
    memo: dict = {}

    def chain(k):
        if k not in memo:
            best = max((chain(n) for n in needs[k]), key=len, default=[])
            memo[k] = best + [k]
        return memo[k]
    return max((chain(s["id"]) for s in stories if s["id"] not in out), key=len, default=[])


def build_order(stories: list) -> list:
    """The stories in an order where every story comes after what it needs; among the ready ones the given order
    wins, with a story of the area just placed first (stories of one area stay together). Raises ValueError naming a
    cycle or an unknown need."""
    ids = [s["id"] for s in stories]
    known = set(ids)
    raw = {s["id"]: [n for n in dict.fromkeys(s.get("needs") or []) if n != s["id"]] for s in stories}
    bad = [f"{k} needs {n}" for k, ns in raw.items() for n in ns if n not in known]
    if bad:
        raise ValueError("a need names a story the order does not hold: " + "; ".join(bad))
    out = _outside(stories)
    needs = ordering_needs(stories)
    ids = [k for k in ids if k not in out] + [k for k in ids if k in out]      # outside stories last
    area = {s["id"]: s.get("area") or "" for s in stories}
    done: list = []
    placed: set = set()
    last_area = None
    while len(done) < len(ids):
        ready = [k for k in ids if k not in placed and all(n in placed for n in needs[k])
                 and (k not in out or all(j in placed for j in ids if j not in out))]   # outside: after all else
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
    needs = ordering_needs(stories)
    out_ids = _outside(stories)
    top = max([_num(s.get("key")) for s in board.get("slices") or []] + [0])
    out = [{"key": s["key"], "stories": list(s["rows"]), "kept": True} for s in sorted(kept, key=lambda s: _num(s["key"]))]
    current: list = []
    for k in order:
        if len(current) >= size or (k in out_ids and current and current[-1] not in out_ids):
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


def waves_section(stories: list, titles: dict) -> str:
    by = waves(stories)
    chain = longest_chain(stories)
    out = _outside(stories)
    lines = ["## Build waves", "",
             "Written by scripts/pack_sprints.py from the same order. The builder builds several stories at once: a "
             "story starts as soon as every story it needs is built, so the stories of one wave can be built at the "
             "same time. Sprints stay the delivery increments; waves are how the build runs.", "",
             f"- **Size:** {sum(len(v) for v in by.values())} stories in {len(by)} waves; the widest holds "
             f"{max((len(v) for v in by.values()), default=0)}.",
             f"- **The longest chain** ({len(chain)} stories, the floor no number of helpers beats): "
             + (" → ".join(chain) if chain else "none") + "."]
    if out:
        lines.append("- **Outside services, built last against a stand-in until then:** "
                     + ", ".join(k + (f" ({titles[k]})" if titles.get(k) and titles[k] != k else "") for k in sorted(out)) + ".")
    lines.append("")
    for w, ks in by.items():
        lines.append(f"- **Wave {w}** ({len(ks)}): {', '.join(ks)}")
    return "\n".join(lines) + "\n"


def waves_json(stories: list) -> dict:
    by = waves(stories)
    out = _outside(stories)
    wave_of = {k: w for w, ks in by.items() for k in ks}
    return {"waves": [{"wave": w, "stories": ks} for w, ks in by.items()],
            "longest_chain": longest_chain(stories),
            "stories": [{"id": s["id"], "wave": wave_of[s["id"]], "area": s.get("area") or "",
                         "needs": ordering_needs(stories)[s["id"]],
                         "stand_in": [n for n in (s.get("needs") or []) if n in out],
                         "outside": s["id"] in out} for s in stories]}


def write_plan(plan_text: str, new_section: str, heading: str = "Sprints") -> str:
    """Replace the "## <heading>" section (to the next "## " heading), or add it at the end."""
    m = re.search(rf"^## {heading}\s*$", plan_text, re.M)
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
    text = write_plan(plan_text, section(sprints, titles))
    plan_p.write_text(write_plan(text, waves_section(stories, titles), "Build waves"))
    by = waves(stories)
    (plan_p.parent / "build-waves.json").write_text(json.dumps(waves_json(stories), indent=1) + "\n")
    print(json.dumps({"sprints": len(sprints), "stories": sum(len(s["stories"]) for s in sprints), "size": size,
                      "waves": len(by), "widest": max((len(v) for v in by.values()), default=0),
                      "longest_chain": len(longest_chain(stories))}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
