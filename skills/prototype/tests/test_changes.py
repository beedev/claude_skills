"""changes.py from where an update starts: a prototype made from a BRD and a design, then a BRD edit, a design change
with a new Figma frame, and a real review-service export (fixture-update/review-export-v1.md, written by the service's
own export). Real files, the real script (subprocess), no stand-ins. Elixa PROTOTYPE-UPDATE-DESIGN-2026-12-16.md."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent / "scripts"


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)


def plan_folder(tmp: Path) -> Path:
    root = tmp / "plan"
    (root / "inputs" / "design-system" / "screens").mkdir(parents=True)
    (root / "inputs" / "requirements.json").write_text(json.dumps([
        {"id": "REQ-1", "module": "ORD", "who": "Manager", "need": "See all open orders in one list with filters", "priority": "M"},
        {"id": "REQ-2", "module": "HOME", "who": "Crew member", "need": "See what is waiting for me when I sign in", "priority": "M"},
        {"id": "REQ-3", "module": "ORD", "who": "Manager", "need": "Print an order as a PDF for the supplier", "priority": "S"}]))
    (root / "inputs" / "design-system" / "DESIGN.md").write_text(
        "# Demo design\n\n## Colours\nPrimary #1F5FBF. Accent #F2A900.\n\n## Buttons\nRounded 4 px.\n")
    (root / "inputs" / "design-system" / "screens" / "orders.png").write_bytes(b"frame-v1")
    (root / ".prototype").mkdir()
    (root / ".prototype" / "plan.json").write_text(json.dumps({"groups": [
        {"id": "ord", "title": "Orders", "screens": [{"id": "orders", "title": "Orders", "reqs": ["REQ-1", "REQ-3"]}]},
        {"id": "home", "title": "Home", "screens": [{"id": "home", "title": "Home", "reqs": ["REQ-2"]}]}]}))
    assert run(S / "requirements.py", "collect", "--root", root).returncode == 0
    return root


def test_an_update_finds_brd_design_and_review_changes_and_the_list_drives_the_footer(tmp_path):
    root = plan_folder(tmp_path)
    proto = root / "prototype-generated"
    proto.mkdir()

    # a prototype made before this feature: no copies of the design yet, so the design counts as all new
    r = run(S / "changes.py", "detect", "--root", root)
    assert r.returncode == 0 and "no earlier copy: all new" in r.stdout, r.stdout
    # the first make keeps its sources; then nothing waits
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    r = run(S / "changes.py", "detect", "--root", root)
    assert r.returncode == 1 and r.stdout.startswith("NOTHING TO UPDATE"), r.stdout

    # the three sources change
    reqs = json.loads((root / "inputs" / "requirements.json").read_text())
    reqs[0]["need"] = "See all open orders in one list, filters side by side, and export them"
    reqs = [x for x in reqs if x["id"] != "REQ-3"] + [
        {"id": "REQ-4", "module": "ORD", "who": "Manager", "need": "Delete several orders at once after a check", "priority": "S"}]
    (root / "inputs" / "requirements.json").write_text(json.dumps(reqs))
    d = root / "inputs" / "design-system" / "DESIGN.md"
    d.write_text(d.read_text().replace("#1F5FBF", "#0B4FA8"))
    (root / "inputs" / "design-system" / "screens" / "orders.png").write_bytes(b"frame-v2")
    (root / "inputs" / "prototype-review").mkdir()
    shutil.copy(HERE / "fixture-update" / "review-export-v1.md", root / "inputs" / "prototype-review" / "2026-12-16-v1.md")

    r = run(S / "changes.py", "detect", "--root", root)
    assert r.returncode == 0, r.stdout
    assert "1 comment(s) not consolidated" in r.stdout          # an unconsolidated comment is reported, never read
    pend = json.loads((root / ".prototype" / "changes" / "pending.json").read_text())
    by = {x["id"]: x for x in pend["requirements"]}
    assert by["REQ-1"]["kind"] == "changed" and by["REQ-1"]["fields"] == ["text"] and by["REQ-1"]["screens"] == ["orders"]
    assert by["REQ-3"]["kind"] == "removed" and by["REQ-3"]["screens"] == ["orders"]
    assert by["REQ-4"]["kind"] == "added" and by["REQ-4"]["screens"] == []
    rv = {x["id"]: x for x in pend["review"]}
    assert set(rv) == {"F-1.1", "F-1.2"}                          # "Looks good" is not a change; declined is not an item
    assert rv["F-1.1"]["text"] == "Show the filters side by side" and rv["F-1.1"]["screens"] == ["orders"]
    assert pend["design"]["figma"] and [s["heading"] for s in pend["design"]["sections"]] == ["Colours"]
    assert pend["next"] == 2                                      # the baseline is version 1: this update makes 2

    # the change list must carry every pending entry, with an action and a reason
    lst = {"n": 2, "items": [
        {"id": "REQ-1", "source": "requirement", "ref": "REQ-1", "what": "Orders: export action", "screens": ["orders"], "action": "apply", "why": "REQ-1 now asks for export"},
        {"id": "REQ-3", "source": "requirement", "ref": "REQ-3", "what": "Orders: PDF print removed", "screens": ["orders"], "action": "apply", "why": "REQ-3 removed"},
        {"id": "D-2.1", "source": "design", "ref": "DESIGN.md Colours", "what": "Primary colour #0B4FA8", "screens": ["orders", "home"], "action": "apply", "why": "Figma Orders frame"},
        {"id": "F-1.1", "project": "Demo", "source": "review", "ref": "F-1.1", "what": "Filters side by side", "screens": ["orders"], "action": "apply", "why": "within REQ-1",
         "where": ["Orders: the filter bar"], "done_when": [{"type": "person", "what": "the filters sit side by side"}]},
        {"id": "F-1.2", "project": "Demo", "source": "review", "ref": "F-1.2", "what": "Bulk delete", "screens": ["orders"], "action": "hold", "why": "a new capability: waits for a BRD change"}]}
    (root / ".prototype" / "changes" / "2.json").write_text(json.dumps(lst))
    r = run(S / "changes.py", "check", "--root", root, "--n", 2)
    assert r.returncode == 1 and "requirement REQ-4 (added) is not in the list" in r.stdout
    lst["items"].append({"id": "REQ-4", "source": "requirement", "ref": "REQ-4", "what": "Bulk delete with a check",
                         "group": "ord", "action": "apply", "why": "REQ-4 added"})
    (root / ".prototype" / "changes" / "2.json").write_text(json.dumps(lst))
    assert run(S / "changes.py", "check", "--root", root, "--n", 2).returncode == 0

    # the fixers report; one item nobody reported is failed, never silently done
    (root / ".prototype" / "changes" / "2").mkdir()
    (root / ".prototype" / "changes" / "2" / "fix-ord.json").write_text(json.dumps([
        {"id": "REQ-1", "status": "done", "screens": ["orders"]}, {"id": "REQ-3", "status": "done", "screens": ["orders"]},
        {"id": "F-1.1", "status": "done", "screens": ["orders"]}, {"id": "D-2.1", "status": "done", "screens": ["orders", "home"]}]))
    r = run(S / "changes.py", "finish", "--root", root, "--proto", proto, "--n", 2)
    assert r.returncode == 1 and "done 4" in r.stdout and "failed 1" in r.stdout and "held 1" in r.stdout, r.stdout
    final = {i["id"]: i for i in json.loads((root / ".prototype" / "changes" / "2.json").read_text())["items"]}
    assert final["REQ-4"]["status"] == "failed" and "no fixer reported" in final["REQ-4"]["note"]
    assert final["F-1.2"]["status"] == "held"
    js = (proto / "changes.js").read_text()
    assert js.startswith("/* Written by changes.py") and '"id": "F-1.2"' in js and '"label": "Version 2"' in js

    # after the update: the BRD and design are the new "before"; a done review item never comes back, a held one does
    pend2 = run(S / "changes.py", "detect", "--root", root)
    p2 = json.loads((root / ".prototype" / "changes" / "pending.json").read_text())
    assert p2["requirements"] == [] and not p2["design"]["changed"]
    assert [x["id"] for x in p2["review"]] == ["F-1.2"] and p2["next"] == 3, pend2.stdout


def test_the_saved_copy_not_the_live_file_is_the_before_and_a_regenerated_list_stops(tmp_path):
    """Third-eye review, 16 Dec: /prototype run rewrites .prototype/requirements.json, which would swallow BRD edits;
    planner stories are rewritten on every planner run, which would read as hundreds of changes."""
    root = plan_folder(tmp_path)
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    reqs = json.loads((root / "inputs" / "requirements.json").read_text())
    reqs[1]["need"] = "See what is waiting for me, newest first, when I sign in"
    (root / "inputs" / "requirements.json").write_text(json.dumps(reqs))
    assert run(S / "requirements.py", "collect", "--root", root).returncode == 0      # what "Run again" does
    run(S / "changes.py", "detect", "--root", root)
    pend = json.loads((root / ".prototype" / "changes" / "pending.json").read_text())
    assert [(x["id"], x["kind"]) for x in pend["requirements"]] == [("REQ-2", "changed")]

    # the live screen list wins over the plan: a fixer moved REQ-2 to a new screen
    (root / ".prototype" / "coverage-after.json").write_text(json.dumps({"screen_rows": [
        {"id": "home", "title": "Home", "reqs": []}, {"id": "inbox", "title": "Inbox", "reqs": ["REQ-2"]}]}))
    run(S / "changes.py", "detect", "--root", root)
    pend = json.loads((root / ".prototype" / "changes" / "pending.json").read_text())
    assert pend["requirements"][0]["screens"] == ["inbox"]

    # a regenerated list: most ids new
    (root / "inputs" / "requirements.json").write_text(json.dumps([
        {"id": f"US-{i}", "who": "Manager", "need": f"Story number {i} about orders and lists", "priority": "M"} for i in range(5)]))
    r = run(S / "changes.py", "detect", "--root", root)
    assert r.returncode == 3 and "requirement ids are new" in r.stdout, r.stdout


def test_review_items_span_lines_questions_are_not_changes_and_projects_keep_ids_apart(tmp_path):
    root = plan_folder(tmp_path)
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    (root / "inputs" / "prototype-review").mkdir()
    (root / "inputs" / "prototype-review" / "a.md").write_text(
        "# Prototype feedback: Demo, version 2\n\n## Screen: Orders\n\n"
        "- **[F-2.1] Change** · as Manager, desktop, state ?\n  Show the filters side by side\nand keep them open\n"
        "  From: 2 comments (Priya) · at #/orders\n"
        "- **[F-2.2] Question** · as Manager, desktop, state ?\n  Who can delete an order?\n  From: 1 comment (Priya)\n")
    (root / "inputs" / "prototype-review" / "b.md").write_text(
        "# Prototype feedback: Demo mobile, version 2\n\n## Screen: Orders\n\n"
        "- **[F-2.1] Change** · as Crew member, phone, state ?\n  Bigger tap targets\n  From: 1 comment (Ravi)\n")
    r = run(S / "changes.py", "detect", "--root", root)
    pend = json.loads((root / ".prototype" / "changes" / "pending.json").read_text())
    got = {(x["project"], x["id"]): x["text"] for x in pend["review"]}
    assert got == {("Demo", "F-2.1"): "Show the filters side by side\nand keep them open",
                   ("Demo mobile", "F-2.1"): "Bigger tap targets"}
    assert [q["id"] for q in pend["questions"]] == ["F-2.2"] and "QUESTION F-2.2" in r.stdout


def test_typed_changes_versions_and_a_brought_in_history(tmp_path):
    """PROTOTYPING-DESIGN-2026-12-16: a typed change is a fourth source; Elixa's page checks without writing; the
    baseline and each update are kept for good with their inputs; history carried from another Elixa stays in the
    footer."""
    root = plan_folder(tmp_path)
    proto = root / "prototype-generated"
    (proto / "screens").mkdir(parents=True)
    (proto / "index.html").write_text("<!doctype html>")
    (proto / "screens" / "ord-orders.js").write_text("P.screen({id: 'orders'})")
    (root / ".prototype" / "people.json").write_text("[]")
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    r = run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", 1, "--kind", "baseline")
    assert r.returncode == 0, r.stdout
    v1 = root / ".prototype" / "versions" / "1"
    pkg = json.loads((v1 / "package.json").read_text())
    assert {"prototype/index.html", "inputs/inputs/requirements.json", "inputs/inputs/design-system/DESIGN.md",
            "inputs/.prototype/people.json", "records/requirements.json", "version.json"} <= set(pkg["files"])
    assert pkg["version"]["kind"] == "baseline" and pkg["version"]["v"] == 1
    # a version is never changed
    (proto / "index.html").write_text("<!doctype html><p>later")
    assert "KEPT" in run(S / "changes.py", "freeze", "--root", root, "--proto", proto, "--v", 1).stdout
    assert (v1 / "prototype" / "index.html").read_text() == "<!doctype html>"

    (root / "inputs" / "prototype-changes.json").write_text(json.dumps([
        {"id": "C-1", "text": "Make the filters sticky", "screen": "Orders", "by": "admin", "at": "2026-12-16T10:00"}]))
    before = sorted(p.name for p in (root / ".prototype").rglob("*"))
    r = run(S / "changes.py", "detect", "--root", root, "--print")
    assert r.returncode == 0 and sorted(p.name for p in (root / ".prototype").rglob("*")) == before  # nothing written
    pend = json.loads(r.stdout)
    assert pend["typed"] == [{"id": "C-1", "text": "Make the filters sticky", "screen": "Orders", "screens": ["orders"],
                              "by": "admin", "at": "2026-12-16T10:00"}] and pend["next"] == 2
    run(S / "changes.py", "detect", "--root", root)
    (root / ".prototype" / "changes" / "2.json").write_text(json.dumps({"n": 2, "items": []}))
    r = run(S / "changes.py", "check", "--root", root, "--n", 2)
    assert r.returncode == 1 and "typed change C-1 is not in the list" in r.stdout

    # history brought in from another Elixa is kept in the footer, labelled with its project
    brought = root / ".prototype" / "changes" / "brought-in" / "LMS"
    brought.mkdir(parents=True)
    (brought / "2.json").write_text(json.dumps({"n": 2, "finished_at": "2026-12-14T09:00", "items": [
        {"id": "F-1.1", "source": "review", "what": "Filters side by side", "screens": ["orders"], "status": "done", "why": "x"}]}))
    assert run(S / "changes.py", "js", "--root", root, "--proto", proto).returncode == 0
    js = (proto / "changes.js").read_text()
    assert '"label": "LMS, version 2"' in js and '"label": "Version 2"' in js


def test_changes_js_carries_each_change_scope(tmp_path):
    """The footer folds shared changes by an item's scope: written by the update, else (lists from before 16 Dec)
    a design change is shared and the others belong to their screens."""
    sys.path.insert(0, str(S))
    import changes
    root, proto = tmp_path / "plan", tmp_path / "plan" / "proto"
    (root / ".prototype" / "changes").mkdir(parents=True)
    proto.mkdir()
    (root / ".prototype" / "changes" / "2.json").write_text(json.dumps({"n": 2, "at": "2026-12-16T11:00:00", "items": [
        {"id": "D-2.1", "source": "design", "what": "a", "screens": ["x"]},
        {"id": "F-1.1", "source": "review", "what": "b", "screens": ["x"]},
        {"id": "C-1", "source": "change", "what": "c", "screens": ["x"], "scope": "shared"}]}))
    changes.write_js(root, proto)
    js = (proto / "changes.js").read_text()
    data = json.loads(js[js.index("= ") + 2:].rstrip().rstrip(";"))
    assert [(i["id"], i["scope"]) for i in data[0]["items"]] == [("D-2.1", "shared"), ("F-1.1", "screen"), ("C-1", "shared")]


def test_an_item_two_groups_report_is_failed_when_either_fails_and_keeps_both_groups_screens(tmp_path):
    """LMS v2, 16 Dec: an item whose screens sit in two groups is reported by both fixers. The last report used to win,
    so "done" from one group hid "failed" from the other (fix-home sorts before fix-ord)."""
    root = plan_folder(tmp_path)
    proto = root / "prototype-generated"
    proto.mkdir()
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    ch = root / ".prototype" / "changes"
    (ch / "2").mkdir(parents=True)
    (ch / "2.json").write_text(json.dumps({"n": 2, "items": [
        {"id": "D-2.1", "source": "design", "ref": "DESIGN.md Colours", "what": "Primary colour", "screens": ["orders", "home"],
         "action": "apply", "why": "Figma"},
        {"id": "REQ-2", "source": "requirement", "ref": "REQ-2", "what": "Home: waiting list", "screens": ["home", "orders"],
         "action": "apply", "why": "REQ-2"}]}))
    (ch / "2" / "fix-home.json").write_text(json.dumps([
        {"id": "D-2.1", "status": "failed", "screens": ["home"], "note": "home card has no colour token"},
        {"id": "REQ-2", "status": "done", "screens": ["home"]}]))
    (ch / "2" / "fix-ord.json").write_text(json.dumps([
        {"id": "D-2.1", "status": "done", "screens": ["orders"]},
        {"id": "REQ-2", "status": "done", "screens": ["orders"]}]))
    r = run(S / "changes.py", "finish", "--root", root, "--proto", proto, "--n", 2)
    assert r.returncode == 1 and "failed 1" in r.stdout and "done 1" in r.stdout, r.stdout
    final = {i["id"]: i for i in json.loads((ch / "2.json").read_text())["items"]}
    assert final["D-2.1"]["status"] == "failed" and final["D-2.1"]["note"] == "home card has no colour token"
    assert final["REQ-2"]["status"] == "done" and final["REQ-2"]["screens"] == ["home", "orders"]
