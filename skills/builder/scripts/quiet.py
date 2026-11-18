#!/usr/bin/env python3
"""Run a command and keep its output out of the agent's context.

Every turn of an agent re-sends everything it has seen, so a 20K-character Maven or Docker log read once is paid for
on every later turn. This runs the command, writes the whole output to a log file, and prints only what an agent
needs to decide the next step: the exit code, the lines that name a failure, and the last lines.

Usage (from the code folder root):
    python3 <scripts>/quiet.py <log-name> <command> [args...]
The log goes to .build-logs/<log-name>.log (git-ignored); read more of it with grep or sed -n when needed.
Exit code: the command's own.
"""
import re
import subprocess
import sys
from pathlib import Path

FAILURE = re.compile(r"(ERROR|FAIL|Exception|BUILD FAILURE|Tests run:.*Failures: [1-9]|Caused by|error:|refused|denied)",
                     re.IGNORECASE)
TAIL = 25
MAX_FAILURE_LINES = 40


def main(argv):
    """Run argv[2:] with output to .build-logs/<argv[1]>.log and print a short summary.

    @param argv the script name, the log name, then the command and its arguments
    @return the command's exit code (2 when called wrongly)
    """
    if len(argv) < 3:
        print(__doc__)
        return 2
    name = re.sub(r"[^A-Za-z0-9._-]", "_", argv[1])
    logs = Path(".build-logs")
    logs.mkdir(exist_ok=True)
    ignore = Path(".gitignore")
    if ignore.exists() and ".build-logs/" not in ignore.read_text():
        with ignore.open("a") as f:
            f.write("\n.build-logs/\n")
    log = logs / f"{name}.log"
    with log.open("w") as out:
        code = subprocess.call(argv[2:], stdout=out, stderr=subprocess.STDOUT)
    lines = log.read_text(errors="replace").splitlines()
    failures = [f"{i + 1}: {line[:300]}" for i, line in enumerate(lines) if FAILURE.search(line)]
    print(f"exit {code} · {len(lines)} lines in {log}")
    if failures:
        print(f"-- lines naming a failure ({len(failures)}, first {MAX_FAILURE_LINES}):")
        print("\n".join(failures[:MAX_FAILURE_LINES]))
    print(f"-- last {TAIL} lines:")
    print("\n".join(line[:300] for line in lines[-TAIL:]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
