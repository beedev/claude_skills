"""What a pull request goes through: `release.py check`, for real, with Terraform and the security scan. No AWS.

Needs Docker (Trivy) and Terraform. About a minute.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import floci as f

pytestmark = pytest.mark.skipif(not (shutil.which("docker") and shutil.which("terraform")), reason="needs Docker and Terraform")


@pytest.fixture
def repo(tmp_path):
    d = tmp_path / "repo"
    shutil.copytree(f.HERE / "sample", d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(f.KIT, d / "release", ignore=shutil.ignore_patterns(".terraform", ".terraform-*", "results", "__pycache__"))
    shutil.move(d / "settings.json", d / "release" / "settings.json")

    def git(*a):
        return f.run("git", "-c", "user.name=t", "-c", "user.email=t@example.test", *a, cwd=d).stdout.strip()

    def commit():
        git("add", "-A"), git("commit", "-qm", "x")
        return git("rev-parse", "HEAD")

    def check(base):
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("AWS_")}, "AWS_SECRET_ACCESS_KEY": "must-not-reach-the-tests"}
        # Terraform's AWS plugin is several hundred MB: fetched once for this computer, not once for every check
        cache = pathlib.Path.home() / ".cache/elixa-tests/terraform"
        cache.mkdir(parents=True, exist_ok=True)
        env["TF_PLUGIN_CACHE_DIR"] = str(cache)
        r = subprocess.run([sys.executable, "release/release.py", "check", "--base", base], cwd=d, env=env, capture_output=True, text=True)
        print(r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    git("init", "-q")
    return d, commit, check


def test_a_pull_request(repo):
    d, commit, check = repo
    s = json.loads((d / "release/settings.json").read_text())
    s["backend"]["tests"] = 'test -z "$AWS_SECRET_ACCESS_KEY"'                  # the unit tests get no access to AWS
    (d / "release/settings.json").write_text(json.dumps(s))
    base = commit()
    (d / "app/migrations/V2__more.sql").write_text("ALTER TABLE notes ADD COLUMN extra text;")
    commit()
    code, out = check(base)
    assert code == 0 and "ready to release" in out

    (d / "app/migrations/V3__drop.sql").write_text("ALTER TABLE notes DROP COLUMN body;")
    # made up, and split so that no scanner takes this file for a leak
    (d / "release/infra/oops.tf").write_text('locals {\n  key = "' + "AKIA" + "Z7QK3MNPX4RTB2WD" + '"\n}\n')
    commit()
    code, out = check(base)
    assert code == 1 and "V3__drop.sql: drops column notes.body" in out
    assert "secret in release/infra/oops.tf" in out and "Z7QK3MNPX4RTB2WD" not in out
    assert "not ready: database changes, security scan" in out


def test_settings_that_must_not_pass(repo):
    d, commit, check = repo
    p = d / "release/settings.json"
    s = json.loads(p.read_text())
    s["environments"]["test"]["allowed_cidrs"] = ["0.0.0.0/0"]
    s["environments"]["production"]["environment"]["AUTH_MODE"] = "standin"
    s["environments"]["production"]["database"]["backup_days"] = 0
    p.write_text(json.dumps(s))
    code, out = check(commit())
    assert code == 2 and "can never be open to everyone" in out and "not to the stand-in login" in out and "backup_days must be 7" in out
