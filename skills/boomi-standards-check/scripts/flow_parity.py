#!/usr/bin/env python3
"""Prove a generated Boomi process implements its source flow — mechanically.

The standards and platform checks read only the target. That makes them structurally blind
to the failure that matters most: a target that is well-named, well-formed, deployable, and
does something *different from the source*. A lock moved after a decision, an invented read,
six branches collapsed into two — none of those are visible from the target alone.

So this check is **source-anchored**. It starts from what the source does and demands an
account of each step. Three inputs:

  source flow   the parsed step tree (seq, type, service, guard, order)
  target XML    the Boomi component, ideally pulled back from the platform
  manifest      the generator's own declaration of what each source step became

The manifest matters. Without it a checker has to guess which shape corresponds to which
step, and a guess that is usually right is worse than no check — it fails silently in
exactly the unusual cases worth catching. Requiring the generator to *declare* the mapping
turns a guess into an assertion that can be falsified.

Four rules, each catching a defect seen in practice:

  coverage    every source step is accounted for       — catches silently dropped behaviour
  existence   each declared shape is really in the XML  — catches a manifest that drifted
  reason      every INTENTIONAL explains itself         — catches "dropped because I forgot"
  order       mapped shapes follow the source's order   — catches a lock moved after a
                                                          decision, which is a different
                                                          program wearing the same name
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

OK, WARN, FAIL = "ok", "warn", "fail"
PRESENT, MISSING, INTENTIONAL = "PRESENT", "MISSING", "INTENTIONAL"

# Source step types that must show up in the target as something. A MAP with no live field
# operations, or a SEQUENCE that is only a scope, carries no behaviour of its own.
_BEHAVIOURAL = {"INVOKE", "BRANCH", "LOOP", "RETRY", "EXIT", "MAP"}


@dataclass
class ParityFinding:
    level: str
    seq: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level:4s}] step {self.seq or '-':<12s} {self.message}"


def target_shape_order(xml_text: str) -> List[str]:
    """Shape names in execution order, walked from `start` along the dragpoints.

    Reading document order instead would be wrong: Boomi stores shapes in whatever order
    they were written, and the graph is what executes. A branch is walked depth-first in
    dragpoint order, which is the order a reader follows on the canvas.
    """
    root = ET.fromstring(xml_text)
    shapes = {sh.get("name"): sh for sh in root.iter("shape")}
    start = next((n for n, sh in shapes.items() if sh.get("shapetype") == "start"), None)
    if not start:
        return list(shapes)

    order: List[str] = []
    seen: set = set()

    def walk(name: str) -> None:
        if name in seen or name not in shapes:
            return
        seen.add(name)
        order.append(name)
        for dp in shapes[name].iter("dragpoint"):
            walk(dp.get("toShape") or "")

    walk(start)
    # Anything unreachable still exists; append it so `existence` can see it.
    order += [n for n in shapes if n not in seen]
    return order


def flatten_source(steps: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Source steps in execution order — the seq's dotted parts, compared numerically."""
    def key(seq: str) -> List[int]:
        return [int(p) for p in seq.split(".") if p.isdigit()]
    return sorted(steps.items(), key=lambda kv: key(kv[0]))


def _carries_behaviour(step: Dict[str, Any]) -> bool:
    if step.get("type") not in _BEHAVIOURAL:
        return False
    if step.get("type") == "MAP":
        return bool(step.get("field_ops") or step.get("input_ops") or step.get("output_ops"))
    return True


def _is_component_level(entry: Dict[str, Any]) -> bool:
    """Some source steps become a whole component, not a shape inside one.

    A webMethods MAP service becomes a Boomi map component, which has no shapes at all.
    Demanding a shape name there forces the manifest to invent one, and an invented answer
    is worse than an honest "the component is the answer".
    """
    return str(entry.get("target_kind", "")).lower() == "component"


def _shapes_of(entry: Dict[str, Any]) -> List[str]:
    """Target shapes for one source step.

    One source step routinely becomes several target shapes: a webMethods adapter call that
    carried its own literal values becomes a Set Properties shape *and* a shared connector
    step. Forcing a single answer makes the manifest lie, and then the configuration rules
    look in the wrong shape and fail correct work.
    """
    v = entry.get("target_shape")
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [str(v)] if v else []


