#!/usr/bin/env python3
"""PostToolUse hook: tell a builder subagent to hand over once it has made HANDOVER_AT tool calls.

Why (token review, 2026-11-19): an agent re-sends its whole conversation on every turn, so its cost grows with the
square of its length. The prompts already said "hand over after about 30 tool calls", but a developer made 136 calls
without doing so: a rule an agent must count for itself is not followed. This hook counts for it.

Counts per subagent (`agent_id` in the hook input); the main session (no agent_id) is never counted. At HANDOVER_AT
calls, and every 10 calls after, it adds a message to that subagent's context. Counts live in ~/.cache/elixa-builder/.
Started by the launcher for phased runs only (`claude --settings`), so a run without `phased` is unchanged.
Proven 2026-11-19: under `claude -p` the hook fires inside a subagent and the message reaches it.
"""
import json
import os
import sys
from pathlib import Path

HANDOVER_AT = int(os.environ.get("BUILDER_HANDOVER_AT", "35"))
STORE = Path.home() / ".cache" / "elixa-builder" / "handover"


def main() -> None:
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    aid = d.get("agent_id")
    if not aid:
        return
    STORE.mkdir(parents=True, exist_ok=True)
    f = STORE / str(aid).replace("/", "_")
    n = (int(f.read_text()) if f.exists() else 0) + 1
    f.write_text(str(n))
    if n >= HANDOVER_AT and (n - HANDOVER_AT) % 10 == 0:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": (
            f"BUILDER HANDOVER (from the builder's own hook, as your prompt says): you have made {n} tool calls. "
            "If your prompt has a hand-over rule, follow it now: commit what builds, write your handoff file "
            "(what is done, what is next, the files touched, what still fails, what you learned) and return "
            "`handoff`. If it has none, finish the smallest useful part and return.")}}))


if __name__ == "__main__":
    main()
