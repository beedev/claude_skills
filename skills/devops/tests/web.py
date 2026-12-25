"""What the tests of the web hosting writer share: a web app beside a backend, in a repository of its own."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import k8s
from install import install

EXAMPLE = json.loads((k8s.HERE.parent / "kit/amplify/settings.example.json").read_text())


class Web:
    def __init__(self, d: Path):
        self.app = d / "app"
        self.app.mkdir()
        shutil.copytree(k8s.HERE / "sample-web", self.app / "web")
        install("amplify", self.app)
        self.s = copy.deepcopy(EXAMPLE)
        self.s["web"].update(install="true", tests="test -s src/word.txt", build="sh build.sh")
        self.save()
        k8s.git(self.app, "init", "-q", "-b", "main")
        (self.app / ".gitignore").write_text("release/web/results/\n__pycache__/\n")
        self.commit()

    def save(self):
        (self.app / "release/web/settings.json").write_text(json.dumps(self.s, indent=1))

    def commit(self, word=None):
        if word:
            (self.app / "web/src/word.txt").write_text(word)
        k8s.git(self.app, "add", "-A"), k8s.git(self.app, "commit", "-qm", "x", "--allow-empty")
        return k8s.git(self.app, "rev-parse", "--short=12", "HEAD")

    def run(self, *a, **env):
        import os
        r = subprocess.run([sys.executable, "release/web/release.py", *a], cwd=self.app, env={**os.environ, **env}, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def result(self, name):
        return json.loads((self.app / f"release/web/results/{name}.json").read_text())
