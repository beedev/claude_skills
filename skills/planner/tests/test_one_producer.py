"""One producer per role (Elixa docs/elixa/DOCUMENTS-AGGREGATOR-DESIGN-2026-12-13.md).

CRM rerun 5 (13 Dec): the planner's own prototype-generate, planned in the requirements stage, began a neutral
prototype minutes before Elixa's prototype stage would have made the HFN one. The prototype stage is now the only
producer: the catalog retires prototype-generate and no stage makes it."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parents[1] / "catalog.json").read_text())


def _d(did):
    return next(d for d in CATALOG["deliverables"] if d["id"] == did)


def test_prototype_generate_is_retired_and_not_made_by_default():
    d = _d("prototype-generate")
    assert d.get("retired") and "prototype stage" in d["retired"]
    assert d["default"] is False


def test_no_stage_makes_a_prototype():
    for stage, ids in CATALOG["stages"].items():
        if stage.startswith("_"):
            continue
        assert "prototype-generate" not in ids, stage


def test_the_planner_is_told_the_design_system_comes_from_elixa():
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "planner.md").read_text()
    assert "origin `standards`" in prompt and "ONLY producer" in prompt