def check_parity(
    source: Dict[str, Any],
    manifest: Dict[str, Any],
    component_xml: str,
) -> List[ParityFinding]:
    out: List[ParityFinding] = []
    steps: Dict[str, Any] = source.get("steps") or {}
    declared = {str(e.get("seq")): e for e in (manifest.get("steps") or [])}
    shape_order = target_shape_order(component_xml)
    shape_index = {n: i for i, n in enumerate(shape_order)}

    # ── coverage + reason ────────────────────────────────────────────
    expected = [(seq, st) for seq, st in flatten_source(steps) if _carries_behaviour(st)]
    for seq, st in expected:
        entry = declared.get(seq)
        if st.get("disabled"):
            # Dead in the source. It needs no target, but it must not be forgotten either.
            if entry and entry.get("status") == PRESENT:
                out.append(ParityFinding(
                    WARN, seq, "coverage",
                    f"{st.get('label','')!r} is disabled in the source but the target "
                    f"implements it"))
            continue
        if entry is None:
            out.append(ParityFinding(
                FAIL, seq, "coverage",
                f"{st.get('label','')!r} is not accounted for — declare it PRESENT with a "
                f"target shape, or INTENTIONAL with a reason"))
            continue
        status = entry.get("status")
        if status == INTENTIONAL and not (entry.get("reason") or "").strip():
            out.append(ParityFinding(
                FAIL, seq, "reason",
                f"{st.get('label','')!r} is marked INTENTIONAL with no reason"))
        elif status == MISSING:
            out.append(ParityFinding(
                FAIL, seq, "coverage",
                f"{st.get('label','')!r} is declared MISSING — an unimplemented source "
                f"behaviour is a gap, not a decision"))

    # ── existence ────────────────────────────────────────────────────
    for seq, entry in declared.items():
        if entry.get("status") != PRESENT:
            continue
        if _is_component_level(entry):
            continue                       # satisfied by the component itself
        named = _shapes_of(entry)
        if not named:
            out.append(ParityFinding(FAIL, seq, "existence",
                                     "declared PRESENT with no target shape named"))
        for shape in named:
            if shape not in shape_index:
                out.append(ParityFinding(
                    FAIL, seq, "existence",
                    f"declared PRESENT as {shape!r}, which is not in the component"))

    # ── order ────────────────────────────────────────────────────────
    # Order is only meaningful between steps that actually run one after the other.
    # Children of a BRANCH are alternatives: exactly one arm executes, so asking whether
    # arm 4.3 comes before arm 4.2.1.2.1.2 is a question with no answer, and answering it
    # produces a false failure on a correct process. Compare siblings only where the
    # parent sequences them.
    #
    # Several source steps legitimately converge on one shape (six branch-specific updates
    # onto a single UPDATE), so a shape used more than once is skipped rather than treated
    # as disorder.
    seq_to_shape = {s: _shapes_of(e)[0] for s, e in declared.items()
                    if e.get("status") == PRESENT and not _is_component_level(e)
                    and _shapes_of(e)
                    and _shapes_of(e)[0] in shape_index}
    counts: Dict[str, int] = {}
    for sh in seq_to_shape.values():
        counts[sh] = counts.get(sh, 0) + 1

    def parent_of(seq: str) -> str:
        return seq.rsplit(".", 1)[0] if "." in seq else ""

    groups: Dict[str, List[str]] = {}
    for seq in seq_to_shape:
        groups.setdefault(parent_of(seq), []).append(seq)

    for parent, members in groups.items():
        if parent and (steps.get(parent, {}) or {}).get("type") == "BRANCH":
            continue                       # alternatives, not a sequence
        ordered = [s for s in sorted(members, key=lambda x: [int(p) for p in x.split(".")])
                   if counts[seq_to_shape[s]] == 1]
        prev_seq = prev_shape = None
        for seq in ordered:
            shape = seq_to_shape[seq]
            if prev_shape is not None and shape_index[shape] < shape_index[prev_shape]:
                out.append(ParityFinding(
                    FAIL, seq, "order",
                    f"runs at {shape} but source step {prev_seq} (mapped to {prev_shape}) "
                    f"comes first in the target — the target reorders the source"))
            prev_seq, prev_shape = seq, shape

        # A parent must run before the children it contains.
        if parent and parent in seq_to_shape:
            p_shape = seq_to_shape[parent]
            for seq in ordered:
                if shape_index[seq_to_shape[seq]] < shape_index[p_shape]:
                    out.append(ParityFinding(
                        FAIL, seq, "order",
                        f"runs at {seq_to_shape[seq]}, before its enclosing step "
                        f"{parent} at {p_shape}"))

    out.extend(config_findings(source, manifest, component_xml))

    if not any(f.level in (FAIL, WARN) for f in out):
        out.append(ParityFinding(
            OK, "", "parity",
            f"{len(expected)} behavioural source step(s) accounted for, in order, "
            f"with their configuration matching"))
    return out


