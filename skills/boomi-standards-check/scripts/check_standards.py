#!/usr/bin/env python3
"""Check Boomi component XML against a customer's development standards.

Deliberately standalone: no CodeLoom import, no Boomi SDK, stdlib + PyYAML only. Anyone
building Boomi components — with the Companion, by hand, or from a migration — can run it.
The rules live in the profile YAML, so this file holds no customer's opinions.

Design notes worth keeping:

* Findings, not booleans. "Cannot tell yet" is a real answer: while an application-code
  list is provisional an unknown code warns rather than fails, and saying so is more useful
  than a green tick that means nothing.
* Every finding cites the standards section it came from, so an argument about a rule is an
  argument with the document rather than with the tool.
* Two of the eight peer-review checks are not implemented on purpose. Approved technical
  flow needs the architect's diagram; load testing is not in the XML. Pretending otherwise
  would make the report a worse signal than no report.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

try:
    import yaml
except ImportError:                                    # pragma: no cover
    sys.stderr.write("PyYAML is required: pip install pyyaml\n")
    raise SystemExit(2)

OK, WARN, FAIL = "ok", "warn", "fail"

# Boomi wraps every component in bns:Component. The namespace is stable.
_NS = {"bns": "http://api.platform.boomi.com/"}

# Boomi component `type` -> the key(s) used in the profile's naming.tags map. A type may
# admit several tags: Boomi calls a main process, a subprocess and an API listener all
# `type="process"`, so requiring [main] of every one of them invents a rule the standard
# does not contain -- and a checker that invents rules gets switched off.
_TYPE_TO_TAGKEY = {
    "process": ("process", "subprocess", "api_listener"),
    "profile.json": ("profile_json",),
    "profile.xml": ("profile_xml",),
    "profile.flatfile": ("profile_flatfile",),
    "transform.map": ("map",),
    "processproperty": ("process_property",),
    "crossref": ("crossref_table",),
    "webservice": ("api_listener",),
    "api": ("api_service",),
}


@dataclass
class Finding:
    level: str
    component: str
    rule: str
    section: str
    message: str

    def __str__(self) -> str:
        # `platform` findings come from Boomi, not from a customer's document, so they get
        # no section number — "(Section platform)" would misattribute the rule.
        if not self.section:
            where = ""
        elif self.section == "platform":
            where = " (platform rule)"
        elif self.section == "source":
            where = " (source parity)"
        else:
            where = f" (Section {self.section})"
        return f"[{self.level:4s}] {self.component}: {self.message}{where}"


@dataclass
class Component:
    """The parts of a Boomi component XML this checker reasons about."""

    path: Path
    name: str
    type: str
    folder_id: str
    folder_name: str
    xml: str
    root: Optional[ET.Element]

    @classmethod
    def load(cls, path: Path) -> "Component":
        text = path.read_text(errors="replace")
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            root = None
        attrs = root.attrib if root is not None else {}
        return cls(
            path=path,
            name=attrs.get("name", path.stem),
            type=attrs.get("type", ""),
            folder_id=attrs.get("folderId", ""),
            folder_name=attrs.get("folderFullPath", attrs.get("folderName", "")),
            xml=text,
            root=root,
        )

    def shapes(self) -> List[ET.Element]:
        return list(self.root.iter("shape")) if self.root is not None else []


# ── checks ───────────────────────────────────────────────────────────
#
# Each takes (component, profile) and yields findings. A check that cannot apply yields
# nothing rather than a false pass.


def check_type_tag(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    tags = ((p.get("naming") or {}).get("tags") or {})
    section = str(tags.get("section", "5.3"))
    keys = _TYPE_TO_TAGKEY.get(c.type) or ()
    expected = [tags[k] for k in keys if k in tags]
    if not expected:
        return
    hit = next((e for e in expected if c.name.startswith(e)), None)
    if hit:
        yield Finding(OK, c.name, "type_tag", section, f"carries {hit}")
    else:
        yield Finding(FAIL, c.name, "type_tag", section,
                      f"a {c.type} component must be named "
                      f"{' or '.join(expected)} ...")


def check_main_pattern(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    rule = ((p.get("naming") or {}).get("main_process") or {})
    pattern, section = rule.get("pattern"), str(rule.get("section", "5.3"))
    if not pattern or c.type != "process":
        return
    tags = ((p.get("naming") or {}).get("tags") or {})
    if not c.name.startswith(tags.get("process", "[main]")):
        return                                  # a [sub] is not held to this pattern
    m = re.match(pattern, c.name)
    if not m:
        yield Finding(FAIL, c.name, "main_process", section,
                      "does not match [main] <source>_<target>_<object>")
        return

    if not rule.get("uses_application_codes"):
        return
    codes_block = p.get("application_codes") or {}
    known = {k.casefold() for k in (codes_block.get("codes") or {})}
    policy = str(codes_block.get("unknown_code_policy", WARN)).lower()
    level = FAIL if policy == FAIL else WARN
    provisional = str(codes_block.get("status", "")).lower() == "provisional"
    for role in ("source", "target"):
        code = (m.groupdict().get(role) or "")
        if code.casefold() in known:
            continue
        tail = " — the registered list is provisional" if provisional and level == WARN else ""
        yield Finding(level, c.name, "application_codes", section,
                      f"{role} code {code!r} is not registered{tail}")


def check_folder(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    folders = p.get("folders") or {}
    section = str(folders.get("section", "6"))
    rules = folders.get("required") or {}
    if not rules:
        return
    for prefix, required in rules.items():
        if not c.name.startswith(prefix):
            continue
        # Resolve the id to a path where the profile knows it. A local component carries
        # only the id; the path appears once Boomi returns it on a pull.
        where = c.folder_name or (folders.get("ids") or {}).get(c.folder_id, "") or c.folder_id
        if not where:
            yield Finding(WARN, c.name, "folder", section,
                          f"no folder recorded on the component; must be in {required!r}")
        elif required.casefold() not in where.casefold():
            yield Finding(FAIL, c.name, "folder", section,
                          f"is in {where!r}; components named {prefix} belong in {required!r}")
        else:
            yield Finding(OK, c.name, "folder", section, f"in {required!r}")
        return


def check_no_groovy(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    rule = p.get("no_groovy") or {}
    section = str(rule.get("section", "7.7"))
    if rule.get("enabled") is False:
        return
    hits = re.findall(
        r"""language\s*=\s*['"]?groovy\d*['"]?|<groovy|dataprocessscript[^>]*groovy""",
        c.xml, re.IGNORECASE)
    if hits:
        yield Finding(FAIL, c.name, "no_groovy", section,
                      f"contains Groovy scripting ({len(hits)} reference(s)); "
                      f"any use must be justified in code review")
    else:
        yield Finding(OK, c.name, "no_groovy", section, "no Groovy")


