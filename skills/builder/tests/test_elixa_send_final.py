"""The end review's record is refused without its typed defect list (Bharath 15 Dec 2026, Elixa 0.1.5)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import elixa_send  # noqa: E402


def _record(**over):
    items = [{"n": 1, "type": "ui", "what": "directory filters stacked", "where": "screen directory",
              "evidence": "round-3-screens.log; r3-directory-app.png / r3-directory-prototype.png",
              "fault": "app: the prototype puts them side by side", "fix": "one row of filters"},
             {"n": 2, "type": "test", "what": "KF-3 looks for a combobox", "where": "acceptance/regression/KF-3.spec.ts:12",
              "evidence": "round-3-regression.log", "fault": "test: the form draws a button", "fix": "use the button"}]
    rec = {"kind": "final", "report_md": "# End review\\n## Open defects\\n...",
           "defects": {"counts": {"ui": 1, "requirement": 0, "nfr": 0, "test": 1, "data": 0, "environment": 0,
                                  "accepted": 2}, "items": items}}
    rec.update(over)
    return rec


def test_a_complete_record_passes():
    assert elixa_send.final_problem(_record()) is None


def test_the_end_review_from_15_dec_without_the_list_is_refused(tmp_path, capsys):
    rec = {"kind": "final", "report_md": "# End review\\n## Verdict"}
    assert "no defects" in elixa_send.final_problem(rec)
    assert elixa_send.send_check(tmp_path, "BUILD", "final-3", rec) is False
    assert "final-3 not sent" in capsys.readouterr().out


def test_counts_must_match_the_items_and_the_report_must_open_with_the_list():
    bad = _record()
    bad["defects"]["counts"]["ui"] = 3
    assert "counts.ui is 3" in elixa_send.final_problem(bad)
    assert "Open defects" in elixa_send.final_problem(_record(report_md="# End review"))
    untyped = _record()
    untyped["defects"]["items"][0]["type"] = "bug"
    assert "no type" in elixa_send.final_problem(untyped)


def test_other_records_are_not_touched(tmp_path, monkeypatch):
    monkeypatch.setenv("ELIXA_SEND", "off")
    assert elixa_send.send_check(tmp_path, "BUILD", "round-2", {"anything": 1}) is False   # off, not refused
