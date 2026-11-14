#!/usr/bin/env python3
"""Compare two Figma snapshots of a project's Figma "Prototype" page and say what changed.

A snapshot is a folder with:
  outline.xml  - get_metadata output for the page (every layer: id, type, name, x, y, w, h, hidden)
  edges.json   - prototype links between top-level frames: {"edges": [{"from", "to", "kind", "count"}]}

Figma names a text layer after its text, so a changed text-layer name means changed copy.

Usage:
  python3 tools/pipeline/figma_diff.py <old_snapshot_dir> <new_snapshot_dir> <out_dir>
Writes <out_dir>/figma-diff.json (for the pipeline) and <out_dir>/figma-diff.md (for people).
Each changed frame is mapped to its prototype route and screen file, so the update stage
knows exactly which files to touch.
"""
import os
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()  # the project folder, not this skill
PROJECT = os.environ.get("PLANNER_PROJECT_NAME") or (json.loads((ROOT / ".elixa" / "planner.json").read_text()).get("projectName")
           if (ROOT / ".elixa" / "planner.json").is_file() else None) or "the project"
PROTO = ROOT / "prototype"
NODE = re.compile(r'^(\s*)<(\w[\w-]*) id="([^"]+)" name="([^"]*)" x="([^"]+)" y="([^"]+)" '
                  r'width="([^"]+)" height="([^"]+)"([^>]*?)(/?)>')
MOVE_PX = 8  # geometry changes smaller than this are noise


def parse_outline(path):
    """Return {frame_id: {"name", "order", "nodes": {id: {...}}}} for top-level frames."""
    frames, stack, current = {}, [], None
    order = 0
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        if s.startswith("</"):
            if stack:
                stack.pop()
            continue
        m = NODE.match(line)
        if not m:
            continue
        indent, typ, nid, name, x, y, w, h, rest, selfclose = m.groups()
        name = html.unescape(name)
        depth = len(indent) // 2
        hidden = 'hidden="true"' in rest or (bool(stack) and stack[-1])
        if depth == 1:
            current = nid
            frames[nid] = {"name": name, "order": order, "nodes": {}}
            order += 1
        if current and depth >= 1:
            frames[current]["nodes"][nid] = {
                "type": typ, "name": name, "hidden": hidden,
                "box": tuple(round(float(v)) for v in (x, y, w, h)),
            }
        if not selfclose:
            stack.append(hidden)
    return frames


def route_map():
    """Map Figma frame id -> (route, screen file) from the screen files' `figma: '<id>'` fields."""
    out = {}
    for f in sorted((PROTO / "screens").glob("*.js")):
        src = f.read_text()
        for m in re.finditer(r"PE\.(?:screen|overlay)\('([\w-]+)',\s*\{[^}]*?figma:\s*'([\d:]+)'", src, re.S):
            out[m.group(2)] = (m.group(1), f"prototype/screens/{f.name}")
    # Some files register screens in loops, so also read the route table in BUILD-GUIDE.md
    # ("| # | route | Figma node | ..."), and find the file that mentions the route id.
    sources = {f.name: f.read_text() for f in (PROTO / "screens").glob("*.js")}
    for m in re.finditer(r"^\|\s*\d+\s*\|\s*([\w-]+)[^|]*\|\s*([\d]+:[\d]+)\s*\|", (PROTO / "BUILD-GUIDE.md").read_text(), re.M):
        route, node = m.group(1), m.group(2)
        if node in out:
            continue
        hits = [n for n, s in sources.items() if f"'{route}'" in s or f'"{route}"' in s]
        hits = hits or [n for n, s in sources.items() if f"'{node}'" in s]  # route built in code, e.g. 'p28-' + tab
        if hits:
            out[node] = (route, f"prototype/screens/{hits[0]}")
    return out


def texts(frame):
    return Counter(n["name"] for n in frame["nodes"].values() if n["type"] == "text" and not n["hidden"])


def diff_frame(old, new):
    changes = {}
    ot, nt = texts(old), texts(new)
    added, removed = list((nt - ot).elements()), list((ot - nt).elements())
    if added:
        changes["text_added"] = added
    if removed:
        changes["text_removed"] = removed
    on, nn = old["nodes"], new["nodes"]
    changes_nodes = {"layers_added": [], "layers_removed": [], "visibility": [], "moved_or_resized": []}
    for nid, n in nn.items():
        if nid not in on:
            changes_nodes["layers_added"].append(f'{n["type"]} "{n["name"]}" ({nid})')
            continue
        o = on[nid]
        if o["hidden"] != n["hidden"]:
            changes_nodes["visibility"].append(f'"{n["name"]}" ({nid}) {"hidden" if n["hidden"] else "shown"}')
        if any(abs(a - b) >= MOVE_PX for a, b in zip(o["box"], n["box"])):
            changes_nodes["moved_or_resized"].append(f'"{n["name"]}" ({nid}) {o["box"]} -> {n["box"]}')
    for nid, o in on.items():
        if nid not in nn:
            changes_nodes["layers_removed"].append(f'{o["type"]} "{o["name"]}" ({nid})')
    changes.update({k: v for k, v in changes_nodes.items() if v})
    return changes