# ── deep configuration ───────────────────────────────────────────────
#
# Existence is too weak a test. "Source step 4 became shape4" can be true while shape4
# routes on the wrong property, loops over the wrong array, or drops a hardcoded value the
# source depended on. So for each mapped step the source's own facts are extracted and
# looked for inside that shape's configuration.
#
# Every rule reports one of three verdicts, and the third matters as much as the others:
#   ok        the fact was found in the target shape
#   fail      the fact is absent — the target is configured differently from the source
#   unchecked the fact cannot be verified from XML alone; say so rather than imply a pass
#
# A checker that silently skips what it cannot see is indistinguishable from one that
# passes everything.


def _shape_xml(component_xml: str) -> Dict[str, str]:
    """Raw XML per shape name, so a fact can be looked for in the right place."""
    out: Dict[str, str] = {}
    for m in re.finditer(r'<shape\b[^>]*name="([^"]+)"[^>]*>.*?</shape>', component_xml, re.S):
        out[m.group(1)] = m.group(0)
    return out


def _tail(path: str) -> str:
    """`/Pkg.Records:doc/updateDetails/error_found` -> `error_found`."""
    return re.split(r"[/:.]", (path or "").rstrip("/"))[-1]


def _norm(text: str) -> str:
    """Letters and digits only, lower-cased.

    `error_found` becomes `ddp_ErrorFound` in any sane migration — renaming to the target's
    convention is correct work, and a checker that fails it teaches people to ignore the
    checker. Comparing on letters alone keeps the field identity while allowing the rename.
    """
    return re.sub(r"[^a-z0-9]", "", (text or "").casefold())


