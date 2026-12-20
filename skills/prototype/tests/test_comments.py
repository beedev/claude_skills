"""Review comments sorted by the update, every one accounted for (Elixa
docs/elixa/PROTOTYPE-REVIEW-COMMENTS-DESIGN-2026-12-20.md). Starts where a person starts: the review service's own
export (fixture-update/review-export-comments.md, written by the real service: nobody consolidated three of its five
comments, one reviewer's name holds " · "), dropped into the planning folder. The real script runs (subprocess)."""
import json
import shutil
import sys
from pathlib import Path

from test_changes import HERE, S, plan_folder, run

sys.path.insert(0, str(S))
from changes import embed, modified, run_check, summary  # noqa: E402

EXPORT = HERE / "fixture-update" / "review-export-comments.md"


def setup(tmp_path):
    root = plan_folder(tmp_path)
    (root / "prototype-generated").mkdir()
    assert run(S / "changes.py", "snapshot", "--root", root).returncode == 0
    (root / "inputs" / "prototype-review").mkdir()
    shutil.copy(EXPORT, root / "inputs" / "prototype-review" / "demo-v1.md")
    return root


def pending(root):
    r = run(S / "changes.py", "detect", "--root", root)
    return r, json.loads((root / ".prototype" / "changes" / "pending.json").read_text())


def write(root, n, lst):
    (root / ".prototype" / "changes" / f"{n}.json").write_text(json.dumps(lst))


GOOD = {"id": "R-2.1", "project": "Demo", "source": "review", "comments": ["RC-1.1", "RC-1.2"],
        "what": "Orders: the filters in one row, side by side", "screens": ["orders"], "action": "apply",
        "why": "RC-1.1, RC-1.2 ask for it; within REQ-1", "where": ["Orders: the filter bar"],
        "done_when": [{"type": "present", "text": "Filters: one row", "screens": ["orders"]},
                      {"type": "person", "what": "the filters sit side by side on desktop"}]}


def the_list(n=2):
    return {"n": n, "items": [dict(GOOD), {"id": "F-1.1", "project": "Demo", "source": "review", "ref": "F-1.1",
                                           "what": "Bulk delete", "screens": ["orders"], "action": "hold",
                                           "why": "a new capability: waits for a BRD change"}],
            "comments": [{"id": "RC-1.1", "project": "Demo", "outcome": "change", "item": "R-2.1", "why": "one row"},
                         {"id": "RC-1.2", "project": "Demo", "outcome": "change", "item": "R-2.1", "why": "same ask"},
                         {"id": "RC-1.3", "project": "Demo", "outcome": "question",
                          "why": "Do we keep the shortcuts row, or fold it into the boxes below?"}]}


def test_every_open_comment_waits_and_the_list_must_account_for_each(tmp_path):
    root = setup(tmp_path)
    r, p = pending(root)
    assert r.returncode == 0 and "review comments to sort 3" in r.stdout, r.stdout
    assert "not consolidated" not in r.stdout                  # an export with every comment is read, not noted
    c = {x["id"]: x for x in p["comments"]}
    assert set(c) == {"RC-1.1", "RC-1.2", "RC-1.3"}            # declined and in-an-item comments are not re-sorted
    assert c["RC-1.2"]["reviewer"] == "Anurag · HTC"           # the JSON block, not the " · "-split line
    assert c["RC-1.1"]["screens"] == ["orders"] and c["RC-1.1"]["address"] == "#/orders"
    assert c["RC-1.1"]["in_view"] == 'heading "Orders"' and c["RC-1.3"]["kind"] == "question"
    assert [x["id"] for x in p["review"]] == ["F-1.1"]
    assert p["open_comments"] == []                            # Elixa's amber list stays empty

    lst = the_list()
    lst["comments"] = lst["comments"][:2]                       # one comment left out
    write(root, 2, lst)
    r = run(S / "changes.py", "check", "--root", root, "--n", 2)
    assert r.returncode == 1 and "review comment RC-1.3 of 'Demo' is not in the list's comments" in r.stdout

    lst = the_list()
    lst["items"][0] = {k: v for k, v in GOOD.items() if k not in ("where", "done_when")}
    lst["comments"][2]["why"] = ""
    lst["comments"][1]["item"] = "R-9.9"
    write(root, 2, lst)
    out = run(S / "changes.py", "check", "--root", root, "--n", 2).stdout
    assert "R-2.1: a review change names where it shows" in out and "R-2.1: a review change says when it is done" in out
    assert "comment RC-1.3: a question says why" in out and "comment RC-1.2: change names no item" in out

    write(root, 2, the_list())
    assert run(S / "changes.py", "check", "--root", root, "--n", 2).returncode == 0


