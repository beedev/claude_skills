"""run_state.py from the outside: a project folder with a plan, as the lead finds it."""
import json
import os
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "run_state.py")
FP = os.path.join(os.path.dirname(__file__), "..", "scripts", "fingerprint.py")


def sh(args, cwd):
    r = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])


def fp(path, cwd):
    return subprocess.run([sys.executable, FP, path], cwd=cwd, capture_output=True, text=True).stdout.split()[0]


def project(tmp_path):
    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs" / "brd.md").write_text("# BRD\n")
    rdir = tmp_path / ".elixa" / "planner" / "runs" / "2026-12-12"
    rdir.mkdir(parents=True)
    f = fp("inputs/brd.md", tmp_path)
    combined = subprocess.run([sys.executable, FP, "--combine", f], capture_output=True, text=True).stdout.strip()
    (rdir / "inputs.json").write_text(json.dumps({"inputs": [{"type": "requirement-documents", "ref": "inputs/brd.md",
                                                             "fingerprint": f}]}))
    plan = {"inputsFingerprint": combined, "deliverables": [
        {"id": "stories-from-documents", "decision": "produce", "review": "analysis:stories-from-documents"},
        {"id": "architecture-generate", "decision": "produce", "review": "architecture-generated"},
        {"id": "prototype-generate", "decision": "produce", "review": "prototype-generated"},
        {"id": "feature-designs", "decision": "produce", "review": "deliverable:feature-designs"},
        {"id": "threat-model", "decision": "produce", "review": None},
        {"id": "register", "decision": "produce", "review": None},
        {"id": "user-personas", "decision": "reuse", "review": None}]}
    (rdir / "plan.json").write_text(json.dumps(plan))
    return rdir


def test_load_groups_the_plan_by_area_and_marks_it_approved(tmp_path):
    rdir = project(tmp_path)
    code, out = sh(["load", "2026-12-12", "--approved-by", "admin"], tmp_path)
    assert code == 0 and not out["stale"]
    assert out["areas"]["requirements"] == ["stories-from-documents"]
    assert out["areas"]["foundation"] == ["architecture-generate"]
    # its producer moved to Elixa's prototype stage: an old approved plan never makes it (CRM rerun 5's resume did)
    assert out["areas"]["experience"] == []
    assert out["moved"] == [{"id": "prototype-generate", "to": "the prototype stage (Elixa's /prototype run)"}]
    assert out["areas"]["delivery"] == ["feature-designs"]
    assert out["scripted"] == ["register"] and out["reuse"] == ["user-personas"]
    assert out["prompts"]["architecture-generate"] == "architecture-generate.md"
    assert sum(out["solo"].values(), []) == ["threat-model"]
    assert json.loads((rdir / "plan.json").read_text())["approved"] is True


def test_a_changed_input_makes_the_plan_stale_unless_this_run_made_it(tmp_path):
    project(tmp_path)
    (tmp_path / "inputs" / "brd.md").write_text("# BRD, changed by a person\n")
    code, out = sh(["load", "2026-12-12"], tmp_path)
    assert code == 1 and out["stale"] and out["changed"] == ["inputs/brd.md"]


def test_merge_designs_joins_the_writers_parts_and_the_shape(tmp_path):
    parts = tmp_path / "docs" / "deliverables" / "feature-designs" / "index.parts"
    parts.mkdir(parents=True)
    (parts / "_shape.json").write_text(json.dumps({"keyFlows": [{"id": "KF-1"}], "notComplex": [{"story": "S-3", "why": "x"}]}))
    (parts / "g1.json").write_text(json.dumps({"stories": [{"story": "S-1", "feature": "FD-01"}],
                                               "designs": [{"id": "FD-01"}]}))
    (parts / "g2.json").write_text(json.dumps({"stories": [{"story": "S-2", "feature": None}, {"story": "S-1"}]}))
    code, out = sh(["merge-designs"], tmp_path)
    idx = json.loads((parts.parent / "index.json").read_text())
    assert code == 0 and [s["story"] for s in idx["stories"]] == ["S-1", "S-2"]
    assert idx["designs"] == [{"id": "FD-01"}] and idx["keyFlows"] == [{"id": "KF-1"}] and len(idx["notComplex"]) == 1