def config_findings(
    source: Dict[str, Any],
    manifest: Dict[str, Any],
    component_xml: str,
) -> List[ParityFinding]:
    steps: Dict[str, Any] = source.get("steps") or {}
    declared = {str(e.get("seq")): e for e in (manifest.get("steps") or [])}
    shapes = _shape_xml(component_xml)
    out: List[ParityFinding] = []

    for seq, entry in declared.items():
        if entry.get("status") != PRESENT:
            continue
        step = steps.get(seq)
        named = [n for n in _shapes_of(entry) if n in shapes]
        if not step or not named:
            continue
        # A step's facts may be spread across the shapes it became, so search all of them.
        shape_xml = "".join(shapes[n] for n in named)
        where = " + ".join(named)
        hay = shape_xml.casefold()

        # A branch must route on the same field the source switched on.
        if step.get("switch"):
            field = _tail(step["switch"])
            if field and _norm(field) not in _norm(shape_xml):
                out.append(ParityFinding(
                    FAIL, seq, "config",
                    f"the source switches on {step['switch']!r} but {where} "
                    f"never mentions {field!r}"))

        # A loop must iterate the same collection.
        if step.get("in_array"):
            arr = _tail(step["in_array"])
            if arr and _norm(arr) not in _norm(shape_xml):
                out.append(ParityFinding(
                    WARN, seq, "config",
                    f"the source iterates {step['in_array']!r}; {where} does "
                    f"not mention {arr!r} — confirm the split or loop targets the same data"))

        # A retry must keep its budget: a different number is different behaviour.
        if step.get("count"):
            if str(step["count"]) not in shape_xml:
                out.append(ParityFinding(
                    FAIL, seq, "config",
                    f"the source retries {step['count']} times; {where} does "
                    f"not carry that count"))

        # Hardcoded values the source sets are contract, not decoration.
        literals = [op.get("value") for op in (step.get("field_ops") or [])
                    + (step.get("input_ops") or [])
                    if op.get("op") == "SET" and isinstance(op.get("value"), str)
                    and op.get("value").strip() and not op.get("disabled")]
        # A source literal may embed a variable — `... at %currentDate%.` — which the
        # target resolves its own way, usually static text plus a property. Requiring the
        # whole string verbatim would fail a correct migration, so each fixed fragment is
        # checked and the placeholder is not. The words a support team reads still have to
        # be there; only the substitution mechanism is allowed to differ.
        def _fragments(v: str) -> List[str]:
            return [f.strip() for f in re.split(r"%[^%]*%", v) if len(f.strip()) > 3]

        missing = []
        for v in literals:
            frags = _fragments(v)
            if frags:
                if any(f.casefold() not in hay for f in frags):
                    missing.append(v)
            elif v.casefold() not in hay:
                missing.append(v)
        if missing:
            out.append(ParityFinding(
                FAIL, seq, "config",
                f"{len(missing)} hardcoded value(s) the source sets are absent from "
                f"{where}: {', '.join(repr(v) for v in missing[:3])}"))

        # An external call's identity: the service being invoked should be traceable.
        svc = step.get("service") or ""
        if svc and not svc.startswith(("pub.", "wm.", "tundra.")):
            leaf = svc.rsplit(":", 1)[-1]
            if _norm(leaf) not in _norm(shape_xml) and not entry.get("note"):
                out.append(ParityFinding(
                    WARN, seq, "unchecked",
                    f"calls {svc!r}. A connector step names its operation by componentId, "
                    f"so this cannot be confirmed from the process XML — check the "
                    f"operation component, or record what it became in the manifest note"))

        # Field-level mapping is real behaviour and is NOT verifiable here: a Boomi map
        # lives in its own component, keyed by profile element ids that carry no field
        # names. Saying so is the honest answer.
        ops = len([o for o in (step.get("field_ops") or []) if not o.get("disabled")])
        if ops and step.get("type") == "MAP":
            out.append(ParityFinding(
                WARN, seq, "unchecked",
                f"{ops} field operation(s) cannot be verified from the process XML — the "
                f"mapping lives in a separate map component; check it by hand"))

    return out


# ── field mapping ────────────────────────────────────────────────────
#
# A Boomi map stores `<Mapping fromKey="3" toKey="3"/>` — numbers, not field names — so a
# map read on its own says nothing. But the numbers are element keys in the two profiles the
# map names, and those profiles do carry field names. Join the three components and the
# mapping becomes readable:
#
#     map fromKey=3 -> source profile key 3 -> "fromCurrency"
#     map toKey=3   -> target profile key 3 -> "currencyFrom"
#
# The source side already knows what the original map produced: every COPY records the
# target path it wrote. So the question a machine can answer is the one that matters most —
# **is any field the source produced missing from the target?** A dropped field is silent in
# production until someone downstream notices a column is empty.


def _profile_fields(xml_text: str) -> Dict[str, str]:
    """element key -> field name, for a JSON or XML profile."""
    return dict(re.findall(
        r'(?:JSONObjectEntry|XMLElement)[^>]*key="(\d+)"[^>]*name="([^"]+)"', xml_text))


def _component_index(files: Dict[str, str]) -> Dict[str, str]:
    """componentId -> XML, for every component we were given."""
    out: Dict[str, str] = {}
    for xml in files.values():
        m = re.search(r'componentId="([^"]+)"', xml)
        if m:
            out[m.group(1)] = xml
    return out