def test_done_is_what_verify_saw_and_a_failed_change_brings_its_comments_back(tmp_path):
    root = setup(tmp_path)
    pending(root)
    write(root, 2, the_list())
    (root / ".prototype" / "changes" / "2").mkdir()
    (root / ".prototype" / "changes" / "2" / "fix-ord.json").write_text(json.dumps([
        {"id": "R-2.1", "project": "Demo", "status": "done", "screens": ["orders"]}]))
    proto = root / "prototype-generated"

    # the fixer said done, but nothing verified it: failed, and its two comments wait again
    r = run(S / "changes.py", "finish", "--root", root, "--proto", proto, "--n", 2)
    assert r.returncode == 1 and "failed 1" in r.stdout and "comments 3" in r.stdout, r.stdout
    final = json.loads((root / ".prototype" / "changes" / "2.json").read_text())
    assert final["items"][0]["status"] == "failed" and "not verified" in final["items"][0]["note"]
    assert {c["id"]: c["status"] for c in final["comments"]} == {"RC-1.1": "failed", "RC-1.2": "failed",
                                                                  "RC-1.3": "question"}
    _, p = pending(root)
    assert sorted(c["id"] for c in p["comments"]) == ["RC-1.1", "RC-1.2"]   # the question is settled
    assert [x["id"] for x in p["review"]] == ["F-1.1"] and p["review"][0]["held_before"]

    # the next update: verify saw the change on the screens, so it is done, with one thing left for a person
    page = {"main": "Orders\nFilters: one row\nStatus Date", "menu": "Orders Home", "h1": "Orders"}
    checks = [run_check({"manager|desktop|orders": page}, c) for c in GOOD["done_when"] if c["type"] != "person"]
    lst = the_list(3)
    lst["items"][0]["id"] = "R-3.1"
    lst["comments"] = [dict(c, item="R-3.1") for c in lst["comments"][:2]]
    write(root, 3, lst)
    (root / ".prototype" / "changes" / "3").mkdir()
    (root / ".prototype" / "changes" / "3" / "fix-ord.json").write_text(json.dumps([
        {"id": "R-3.1", "project": "Demo", "status": "done", "screens": ["orders"]}]))
    (root / ".prototype" / "changes" / "3" / "verify.json").write_text(json.dumps(
        {"items": {"R-3.1": {"ok": all(c["ok"] for c in checks), "checks": checks}}}))
    r = run(S / "changes.py", "finish", "--root", root, "--proto", proto, "--n", 3)
    assert r.returncode == 0 and "done 1" in r.stdout and "1 done items need a person's look" in r.stdout, r.stdout
    final = json.loads((root / ".prototype" / "changes" / "3.json").read_text())
    assert final["items"][0]["look"] == ["the filters sit side by side on desktop"]
    _, p = pending(root)
    assert p["comments"] == []                                  # every comment settled: none comes back


def test_an_item_made_later_from_settled_comments_is_not_applied_twice(tmp_path):
    root = setup(tmp_path)
    pending(root)
    lst = the_list()
    lst["comments"][2] = {"id": "RC-1.3", "project": "Demo", "outcome": "question", "why": "keep the shortcuts?"}
    write(root, 2, lst)
    (root / ".prototype" / "changes" / "2").mkdir()
    (root / ".prototype" / "changes" / "2" / "fix-ord.json").write_text(json.dumps([
        {"id": "R-2.1", "project": "Demo", "status": "done", "screens": ["orders"]}]))
    page = {"main": "Filters: one row", "menu": "", "h1": "Orders"}
    (root / ".prototype" / "changes" / "2" / "verify.json").write_text(json.dumps({"items": {"R-2.1": {
        "ok": run_check({"manager|desktop|orders": page}, GOOD["done_when"][0])["ok"]}}}))
    assert run(S / "changes.py", "finish", "--root", root, "--proto", root / "prototype-generated", "--n", 2).returncode == 0

    # afterwards the admin makes the two settled comments into an item on the review site and exports again
    md = EXPORT.read_text()
    md = md.replace("## Declined, with the reason", "- **[F-1.2] Change** · as Manager, desktop, state ?\n"
                    "  Filters in one row\n  From: 2 comments (Svenja, Anurag · HTC) · at #/orders\n\n"
                    "## Declined, with the reason", 1)
    md = md.replace('"id": "RC-1.1", "screen": "Orders", "kind": "change", "reviewer": "Svenja", "persona": "Manager", '
                    '"device": "desktop", "state": "", "address": "#/orders", "at": "2026-12-20T06:07:29Z", "status": "open", '
                    '"item": null', '"id": "RC-1.1", "screen": "Orders", "kind": "change", "reviewer": "Svenja", '
                    '"persona": "Manager", "device": "desktop", "state": "", "address": "#/orders", '
                    '"at": "2026-12-20T06:07:29Z", "status": "item", "item": "F-1.2"')
    assert '"item": "F-1.2"' in md
    md = md.replace('"status": "open", "item": null, "reason": null, "text": "Filters should be in one row · please"',
                    '"status": "item", "item": "F-1.2", "reason": null, "text": "Filters should be in one row · please"')
    (root / "inputs" / "prototype-review" / "demo-v1.md").write_text(md)
    _, p = pending(root)
    assert "F-1.2" not in [x["id"] for x in p["review"]]        # its comments were done in update 2


