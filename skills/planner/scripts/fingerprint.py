#!/usr/bin/env python3
"""Deterministic input fingerprints for the planner and the executor.

Both the planner (when it writes inputs.json and plan.json) and the executor
(when it refuses a stale plan) call this script, so the two always compute a
fingerprint the same way. Never re-describe the method in prose; call this.

Usage (run from the project root, or set PLANNER_ROOT):
  python3 fingerprint.py <path> [<path> ...]   one line per path: "<sha256>  <path>"
  python3 fingerprint.py --combine <sha256> ...  the inputsFingerprint of plan.json

Method:
  file    sha256 of the file's bytes.
  folder  sha256 of a listing with one line per file, "<sha256 of file>  <path>\n",
          where <path> is relative to the project root (e.g. "prototype/app.js"),
          every file below the folder is included (hidden files too, symlinks followed
          as files), and lines are sorted by path as raw bytes (the C locale order).
          This equals: find <folder> -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
  combine sha256 of the given fingerprints, sorted, joined by "\n", no trailing newline.
          Empty fingerprints (missing inputs) are left out.
"""
import hashlib
import os
import sys


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def folder_sha256(rel_folder):
    rel_folder = rel_folder.rstrip("/")
    paths = []
    for dirpath, _dirs, files in os.walk(rel_folder, followlinks=True):
        for name in files:
            paths.append(os.path.join(dirpath, name))
    paths.sort(key=lambda p: p.encode("utf-8"))
    listing = "".join(f"{file_sha256(p)}  {p}\n" for p in paths)
    return hashlib.sha256(listing.encode("utf-8")).hexdigest()


def fingerprint(rel_path):
    if os.path.isdir(rel_path):
        return folder_sha256(rel_path)
    if os.path.isfile(rel_path):
        return file_sha256(rel_path)
    raise SystemExit(f"fingerprint.py: no such file or folder: {rel_path}")


def combine(fingerprints):
    kept = sorted(f for f in fingerprints if f)
    return hashlib.sha256("\n".join(kept).encode("utf-8")).hexdigest()


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    root = os.environ.get("PLANNER_ROOT")
    if root:
        os.chdir(root)
    if argv[0] == "--combine":
        print(combine(argv[1:]))
        return
    for p in argv:
        print(f"{fingerprint(p)}  {p}")


if __name__ == "__main__":
    main(sys.argv[1:])