def check_error_handler(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    rule = p.get("error_handler") or {}
    section = str(rule.get("section", "7.14"))
    route = rule.get("route")
    if not route or c.type != "process":
        return
    tags = ((p.get("naming") or {}).get("tags") or {})
    # Only orchestrating processes must report; a shared subprocess may be the handler.
    if not c.name.startswith(tags.get("process", "[main]")):
        return
    if route.casefold() in c.xml.casefold():
        yield Finding(OK, c.name, "error_handler", section, f"routes failures to {route}")
    else:
        yield Finding(FAIL, c.name, "error_handler", section,
                      f"does not reference {route}; every process must report failures "
                      f"through the shared error handler")


def check_property_prefixes(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    prefixes = ((p.get("naming") or {}).get("property_prefixes") or {})
    section = str(prefixes.get("section", "7.6.1"))
    allowed = tuple(v for k, v in prefixes.items() if k != "section")
    if not allowed:
        return
    # Real Boomi XML names a property in `propertyId`, as `dynamicprocess.NAME`,
    # `dynamicdocument.NAME` or `process.NAME` on a documentproperties shape. An earlier
    # version of this check looked for a `propertyName` attribute, which Boomi does not
    # emit -- so it silently passed every component. Checking invented XML is how a
    # checker convinces you it works; checking a real pushed component is how you find out.
    names = set(re.findall(
        r'propertyId\s*=\s*"(?:dynamicprocess|dynamicdocument|process)\.([^"]+)"', c.xml))
    bad = sorted(n for n in names if n and not n.startswith(allowed))
    if bad:
        yield Finding(FAIL, c.name, "property_prefixes", section,
                      f"{len(bad)} property name(s) lack a required prefix "
                      f"({', '.join(allowed)}): {', '.join(bad[:5])}")
    elif names:
        yield Finding(OK, c.name, "property_prefixes", section,
                      f"all {len(names)} property name(s) prefixed")


def check_hardcoded_env(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    rule = p.get("externalize_environment") or {}
    section = str(rule.get("section", "7.3"))
    if rule.get("enabled") is False:
        return
    allow = tuple(rule.get("allow") or ("http://api.platform.boomi.com",
                                        "http://www.w3.org", "http://schemas."))
    hits = [u for u in re.findall(r'https?://[^\s"\'<>]+', c.xml)
            if not u.startswith(allow)]
    paths = re.findall(r'"(/(?:usr|opt|home|var|Users)/[^"]+)"', c.xml)
    found = sorted(set(hits + paths))
    if found:
        yield Finding(WARN, c.name, "externalize_environment", section,
                      f"{len(found)} literal endpoint/path(s) — environment values belong "
                      f"in Environment Extensions: {', '.join(found[:3])}")


# ── structural checks ────────────────────────────────────────────────
#
# These do not come from a customer's standards document — they come from the platform.
# They exist because the Boomi API accepts XML that the designer cannot open and the
# runtime cannot execute: a bare `<stop/>` deploys without complaint and then fails with a
# NullPointerException at StopShape.init and a JavaScript error in the GUI (Companion
# `boomi_error_reference.md` Issue #15).
#
# A standards checker that passes a component nobody can open is worse than no checker, so
# these run alongside the naming and folder rules and are labelled `platform` rather than
# carrying a Gates section number.


def check_stop_shapes(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    if c.root is None or c.type != "process":
        return
    bare = 0
    for shape in c.shapes():
        if shape.get("shapetype") != "stop":
            continue
        stop = shape.find(".//stop")
        if stop is None or stop.get("continue") is None:
            bare += 1
    if bare:
        yield Finding(FAIL, c.name, "stop_continue", "platform",
                      f"{bare} stop shape(s) missing the `continue` attribute — the API "
                      f"accepts this silently, then the designer cannot open the process "
                      f"and the runtime throws at StopShape.init")
    elif any(sh.get("shapetype") == "stop" for sh in c.shapes()):
        yield Finding(OK, c.name, "stop_continue", "platform", "stop shapes configured")


def check_shape_graph(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """Every dragpoint must land on a shape that exists, and there must be one start."""
    if c.root is None or c.type != "process":
        return
    shapes = c.shapes()
    if not shapes:
        return
    names = {sh.get("name") for sh in shapes}
    dangling = sorted({
        dp.get("toShape") for sh in shapes for dp in sh.iter("dragpoint")
        if dp.get("toShape") and dp.get("toShape") not in names
    })
    if dangling:
        yield Finding(FAIL, c.name, "shape_graph", "platform",
                      f"dragpoint(s) point at shapes that do not exist: "
                      f"{', '.join(dangling)}")

    starts = [sh for sh in shapes if sh.get("shapetype") == "start"]
    if len(starts) != 1:
        yield Finding(FAIL, c.name, "shape_graph", "platform",
                      f"a process needs exactly one start shape; found {len(starts)}")

    # A shape nothing points at, and that is not the start, is unreachable.
    targeted = {dp.get("toShape") for sh in shapes for dp in sh.iter("dragpoint")}
    orphans = sorted(sh.get("name") for sh in shapes
                     if sh.get("shapetype") != "start" and sh.get("name") not in targeted)
    if orphans:
        yield Finding(WARN, c.name, "shape_graph", "platform",
                      f"shape(s) nothing routes to: {', '.join(orphans)}")
    if not dangling and len(starts) == 1 and not orphans:
        yield Finding(OK, c.name, "shape_graph", "platform",
                      f"{len(shapes)} shapes, graph connected")


CHECKS = [check_type_tag, check_main_pattern, check_folder, check_no_groovy,
          check_error_handler, check_property_prefixes, check_hardcoded_env,
          check_stop_shapes, check_shape_graph]


def check_component(c: Component, profile: Dict[str, Any]) -> List[Finding]:
    if c.root is None:
        return [Finding(FAIL, c.path.name, "parse", "", "is not parseable XML")]
    out: List[Finding] = []
    for fn in CHECKS:
        out.extend(fn(c, profile))
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", required=True, help="standards profile YAML")
    ap.add_argument("--components", required=True, help="component .xml file or directory")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--strict", action="store_true", help="treat warnings as failures")
    ap.add_argument("--source-flow", help="source flow JSON (from /flow-services/{id}/steps)")
    ap.add_argument("--parity", help="parity manifest: what each source step became")
    ap.add_argument("--mappings", help="field mappings CSV exported from the workbook")
    ap.add_argument("--source-sql", help="source adapter SQL CSV, for table/column comparison")
    ap.add_argument("--replaces", help='JSON: {"[sub] X_operation": "Pkg.AdapterServices:y"}')
    a = ap.parse_args(argv)

    prof_path = Path(a.profile)
    if not prof_path.is_file():
        sys.stderr.write(f"no profile at {prof_path}\n")
        return 2
    profile = yaml.safe_load(prof_path.read_text()) or {}

    target = Path(a.components)
    files = sorted(target.rglob("*.xml")) if target.is_dir() else [target]
    if not files:
        sys.stderr.write(f"no component XML under {target}\n")
        return 2

    findings: List[Finding] = []
    for f in files:
        findings.extend(check_component(Component.load(f), profile))

    if a.source_sql:
        from flow_parity import load_source_sql, sql_findings

        replaces = json.loads(Path(a.replaces).read_text()) if a.replaces else {}
        for pf in sql_findings(
                load_source_sql(Path(a.source_sql)),
                {str(f): f.read_text(errors="replace") for f in files},
                declared_for=replaces):
            findings.append(Finding(pf.level, "sql", f"parity:{pf.rule}", "source", pf.message))

    # Field mapping can be checked on its own — it needs no per-service manifest, because
    # the export already says which source service each mapping belongs to.
    if a.mappings:
        from flow_parity import load_mapping_csv, mapping_csv_findings

        # A parity manifest, where given, declares which source service a component
        # replaces — the only reliable link between a map and its source.
        declared = {}
        if a.parity:
            _m = json.loads(Path(a.parity).read_text())
            if _m.get("target_component") and _m.get("source_service"):
                declared[_m["target_component"]] = _m["source_service"]

        for pf in mapping_csv_findings(
                load_mapping_csv(Path(a.mappings)),
                {str(f): f.read_text(errors="replace") for f in files},
                declared_for=declared):
            findings.append(Finding(pf.level, "mappings", f"parity:{pf.rule}", "source",
                                    pf.message))

    # ── behaviour: does the target implement the source? ─────────────
    # The standards and platform groups read only the target and so cannot see a target
    # that is well-formed and does the wrong thing. This group is source-anchored.
    parity: List[Any] = []
    if a.source_flow or a.parity:
        if not (a.source_flow and a.parity):
            sys.stderr.write("--source-flow and --parity must be given together\n")
            return 2
        from flow_parity import check_parity, load_source, summarise

        src = load_source(Path(a.source_flow))
        man = json.loads(Path(a.parity).read_text())
        target_name = man.get("target_component", "")
        target = next((f for f in files
                       if target_name and target_name in f.read_text(errors="replace")), None)
        if target is None:
            sys.stderr.write(
                f"parity: no component under {target} matches "
                f"target_component {target_name!r}\n")
            return 2
        parity = check_parity(src, man, target.read_text(errors="replace"))
        # Field mapping needs three components joined — the map and both profiles — so it
        # is checked across everything supplied rather than against the one process.
        from flow_parity import map_findings

        parity += map_findings(src, {str(f): f.read_text(errors="replace") for f in files})
        for pf in parity:
            findings.append(Finding(pf.level, target_name, f"parity:{pf.rule}",
                                    "source", pf.message if not pf.seq
                                    else f"step {pf.seq}: {pf.message}"))

    fails = [f for f in findings if f.level == FAIL]
    warns = [f for f in findings if f.level == WARN]

    if a.format == "json":
        print(json.dumps({
            "profile": profile.get("profile", prof_path.stem),
            "source_document": profile.get("source_document", ""),
            "components": len(files),
            "fail": len(fails), "warn": len(warns),
            "findings": [asdict(f) for f in findings],
        }, indent=2))
    else:
        print(f"Standards: {profile.get('source_document','?')} "
              f"v{profile.get('source_version','?')} · profile {profile.get('profile','?')}")
        print(f"Checked {len(files)} component(s)")
        if parity:
            from flow_parity import summarise as _sum
            print(f"Parity:    {_sum(json.loads(Path(a.source_flow).read_text()), json.loads(Path(a.parity).read_text()))}")
        print()
        for f in findings:
            if f.level != OK:
                print(f"  {f}")
        print(f"\n  {len(fails)} failure(s), {len(warns)} warning(s), "
              f"{len(findings) - len(fails) - len(warns)} passing check(s)")
        if not fails and not warns:
            print("  clean")

    return 1 if (fails or (a.strict and warns)) else 0


if __name__ == "__main__":
    raise SystemExit(main())
