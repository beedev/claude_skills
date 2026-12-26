"""Opengrep over a small project with planted faults, with the real program when this computer has it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import code_scan  # noqa: E402

BAD = {
    "frontend/src/Page.tsx": "export const Page = (props: { t: string }) => <div dangerouslySetInnerHTML={{ __html: props.t }} />;\n",
    "src/main/java/Find.java": "import java.sql.*;\nclass Find {\n  void go(Connection c, String name) throws SQLException {\n    Statement s = c.createStatement();\n"
                               "    s.executeQuery(\"select * from t where n = '\" + name + \"'\");\n  }\n}\n",
    "scripts/helper.py": "import subprocess, sys\nsubprocess.run(sys.argv[1], shell=True)\n",
    "tests/a.spec.ts": "eval(process.argv[2]);\n",
}


@pytest.mark.skipif(not code_scan.TOOLS.exists(), reason="Opengrep is not on this computer yet")
def test_planted_faults_are_found_in_the_screens_and_in_the_backend(tmp_path):
    for name, text in BAD.items():
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    got = code_scan.scan(tmp_path)
    where = {f["file"]: f["helper"] for f in got["findings"]}
    assert where == {"frontend/src/Page.tsx": False, "src/main/java/Find.java": False, "scripts/helper.py": True}, got
    assert got["status"] == "fail" and "executeQuery" not in str(got["findings"])
    for name in list(BAD)[:2]:
        (tmp_path / name).unlink()
    assert code_scan.scan(tmp_path)["status"] == "pass"            # the helper script is listed, and is no fault of the app


def test_a_program_that_is_not_the_published_one_is_not_used(tmp_path, monkeypatch):
    import io
    monkeypatch.setattr(code_scan, "TOOLS", tmp_path / "tools")
    monkeypatch.setattr(code_scan.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"something else"))
    got = code_scan.scan(tmp_path)
    assert got["status"] == "notrun" and "not the published one" in got["tail"] and not (tmp_path / "tools").exists()
