"""The pack check passes a sound draft and catches what a person must never be offered: an invented quote, a rule
whose check is missing or crashes, a default rule copied under a new id, an answer outside a question's options."""
import json
import subprocess
import sys
from pathlib import Path

S = Path(__file__).resolve().parents[1] / "scripts"
OK_CHECK = "import argparse, sys\nap = argparse.ArgumentParser(); ap.add_argument('--code'); ap.parse_args(); sys.exit(0)\n"


def draft(tmp: Path, rules, architecture=None) -> Path:
    d = tmp / "inputs" / "standards-draft"
    (d / "sources").mkdir(parents=True)
    (d / "sources" / "std.md").write_text("Every service MUST log through SLF4J and never print to the console.\n")
    (d / "elixa" / "core").mkdir(parents=True)
    (d / "elixa" / "core" / "standards.json").write_text(json.dumps({"rules": [{"id": "secrets", "rule": "No secrets in code."}]}))
    (d / "elixa" / "architecture-questions.json").write_text(json.dumps([{"id": "B1", "type": "choice",
                                                                       "options": ["monolith", "microservices"]}]))
    (d / "pack" / "checks").mkdir(parents=True)
    (d / "pack" / "checks" / "slf4j.py").write_text(OK_CHECK)
    (d / "pack" / "checks" / "boom.py").write_text("raise SystemExit(3)\n")
    (d / "pack" / "standards.json").write_text(json.dumps({"name": "X", "layer": "org", "rules": rules,
                                                           "architecture": architecture or {}}))
    assert subprocess.run([sys.executable, str(S / "text.py"), str(d)], capture_output=True).returncode == 0
    return d


def check(d: Path):
    p = subprocess.run([sys.executable, str(S / "check_pack.py"), str(d)], capture_output=True, text=True)
    return p.returncode, p.stdout


GOOD = {"id": "slf4j", "rule": "Log through SLF4J.", "covers": ["backend"], "check": "slf4j",
        "source": {"file": "std.md", "quote": "Every service MUST log through SLF4J"}}


def test_a_sound_draft_passes(tmp_path):
    code, out = check(draft(tmp_path, [GOOD, {**GOOD, "id": "words", "check": "review"}],
                            {"B1": {"value": "monolith", "why": "std.md: ..."}}))
    assert code == 0, out
    assert json.loads((tmp_path / "inputs/standards-draft/pack-check.json").read_text())["checked"] == 1


def test_what_must_never_reach_a_person_is_caught(tmp_path):
    rules = [{**GOOD, "source": {"file": "std.md", "quote": "Services should use Log4j everywhere"}},
             {**GOOD, "id": "crash", "check": "boom"},
             {**GOOD, "id": "gone", "check": "nowhere"},
             {**GOOD, "id": "my-secrets", "rule": "No secrets in code.", "check": "review"}]
    code, out = check(draft(tmp_path, rules, {"B1": {"value": "serverless", "why": "x"}, "Z9": {"value": 1, "why": "x"}}))
    assert code == 1
    for want in ("quote is not word for word", "boom.py exits 3", "no such script", "repeats the default rule secrets",
                 "'serverless' is not one of", "Z9 is not an architecture question"):
        assert want in out, (want, out)
