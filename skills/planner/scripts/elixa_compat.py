#!/usr/bin/env python3
"""Do these skills and this Elixa fit together? The check made when they connect.

Why (Bharath, 2026-12-01): the Elixa image is built from its own repository and the skills are downloaded from theirs,
so any pair can meet: new skills with an old Elixa, or an Elixa that changed a tool old skills still call. Without a
check, a run fails an hour in with "tool not found". The skills and Elixa touch in one place only, the MCP tools the
skills call, so that is what is compared:

  - tools:    every `codeloom_*` tool the skill's own text names (SKILL.md, prompts, scripts) must be offered by
              Elixa. The list is GENERATED from the skill (`generate`), never written by hand, so a skill that starts
              calling a new tool updates its requirement by itself; `stale` (run by Elixa's tests) fails while a file
              is out of date.
  - contract: Elixa only adds tools and optional fields. A breaking change (a tool removed or renamed, a field that
              now means something else) raises Elixa's contract number, reported by the tool `codeloom_contract`.
              CONTRACT below is the number these skills are written for; whoever makes a breaking change raises both.

Design: Elixa's docs/planner/WORKSTATION-AND-RUNNER-DESIGN.md, "Skills and Elixa: separate, checked when they connect".

    python3 elixa_compat.py generate          rewrite <skill>/elixa-requires.json for the planner and the builder
    python3 elixa_compat.py stale             exit 1 when a file differs from what generate would write
    python3 elixa_compat.py check [FOLDER]    ask the Elixa this folder's MCP server points at (default: the current
                                              folder; the server is "codeloom" or builder.json/planner.json
                                              mcpServer); exit 0 they fit, 1 they do not (each reason printed),
                                              2 Elixa could not be asked

Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent.parent                      # .../skills (planner and builder live side by side)
NAMES = ("planner", "builder", "resolver", "discovery", "prototype", "standards", "devops", "functional-test", "reports")
# Skills a person starts (Elixa never launches them): their requirement files are generated and kept current like the
# others, and Elixa's tests check it offers their tools, but a misfit never stops a launched run (needs_here leaves
# them out). The Elixa helper (Elixa docs/elixa/ELIXA-HELPER-CONSOLE-DESIGN-2026-12-15.md) is the first.
OPTIONAL = ("elixa-helper",)
# Tools the skills do without when Elixa does not have them yet: never a reason to refuse a run (the handoff record
# informs a build and never holds it, builder/scripts/handoff.py)
SOFT = {"codeloom_builder_plan_documents"}
CONTRACT = 1                                     # the Elixa contract these skills are written for
FILE = "elixa-requires.json"
TOOL = re.compile(r"(?<![.\w])codeloom_[a-z0-9_]*[a-z0-9]\b")      # not a function of a module (run_session.codeloom_server)
MCP_PREFIX = re.compile(r"mcp__[A-Za-z0-9-]+__")    # how Claude Code names a server's tool
OWN_DEF = re.compile(r"\b(?:def|function|const|let|var)\s+(codeloom_[a-z0-9_]+)")
TEXT = {".md", ".py", ".js", ".json", ".txt", ".yaml", ".yml", ".sh"}


def _files(skill: Path) -> Iterable[Path]:
    for p in sorted(skill.rglob("*")):
        if p.is_file() and p.suffix in TEXT and p.name != FILE and "__pycache__" not in p.parts:
            yield p


def required(skill: Path) -> Dict:
    """What the skill at `skill` needs from Elixa: the tools its text names, minus names it defines itself."""
    found, own = set(), set()
    for p in _files(skill):
        text = MCP_PREFIX.sub(" ", p.read_text(errors="ignore"))   # drop the "mcp__<server>__" prefix before scanning
        found |= set(TOOL.findall(text))
        own |= set(OWN_DEF.findall(text))
    return {"generatedBy": "planner/scripts/elixa_compat.py generate", "contract": CONTRACT,
            "tools": sorted(found - own - SOFT)}


def _render(data: Dict) -> str:
    return json.dumps(data, indent=2) + "\n"


def generate() -> int:
    for n in NAMES + OPTIONAL:
        (SKILLS / n / FILE).write_text(_render(required(SKILLS / n)))
        print(f"{n}/{FILE}: {len(required(SKILLS / n)['tools'])} tools, contract {CONTRACT}")
    return 0


def stale() -> int:
    bad = [n for n in NAMES + OPTIONAL if not (SKILLS / n / FILE).is_file()
           or (SKILLS / n / FILE).read_text() != _render(required(SKILLS / n))]
    for n in bad:
        print(f"{n}/{FILE} is out of date: run python3 planner/scripts/elixa_compat.py generate")
    return 1 if bad else 0


def compare(needs: List[Dict], offered: Iterable[str], contract: Optional[int], version: str = "") -> List[str]:
    """The reasons a pair does not fit, in plain words; [] when it fits. `needs`: the skills' requirement files.
    `contract` None means Elixa predates the contract (no `codeloom_contract` tool)."""
    have = set(offered)
    out = []
    elixa = f"this Elixa{f' ({version})' if version else ''}"
    if contract is None:
        out.append(f"{elixa} is older than these skills: it does not report its contract. Update Elixa "
                   "(~/elixa/elixa update, or the server's ./elixa.sh update).")
        return out
    want = {n.get("contract", CONTRACT) for n in needs}
    for c in sorted(want):
        if c < contract:
            out.append(f"{elixa} speaks contract {contract}; these skills were written for {c}: update the skills "
                       "(git pull in the skills folder, or ~/elixa/elixa update).")
        elif c > contract:
            out.append(f"these skills need contract {c}; {elixa} speaks {contract}: update Elixa.")
    missing = sorted({t for n in needs for t in n.get("tools", [])} - have)
    if missing:
        out.append(f"{elixa} does not offer {len(missing)} tool(s) these skills call: {', '.join(missing[:8])}"
                   f"{' ...' if len(missing) > 8 else ''}. Update Elixa.")
    return out


def needs_here() -> List[Dict]:
    out = []
    for n in NAMES:
        f = SKILLS / n / FILE
        if f.is_file():
            out.append(json.loads(f.read_text()))
    return out


def _server_name(folder: Path) -> str:
    for f in (folder / ".elixa" / "builder.json", folder / ".elixa" / "planner.json"):
        try:
            name = json.loads(f.read_text()).get("mcpServer")
            if name:
                return name
        except (OSError, ValueError):
            pass
    return "codeloom"


def ask(folder: Path) -> tuple:
    """(tools, contract, version) from the Elixa the folder's MCP server points at. Raises RuntimeError with the
    reason when it cannot be asked."""
    sys.path.insert(0, str(HERE))
    from elixa_upload import Client, server_config  # noqa: E402 - the planner's MCP client
    try:
        client = Client(server_config(folder, _server_name(folder)), folder)
    except BaseException as e:  # noqa: BLE001 - server_config exits when nothing is configured
        raise RuntimeError(str(e).strip() or type(e).__name__)
    try:
        tools = [t.get("name") for t in (client.request("tools/list", {}).get("tools") or [])]
        contract, version = None, ""
        if "codeloom_contract" in tools:
            ans = client.call("codeloom_contract", {})
            contract, version = ans.get("contract"), str(ans.get("version") or "")
        return tools, contract, version
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(str(e))
    finally:
        client.close()


def problems(folder: Path) -> List[str]:
    """The reasons this folder's Elixa and these skills do not fit ([] when they do). Raises RuntimeError when Elixa
    cannot be asked (a check that needs the answer must not pass without it)."""
    tools, contract, version = ask(folder)
    return compare(needs_here(), tools, contract, version)


def check(folder: Path) -> int:
    try:
        tools, contract, version = ask(folder)
    except RuntimeError as e:
        print(f"Elixa could not be asked: {e}")
        return 2
    reasons = compare(needs_here(), tools, contract, version)
    for r in reasons:
        print(f"- {r}")
    print(f"skills and Elixa: {'fit' if not reasons else 'DO NOT FIT'} (contract {contract}, {len(tools)} tools)")
    return 1 if reasons else 0


def main(argv: List[str]) -> int:
    if argv[:1] == ["generate"]:
        return generate()
    if argv[:1] == ["stale"]:
        return stale()
    if argv[:1] == ["check"]:
        return check(Path(argv[1]).expanduser().resolve() if len(argv) > 1 else Path.cwd())
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
