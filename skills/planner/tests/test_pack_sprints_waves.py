"""pack_sprints.py: build waves and outside services last (Bharath 2026-12-14; Elixa
docs/elixa/COWORK-BUILDER-DESIGN-2026-12-14.md). Run: python3 -m pytest tests/test_pack_sprints_waves.py"""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pack_sprints.py"
sys.path.insert(0, str(SCRIPT.parent))
import pack_sprints as ps  # noqa: E402

# sign-in first, everything needs it: the CRM shape that blocked the build all night
STORIES = [
    {"id": "S-1", "needs": [], "area": "EP-04", "outside": True},      # enterprise sign-in
    {"id": "S-2", "needs": ["S-1"], "area": "EP-04"},                  # grants, need a signed-in account
    {"id": "S-3", "needs": ["S-1"], "area": "EP-01"},                  # intake
    {"id": "S-4", "needs": ["S-3"], "area": "EP-01"},
    {"id": "S-5", "needs": ["S-2", "S-3"], "area": "EP-02"},
    {"id": "S-6", "needs": [], "area": "EP-05"},
]


def test_waves_put_independent_stories_together_and_the_outside_story_last():
    by = ps.waves(STORIES)
    assert by == {1: ["S-2", "S-3", "S-6"], 2: ["S-4", "S-5"], 3: ["S-1"]}
    assert ps.longest_chain(STORIES) in (["S-3", "S-4"], ["S-3", "S-5"], ["S-2", "S-5"])


def test_a_need_on_an_outside_story_is_met_by_the_stand_in():
    j = ps.waves_json(STORIES)
    s2 = next(s for s in j["stories"] if s["id"] == "S-2")
    assert s2["needs"] == [] and s2["stand_in"] == ["S-1"] and s2["wave"] == 1


def test_the_outside_story_gets_the_last_sprint_of_its_own(tmp_path):
    (tmp_path / "docs/deliverables").mkdir(parents=True)
    (tmp_path / "docs/deliverables/story-order.json").write_text(json.dumps({"stories": STORIES}))
    (tmp_path / "docs/deliverables/delivery-plan.md").write_text("# Delivery plan\n\n## 1. Epics\n\nx\n")
    out = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    summary = json.loads(out.stdout)
    assert summary["waves"] == 3 and summary["widest"] == 3
    plan = (tmp_path / "docs/deliverables/delivery-plan.md").read_text()
    assert "## Build waves" in plan and "## 1. Epics" in plan
    sprints = [l for l in plan.splitlines() if l.startswith("- **Stories:**")]
    assert sprints[-1] == "- **Stories:** S-1"                       # the enterprise sign-in, alone, last
    assert (tmp_path / "docs/deliverables/build-waves.json").is_file()
    # run again: both sections are replaced, never added twice
    subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, check=True, capture_output=True)
    plan = (tmp_path / "docs/deliverables/delivery-plan.md").read_text()
    assert plan.count("## Build waves") == 1 and plan.count("## Sprints") == 1


def test_without_outside_stories_the_order_is_as_before():
    plain = [{k: v for k, v in s.items() if k != "outside"} for s in STORIES]
    order = ps.build_order(plain)
    assert order[0] == "S-1" and set(order) == {s["id"] for s in STORIES}
