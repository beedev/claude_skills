"""Scenario test of the prototype stage's scripts, from a fresh planning folder, in a real browser.

A supplied prototype holds a screen no requirement asks for (Team chat), a dead button (Export), a broken link,
and misses one requirement's screen (ORD-03). The stage must: refuse to start without people; take a working copy
and leave the original untouched; find all four problems; after the update (here written by the test, as a fixer
would), pass coverage and crawl, prove the rule, and log every decision.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent / "scripts"


def run(*args, cwd=None):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=cwd)


def test_supplied_prototype_is_checked_updated_in_a_copy_and_logged(tmp_path):
    root = tmp_path / "plan"
    shutil.copytree(HERE / "fixture", root)
    people = root / ".prototype" / "people.json"
    saved = people.read_text()
    people.unlink()

    assert run(S / "requirements.py", "collect", "--root", root).returncode == 0
    r = run(S / "requirements.py", "check", "--root", root)
    assert r.returncode == 1 and "no kinds of people" in r.stdout
    people.write_text(saved)
    assert run(S / "requirements.py", "check", "--root", root).returncode == 0

    original = {p: p.read_bytes() for p in (root / "supplied").rglob("*") if p.is_file()}
    proto = root / "prototype-updated"
    assert run(S / "build.py", "copy", "--from", root / "supplied", "--out", proto).returncode == 0
    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0

    crawl = run(S / "crawl.py", proto)
    assert crawl.returncode == 1
    c = json.loads((proto / "results" / "crawl-clerk.json").read_text())
    assert any(d["control"] == "Export" for d in c["dead"]) and c["notFound"] == ["#/nowhere"]
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "before")
    assert cov.returncode == 1
    before = json.loads((root / ".prototype" / "coverage-before.json").read_text())
    assert before["missing"] == ["ORD-03"] and before["screens_without_requirement"] == ["Team chat"]

    # the update a fixer makes: add the report, remove the chat, fix the dead button and the broken link
    (proto / "screens" / "extra.js").unlink()
    orders = (proto / "screens" / "orders.js").read_text()
    orders = orders.replace('<button class="btn secondary">Export</button>', '')
    orders = orders.replace(' <a href="#/nowhere">Broken link</a>', '')
    (proto / "screens" / "orders.js").write_text(orders)
    (proto / "screens" / "report.js").write_text("""P.screen({id: 'report', title: 'Approved this week', route: '/report',
  roles: ['manager'], reqs: ['ORD-03'], nav: {group: 'Work', label: 'Weekly report'}, home: true,
  render() { const a = P.store.get('orders').filter(o => o.status === 'approved');
    return `<h1>Approved this week</h1><p>${a.length} orders, total ${a.reduce((n, o) => n + o.total, 0)}</p>`; }});
""")
    dec = root / ".prototype" / "decisions"
    dec.mkdir()
    (dec / "orders.json").write_text(json.dumps([
        {"id": "orders-PD-01", "action": "add", "item": "Weekly report screen", "requirement": "ORD-03",
         "why": "ORD-03 had no screen", "screens": ["Approved this week"]},
        {"id": "orders-PD-02", "action": "remove", "item": "Team chat screen and its menu link", "requirement": "",
         "why": "No requirement asks for a chat", "screens": ["Team chat"]},
        {"id": "orders-PD-03", "action": "remove", "item": "Export button on Orders", "requirement": "",
         "why": "No requirement asks for an export, and it did nothing", "screens": ["Orders"]}]))
    (proto / "tests").mkdir(exist_ok=True)
    shutil.copy(root / "supplied" / "tests" / "assertions.json", proto / "tests" / "orders.json")
    (proto / "tests" / "assertions.json").unlink()
    (proto / "tests" / "orders.json").write_text((proto / "tests" / "orders.json").read_text().replace(
        '"start": "#/chat"', '"start": "#/orders"').replace('see:Not available for Manager', 'see:Orders'))

    assert run(S / "build.py", "index", "--root", root, "--out", proto).returncode == 0
    assert run(S / "merge_tests.py", proto).returncode == 0
    assert run(S / "crawl.py", proto).returncode == 0, "crawl after the update"
    a = run(S / "assertions.py", proto)
    assert a.returncode == 0, a.stdout
    cov = run(S / "coverage.py", "--root", root, "--proto", proto, "--label", "after")
    assert cov.returncode == 0, cov.stdout
    after = json.loads((root / ".prototype" / "coverage-after.json").read_text())
    assert after["counts"].get("Rule proven") == 1 and not after["missing"]
    assert run(S / "finish.py", "log", "--root", root, "--proto", proto).returncode == 0
    log = (proto / "prototype-decisions.md").read_text()
    assert "Team chat" in log and "ORD-03" in log
    assert run(S / "build.py", "bundle", "--out", proto).returncode == 0
    assert run(S / "finish.py", "manifest", "--root", root, "--proto", proto, "--mode", "updated",
               "--supplied", "supplied").returncode == 0
    assert run(S / "finish.py", "stale", "--root", root).returncode == 0

    # the original is exactly as it was given
    assert {p: p.read_bytes() for p in (root / "supplied").rglob("*") if p.is_file()} == original
    # a changed input makes it stale
    req = root / "inputs" / "requirements.json"
    req.write_text(req.read_text().replace("this week", "this month"))
    assert run(S / "finish.py", "stale", "--root", root).returncode == 1


def test_no_requirements_means_no_prototype(tmp_path):
    r = run(S / "requirements.py", "collect", "--root", tmp_path)
    assert r.returncode == 2 and "discovery" in r.stdout
