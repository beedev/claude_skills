"""design_check.py: a design's Services and Facts lines (Elixa plans a changed answer again from them)."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "design_check.py"


def _fails(tmp_path, lines, contract=True):
    d = tmp_path / "docs/deliverables/feature-designs"
    d.mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs/requirements").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".elixa").mkdir(exist_ok=True)
    (tmp_path / "docs/requirements/register.json").write_text(json.dumps({"items": [{"id": "DR-001"}]}))
    (tmp_path / ".elixa/architecture.json").write_text(json.dumps({
        "environments": [{"id": "test"}, {"id": "prod"}], "services": [{"id": "payments", "name": "Payments"}],
        "answers": [{"id": "K1"}, {"id": "G2"}], "scoped": [{"id": "G6@service:payments"}]}))
    (d / "SD.md").write_text("# D\n\n## DR-001: Pay\n\n### Where it goes\n- Parts: none\n- Operations: none\n- Tables: none\n- Layers: none\n"
                             f"{lines}\n### Touches existing code\nnone\n### How it is tested\nAC-1 unit\n### Open questions\nnone\n")
    (d / "index.json").write_text(json.dumps({**({"factsContract": 1} if contract else {}), "designs": [],
                                              "stories": [{"story": "DR-001", "file": "docs/deliverables/feature-designs/SD.md"}],
                                              "keyFlows": [{"id": "KF-1", "steps": ["pay"], "stories": ["DR-001"]}]}))
    out = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True).stdout
    return [x for x in out.splitlines() if x.startswith("FAIL")]


def test_the_lines_name_what_exists(tmp_path):
    assert _fails(tmp_path, "- Services: payments\n- Facts: G2, K1@env:test, G6@service:payments, G7@service:payments,env:prod") == []
    assert _fails(tmp_path, "- Services: none\n- Facts: none") == []


def test_a_missing_line_or_an_invented_name_fails(tmp_path):
    assert len(_fails(tmp_path, "")) == 2
    got = "\n".join(_fails(tmp_path, "- Services: invoices\n- Facts: Z9, K1@env:uat, G6@service:payments"))
    assert "'invoices'" in got and "'Z9'" in got and "'K1@env:uat'" in got and "names an answer of the service 'payments'" in got


def test_an_older_index_is_checked_as_before(tmp_path):
    assert _fails(tmp_path, "", contract=False) == []
