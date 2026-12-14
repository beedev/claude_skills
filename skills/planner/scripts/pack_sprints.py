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

Outside services: gates last, enablers with their first story (Bharath 2026-12-14; Elixa
docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md section 4). The order's top-level `services` classifies each service
the app does not own: `{"name", "kind": "gate" | "enabler", "why", "keys": [env names]}`. A gate blocks access to
the app (an enterprise sign-in, single sign-on, a VPN): the story that `connects` it is built LAST, in the last
sprint, and the stories that need it are built against the foundation's stand-in (the need is kept in
build-waves.json as `stand_in`, not as an order). An enabler makes one feature work (an AI model, web search,
payments): it is wired by the first story that `uses` it (lowest wave, then plan order), named in build-waves.json
`wires` and in the plan with the wave by which its keys are needed. The old meaning of `"outside": true` (any outside
service, AI included, built last) is refused: a story order that marks a story outside, connects or uses a service
and has no `services` list fails, and so does `outside` without `connects`.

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
    """The stories that connect a gate: built last."""
    return {s["id"] for s in stories if s.get("connects") or s.get("outside")}


def check_services(order: dict) -> list:
    """What is wrong with the order's services and the stories' connects / uses: [problem], [] when right."""
    stories = order.get("stories") or []
    marked = [s["id"] for s in stories if s.get("outside") or s.get("connects") or s.get("uses")]
    services = order.get("services")
    if services is None:
        return ([f"stories {', '.join(marked)} name outside services but the order has no \"services\" list: classify "
                 "each service as a gate (blocks access to the app, connected last) or an enabler (makes one feature "
                 "work, wired with its first story)"] if marked else [])
    bad, kinds = [], {}
    for v in services if isinstance(services, list) else []:
        name, kind = str((v or {}).get("name") or ""), (v or {}).get("kind")
        if not name or kind not in ("gate", "enabler"):
            bad.append(f"service {name or '?'}: kind must be gate or enabler, not {kind!r}")
        elif name in kinds:
            bad.append(f"service {name} is listed twice")
        else:
            kinds[name] = kind
    if not isinstance(services, list):
        bad.append("\"services\" must be a list")
    for s in stories:
        c, uses = s.get("connects"), list(s.get("uses") or [])
        if s.get("outside") and not c:
            bad.append(f"{s['id']} is marked outside but names no gate in \"connects\" (an enabler is not outside: "
                       "list it in \"uses\")")
        if c and kinds.get(c) != "gate":
            bad.append(f"{s['id']} connects {c}, which is not a gate in \"services\"")
        for u in uses:
            if kinds.get(u) != "enabler":
                bad.append(f"{s['id']} uses {u}, which is not an enabler in \"services\"")
        if c and uses:
            bad.append(f"{s['id']} connects a gate and uses an enabler: split it into two stories")
    for name, kind in kinds.items():
        if kind == "gate" and not any(s.get("connects") == name for s in stories):
            bad.append(f"gate {name}: no story connects it")
    return bad


def service_plan(order: dict) -> list:
    """Each service with where it lands: a gate at its connecting stories' wave (last); an enabler at its first story
    (lowest wave, then plan order). [{name, kind, why, keys, stories, first_story, wave}], in the order listed."""
    stories = order.get("stories") or []
    by = waves(stories)
    wave_of = {k: w for w, ks in by.items() for k in ks}
    pos = {s["id"]: i for i, s in enumerate(stories)}
    out = []
    for v in order.get("services") or []:
        name = v["name"]
        users = [s["id"] for s in stories
                 if (s.get("connects") == name if v["kind"] == "gate" else name in (s.get("uses") or []))]
        first = min(users, key=lambda k: (wave_of[k], pos[k])) if users else None
        out.append({"name": name, "kind": v["kind"], "why": v.get("why") or "", "keys": list(v.get("keys") or []),
                    "stories": users, "first_story": first, "wave": wave_of.get(first) if first else None})
    return out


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


def waves_section(stories: list, titles: dict, services: list = ()) -> str:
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
    gates = [v for v in services if v["kind"] == "gate"]
    enablers = [v for v in services if v["kind"] == "enabler"]
    if gates:
        lines.append("- **Gates, connected last against the foundation's stand-in until then** (they block access to "
                     "the app): " + "; ".join(f"{v['name']} by {', '.join(v['stories'])} (wave {v['wave']})"
                                             for v in gates) + ".")
    elif out:
        lines.append("- **Outside services, built last against a stand-in until then:** "
                     + ", ".join(k + (f" ({titles[k]})" if titles.get(k) and titles[k] != k else "") for k in sorted(out)) + ".")
    if enablers:
        lines.append("- **Enablers, wired with the first story that uses them** (behind the foundation's seam; the app "
                     "stays up without them): " + "; ".join(
                         f"{v['name']} by {v['first_story']} (wave {v['wave']})" if v["first_story"]
                         else f"{v['name']}: no story uses it" for v in enablers) + ".")
    sched = {}
    for v in services:
        if v["wave"] and v["keys"]:
            sched.setdefault(v["wave"], []).append(f"{', '.join(v['keys'])} ({v['name']})")
    if sched:
        lines.append("- **Keys needed, by wave** (a person puts them in `.env` before the wave starts; without one the "
                     "story is built against the stand-in and recorded not proven): "
                     + "; ".join(f"wave {w}: {', '.join(x)}" for w, x in sorted(sched.items())) + ".")
    lines.append("")
    for w, ks in by.items():
        lines.append(f"- **Wave {w}** ({len(ks)}): {', '.join(ks)}")
    return "\n".join(lines) + "\n"


def waves_json(stories: list, services: list = ()) -> dict:
    by = waves(stories)
    out = _outside(stories)
    wave_of = {k: w for w, ks in by.items() for k in ks}
    wires = {}
    for v in services:
        if v["kind"] == "enabler" and v["first_story"]:
            wires.setdefault(v["first_story"], []).append(v["name"])
    return {"waves": [{"wave": w, "stories": ks} for w, ks in by.items()],
            "longest_chain": longest_chain(stories),
            "services": list(services),
            "stories": [{"id": s["id"], "wave": wave_of[s["id"]], "area": s.get("area") or "",
                         "needs": ordering_needs(stories)[s["id"]],
                         "stand_in": [n for n in (s.get("needs") or []) if n in out],
                         "outside": s["id"] in out, "connects": s.get("connects"),
                         "uses": list(s.get("uses") or []), "wires": wires.get(s["id"], [])} for s in stories]}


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
    bad = check_services(order)
    if bad:
        for b in bad:
            print(f"FAIL {b}")
        return 1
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
    services = service_plan(order)
    plan_p.write_text(write_plan(text, waves_section(stories, titles, services), "Build waves"))
    by = waves(stories)
    (plan_p.parent / "build-waves.json").write_text(json.dumps(waves_json(stories, services), indent=1) + "\n")
    for v in services:
        if v["kind"] == "enabler" and not v["first_story"]:
            print(f"WARN enabler {v['name']}: no story uses it")
    print(json.dumps({"sprints": len(sprints), "stories": sum(len(s["stories"]) for s in sprints), "size": size,
                      "waves": len(by), "widest": max((len(v) for v in by.values()), default=0),
                      "longest_chain": len(longest_chain(stories))}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