def edge_set(path, frames):
    data = json.loads(Path(path).read_text()) if Path(path).exists() else {"edges": []}
    return {(e["from"], e["to"], e["kind"]) for e in data.get("edges", [])}


def main(old_dir, new_dir, out_dir):
    old_dir, new_dir, out_dir = Path(old_dir), Path(new_dir), Path(out_dir)
    old, new = parse_outline(old_dir / "outline.xml"), parse_outline(new_dir / "outline.xml")
    routes = route_map()
    name_of = lambda fid: (new.get(fid) or old.get(fid) or {"name": fid})["name"]

    result = {"old": str(old_dir), "new": str(new_dir), "frames_added": [], "frames_removed": [],
              "frames_renamed": [], "frames_changed": [], "links_added": [], "links_removed": [],
              "files_to_update": []}
    for fid in new.keys() - old.keys():
        result["frames_added"].append({"id": fid, "name": new[fid]["name"]})
    for fid in old.keys() - new.keys():
        r = routes.get(fid)
        result["frames_removed"].append({"id": fid, "name": old[fid]["name"], "route": r and r[0], "file": r and r[1]})
    for fid in old.keys() & new.keys():
        r = routes.get(fid)
        if old[fid]["name"] != new[fid]["name"]:
            result["frames_renamed"].append({"id": fid, "old": old[fid]["name"], "new": new[fid]["name"]})
        ch = diff_frame(old[fid], new[fid])
        if ch:
            result["frames_changed"].append({"id": fid, "name": new[fid]["name"], "route": r and r[0],
                                             "file": r and r[1], "changes": ch})

    oe, ne = edge_set(old_dir / "edges.json", old), edge_set(new_dir / "edges.json", new)
    if (new_dir / "edges.json").exists():
        for f, t, k in sorted(ne - oe):
            result["links_added"].append({"from": name_of(f), "to": name_of(t) if t != "CLOSE" else "CLOSE", "kind": k,
                                          "from_route": (routes.get(f) or [None])[0]})
        for f, t, k in sorted(oe - ne):
            result["links_removed"].append({"from": name_of(f), "to": name_of(t) if t != "CLOSE" else "CLOSE", "kind": k,
                                            "from_route": (routes.get(f) or [None])[0]})
    else:
        result["links_note"] = "New snapshot has no edges.json (PNG fallback): links were not compared."

    files = {c["file"] for c in result["frames_changed"] if c["file"]}
    files |= {c["file"] for c in result["frames_removed"] if c["file"]}
    files |= {routes[k][1] for k in [x for x in routes] if routes[k][0] in {l["from_route"] for l in result["links_added"] + result["links_removed"]}}
    result["files_to_update"] = sorted(files)
    result["summary"] = {k: len(v) for k, v in result.items() if isinstance(v, list)}

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figma-diff.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    (out_dir / "figma-diff.md").write_text(to_markdown(result))
    print(json.dumps(result["summary"]))


def to_markdown(r):
    s = r["summary"]
    lines = ["# What changed in the Figma Prototype page", "",
             f"Compared `{r['old']}` (before) with `{r['new']}` (after).", "",
             f"- Screens added: {s['frames_added']} · removed: {s['frames_removed']} · renamed: {s['frames_renamed']} · changed: {s['frames_changed']}",
             f"- Links added: {s['links_added']} · removed: {s['links_removed']}",
             f"- Prototype files to update: {', '.join(r['files_to_update']) or 'none'}", ""]
    if r.get("links_note"):
        lines += [f"> {r['links_note']}", ""]
    for title, key in [("New screens (need a route and a builder)", "frames_added"), ("Removed screens", "frames_removed"),
                       ("Renamed screens", "frames_renamed")]:
        if r[key]:
            lines += [f"## {title}", ""] + [f"- {json.dumps(x, ensure_ascii=False)}" for x in r[key]] + [""]
    if r["frames_changed"]:
        lines += ["## Changed screens", ""]
        for c in r["frames_changed"]:
            lines += [f"### {c['name']} (`#{c['route']}`, {c['file']})", ""]
            for k, v in c["changes"].items():
                shown = v[:12]
                lines.append(f"- **{k.replace('_', ' ')}** ({len(v)}): " + "; ".join(str(x) for x in shown)
                             + (f"; … {len(v) - 12} more" if len(v) > 12 else ""))
            lines.append("")
    for title, key in [("Links added", "links_added"), ("Links removed", "links_removed")]:
        if r[key]:
            lines += [f"## {title}", ""] + [f"- {x['from']} → {x['to']} ({x['kind']})" for x in r[key]] + [""]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
