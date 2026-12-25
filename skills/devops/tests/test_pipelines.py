"""Each pipeline file calls only commands its kit accepts, and its shell parts are good shell. A real GitHub or GitLab is not used."""
import re
import subprocess
import sys

import pytest
import yaml

import k8s

CI = k8s.HERE.parent / "kit/ci"


def scripts(v):
    if isinstance(v, dict):
        for k, x in v.items():
            if k in ("run", "script", "before_script"):
                yield from [x] if isinstance(x, str) else x
            else:
                yield from scripts(x)
    elif isinstance(v, list):
        for x in v:
            yield from scripts(x)


@pytest.mark.parametrize("f", sorted(CI.glob("*.yml")), ids=lambda p: p.name)
def test_every_command_is_one_the_kit_knows(f):
    doc = yaml.safe_load(f.read_text())
    kit = {"release": "release", "kubernetes": "kubernetes", "amplify": "amplify"}[f.stem.split("-")[1]]
    source = (k8s.HERE.parent / "kit" / kit / "release.py").read_text()
    known = set(re.search(r'"command", choices=\[([^]]*)', source)[1].replace('"', "").split(", "))
    asked = {x for x in ((doc.get(True) or {}).get("workflow_dispatch") or {}).get("inputs", {}).get("action", {}).get("options", [])}
    found = list(scripts(doc))
    for s in found:
        assert subprocess.run(["bash", "-n"], input=s, text=True, capture_output=True).returncode == 0, s
        for command, rest in re.findall(r"release\.py (\S+)(.*)", s):
            if "$" not in command:
                asked.add(command)
            for flag in re.findall(r"--[a-z]+", rest):
                assert f'"{flag}"' in source, (flag, s)
        assert ("release/web/release.py" in s) == ("release.py" in s and kit == "amplify"), s
    assert asked and asked <= known, asked - known
    assert not re.search(r"\$\{\{ *inputs|\$\{\{ *github.event.inputs", "\n".join(found))         # what a person types never becomes a command


def test_the_way_a_person_starts_production(tmp_path):
    """The line of the manual job, with a kit that only says how it was called."""
    (tmp_path / "release").mkdir()
    (tmp_path / "release/release.py").write_text("import sys; print(sys.argv[1:])")
    job = yaml.safe_load((CI / "gitlab-kubernetes.yml").read_text())["release-production"]["script"]
    say = lambda **env: subprocess.run(["bash", "-ec", "\n".join(job).replace("python3", sys.executable)], cwd=tmp_path, env=env, text=True, capture_output=True).stdout.strip()  # noqa: E731
    assert say() == "['prepare', 'production', '--push']"
    assert say(ACTION="rollback", VERSION="abc") == "['rollback', 'production', '--version', 'abc', '--push']"
    assert say(ACTION="verify", VERSION="abc") == "['verify', 'production']"