def test_a_check_never_passes_on_a_page_that_did_not_draw():
    ok = {"main": "My Boarding Pass\nYour first three months", "menu": "Home", "h1": "My Boarding Pass"}
    blank = {"main": "", "menu": "", "h1": ""}
    absent = {"type": "absent", "text": "Setting Sail", "role": "crew"}
    assert run_check({"crew|phone|journey": ok}, absent)["ok"]
    assert not run_check({"crew|phone|journey": ok, "crew|phone|me": blank}, absent)["ok"]
    assert not run_check({"crew|phone|journey": ok, "crew|phone|me": {"error": "timeout"}}, absent)["ok"]
    assert not run_check({"manager|desktop|me": ok}, absent)["ok"]           # no page for the role: not a pass
    assert run_check({"crew|phone|journey": ok}, {"type": "present", "text": r"My Boarding\s+Pass", "regex": True})["ok"]
    assert not run_check({"crew|phone|journey": ok}, {"type": "present", "text": "My Feedback"})["ok"]


def test_the_compare_page_says_above_each_screen_what_was_modified_there_and_who_asked(tmp_path):
    """His ask (20 Dec): before each screen's pictures, what was changed on it. The words come from the export."""
    root = setup(tmp_path)
    item = dict(GOOD, where=["Orders: the filter bar (lead)", "home, reports (manager view): a count moved"])
    lst = {"n": 2, "items": [item]}
    (root / ".prototype" / "changes" / "2").mkdir(parents=True)
    (root / ".prototype" / "changes" / "2" / "verify.json").write_text(
        json.dumps({"items": {"R-2.1": {"ok": True, "checks": [{"ok": True}], "look": []}}}))
    page = modified(root, lst, "orders", ["R-2.1"], 2)
    assert "R-2.1" in page and "the filters in one row" in page and "check passed" in page
    assert "Show the filters side by side" in page and "Anurag · HTC" in page      # the reviewer's own words
    assert "the filter bar" in page and "a count moved" not in page                # only this screen's where
    assert "(lead)" not in page                                                    # our notes stay ours
    assert "the filters sit side by side on desktop" in page                       # what a person must look at
    assert "a count moved" in modified(root, lst, "reports", ["R-2.1"], 2)
    assert "Where" not in modified(root, lst, "home2", ["R-2.1"], 2)      # no line for this screen: none shown
    assert "No item names this screen" in modified(root, lst, "home", [], 2)


def test_finish_keeps_the_screens_the_lead_added_to_explain_the_compare(tmp_path):
    """LMS v3 (20 Dec): the lead named Reports on R-3.18 to explain a count the change moved; finish replaced the
    item's screens with the fixer's report (documents only), so the footer and a later compare lost the reason."""
    root = setup(tmp_path)
    pending(root)
    lst = the_list()
    lst["items"][0]["screens"] = ["orders", "reports"]          # "reports" added by the lead after the compare
    write(root, 2, lst)
    (root / ".prototype" / "changes" / "2").mkdir()
    (root / ".prototype" / "changes" / "2" / "fix-ord.json").write_text(json.dumps([
        {"id": "R-2.1", "project": "Demo", "status": "done", "screens": ["orders", "home"]}]))
    proto = root / "prototype-generated"
    run(S / "changes.py", "finish", "--root", root, "--proto", proto, "--n", 2)
    final = json.loads((root / ".prototype" / "changes" / "2.json").read_text())
    assert final["items"][0]["screens"] == ["orders", "reports", "home"]
    assert '"reports"' in (proto / "changes.js").read_text()           # the footer on Reports names it too


def test_the_compare_page_opens_with_the_whole_report_for_the_customer(tmp_path):
    """His ask (20 Dec): the page is the update's summary to send, every comment on it: the questions with our
    proposed answer, the held ones with what blocks them, looks good and declined, and what a person must look at."""
    root = setup(tmp_path)
    lst = the_list()
    lst["comments"] += [{"id": "RC-1.5", "project": "Demo", "outcome": "hold", "item": "F-1.1", "why": "new"},
                        {"id": "RC-1.4", "project": "Demo", "outcome": "declined", "why": "a test comment"}]
    top = summary(root, lst, 2, ["orders"])
    assert "5 review comments" in top and "2 became 1 changes" in top
    assert "Questions for you (1)" in top and "Do we need the shortcuts?" in top              # the reviewer's words
    assert "Do we keep the shortcuts row, or fold it into the boxes below?" in top            # our proposed answer
    assert "Held until the requirements change (1)" in top and "waits for a BRD change" in top
    assert "Add bulk delete" in top and "Declined" in top and "a test comment" in top
    assert "the filters sit side by side on desktop" in top and "href='#s-orders'" in top
    other = summary(root, lst, 2, [])                       # no picture of Orders below: the change is listed on top
    assert "Other changes, with no picture below (1)" in other and "Show the filters side by side" in other
    assert "Other changes" not in top
    png = tmp_path / "a.png"
    from PIL import Image
    Image.new("RGBA", (20, 10), (255, 0, 0, 255)).save(png)
    assert embed(png).startswith("data:image/jpeg;base64,")                    # one file, the pictures inside
