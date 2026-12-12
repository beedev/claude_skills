"""The outside review never stops a run: no Codex, or switched off, is a skip with exit 0."""
import json
import os
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "outside_review.py")


def run(tmp_path, env):
    (tmp_path / "p.md").write_text("Review the folder.")
    r = subprocess.run([sys.executable, SCRIPT, "--root", str(tmp_path), "--prompt", str(tmp_path / "p.md"),
                        "--out", str(tmp_path / "o.json")], capture_output=True, text=True, env=env)
    return r.returncode, json.loads(r.stdout)


def test_no_codex_is_a_skip_not_a_failure(tmp_path):
    code, out = run(tmp_path, {"PATH": "/usr/bin:/bin"})
    assert code == 0 and out["ok"] is False and "not installed" in out["skipped"]


def test_switched_off_for_the_project_is_a_skip(tmp_path):
    code, out = run(tmp_path, {**os.environ, "ELIXA_OUTSIDE_REVIEWER": "claude"})
    assert code == 0 and out["ok"] is False and "off" in out["skipped"]
