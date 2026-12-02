#!/usr/bin/env python3
"""Build docs/START-HERE.md: the lead-in page of the project's document pack.

What it is for: one page that explains the whole workflow (what we produce, how a refresh runs,
how each stage is checked), shows the state of the LATEST run, and sends each reader to the
right page. Every number and status is read from files, never typed in, so the page can't
drift from what the pipeline actually did.

Reads:  tools/pipeline/runs/<latest>/run.json   (written by the workflow's wrap-up stage)
        docs/requirements/register.json         (requirements counts)
        docs/analysis/heuristic-review.md        (finding counts)
        tools/pipeline/state.json, tools/arch-pack/pack.json (tab ids for links)
Writes: docs/START-HERE.md
Run:    cd <project> && python3 <planner skill>/scripts/build_start_page.py <runId>
"""
import os
import json
import sys
import re
from pathlib import Path

ROOT = Path(os.environ.get("PLANNER_ROOT") or os.getcwd()).resolve()  # the project folder, not this skill
PROJECT = os.environ.get("PLANNER_PROJECT_NAME") or (json.loads((ROOT / ".elixa" / "planner.json").read_text()).get("projectName")
           if (ROOT / ".elixa" / "planner.json").is_file() else None) or "the project"
PIPE = ROOT / "tools" / "pipeline"
OUT = ROOT / "docs" / "START-HERE.md"

SHEET = "https://claude.ai/artifact/GCJRy1ejeFJArBkHjVniNZ"
BOARD = "https://claude.ai/artifact/AT3GDZDTfgwPe3KdHxe4UQ"
PACK = "https://claude.ai/artifact/6sBa7iZJA2hvBMHsC49nGU"


def latest_run():
    runs = sorted(p for p in (PIPE / "runs").glob("*/run.json"))
    return json.loads(runs[-1].read_text()) if runs else None


def tabs():
    cfg = json.loads((ROOT / "tools" / "arch-pack" / "pack.json").read_text())
    return {t["id"]: t["label"] for t in cfg["tabs"]}


def link(tab_id, label=None):
    t = tabs()
    return f"[{label or t.get(tab_id, tab_id)}](#{tab_id})" if tab_id in t or tab_id == "overview" else (label or tab_id)


def register_numbers():
    reg = json.loads((ROOT / "docs" / "requirements" / "register.json").read_text())
    items = [i for i in reg["items"] if i.get("status") != "Resolved"]
    must = [i for i in items if i["priority"] == "Must"]
    full = sum(1 for i in must if i["prototype_coverage"] == "Full")
    sup = sum(1 for i in items if i["model_support"] == "Supported")
    series = {p: sum(1 for i in items if i["id"].startswith(p)) for p in ("XR", "NR", "PS")}
    return {"total": len(items), "must": len(must), "must_full": full, "model_supported": sup, **series,
            "conflicts": len(reg.get("Conflicts", [])), "questions": len(reg.get("Client questions", [])),
            "proto_only": len(reg.get("Prototype-only", []))}


def heuristic_numbers():
    """(findings, fixed in the prototype), or None when no usability review was made (a stage run need not make one;
    the pack of PromoEngine v1's run 2026-11-16-3 failed on this file being absent)."""
    f = ROOT / "docs" / "analysis" / "heuristic-review.md"
    if not f.is_file():
        return None
    txt = f.read_text()
    ids = set(re.findall(r"\bH-\d{2}\b", txt))
    fixed = set(re.findall(r"data-closure=\"[^\"]*?(H-\d{2})", "".join(
        p.read_text() for p in (ROOT / "prototype" / "screens").glob("*.js"))))
    return len(ids), len(fixed)


def run_section(run):
    if not run:
        return "No pipeline run has been recorded yet. The first full run will fill this section."
    lines = [f"**Latest run: {run['date']}** ({run.get('kind', 'pipeline run')}).", ""]
    if run.get("summary"):
        lines += [run["summary"], ""]
    if run.get("inputs"):
        i = run["inputs"]
        lines += [f"**Inputs used** (a supplied input supersedes our default): requirements = {i.get('requirements')}; "
                  f"data model = {i.get('dataModel')}; architecture = {i.get('architecture')}.", ""]
    lines += ["| Stage | Result |", "| --- | --- |"]
    for stage, result in run.get("stages", {}).items():
        lines.append(f"| {stage} | {result} |")
    reviews = run.get("reviews", [])
    if reviews:
        lines += ["", "**Quality reviews** (review → fix → review again; a target is *clean* when no blocker or major issue is left):", "",
                  "| What was reviewed | Rounds | Result |", "| --- | --- | --- |"]
        for r in reviews:
            res = (r["note"] if r.get("note") else "clean" if r.get("converged")
                   else f"**not clean**: {len(r.get('open', []))} issue(s) for a person to decide")
            lines.append(f"| {r['target']} | {r.get('rounds', '?')} | {res} |")
        open_items = [f"- {r['target']}: {issue_text(i)}" for r in reviews for i in r.get("open", [])]
        if open_items:
            lines += ["", "**Waiting for a person** (the loop could not settle these):", ""] + open_items
    return "\n".join(lines)


