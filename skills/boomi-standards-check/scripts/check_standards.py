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
import functools
import json
import pathlib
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

#: A fourth verdict, distinct from all three. `warn` means *the rule is not yet authoritative*;
#: `unchecked` means **this check could not look**. Collapsing them cost us twice in opposite
#: directions: a check that could not tell reported nothing and read as a pass, and a check that
#: lost its inputs turned its own blindness into 73 false failures on a build with none.
UNCHECKED = "unchecked"

#: How an `unchecked` bears on a release. Defaulting an unknown to RELEASE_BLOCKING is deliberate:
#: the safe reading of "nobody looked" is "not cleared", not "fine".
INFORMATIONAL = "informational"     #: the rule itself is not authoritative yet; nothing to clear
PRE_PUSH = "pre-push"               #: expected before a push, resolved by pushing
RELEASE_BLOCKING = "release-blocking"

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
    #: Only meaningful when `level` is UNCHECKED. Anything else ignores it.
    blocking: str = RELEASE_BLOCKING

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


_ACCOUNT_FOLDERS: Dict[str, str] = {}


def _account_folders() -> Dict[str, str]:
    """id -> path, as `scripts/highway-ensure-folders.py` last resolved it from the account.

    Folder ids are account state and no longer live in the standards profile. Without this the
    checker cannot name the folder a component sits in, so every placement rule fails at once —
    33 failures on a build whose folders were all correct.
    """
    global _ACCOUNT_FOLDERS
    if _ACCOUNT_FOLDERS:
        return _ACCOUNT_FOLDERS
    import os
    account = os.environ.get("BOOMI_ACCOUNT_ID", "")
    if account:
        for base in (Path.cwd(), *Path.cwd().parents):
            f = base / "migration-output" / f"boomi-folders.{account}.json"
            if f.exists():
                try:
                    _ACCOUNT_FOLDERS = {v: k for k, v in json.loads(f.read_text()).items()}
                except Exception:
                    _ACCOUNT_FOLDERS = {}
                break
    return _ACCOUNT_FOLDERS


