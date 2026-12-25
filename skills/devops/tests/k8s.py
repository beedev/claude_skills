"""What the tests of the Kubernetes writer share: the sample app in a repository of its own, a platform's repository, and its settings."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kit"))
from install import install  # noqa: E402

EXAMPLE = json.loads((HERE.parent / "kit/kubernetes/settings.example.json").read_text())


def git(cwd, *a):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *a], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


class World:
    def __init__(self, d: Path, registry: str):
        import shutil
        self.app, self.platform, self.registry = d / "app", d / "platform.git", registry
        shutil.copytree(HERE / "sample", self.app, ignore=shutil.ignore_patterns("__pycache__", "settings.json", "keyflow"))
        install("kubernetes", self.app)
        git(d, "init", "-q", "--bare", "-b", "main", str(self.platform))
        seed = d / "seed"
        git(d, "clone", "-q", str(self.platform), str(seed))
        (seed / "README.md").write_text("the platform")
        git(seed, "checkout", "-qB", "main"), git(seed, "add", "-A"), git(seed, "commit", "-qm", "start"), git(seed, "push", "-q", "origin", "main")
        self.s = copy.deepcopy(EXAMPLE)
        self.s["registry"] = registry
        self.s["architecture"] = "ARM64" if os.uname().machine == "arm64" else "X86_64"
        self.s["platform"]["repository"] = str(self.platform)
        for e in self.s["environments"].values():
            e.pop("kube_context")
        self.save()
        git(self.app, "init", "-q", "-b", "main")
        (self.app / ".gitignore").write_text("release/results/\n__pycache__/\n")
        self.commit()

    def save(self):
        (self.app / "release/settings.json").write_text(json.dumps(self.s, indent=1))

    def commit(self):
        git(self.app, "add", "-A"), git(self.app, "commit", "-qm", "x", "--allow-empty")
        return git(self.app, "rev-parse", "--short=12", "HEAD")

    def run(self, *a, **env):
        r = subprocess.run([sys.executable, "release/release.py", *a], cwd=self.app, env={**os.environ, **env}, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def result(self, name):
        return json.loads((self.app / f"release/results/{name}.json").read_text())

    def merge(self, out):
        """The platform's people approve the pull request."""
        branch = next(s["detail"] for s in out["steps"] if s["name"] == "branch")
        c = self.platform.parent / f"merge-{branch.replace('/', '-')}-{len(list(self.platform.parent.iterdir()))}"
        git(self.platform.parent, "clone", "-q", str(self.platform), str(c))
        git(c, "merge", "-q", f"origin/{branch}"), git(c, "push", "-q", "origin", "main")
        return c

    def asked(self, path):
        return git(self.platform, "show", f"main:{path}")
