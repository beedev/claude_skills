#!/usr/bin/env python3
"""The lead's bookkeeping for an approved planner run made area by area (run.js; Elixa
docs/elixa/COWORK-SHAPE-PLANNER-BUILDER-DESIGN-2026-12-12.md section 3). No model: the lead calls it.

Usage, from the project folder:
  run_state.py load <run key> [--approved-by NAME] [--own id,id]
      Refuse a stale plan (an input changed since the plan was made: the same fingerprints the planner wrote, from
      fingerprint.py), mark plan.json approved, and print one JSON line: the produced deliverables grouped by area,
      the review target of each, and what the run should not do itself. --own: deliverables this run already made
      (a resume); a changed fingerprint on one of their outputs is this run's own work, never "stale".
  run_state.py merge-designs
      Join docs/deliverables/feature-designs/index.parts/*.json (one per design writer) and _shape.json (the delivery
      author's complex features and key flows) into index.json, the layout feature-design.md describes.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from fingerprint import combine, fingerprint  # noqa: E402

SKILL = os.path.dirname(HERE)

# The four areas (design section 3). A deliverable not named here goes to its catalog phase's area as a "solo".
AREAS = {
    "requirements": ["scope-read", "user-personas", "excel-stories", "requirements-intake", "stories-from-documents",
                     "requirements-validation", "prototype-stories", "req-coverage"],
    "foundation": ["nfr-baseline", "architecture-generate", "data-model-generate", "api-contracts"],
    "experience": ["prototype-generate"],
    "delivery": ["traceability-register", "delivery-plan", "feature-designs", "demo-script", "architecture-deck"],
}
PHASE_AREA = {"setup": "requirements", "inputs": "requirements", "analysis": "requirements",
              "architecture": "foundation", "design": "experience", "planning": "delivery", "reports": "delivery",
              "publish": "delivery"}
SCRIPTED = {"register", "pack"}          # the lead runs their scripts (build_register.py, build_start_page.py)
CLASSIC_ONLY = {"prototype-refresh"}     # the Figma intake: made by the classic planner.js run


def _catalog():
    with open(os.path.join(SKILL, "catalog.json")) as f:
        return {d["id"]: d for d in json.load(f)["deliverables"]}


def _read(path):
    with open(path) as f:
        return json.load(f)


def load(run_key, approved_by="", own=()):
    runs = (_read(".elixa/planner.json").get("paths") or {}).get("runs", ".elixa/planner/runs") \
        if os.path.exists(".elixa/planner.json") else ".elixa/planner/runs"
    rdir = os.path.join(runs, run_key)
    plan, inputs = _read(os.path.join(rdir, "plan.json")), _read(os.path.join(rdir, "inputs.json"))
    cat = _catalog()
    own_outputs = []
    for d in own:
        for o in (cat.get(d) or {}).get("outputs", []):
            own_outputs.append(o.replace("<runId>", run_key).rstrip("/"))

    def mine(ref):
        r = ref.rstrip("/")
        return any(r == o or r.startswith(o + "/") or o.startswith(r + "/") for o in own_outputs)

    now, changed = [], []
    for i in inputs.get("inputs", []):
        for ref, fp in [(i.get("ref"), i.get("fingerprint"))] + [(e.get("ref"), e.get("fingerprint"))
                                                                 for e in i.get("extraRefs") or []]:
            if not ref or not fp:
                continue
            cur = fingerprint(ref) if os.path.exists(ref) else ""
            if cur != fp and not mine(ref):
                changed.append(ref)
            now.append(fp if mine(ref) else cur)
    stale = bool(changed)
    if not stale and plan.get("inputsFingerprint") and combine(now) != plan["inputsFingerprint"] and not own:
        stale, changed = True, ["(the combined fingerprint differs)"]
    out = {"ok": not stale, "stale": stale, "changed": changed, "areas": {a: [] for a in AREAS}, "solo": {},
           "scripted": [], "classic_only": [], "review": {}, "reuse": [], "blocked": [], "skip": [], "moved": []}
    for d in plan.get("deliverables", []):
        did, dec = d.get("id"), d.get("decision")
        moved = (cat.get(did) or {}).get("movedTo")
        if dec == "produce" and moved:
            # its producer is no longer the planner (Elixa DOCUMENTS-AGGREGATOR-DESIGN-2026-12-13: one producer per role):
            # a plan approved before the move, resumed after it, must not make it (CRM rerun 5 resumed its old plan
            # and started prototype-generate again). Not made, whatever the plan says; Elixa records it skipped.
            out["moved"].append({"id": did, "to": moved})
            continue
        if dec != "produce":
            out.setdefault(dec, []).append(did)
            continue
        out["review"][did] = d.get("review") or (cat.get(did) or {}).get("review")
        out.setdefault("prompts", {})[did] = (cat.get(did) or {}).get("prompt")
        if did in SCRIPTED:
            out["scripted"].append(did)
        elif did in CLASSIC_ONLY:
            out["classic_only"].append(did)
        else:
            area = next((a for a, ids in AREAS.items() if did in ids), None)
            if area:
                out["areas"][area].append(did)
            else:
                a = PHASE_AREA.get((cat.get(did) or {}).get("phase"), "delivery")
                out["solo"].setdefault(a, []).append(did)
    if not stale:
        plan.update({"approved": True, "approvedBy": approved_by or plan.get("approvedBy", "")})
        with open(os.path.join(rdir, "plan.json"), "w") as f:
            json.dump(plan, f, indent=2)
    return out


def merge_designs(root="."):
    base = os.path.join(root, "docs/deliverables/feature-designs")
    shape_p = os.path.join(base, "index.parts", "_shape.json")
    shape = _read(shape_p) if os.path.exists(shape_p) else {}
    idx = {"stories": [], "designs": [], "notComplex": list(shape.get("notComplex") or []),
           "keyFlows": list(shape.get("keyFlows") or [])}
    seen = set()
    for p in sorted(glob.glob(os.path.join(base, "index.parts", "*.json"))):
        if p == shape_p:
            continue
        part = _read(p)
        for s in part.get("stories") or []:
            if s.get("story") not in seen:
                seen.add(s.get("story"))
                idx["stories"].append(s)
        idx["designs"] += [d for d in part.get("designs") or [] if d.get("id") not in {x["id"] for x in idx["designs"]}]
        idx["notComplex"] += [n for n in part.get("notComplex") or []
                              if n.get("story") not in {x.get("story") for x in idx["notComplex"]}]
    with open(os.path.join(base, "index.json"), "w") as f:
        json.dump(idx, f, indent=2)
    return {"ok": True, "stories": len(idx["stories"]), "designs": len(idx["designs"]),
            "keyFlows": len(idx["keyFlows"])}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "load" and len(argv) >= 2:
        by = argv[argv.index("--approved-by") + 1] if "--approved-by" in argv else ""
        own = argv[argv.index("--own") + 1].split(",") if "--own" in argv else []
        out = load(argv[1], by, [o for o in own if o])
    elif argv[0] == "merge-designs":
        out = merge_designs()
    else:
        print(__doc__)
        return 2
    print(json.dumps(out))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