def _leaf(path: str) -> str:
    """`/doc/companies[0]/companyCode` -> `companyCode`."""
    return re.sub(r"\[\d+\]", "", (path or "")).rstrip("/").rsplit("/", 1)[-1]


def map_findings(source: Dict[str, Any], files: Dict[str, str]) -> List[ParityFinding]:
    """Compare the fields the source map produced against those the Boomi map produces."""
    steps: Dict[str, Any] = source.get("steps") or {}
    by_id = _component_index(files)

    produced_by_source: Dict[str, str] = {}      # target field -> source field
    for st in steps.values():
        for op in st.get("field_ops") or []:
            if op.get("op") == "COPY" and op.get("to") and not op.get("disabled"):
                produced_by_source[_leaf(op["to"])] = _leaf(op.get("from") or "")
    if not produced_by_source:
        return []

    maps = [x for x in files.values() if 'type="transform.map"' in x]
    if not maps:
        return [ParityFinding(
            WARN, "", "mapping",
            f"the source map produces {len(produced_by_source)} field(s), but no Boomi map "
            f"component was supplied to check against")]

    out: List[ParityFinding] = []
    for map_xml in maps:
        m_from = re.search(r'fromProfile="([^"]+)"', map_xml)
        m_to = re.search(r'toProfile="([^"]+)"', map_xml)
        name = (re.search(r'name="([^"]+)"', map_xml) or [None, "map"])[1]
        if not (m_from and m_to):
            continue
        src_prof, tgt_prof = by_id.get(m_from.group(1)), by_id.get(m_to.group(1))
        if not (src_prof and tgt_prof):
            out.append(ParityFinding(
                WARN, "", "unchecked",
                f"{name}: its profiles were not supplied, so the field names behind the "
                f"mapping keys cannot be resolved — pull both profiles and re-run"))
            continue

        src_fields, tgt_fields = _profile_fields(src_prof), _profile_fields(tgt_prof)
        produced_by_target = {
            tgt_fields.get(t, f"key {t}") for _, t in
            re.findall(r'<Mapping fromKey="(\d+)"[^>]*toKey="(\d+)"', map_xml)}

        missing = sorted(f for f in produced_by_source
                         if not any(_norm(f) == _norm(t) for t in produced_by_target))
        if missing:
            out.append(ParityFinding(
                FAIL, "", "mapping",
                f"{name} does not produce {len(missing)} field(s) the source map produced: "
                f"{', '.join(missing)}"))

        extra = sorted(t for t in produced_by_target
                       if not any(_norm(t) == _norm(f) for f in produced_by_source))
        if extra:
            out.append(ParityFinding(
                WARN, "", "mapping",
                f"{name} produces {len(extra)} field(s) the source did not: "
                f"{', '.join(extra)} — new behaviour, or a renamed field to confirm"))

        if not missing and not extra:
            out.append(ParityFinding(
                OK, "", "mapping",
                f"{name}: all {len(produced_by_source)} source-produced field(s) present"))
    return out


def load_mapping_csv(path: Path) -> Dict[str, List[Dict[str, str]]]:
    """The project's field mappings, grouped by source service.

    CodeLoom's workbook already holds every field the source moves, with its transform, its
    condition and whether it is live. Reading that export covers every service in one run
    instead of one flow at a time, and it uses the artifact a person reviews rather than a
    second derivation of the same thing.

    CSV rather than .xlsx on purpose: this checker stays stdlib-only so it can run anywhere.
    """
    import csv

    out: Dict[str, List[Dict[str, str]]] = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            unit = (row.get("Source Map Unit") or "").strip()
            if unit:
                out.setdefault(unit, []).append(row)
    return out