def build():
    run = latest_run()
    n = register_numbers()
    h = heuristic_numbers()
    usability = (f"{h[0]} usability findings, {h[1]} fixed in the prototype." if h
                 else "No usability review yet (heuristic-review was not made).")
    md = f"""# Start here: the {PROJECT} POC workspace

This page is the way in. It explains what this workspace produces, how it is kept up to date, and where each reader should go. It is generated from the files by the planner skill (`scripts/build_start_page.py` in the skill, not a copy in this folder) on every run, so its numbers and status are always the latest; don't edit it by hand.

## 1. What this workspace is for

Bass Pro's promotion engine POC has three moving sources:
- the **Figma design**, which changes as the designers work;
- the client's **requirements Excel**;
- our **data model**.

Each time one of them changes, the same questions come back:
- Does the clickable prototype still match the design?
- Which requirements does it show?
- Can the data model hold what the screens show?
- Is the design usable, for every kind of user?
- What does each person on the team need to do next?

This workspace answers those questions the same way every time. A pipeline rebuilds and re-checks everything, then writes one report per reader.

## 2. The flow at a glance

```mermaid
flowchart LR
  Q[Requirement stories<br/>Jira or Excel] --> RQ[0 Requirements<br/>intake, validate<br/>vs customer Excel]
  RQ --> A
  F[Figma design] --> I[1 Intake<br/>snapshot]
  I --> D[2 Diff<br/>what changed]
  D --> U[3 Update<br/>prototype screens]
  U --> V[4 Verify<br/>links, money]
  V --> R1{{Review loop}}
  R1 --> A[5 Analyse: prototype → stories<br/>→ data model → architecture;<br/>personas, usability]
  A --> R2{{Review loop<br/>per analysis}}
  R2 --> T[6 Trace<br/>gaps, register]
  T --> R3{{Review loop}}
  R3 --> P[7 Reports<br/>architect, BA,<br/>designer, data modeler]
  P --> R4{{Review loop<br/>per report}}
  R4 --> S[8 Sync<br/>Sheet, this pack]
  X[Customer Excel] --> RQ
  M[Data model] --> A
```

Every arrow is a fixed stage in `.claude/workflows/promo-refresh.js`.
- **Scripts do the deterministic work,** so it gives the same answer every time: the Figma diff, the link audit, the traceability, the register and this page.
- **Agents do the work that needs judgment:** updating screens, analysing, writing reports.
- **No agent output is trusted until it is checked.** After every agent stage, the **review loop** runs. An independent reviewer checks the work against its sources and lists the issues by severity. A separate fixer fixes the serious ones. A new reviewer then confirms each fix itself and looks for anything the fix broke. This repeats until nothing serious is left, or 3 rounds have passed. Whatever is still open is shown below as waiting for a person, never dropped.

## 3. Where things stand

{run_section(run)}

**Headline numbers** (more in {link('overview', 'Overview')}):
- {n['total']} requirements: {n['XR']} from the Excel, {n['NR']} non-functional, {n['PS']} persona and permission rules.
- {n['must_full']} of {n['must']} Must requirements fully work in the prototype.
- {n['model_supported']} of {n['total']} are fully supported by the data model.
- {n['proto_only']} prototype features the Excel never asked for.
- {n['conflicts']} conflicts and {n['questions']} questions for the client.
- {usability}

## 4. Where to go, by reader

| You are | Start with | Then |
| --- | --- | --- |
| Anyone, first time | {link('summary')} (what is missing where, and the decisions needed) | this page's section 5 |
| Business analyst | the [requirements register in Claude Sheets]({SHEET}) (filterable, one row per requirement) | {link('traceability')}, {link('requirements-excel')}, {link('personas')} |
| Architect | {link('architecture')} and the [architecture whiteboard]({BOARD}) | the draw.io file `docs/architecture/promoengine-azure.drawio`; {link('model-vs-prototype')} |
| Designer | {link('heuristic-review')} | {link('figma-questions')}; the designer report, when one was asked for, in `docs/reports/designer/` |
| Data modeler | {link('data-model')} and {link('model-vs-prototype')} | the data-modeler report, when one was asked for, in `docs/reports/data-modeler/` |
| Client stakeholder | {link('summary')}, section 7 (decisions) | the "Client questions" sheet in the [register]({SHEET}) |

The clickable prototype itself is a local folder (`prototype/index.html`), not published. It carries the client's branding.

## 5. Decisions waiting

These are listed in {link('summary')}, section 7: architecture decisions (Blob snapshots, Container Apps vs AKS, version approval), prototype additions (a BOGO basket, a "View as" role switch), revising two of our own role proposals, and the client questions with the biggest effect (approval before go-live, editing a live promotion, "lowest price always wins").

## 6. How to refresh

After the Figma design (or the Excel, or the data model) changes, ask Claude Code in this repo: **"run promo-refresh with date YYYY-MM-DD"**.
- **If Figma refuses the call** (the account's monthly quota is small), export the Prototype page as PNG from the Figma desktop app into `tools/pipeline/png/<date>/` and run again.
- **To re-check only one part** after a manual fix, add `only prototype`, `only analysis`, `only trace` or `only reports`.

Full instructions: `tools/pipeline/README.md`. Shareable links: [this pack]({PACK}), [register]({SHEET}), [whiteboard]({BOARD}). All three are private until shared from the page's Share menu.
"""
    OUT.write_text(md)
    print(f"wrote {OUT.relative_to(ROOT)} (latest run: {run['date'] if run else 'none'})")


