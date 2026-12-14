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
    {"id": "S-1", "needs": [], "area": "EP-04", "connects": "HFNAuth"},  # enterprise sign-in: a gate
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
    (tmp_path / "docs/deliverables/story-order.json").write_text(json.dumps({"stories": STORIES, "services": [{"name": "HFNAuth", "kind": "gate"}]}))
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
    plain = [{k: v for k, v in s.items() if k not in ("outside", "connects")} for s in STORIES]
    order = ps.build_order(plain)
    assert order[0] == "S-1" and set(order) == {s["id"] for s in STORIES}


# CRM rerun 6's shape under the 14 Dec rule: card reading (AI) early, web relevance (Tavily) later, sign-in a gate
CRM = {"services": [{"name": "HFNAuth", "kind": "gate", "keys": ["HFNAUTH_CLIENT_ID"]},
                    {"name": "OpenAI", "kind": "enabler", "keys": ["AI_API_KEY"]},
                    {"name": "Tavily", "kind": "enabler", "keys": ["TAVILY_API_KEY"]}],
       "stories": [{"id": "DR-001", "needs": [], "area": "EP-01"},
                   {"id": "DR-007", "needs": ["DR-001"], "area": "EP-01", "uses": ["OpenAI"]},     # card reading
                   {"id": "DR-013", "needs": ["DR-001"], "area": "EP-05", "uses": ["OpenAI"]},     # smart search
                   {"id": "DR-014", "needs": ["DR-013"], "area": "EP-05", "uses": ["OpenAI"]},
                   {"id": "DR-015", "needs": ["DR-014"], "area": "EP-05", "uses": ["OpenAI", "Tavily"]},
                   {"id": "DR-026", "needs": ["DR-001"], "area": "EP-04", "connects": "HFNAuth"}]}


def _run(tmp_path, order):
    (tmp_path / "docs/deliverables").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs/deliverables/story-order.json").write_text(json.dumps(order))
    (tmp_path / "docs/deliverables/delivery-plan.md").write_text("# Delivery plan\n\n## 1. Epics\n\nx\n")
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)


def test_an_enabler_is_wired_by_its_first_story_and_only_the_gate_goes_last(tmp_path):
    out = _run(tmp_path, CRM)
    assert out.returncode == 0, out.stdout + out.stderr
    j = json.loads((tmp_path / "docs/deliverables/build-waves.json").read_text())
    st = {s["id"]: s for s in j["stories"]}
    assert st["DR-007"]["wave"] == 2 and st["DR-007"]["outside"] is False and st["DR-007"]["wires"] == ["OpenAI"]
    assert st["DR-013"]["wires"] == [] and st["DR-015"]["wires"] == ["Tavily"]
    assert st["DR-026"]["outside"] is True and st["DR-026"]["wave"] == max(s["wave"] for s in j["stories"])
    sv = {v["name"]: v for v in j["services"]}
    assert (sv["OpenAI"]["first_story"], sv["OpenAI"]["wave"]) == ("DR-007", 2)
    assert (sv["Tavily"]["first_story"], sv["Tavily"]["wave"]) == ("DR-015", 4)
    plan = (tmp_path / "docs/deliverables/delivery-plan.md").read_text()
    assert "Gates, connected last" in plan and "HFNAuth by DR-026" in plan
    assert "OpenAI by DR-007 (wave 2); Tavily by DR-015 (wave 4)" in plan
    assert "wave 2: AI_API_KEY (OpenAI); wave 4: TAVILY_API_KEY (Tavily)" in plan


def test_the_old_marking_is_refused_not_read_the_old_way(tmp_path):
    """CRM's story order of 13 Dec marks the AI stories outside with no services list: it must fail loudly, never
    quietly build card reading last again."""
    old = {"stories": [{"id": "DR-001", "needs": []}, {"id": "DR-007", "needs": ["DR-001"], "outside": True}]}
    out = _run(tmp_path, old)
    assert out.returncode == 1 and "no \"services\" list" in out.stdout
    old["services"] = [{"name": "OpenAI", "kind": "enabler"}]
    out = _run(tmp_path, old)
    assert out.returncode == 1 and "DR-007 is marked outside but names no gate" in out.stdout


def test_wrong_classifications_are_named():
    bad = ps.check_services({"services": [{"name": "HFNAuth", "kind": "gate"}, {"name": "OpenAI", "kind": "enabler"},
                                          {"name": "Okta", "kind": "gate"}],
                             "stories": [{"id": "A", "uses": ["HFNAuth"]}, {"id": "B", "connects": "OpenAI"},
                                         {"id": "C", "connects": "HFNAuth", "uses": ["OpenAI"]}]})
    assert "A uses HFNAuth, which is not an enabler in \"services\"" in bad
    assert "B connects OpenAI, which is not a gate in \"services\"" in bad
    assert "C connects a gate and uses an enabler: split it into two stories" in bad
    assert "gate Okta: no story connects it" in bad