def mapping_csv_findings(
    mappings: Dict[str, List[Dict[str, str]]],
    files: Dict[str, str],
    declared_for: Optional[Dict[str, str]] = None,
) -> List[ParityFinding]:
    """Check every Boomi map against the fields the source service of the same name moved.

    Only *live* rows are required. A row the source marks `disabled-in-source` or
    `dropped-by-design` is behaviour the source does not perform, and demanding it in the
    target would be demanding dead code be resurrected.
    """
    by_id = _component_index(files)
    maps = [x for x in files.values() if 'type="transform.map"' in x]
    if not maps or not mappings:
        return []

    out: List[ParityFinding] = []
    for map_xml in maps:
        name = (re.search(r'name="([^"]+)"', map_xml) or [None, "map"])[1]
        m_from, m_to = (re.search(r'fromProfile="([^"]+)"', map_xml),
                        re.search(r'toProfile="([^"]+)"', map_xml))
        if not (m_from and m_to):
            continue
        src_prof, tgt_prof = by_id.get(m_from.group(1)), by_id.get(m_to.group(1))
        if not (src_prof and tgt_prof):
            continue
        tgt_fields = _profile_fields(tgt_prof)
        produced = {tgt_fields.get(t, "") for _, t in
                    re.findall(r'<Mapping fromKey="(\d+)"[^>]*toKey="(\d+)"', map_xml)}

        # Which source service does this map stand for? Take the declaration if there is
        # one. Guessing from the name cannot work here: the Gates naming standard for a map
        # is [map] <Src>_<Tgt>_<Object>, which deliberately says nothing about the source
        # service it replaces. `[map] Oraebs_Basware_ExchangeRates` is a correct name for a
        # map of `Maps:mapOracleToBasware` and shares not one word with it.
        unit = (declared_for or {}).get(name)
        if unit is None:
            stem = _norm(name.split("]", 1)[-1])
            unit = next((u for u in mappings
                         if _norm(u.rsplit(":", 1)[-1])
                         and _norm(u.rsplit(":", 1)[-1]) in stem), None)
        if unit is None:
            out.append(ParityFinding(
                WARN, "", "unchecked",
                f"{name}: which source service this map replaces was not declared, and the "
                f"name cannot reveal it — add a parity manifest naming this component, so "
                f"its fields can be checked against the source"))
            continue

        wanted = {r["Target Field"]: r for r in mappings[unit]
                  if (r.get("Status") or "") == "wired" and (r.get("Target Field") or "").strip()
                  and (r.get("Transform") or "") != "drop"}
        missing = sorted(f for f in wanted
                         if not any(_norm(f) == _norm(p) for p in produced if p))
        if missing:
            out.append(ParityFinding(
                FAIL, "", "mapping",
                f"{name} does not produce {len(missing)} live field(s) that "
                f"{unit.rsplit(':', 1)[-1]} moves: {', '.join(missing)}"))
        else:
            out.append(ParityFinding(
                OK, "", "mapping",
                f"{name}: all {len(wanted)} live field(s) from "
                f"{unit.rsplit(':', 1)[-1]} are produced"))
    return out


# ── SQL ──────────────────────────────────────────────────────────────
#
# Two questions, and they are worth different amounts.
#
#   Is it well-formed?      A lint. Catches an unbalanced quote or a missing FROM before the
#                           statement reaches a database. Cheap and shallow.
#   Does it match the source? Far stronger. The webMethods adapter keeps its statement, so
#                           the target can be held to the same table and the same columns.
#                           A migrated query against the wrong view returns rows and looks
#                           fine, which is the sort of defect that reaches production.
#
# This is a lint, not a parser. It will not catch a semantic error, a bad join, or a
# predicate that changes which rows come back. Those stay with a person.

_SQL_VERBS = ("select", "insert", "update", "delete", "merge", "alter", "call", "with")


def sql_lint(sql: str) -> List[str]:
    """Obvious malformations, in plain terms. Empty list means nothing obvious is wrong."""
    problems: List[str] = []
    q = " ".join((sql or "").split())
    if not q:
        return problems

    low = q.casefold()
    if not low.startswith(_SQL_VERBS):
        problems.append(f"does not begin with a SQL verb (starts {q.split(' ')[0]!r})")
    if q.count("'") % 2:
        problems.append("an odd number of single quotes — a string is not closed")
    if q.count('"') % 2:
        problems.append("an odd number of double quotes — an identifier is not closed")
    if q.count("(") != q.count(")"):
        problems.append(f"{q.count('(')} opening and {q.count(')')} closing parentheses")
    if low.startswith("select") and " from " not in low and "dual" not in low:
        problems.append("a SELECT with no FROM")
    if low.startswith("update") and " set " not in low:
        problems.append("an UPDATE with no SET")
    if low.startswith("insert") and " into " not in low:
        problems.append("an INSERT with no INTO")
    if re.search(r",\s*(from|where)\b", low):
        problems.append("a trailing comma before FROM or WHERE")
    if re.search(r"\bwhere\s*$", low):
        problems.append("a WHERE with no condition")
    return problems