def check_folder(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    folders = p.get("folders") or {}
    section = str(folders.get("section", "6"))
    rules = folders.get("required") or {}
    by_type = folders.get("required_by_type") or {}
    if not rules and not by_type:
        return

    def _verdict(required):
        # A rule may name SEVERAL acceptable folders. A connector wrapper called by two or more
        # interfaces belongs on the reusable shelf; one called by a single interface belongs
        # beside the process that calls it, and 6.1's own test is "if TWO interfaces would write
        # the same shape twice". The design decides which by counting callers — a fact this
        # checker cannot see in one component's XML — so both placements are conformant here.
        wanted = [required] if isinstance(required, str) else list(required)
        resolved = (c.folder_name or _account_folders().get(c.folder_id, "")
                    or (folders.get("ids") or {}).get(c.folder_id, ""))
        where = resolved or c.folder_id
        shown = " or ".join(repr(w) for w in wanted)
        if not where:
            return Finding(WARN, c.name, "folder", section,
                           f"no folder recorded on the component; must be in {shown}")
        if not resolved:
            # The component names a folder; we could not turn that id into a path. The map comes
            # from `boomi-folders.<account>.json`, keyed off BOOMI_ACCOUNT_ID — run without it and
            # EVERY placement rule used to fail at once: 73 failures on a build with none. A gate
            # that loses its inputs must say it could not look. It must not manufacture findings.
            return Finding(UNCHECKED, c.name, "folder", section,
                           f"folder {where!r} could not be resolved to a path — no account folder "
                           f"map loaded (set BOOMI_ACCOUNT_ID, or run "
                           f"scripts/highway-ensure-folders.py); required {shown}",
                           blocking=RELEASE_BLOCKING)
        if not any(w.casefold() in where.casefold() for w in wanted):
            return Finding(FAIL, c.name, "folder", section,
                           f"is in {where!r}; belongs in {shown}")
        return Finding(OK, c.name, "folder", section, f"in {where!r}")

    # Longest prefix first, so "[sub] common_" beats the bare "[sub]".
    for prefix in sorted(rules, key=len, reverse=True):
        if c.name.startswith(prefix):
            yield _verdict(rules[prefix])
            return

    # No name rule matched. A connection carries no tag by design, so its folder would
    # otherwise go unchecked entirely — fall back to what its type requires.
    if c.type in by_type:
        yield _verdict(by_type[c.type])
        return
    return
    for prefix, required in rules.items():
        if not c.name.startswith(prefix):
            continue
        # Resolve the id to a path where the profile knows it. A local component carries
        # only the id; the path appears once Boomi returns it on a pull.
        where = (c.folder_name or _account_folders().get(c.folder_id, "")
                 or (folders.get("ids") or {}).get(c.folder_id, "") or c.folder_id)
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


def _catch_reachable(root, catcherrors_name: str) -> set:
    """Shape names reachable from a Try/Catch shape's CATCH arm.

    The catch arm is the second dragpoint; the first is the try arm. Following only the
    second is what separates "the process has an error path" from "the process mentions
    the error handler somewhere".
    """
    by_name, drags = {}, {}
    for sh in root.iter():
        if sh.tag.split("}")[-1] != "shape":
            continue
        n = sh.attrib.get("name", "")
        by_name[n] = sh
        drags[n] = [d.attrib.get("toShape", "")
                    for d in sh.iter() if d.tag.split("}")[-1] == "dragpoint"]
    start = drags.get(catcherrors_name) or []
    if len(start) < 2:
        return set()
    seen, stack = set(), [start[1]]
    while stack:
        n = stack.pop()
        if not n or n in seen:
            continue
        seen.add(n)
        stack.extend(drags.get(n) or [])
    return seen


def check_error_handler(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """7.14 — an orchestrating process must REACH the shared handler from a catch arm.

    This was a substring search: `route in c.xml`. A process passed by naming the route in a
    shape *label* while wired to nothing, and one shipped to a live account with no error path
    at all — the 7.14 call sat on the happy path and could only run when nothing had failed.
    A spelling check is not a wiring check.
    """
    rule = p.get("error_handler") or {}
    section = str(rule.get("section", "7.14"))
    route = rule.get("route")
    if not route or c.type != "process":
        return
    tags = ((p.get("naming") or {}).get("tags") or {})
    # Only orchestrating processes must report; a shared subprocess may be the handler.
    if not c.name.startswith(tags.get("process", "[main]")):
        return
    if c.root is None:
        yield Finding(FAIL, c.name, "error_handler", section, "unparseable XML")
        return

    catchers = [sh.attrib.get("name", "") for sh in c.root.iter()
                if sh.tag.split("}")[-1] == "shape"
                and sh.attrib.get("shapetype") == "catcherrors"]
    if not catchers:
        yield Finding(FAIL, c.name, "error_handler", section,
                      "has no Try/Catch shape — nothing catches a mid-flow failure, so the "
                      f"hand-off to {route} can only run when nothing went wrong")
        return

    # What the push will fill an empty processId with.
    wiring = {}
    wf = c.path.parent / "wiring.json"
    if wf.exists():
        try:
            for e in json.loads(wf.read_text()):
                if e.get("file") == c.path.name and e.get("attr") == "processId":
                    wiring[e.get("shape", "")] = e.get("target", "")
        except Exception:
            pass

    for catcher in catchers:
        arm = _catch_reachable(c.root, catcher)
        for sh in c.root.iter():
            if sh.tag.split("}")[-1] != "shape":
                continue
            n = sh.attrib.get("name", "")
            if n not in arm or sh.attrib.get("shapetype") != "processcall":
                continue
            pid = ""
            for cfg in sh.iter():
                if cfg.tag.split("}")[-1] == "processcall":
                    pid = cfg.attrib.get("processId", "")
            # Before a push the shape names the route through `wiring.json`; when the route is a
            # SHARED component the reference already carries its **id**, because a consumer wires
            # straight to the library rather than leaving the slot. Both are the same claim — this
            # arm reaches the standard's route — so both are accepted.
            if (wiring.get(n) == route
                    or (pid and wiring.get(n, route) == route)
                    or (pid and pid in _shared_route_ids(route))):
                yield Finding(OK, c.name, "error_handler", section,
                              f"catch arm of {catcher} routes failures to {route}")
                return

    yield Finding(FAIL, c.name, "error_handler", section,
                  f"has a Try/Catch but its catch arm does not reach {route} — a process may "
                  f"not build its own notification path")


def check_map_populated(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """A map that maps nothing is a component that does nothing.

    Two reached the Gates account carrying 0 and 1 `<Mapping>` rows with `<Functions/>` empty,
    and every check passed them: the reference check saw both profiles wired, the account verify
    saw a component that matched its file, and field-level mapping is explicitly out of scope for
    the parity rules because it lives in a separate component. Nothing looked at whether the map
    had any content. This does.
    """
    if c.type != "transform.map":
        return
    rows = c.xml.count("<Mapping ")
    functions = c.xml.count("<FunctionStep ")
    defaults = c.xml.count("<Default ")
    if rows or functions or defaults:
        yield Finding(OK, c.name, "map_content", "6.2",
                      f"{rows} mapping(s), {functions} function(s), {defaults} default(s)")
    else:
        yield Finding(FAIL, c.name, "map_content", "6.2",
                      "has no mappings, functions or defaults — it will push, open in the "
                      "designer, and move no data")


def _shared_route_ids(route: str) -> set:
    """The component ids a shared library publishes for the standard's error route.

    A consumer that wires to a shared library writes the id into its reference, so the route is no
    longer nameable from the consumer's own files. The library's directory is named by
    `--referenced-by`'s counterpart on the group side; here the same directories are searched for a
    component whose NAME is the route, and its id is what a catch arm may legitimately carry.

    Measured: once G0 owned `[pr] error_report_route`, all six G1v main processes failed 7.14 — not
    because their catch arms had changed, but because the reference had become an id.
    """
    global _SHARED_ROUTE_IDS
    if _SHARED_ROUTE_IDS is None:
        found = set()
        for d in _SHARED_DIRS:
            for path in Path(d).glob("*.xml"):
                try:
                    text = path.read_text()
                except OSError:
                    continue
                m = re.search(r'\bname="([^"]+)"\s+type="', text)
                cid = re.search(r'componentId="([0-9a-f-]{36})"', text)
                if m and cid and m.group(1) == route:
                    found.add(cid.group(1))
        _SHARED_ROUTE_IDS = found
    return _SHARED_ROUTE_IDS


#: A shared library this build REFERENCES — set by `--shared-with`.
_SHARED_DIRS: List[str] = []
_SHARED_ROUTE_IDS: Optional[set] = None


#: Build directories whose components reference the tree being checked — set by `--referenced-by`.
_CONSUMER_DIRS: List[str] = []
_CONSUMER_IDS: Optional[set] = None


def _referenced_elsewhere(c) -> bool:
    """Is this component referenced from one of the consuming builds?

    Matched on the component **id**, because a consumer that wires to a shared library writes the
    id straight into its reference — there is no name left to match on by the time it is wired.
    """
    global _CONSUMER_IDS
    if not _CONSUMER_DIRS:
        return False
    if _CONSUMER_IDS is None:
        found = set()
        for d in _CONSUMER_DIRS:
            for path in Path(d).glob("*.xml"):
                try:
                    found.update(re.findall(
                        r'(?:connectionId|operationId|processId|profileId|mapId|'
                        r'fromProfile|toProfile|crossRefTableId)="([0-9a-f-]{36})"',
                        path.read_text()))
                except OSError:
                    continue
        _CONSUMER_IDS = found
    # The Component class carries the parsed XML, not a componentId field — read it from the
    # element, which is where it actually lives.
    own = (c.root.attrib.get("componentId") or "") if getattr(c, "root", None) is not None else ""
    return bool(own and own in _CONSUMER_IDS)


@functools.lru_cache(maxsize=8)
def _entry_points(directory) -> tuple:
    """Component names the composer derived as scheduled entry points, if it said."""
    path = pathlib.Path(directory) / "entry-points.json"
    if not path.exists():
        return ()
    try:
        return tuple(json.loads(path.read_text()).get("roots") or ())
    except Exception:
        return ()


def check_orphan(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """Is anything pointing AT this component?

    Every other reference check looks outward from a component — are *my* slots filled. None
    looks inward, so a component nothing calls is invisible: it is well-formed, it pushes, it
    verifies against the account, and it does nothing. Five maps were built for Invoice
    Acknowledge's five branch arms and the process referenced three; the two unreferenced ones
    carried the 400 and 405 handling, and a 405 — which the recovered rule says is ACCEPTED —
    was being marked as an error instead.

    The deeper cause is that the arms were computed mechanically and the routing was written by
    hand, so the two could disagree with nothing to notice. This is the check that notices.
    """
    roots = tuple((p.get("orphans") or {}).get("roots") or ["[main]"])
    allowed = set((p.get("orphans") or {}).get("allowed") or [])
    # An ENTRY POINT has no caller in the source and never will — a scheduler starts it, and a
    # scheduler is runtime configuration rather than code. The composer derives that set from the
    # source and writes it beside the components; reading it here is what stops six scheduled
    # flows being reported as dead. It is a derived fact, not a policy exception someone has to
    # remember to type into a profile — which is what `orphans.allowed` is, and why that list
    # cannot be the answer for something the source already states.
    allowed |= set(_entry_points(c.path.parent))
    if c.name.startswith(roots) or c.name in allowed:
        return
    wf = c.path.parent / "wiring.json"
    if not wf.exists():
        return
    try:
        wiring = json.loads(wf.read_text())
    except Exception:
        return
    if any(e.get("target") == c.name for e in wiring):
        return
    # A SHARED LIBRARY's consumers are in other trees by definition, so "nothing in this directory
    # references it" is the wrong question for one. `--referenced-by` names the consuming build
    # directories; a component whose id appears in one of their references is not an orphan.
    #
    # Measured on the Gates G0 library: four components — two connections, the error route and the
    # handler — every one referenced by both interface groups, all four reported as orphans
    # because the check could only see G0's own folder.
    if _referenced_elsewhere(c):
        return
    yield Finding(FAIL, c.name, "orphan", "6.1",
                  "nothing references it — it will push, verify against the account, and never "
                  "run. If that is deliberate, name it under `orphans.allowed` with the reason")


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


# Fields whose value is a constant, not an environment value. A driver class is the same in
# test and live.
_CONSTANT_FIELDS = {"className", "driverClassName", "driver"}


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
    # A database connection's environment value is a JDBC URL, and it is neither http nor an
    # absolute path — so the most obvious hardcoded host in the estate was invisible here. The
    # connection this check was first run against carried
    # `jdbc:oracle:thin:@erpuatdb.dn.gates.com:1591:ERPUAT` and the check passed it.
    jdbc = re.findall(r'"(jdbc:[^"]+)"', c.xml)
    # A bare host in a value attribute, skipping fields whose value is a constant rather than
    # an environment value — a JDBC driver class is `oracle.jdbc.driver.OracleDriver`, which is
    # dot-separated and identical in every environment. Flagging it teaches people to ignore
    # this check, which costs more than the false positive does.
    hosts = []
    for field_id, value in re.findall(r'<field\s+id="([^"]+)"[^>]*?value="([^"]*)"', c.xml):
        if field_id in _CONSTANT_FIELDS:
            continue
        if re.fullmatch(r'[A-Za-z0-9][\w-]*(?:\.[\w-]+){2,}', value) \
                and not value.startswith(allow) and not value.replace(".", "").isdigit():
            hosts.append(value)
    found = sorted(set(hits + paths + jdbc + hosts))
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


#: Every attribute in Boomi's process/map XML that holds another component's id.
# `profileId` — a Split Documents step names the profile it iterates. Three shipped empty
# and no gate saw it, because it is shape configuration rather than a component reference.
REFERENCE_ATTRS = ("connectionId", "operationId", "processId", "mapId", "profileId",
                   # a map function names its lookup table by id
                   "crossRefTableId",
                   "fromProfile", "toProfile")


def check_references(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """No reference may be left empty, and the target must be named somewhere.

    This rule exists because its absence let a whole build through. Seventy components passed
    241 checks with zero failures while carrying seventy-nine empty reference slots: no process
    reached its operations, no map bound to its profiles. Every existing check read naming,
    folders, Groovy, hardcoded values — all of which were correct. None of them asked whether a
    component pointed at anything.

    A build ships wired or it does not ship. Before the push the slots are legitimately empty
    (an id cannot exist yet), so `--unwired-ok` downgrades this to a warning; after the push an
    empty slot is a component that does not work.
    """
    if c.root is None:
        return
    raw = c.path.read_text(encoding="utf-8", errors="replace")
    empty: Dict[str, int] = {}
    for attr in REFERENCE_ATTRS:
        n = raw.count(f'{attr}=""')
        if n:
            empty[attr] = n
    if not empty:
        wired = sum(raw.count(f'{attr}="') for attr in REFERENCE_ATTRS)
        if wired:
            yield Finding(OK, c.name, "reference_integrity", "platform",
                          f"{wired} reference(s), all wired")
        return

    detail = ", ".join(f"{n}× {attr}" for attr, n in sorted(empty.items()))
    if p.get("_unwired_ok"):
        yield Finding(WARN, c.name, "reference_integrity", "platform",
                      f"{detail} not yet wired — expected before the push, and every one "
                      f"must be named in wiring.json so the push can fill it")
    else:
        yield Finding(FAIL, c.name, "reference_integrity", "platform",
                      f"{detail} left empty — this component references another by id and "
                      f"points at nothing. It will push, open in the designer, and do nothing")



#: Where a dragpoint sits relative to the shape it points AT, measured on a component the
#: customer's own team built in the same account. See `check_flow`.
INBOUND_PORT = (-16, 10)


def check_flow(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """Can a document actually get from one shape to the next?

    Every check before this one reads names, folders, values and whether the shape graph is
    connected. All of them passed on a build whose six interfaces **could not execute past their
    own first step**: each reader ended in a Stop, which by definition returns no documents, so
    every parent Process Call had no return branch and no output port at all. The canvas showed
    unattached stubs; the graph check saw a connected graph, because the dragpoints were there.

    Two things a connected graph does not tell you:

    - a Process Call with no declared return branch cannot continue, however many dragpoints it
      has (`process_call_step.md`: "Each <returnpaths> child defines one return branch");
    - a dragpoint whose coordinates do not track the shape it points at renders on top of its
      sibling. Both arms of every try/catch were emitted at one point, one over empty canvas,
      because the coordinates were derived from the source shape instead of the target.
    """
    if c.root is None or c.type != "process":
        return

    shapes = c.shapes()
    if not shapes:
        return
    at = {sh.get("name"): (sh.get("x"), sh.get("y")) for sh in shapes}

    dead = []
    for sh in shapes:
        if sh.get("shapetype") != "processcall":
            continue
        call = sh.find(".//processcall")
        if call is None:
            continue
        branches = call.findall(".//returnpaths/returnpaths")
        outgoing = [dp for dp in sh.iter("dragpoint") if dp.get("toShape")]
        if outgoing and not branches:
            dead.append(sh.get("name"))
    if dead:
        yield Finding(FAIL, c.name, "flow", "platform",
                      f"process call(s) {', '.join(dead)} have an outgoing connection and no "
                      f"declared return branch — the shape has no output port, so the document "
                      f"stops there. Check the callee returns documents rather than stopping")

    misplaced, collisions = [], []
    for sh in shapes:
        seen = {}
        for dp in sh.iter("dragpoint"):
            to = dp.get("toShape")
            if not to or to not in at:
                continue
            tx, ty = at[to]
            try:
                want = (float(tx) + INBOUND_PORT[0], float(ty) + INBOUND_PORT[1])
                got = (float(dp.get("x")), float(dp.get("y")))
            except (TypeError, ValueError):
                continue
            if abs(got[0] - want[0]) > 2 or abs(got[1] - want[1]) > 2:
                misplaced.append(f"{sh.get('name')}->{to}")
            if got in seen:
                collisions.append(f"{sh.get('name')}: {seen[got]} and {to} share one point")
            seen[got] = to

    # A shape with several arms whose dragpoints land on one point draws one line, not several.
    if collisions:
        yield Finding(FAIL, c.name, "flow", "platform",
                      "; ".join(collisions[:3])
                      + " — a branch arm is drawn from its own dragpoint, so two arms at one "
                        "point lose a path")
    if misplaced:
        yield Finding(WARN, c.name, "flow", "platform",
                      f"{len(misplaced)} dragpoint(s) not on their target's inbound port "
                      f"({', '.join(misplaced[:3])}{'…' if len(misplaced) > 3 else ''}) — "
                      f"tolerated on a straight row, wrong anywhere else")
    if not dead and not collisions and not misplaced:
        yield Finding(OK, c.name, "flow", "platform",
                      "every shape can pass a document to the next")



def check_direction(c: Component, p: Dict[str, Any]) -> Iterable[Finding]:
    """Is the direction in the name the direction the interface actually runs?

    `check_main_pattern` asks whether a name has the SHAPE `<source>_<target>_<object>` and
    whether both codes are registered. `Oraebs_Basware_InvoiceTransfer` satisfies both — for an
    interface that reads Basware and writes Oracle. Eighty-two checks passed on a build where
    every name stated the wrong direction, because no check compared the name to the behaviour.

    The comparison needs one fact the target XML cannot contain: which system the interface reads
    and which it writes. Pass it with `--directions`, a JSON map of
    `{"<object>": {"source": "<code>", "target": "<code>"}}` — the highway writes one beside the
    components. Without it this reports **unchecked** rather than passing, because a check that
    silently skips is indistinguishable from one that passes.
    """
    rule_ = ((p.get("naming") or {}).get("main_process") or {})
    pattern = rule_.get("pattern")
    tags = ((p.get("naming") or {}).get("tags") or {})
    if not pattern or c.type != "process" or not c.name.startswith(tags.get("process", "[main]")):
        return

    m = re.match(pattern, c.name)
    if not m:
        return                                   # the shape check already failed on this
    named_source = (m.groupdict().get("source") or "").casefold()
    named_target = (m.groupdict().get("target") or "").casefold()
    obj = (m.groupdict().get("object") or "").casefold()

    directions = p.get("_directions") or {}
    if not directions:
        yield Finding(UNCHECKED, c.name, "direction", "5.3",
                      "direction unchecked — no --directions map given, so nothing verified that "
                      "the name states the way this interface actually runs")
        return

    measured = {k.casefold(): v for k, v in directions.items()}.get(obj)
    if not measured:
        # A main process must correspond to an interface that was measured. Naming an object no
        # interface has is itself the defect — it is how `InvoiceTransfer_Basware` appeared, the
        # package's direction suffix left inside the object name. Warning here would let the
        # check degrade to silence exactly where it matters most, which is the failure this
        # whole check exists to end.
        yield Finding(FAIL, c.name, "direction", "5.3",
                      f"names the object {obj!r}, which is not any interface measured in this "
                      f"group ({', '.join(sorted(directions)) or 'none'}) — either the object "
                      f"name carries something it should not, or this process has no interface")
        return

    want_s = str(measured.get("source", "")).casefold()
    want_t = str(measured.get("target", "")).casefold()
    if not want_s or not want_t:
        yield Finding(WARN, c.name, "direction", "5.3",
                      "the source does not establish which system is which, so the name cannot "
                      "be checked — and should not have been generated either")
        return

    if (named_source, named_target) == (want_s, want_t):
        yield Finding(OK, c.name, "direction", "5.3",
                      f"reads {measured['source']}, writes {measured['target']} — the name agrees")
    elif (named_source, named_target) == (want_t, want_s):
        yield Finding(FAIL, c.name, "direction", "5.3",
                      f"the name says {m.group('source')} -> {m.group('target')} and this "
                      f"interface runs {measured['source']} -> {measured['target']} — reversed")
    else:
        yield Finding(FAIL, c.name, "direction", "5.3",
                      f"the name says {m.group('source')} -> {m.group('target')} and this "
                      f"interface runs {measured['source']} -> {measured['target']}")


CHECKS = [check_type_tag, check_main_pattern, check_folder, check_no_groovy,
          check_error_handler, check_map_populated, check_orphan,
          check_property_prefixes,
          check_hardcoded_env,
          check_stop_shapes, check_shape_graph, check_references, check_flow,
          check_direction]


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
    ap.add_argument("--roots", help="JSON file naming components that are entry points. A check "
                                    "that knows only `[main]` reports a scheduled entry point as "
                                    "an orphan and as unreachable -- twice, for the same reason.")
    ap.add_argument("--accept-unchecked", default="",
                    help="comma-separated rule names whose `unchecked` verdict has been reviewed "
                         "and accepted, so it no longer blocks. `all` accepts every one.")
    ap.add_argument("--directions",
                    help="JSON map {object: {source, target}} of the direction each interface "
                         "measurably runs, so a name can be checked against behaviour and not "
                         "only against the pattern")
    ap.add_argument("--shared-with", nargs="*", default=[],
                    help="a shared library this build references by id. Without it "
                         "a catch arm wired to a shared error route is unnameable "
                         "and 7.14 fails on every process.")
    ap.add_argument("--referenced-by", nargs="*", default=[],
                    help="build directories that reference this one. For a shared "
                         "library, whose consumers live in other trees, this is "
                         "what makes the orphan check answerable at all.")
    ap.add_argument("--unwired-ok", action="store_true",
                    help="components have not been pushed yet, so empty reference slots are "
                         "expected — report them as warnings rather than failures")
    ap.add_argument("--source-flow", help="source flow JSON (from /flow-services/{id}/steps)")
    ap.add_argument("--parity", help="parity manifest: what each source step became")
    ap.add_argument("--mappings", help="field mappings CSV exported from the workbook")
    ap.add_argument("--source-sql", help="source adapter SQL CSV, for table/column comparison")
    ap.add_argument("--replaces", help='JSON: {"[sub] X_operation": "Pkg.AdapterServices:y"}')
    a = ap.parse_args(argv)
    globals()['_CONSUMER_DIRS'] = list(a.referenced_by or [])
    globals()['_SHARED_DIRS'] = list(a.shared_with or [])

    prof_path = Path(a.profile)
    if not prof_path.is_file():
        sys.stderr.write(f"no profile at {prof_path}\n")
        return 2
    profile = yaml.safe_load(prof_path.read_text()) or {}
    if getattr(a, "roots", None):
        # A component the build states is an entry point joins the profile's allowances for this
        # run only. It is not written into the profile: a standards profile is the customer's
        # document and describes rules, while which components are entry points is a fact about
        # one build. Two checks -- orphan and reachability -- both start from `[main]` and have no
        # other notion of a root, so a scheduled flow with no caller fails both for the same
        # reason. The build is the only thing that knows, so the build is what says it.
        stated = json.loads(Path(a.roots).read_text())
        names = stated.get("roots") if isinstance(stated, dict) else list(stated or [])
        orphans = profile.setdefault("orphans", {})
        orphans["allowed"] = list(orphans.get("allowed") or []) + list(names or [])
        # stderr: stdout carries the report, and `--format json` means stdout must be JSON and
        # nothing else. A status line printed there turns a machine-readable result into a
        # parse error for every caller that pipes it.
        print(f"[roots] {len(names or [])} component(s) declared entry points by the build",
              file=sys.stderr)
    # Not a rule from the customer's document — a fact about when the check is running.
    profile["_unwired_ok"] = bool(a.unwired_ok)
    # The build writes `directions.json` beside the components it built. Finding it there is the
    # difference between six release-blocking `unchecked` verdicts and six real checks — the input
    # existed the whole time and the check reported it as missing because nobody passed a flag.
    # An explicit `--directions` still wins, for checking a tree against another group's map.
    beside = Path(a.components)
    beside = (beside if beside.is_dir() else beside.parent) / "directions.json"
    for source in (Path(a.directions) if a.directions else None, beside):
        if source and source.is_file():
            profile["_directions"] = json.loads(source.read_text())
            break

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
    unchecked = [f for f in findings if f.level == UNCHECKED]

    # An `unchecked` a person has looked at and accepted stops blocking — named by rule, so the
    # decision is in the command that ran and not a blanket switch. This is the "approved
    # exception" the charter asks for; `--accept-unchecked all` exists but is deliberately ugly.
    accepted = {r.strip() for r in (a.accept_unchecked or "").split(",") if r.strip()}
    blocking = [f for f in unchecked
                if f.blocking == RELEASE_BLOCKING
                and "all" not in accepted and f.rule not in accepted]

    if a.format == "json":
        print(json.dumps({
            "profile": profile.get("profile", prof_path.stem),
            "source_document": profile.get("source_document", ""),
            "components": len(files),
            "fail": len(fails), "warn": len(warns),
            "unchecked": len(unchecked), "release_blocking_unchecked": len(blocking),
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
              f"{len(unchecked)} unchecked, "
              f"{len(findings) - len(fails) - len(warns) - len(unchecked)} passing check(s)")
        if blocking:
            rules = sorted({f.rule for f in blocking})
            print(f"  {len(blocking)} unchecked are release-blocking ({', '.join(rules)}) — "
                  f"supply the missing input, or accept them explicitly with "
                  f"--accept-unchecked {','.join(rules)}")
        if not fails and not warns and not unchecked:
            print("  clean")

    # An unchecked release-blocker exits non-zero. "Nobody looked" is not a pass, and the whole
    # point of a distinct verdict is that the exit code can act on it.
    return 1 if (fails or blocking or (a.strict and warns)) else 0


if __name__ == "__main__":
    raise SystemExit(main())