# ── the start page of any other project (2026-11-16) ─────────────────────────────────────────────────────────────
# The page above is bp_promo's: its share links, its decisions, its Figma refresh. Written into another project it
# would state that project's facts wrongly (PromoEngine v1's run 2026-11-16-3 nearly published it; a missing file
# crashed it first). Any project without tools/arch-pack/pack.json gets this page instead, built only from the run's
# own records: run.json (what was made, the reviews), plan.json (what waits and why) and the catalog (who reads what).
CATALOG = Path(__file__).resolve().parent.parent / "catalog.json"


def _runs_dir() -> Path:
    prof = ROOT / ".elixa" / "planner.json"
    paths = (json.loads(prof.read_text()).get("paths") or {}) if prof.is_file() else {}
    return ROOT / (paths.get("runs") or ".elixa/planner/runs")


def _run_key(arg) -> str:
    if arg:
        return arg
    state = ROOT / ".elixa" / "planner" / "state.json"
    return json.loads(state.read_text()).get("last_run", "") if state.is_file() else ""


def _rel(path: str) -> str:
    return path.replace(" ", "%20")


def issue_text(i) -> str:
    """Return one open review issue as text: "[severity] problem" for a structured issue, the text itself when a
    review recorded it as plain text (CRM App run 2026-12-02: the pack failed on such an issue).

    i: the issue, a dict or a string.
    """
    if isinstance(i, dict):
        return f"[{i.get('severity')}] {i.get('problem')}"
    return str(i)


