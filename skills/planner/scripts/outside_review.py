#!/usr/bin/env python3
"""The outside review: one round by Codex, after Claude's own review and fixes (Bharath 2026-12-12: "one round
claude and one codex"; Cowork had its BRD reviewed by Codex). A reviewer trained differently has different blind
spots, which is the point. Used by discovery and the planner. No Claude model here.

Usage:
  outside_review.py --root <folder> --prompt <review prompt file> --out <findings.json>
                    [--fill KEY=VALUE ...] [--done <file of findings already handled>]

Prints one JSON line: {"ok": true, "findings": n, "blockers": n, "majors": n, "out": path}, or
{"ok": false, "skipped": "<why>"} when the outside review is off for this project (ELIXA_OUTSIDE_REVIEWER=claude)
or Codex is not installed, failed or timed out. It always exits 0: a skip never stops a run (Bharath: "only if
codex is present, else don't abend"). A skip is not a failure: Claude's review stands alone, and the caller says so.
Codex runs read-only: it reads the documents and changes nothing.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["pass", "summary", "issues"],
    "properties": {
        "pass": {"type": "boolean"}, "summary": {"type": "string"},
        "issues": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["key", "target", "severity", "file", "location", "problem", "evidence", "fix"],
            "properties": {k: {"type": "string"} for k in
                           ("key", "target", "file", "location", "problem", "evidence", "fix")} |
                          {"severity": {"type": "string", "enum": ["blocker", "major", "minor"]}}}}}}

FRAME = """You are the OUTSIDE reviewer of a set of documents in the folder {root}. Another reviewer has already
reviewed them and the authors fixed what it found{done}. You are a second, independent pair of eyes: find what is
still wrong. Read the files yourself; change nothing. The review instructions follow; where they mention returning
answers in some format, use the JSON response format you were given instead. Give each finding a key starting
"outside:". At most 12 findings, blockers first. pass = no blocker or major.

The writing rules every document must follow (a breach in a document the customer reads is a major):
{writing}

----- REVIEW INSTRUCTIONS -----
{prompt}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fill", action="append", default=[])
    ap.add_argument("--done", default="")
    ap.add_argument("--timeout", type=int, default=2400)
    a = ap.parse_args()
    if (os.getenv("ELIXA_OUTSIDE_REVIEWER") or "codex").lower() in ("claude", "off", "none"):
        print(json.dumps({"ok": False, "skipped": "the outside review is off for this project (How Elixa runs)"}))
        return 0
    codex = shutil.which("codex")
    if not codex:
        print(json.dumps({"ok": False, "skipped": "Codex is not installed on this machine"}))
        return 0
    root = os.path.abspath(os.path.expanduser(a.root))
    prompt = open(os.path.expanduser(a.prompt)).read()
    for kv in a.fill:
        k, _, v = kv.partition("=")
        prompt = prompt.replace("{{" + k + "}}", v)
    wpath = os.path.expanduser("~/.claude/commands/shared/writing.md")
    writing = open(wpath).read() if os.path.exists(wpath) else "Simple English, detailed, first principles; no AI jargon."
    done = f" (their answers are in {a.done}: do not raise a finding that is already answered there)" if a.done else ""
    text = FRAME.format(root=root, done=done, writing=writing, prompt=prompt)
    with tempfile.TemporaryDirectory() as tmp:
        sp = os.path.join(tmp, "schema.json")
        with open(sp, "w") as f:
            json.dump(SCHEMA, f)
        out_tmp = os.path.join(tmp, "last.json")
        try:
            r = subprocess.run([codex, "exec", "-s", "read-only", "-C", root, "--skip-git-repo-check", "--ephemeral",
                                "--output-schema", sp, "-o", out_tmp, "-"], input=text, capture_output=True,
                               text=True, timeout=a.timeout)
        except subprocess.TimeoutExpired:
            print(json.dumps({"ok": False, "skipped": f"Codex did not finish in {a.timeout} seconds"}))
            return 0
        if r.returncode != 0 or not os.path.exists(out_tmp):
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            print(json.dumps({"ok": False, "skipped": "Codex failed: " + " | ".join(tail)}))
            return 0
        try:
            res = json.load(open(out_tmp))
        except ValueError:
            print(json.dumps({"ok": False, "skipped": "Codex's answer was not the JSON asked for"}))
            return 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(res, f, indent=2)
    iss = res.get("issues") or []
    print(json.dumps({"ok": True, "findings": len(iss), "blockers": sum(i["severity"] == "blocker" for i in iss),
                      "majors": sum(i["severity"] == "major" for i in iss), "pass": res.get("pass"), "out": a.out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