def _norm_table(t: str) -> str:
    """`apps.GCCA_APIA_EXCHANGE_RATE_V` -> `gcca_apia_exchange_rate_v`.

    The schema prefix is dropped: Boomi carries it on the connection, so a target that omits
    it is configured correctly, not wrongly.
    """
    return (t or "").strip('"').rsplit(".", 1)[-1].casefold()


def load_source_sql(path: Path) -> Dict[str, Dict[str, str]]:
    import csv

    out: Dict[str, Dict[str, str]] = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            out[(row.get("Service") or "").strip()] = row
    return out


def sql_findings(
    source_sql: Dict[str, Dict[str, str]],
    files: Dict[str, str],
    declared_for: Optional[Dict[str, str]] = None,
) -> List[ParityFinding]:
    """Lint every target statement, and compare it to the source where one is declared."""
    out: List[ParityFinding] = []
    by_service = {k.rsplit(":", 1)[-1]: v for k, v in source_sql.items()}

    for xml in files.values():
        if 'type="connector-action"' not in xml:
            continue
        name = (re.search(r'name="([^"]+)"', xml) or [None, "operation"])[1]
        m = re.search(r'<field id="query"[^>]*value="([^"]*)"', xml)
        if not m:
            continue
        sql = m.group(1).replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")

        for problem in sql_lint(sql):
            out.append(ParityFinding(FAIL, "", "sql", f"{name}: {problem}"))

        # Compare against the source, where the manifest says which service this replaces.
        src_name = (declared_for or {}).get(name)
        src = by_service.get((src_name or "").rsplit(":", 1)[-1]) if src_name else None
        if src is None:
            out.append(ParityFinding(
                WARN, "", "unchecked",
                f"{name}: which source adapter service this replaces was not declared, so "
                f"its table and columns were not compared — add it to the manifest"))
            continue
        if (src.get("Kind") or "") != "literal":
            out.append(ParityFinding(
                WARN, "", "unchecked",
                f"{name}: the source service builds its SQL from adapter configuration "
                f"({src.get('Kind')}), so there is no statement to compare against"))
            continue

        want_table = _norm_table(src.get("Table", ""))
        if want_table and want_table not in sql.casefold():
            out.append(ParityFinding(
                FAIL, "", "sql",
                f"{name} queries a different table: the source reads "
                f"{src.get('Table')!r}"))

        want_cols = [c for c in (src.get("Columns") or "").split(";") if c]
        missing = [c for c in want_cols if c.casefold() not in sql.casefold()]
        if missing:
            out.append(ParityFinding(
                FAIL, "", "sql",
                f"{name} does not read {len(missing)} column(s) the source reads: "
                f"{', '.join(missing)}"))
        if not missing and want_table and want_table in sql.casefold():
            out.append(ParityFinding(
                OK, "", "sql",
                f"{name}: same table, all {len(want_cols)} source column(s) present"))
    return out


def load_source(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text())


def summarise(source: Dict[str, Any], manifest: Dict[str, Any]) -> str:
    steps = source.get("steps") or {}
    declared = {str(e.get("seq")): e for e in (manifest.get("steps") or [])}
    beh = [s for s, st in steps.items() if _carries_behaviour(st) and not st.get("disabled")]
    present = sum(1 for s in beh if declared.get(s, {}).get("status") == PRESENT)
    intent = sum(1 for s in beh if declared.get(s, {}).get("status") == INTENTIONAL)
    return (f"{len(beh)} behavioural source steps: {present} PRESENT, "
            f"{intent} INTENTIONAL, {len(beh) - present - intent} unaccounted")