def build_generic(arg=None):
    key = _run_key(arg)
    rdir = _runs_dir() / key
    run = json.loads((rdir / "run.json").read_text()) if (rdir / "run.json").is_file() else {}
    plan = json.loads((rdir / "plan.json").read_text()) if (rdir / "plan.json").is_file() else {}
    cat = {d["id"]: d for d in json.loads(CATALOG.read_text())["deliverables"]}
    title = lambda i: (cat.get(i) or {}).get("shortTitle") or (cat.get(i) or {}).get("title") or i
    lines = [f"# Start here: {PROJECT}", "",
             f"Built by the planner from run {key or '(none yet)'}{' on ' + run['date'] if run.get('date') else ''}, from the run's "
             "own records. Do not edit it by hand: the next run writes it again. The same documents are in Elixa "
             "(the project's Planner, Documents).", "", "## This run", ""]
    lines += [run.get("summary") or "No summary recorded.", ""]
    stages = run.get("stages") or {}
    if stages:
        lines += ["| Deliverable | Result |", "| --- | --- |"]
        lines += [f"| {title(k)} | {' '.join(str(v).split()).replace('|', '/')} |" for k, v in stages.items()]
        lines.append("")
    reviews = run.get("reviews") or []
    if reviews:
        lines += ["**Reviews** (review, fix, review again; clean = no blocker or major left):", "",
                  "| What was reviewed | Rounds | Result |", "| --- | --- | --- |"]
        for r in reviews:
            res = "clean" if r.get("converged") else f"**not clean**: {len(r.get('open') or [])} issue(s) for a person"
            lines.append(f"| {r.get('target')} | {r.get('rounds', '?')} | {res} |")
        lines.append("")
    waiting = [d for d in plan.get("deliverables") or [] if d.get("decision") == "blocked"]
    open_items = [(r.get("target"), i) for r in reviews for i in r.get("open") or []]
    lines += ["## Waiting for a person", ""]
    if not waiting and not open_items:
        lines.append("Nothing from this run.")
    for d in waiting:
        lines.append(f"- **{title(d['id'])}** is blocked: {d.get('reason') or 'see the plan'}.")
    for target, i in open_items:
        # a review may record an open issue as plain text instead of {severity, problem} (CRM App run 2026-12-02:
        # the pack failed here with "'str' object has no attribute 'get'" and nothing was uploaded)
        lines.append(f"- {target}: {issue_text(i)}")
    # by role, from the run's own records (2026-11-16: the role reports are made on demand only; this section is the
    # everyday "what changed for me, what waits on me", with no model)
    lines += ["", "## For each role", ""]
    readers = {}
    for did, d in cat.items():
        for out in d.get("outputs") or []:
            path = out.replace("<runId>", key)
            if (ROOT / path).exists():
                for who in d.get("readers") or ["Everyone"]:
                    readers.setdefault(who, []).append(f"[{title(did)}]({_rel(path)})")
                break
    if (ROOT / "docs" / "deliverables" / "architecture-decisions.md").is_file():
        readers.setdefault("Architect", []).insert(0, "[Architecture decisions](docs/deliverables/architecture-decisions.md)")
    log_file = ROOT / ".elixa" / "decisions.json"
    log = json.loads(log_file.read_text()) if log_file.is_file() else {}
    if (ROOT / "docs" / "deliverables" / "decision-log.md").is_file():
        readers.setdefault("Architect", []).insert(0, "[Decision log](docs/deliverables/decision-log.md)")
    made = {d["id"] for d in plan.get("deliverables") or [] if d.get("decision") == "produce"}
    report_of = {"BA": "ba", "Designer": "designer", "Architect": "architect", "Data modeler": "data-modeler"}
    roles = sorted({w for d in cat.values() for w in d.get("readers") or []} | set(readers))
    for who in roles:
        mine = [i for i, d in cat.items() if who in (d.get("readers") or [])]
        new_here = [title(i) for i in mine if i in made and not i.startswith("report-") and i != "pack"]
        blocked = [d for d in waiting if d["id"] in mine]
        issues = [(t, i) for t, i in open_items if any(t and (t.endswith(m) or m in t) for m in mine)]
        proposed = (log.get("counts") or {}).get("proposed", 0) if who == "Architect" else 0
        if not (new_here or blocked or issues or proposed or readers.get(who)):
            continue
        lines += [f"### {who}", ""]
        lines.append("- **Made or remade in this run:** " + (", ".join(new_here) if new_here else "nothing for you."))
        waits = [f"{title(d['id'])} is blocked ({d.get('reason') or 'see the plan'})" for d in blocked]
        waits += [f"{t}: {issue_text(i)}" for t, i in issues]
        if proposed:
            waits.append(f"{proposed} decision{'s' if proposed != 1 else ''} wait{'s' if proposed == 1 else ''} on the Decisions page")
        lines.append("- **Waiting on you:** " + ("; ".join(waits) if waits else "nothing."))
        if readers.get(who):
            lines.append("- **Read:** " + ", ".join(readers[who]))
        if who in report_of:
            lines.append(f"- **A full {who} report** is made on demand: in Elixa, Documents, \"Make the report\" "
                         f"(it goes to `docs/reports/{report_of[who]}/`).")
        lines.append("")
    lines += ["", f"The run's plan, with every decision and its reason: `{_runs_dir().relative_to(ROOT) / key / 'plan.md'}`.", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines))
    print(f"wrote {OUT.relative_to(ROOT)} (run {key or 'none'})")


if __name__ == "__main__":
    if (ROOT / "tools" / "arch-pack" / "pack.json").is_file():
        build()               # bp_promo's own page
    else:
        build_generic(sys.argv[1] if len(sys.argv) > 1 else None)
