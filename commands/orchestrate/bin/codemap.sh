#!/usr/bin/env bash
# codemap.sh — build the CODE half of project memory, on disk, without an LLM reading anything.
#
# WHY THIS EXISTS
#   `.claude/project/` already holds PRODUCT memory: what we are building (manifest.json), how to
#   bring the env up (bootstrap.sh), what happened before (progress.log). It holds nothing about
#   the codebase. So every phase of every run re-derives "where does X live" the only way it can
#   without a store — by reading files into the context window. On 2026-09-23 that fallback cost
#   200,000,000 cached tokens on a 373-file repository.
#
#   This writes those facts down once. The model runs ONE command and reads ONE finished file.
#   The scan emits tens of thousands of lines; all of them go to disk, none into a context window.
#   The expensive part was never summarising the repo — it was summarising it *in the model*.
#
#   It is a poor cousin of a real semantic index: no call graph, no resolved types, no business
#   rules. It answers LOCATING questions, which is what the unbounded fallback did badly.
#
# WHY ONLY awk, grep AND git
#   Every richer tool is optional on a given machine, and — worse — can appear present when it is
#   not usable:
#     - macOS ships BSD ctags: no -R, no --languages, indexes almost nothing. `command -v ctags`
#       still succeeds, so a naive capability check reports a tool that cannot do the job.
#     - `rg` on this developer's machine is a SHELL FUNCTION injected by the agent harness, with no
#       binary anywhere on PATH. It works when the agent types it and vanishes inside a script or a
#       headless child.
#   A grounding rule that depends on a tool which is silently absent is how the expensive fallback
#   gets taken in the first place. So: one code path, built from tools that are always there.
#
# CONTRACT
#   - Read-only on source. Writes exactly one path: <root>/.claude/project/codemap.md
#   - Deterministic: same commit in, same map out. Stamped with HEAD; staleness is a string compare.
#   - Budgeted: degrades by dropping a whole SECTION and naming it, never by truncating one. A
#     cut-off map reads exactly like a complete one — the failure class this all exists to prevent.
#
# USAGE  codemap.sh [--refresh] [--budget-kb N] [--root DIR]

set -uo pipefail

REFRESH=0; BUDGET_KB=64; ROOT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --refresh)   REFRESH=1; shift ;;
    --budget-kb) BUDGET_KB="${2:-32}"; shift 2 ;;
    --root)      ROOT="${2:-}"; shift 2 ;;
    -h|--help)   sed -n '2,40p' "$0"; exit 0 ;;
    *)           echo "codemap: unknown argument: $1" >&2; exit 2 ;;
  esac
done

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AWK_PROG="$SELF_DIR/codemap.awk"
[ -f "$AWK_PROG" ] || { echo "codemap: missing $AWK_PROG" >&2; exit 2; }

[ -z "$ROOT" ] && ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$ROOT" || { echo "codemap: cannot cd to $ROOT" >&2; exit 2; }

OUT_DIR=".claude/project"; OUT="$OUT_DIR/codemap.md"; BUDGET=$(( BUDGET_KB * 1024 ))
HEAD_SHA="$(git rev-parse --short HEAD 2>/dev/null || echo 'no-git')"
DIRTY=""; git diff --quiet 2>/dev/null || DIRTY=" +uncommitted"

if [ "$REFRESH" -eq 0 ] && [ -f "$OUT" ]; then
  STAMPED="$(sed -n 's/^<!-- codemap-stamp: \(.*\) -->$/\1/p' "$OUT" | head -1)"
  if [ "$STAMPED" = "${HEAD_SHA}${DIRTY}" ]; then
    echo "codemap: fresh at ${HEAD_SHA}${DIRTY} — $OUT ($(wc -c < "$OUT" | tr -d ' ') bytes). --refresh to rebuild."
    exit 0
  fi
fi

mkdir -p "$OUT_DIR"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# --- file inventory. git ls-files respects .gitignore for free; find is the no-git fallback. -----
if [ "$HEAD_SHA" != "no-git" ]; then
  git ls-files > "$TMP/files.txt" 2>/dev/null
else
  find . -type f -not -path '*/.git/*' -not -path '*/node_modules/*' -not -path '*/.venv/*' \
       -not -path '*/venv/*' -not -path '*/__pycache__/*' -not -path '*/dist/*' \
       -not -path '*/build/*' -not -path '*/target/*' | sed 's|^\./||' > "$TMP/files.txt"
fi

grep -Ei '\.(py|js|jsx|ts|tsx|java|cs|go|rb|php|rs|kt|scala|swift|c|h|cpp|hpp|vb|sql|sh)$' \
  "$TMP/files.txt" 2>/dev/null | grep -Ev '\.min\.js$|_pb2\.py$|\.generated\.' > "$TMP/src.txt" || : > "$TMP/src.txt"

TOTAL_FILES=$(wc -l < "$TMP/files.txt" | tr -d ' ')
SRC_FILES=$(wc -l < "$TMP/src.txt" | tr -d ' ')

# --- ONE pass over every source file: symbols + imports ------------------------------------------
# xargs chunks the file list, so this scales past ARG_MAX without a per-file process spawn.
: > "$TMP/syms.raw"; : > "$TMP/imps.raw"
if [ "$SRC_FILES" -gt 0 ]; then
  tr '\n' '\0' < "$TMP/src.txt" \
    | xargs -0 awk -v SYMS="$TMP/syms.raw" -v IMPS="$TMP/imps.raw" -f "$AWK_PROG" 2>/dev/null
fi

# Test files and private helpers are dropped from the index, not because they do not matter but
# because they are the cheapest things to find by other means: tests live at a conventional path,
# and a `_private` helper is always in the file you are already reading. On this repository that
# is 3,714 of 10,608 symbols — 35% of the index for close to none of the locating value.
grep -Ev '(^|/)(tests?|spec|__tests__)/|(_test|\.test|\.spec|_spec)\.' "$TMP/syms.raw" 2>/dev/null \
  | awk -F: '$3 !~ /^_/' > "$TMP/syms.kept" || : > "$TMP/syms.kept"
DROPPED=$(( $(wc -l < "$TMP/syms.raw" | tr -d ' ') - $(wc -l < "$TMP/syms.kept" | tr -d ' ') ))
grep ':T$' "$TMP/syms.kept" 2>/dev/null | sed 's/:T$//' | sort -u > "$TMP/types.txt" || : > "$TMP/types.txt"
grep ':F$' "$TMP/syms.kept" 2>/dev/null | sed 's/:F$//' | sort -u > "$TMP/funcs.txt" || : > "$TMP/funcs.txt"
TYPE_COUNT=$(wc -l < "$TMP/types.txt" | tr -d ' ')
FUNC_COUNT=$(wc -l < "$TMP/funcs.txt" | tr -d ' ')
SYM_COUNT=$(( TYPE_COUNT + FUNC_COUNT ))

# Render as `dir/` header + `basename: name(line)`. The full path repeated once per file was
# roughly half the byte cost of the index; the information is identical.
group_by_file () {
  sort -t: -k1,1 -k2,2n | awk -F: '
    { path=$1; ln=$2; nm=$3
      d = path; if (sub(/\/[^\/]*$/, "/", d) == 0) d = "./"
      b = path; sub(/^.*\//, "", b)
      if (d != lastd) { if (lastd != "") printf "\n\n"; printf "%s", d; lastd = d; lastb = "" }
      if (b != lastb) { printf "\n  %s:", b; lastb = b }
      printf " %s(%s)", nm, ln }
    END { if (lastd != "") printf "\n" }'
}

# =================================================================================================
{
  echo "<!-- codemap-stamp: ${HEAD_SHA}${DIRTY} -->"
  echo "# Code Map — $(basename "$ROOT")"
  echo
  echo "Derived facts about this codebase, on disk, so no phase has to read the repository to find"
  echo "things. Generated by \`orchestrate/bin/codemap.sh\` (\`--refresh\` to rebuild)."
  echo
  echo "**How to use this.** Locate here first, then open a file *at the line this map names*. If"
  echo "the map is silent on something, that is a fact about the map — not permission to read the"
  echo "tree. Fall through to \`grep -rl\` for paths, and read only what it names."
  echo
  echo "**What it cannot see.** Declarations with no keyword — Java and C# methods, most class"
  echo "members — are absent by construction. Their enclosing type is listed, which is enough to"
  echo "locate them. Treat absence here as unknown, never as \"does not exist\"."
  echo
  echo "- commit: \`${HEAD_SHA}${DIRTY}\` · generated: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  echo "- ${TOTAL_FILES} tracked files, ${SRC_FILES} source, ${SYM_COUNT} symbols indexed"
  echo "- ${DROPPED} symbols excluded: test files and \`_private\` names (find those by path and by"
  echo "  reading the file you are already in, respectively)"
  echo
  echo "## Shape"
  echo '```'
  awk -F/ 'NF>1 {print $1"/"$2} NF==1 {print "(root)"}' "$TMP/files.txt" \
    | sort | uniq -c | sort -rn | head -30 | awk '{printf "%6d  %s\n", $1, $2}'
  echo '```'
  echo
  echo "### Languages"
  echo '```'
  sed 's/.*\.//' "$TMP/src.txt" | sort | uniq -c | sort -rn | head -12 | awk '{printf "%6d  .%s\n", $1, $2}'
  echo '```'
} > "$TMP/s1.md"

{
  echo
  echo "## Entry points"
  echo
  echo "Where execution starts. Trace behaviour from here."
  echo '```'
  { tr '\n' '\0' < "$TMP/src.txt" \
      | xargs -0 grep -lE '^[[:space:]]*(if[[:space:]]+__name__[[:space:]]*==|func[[:space:]]+main[[:space:]]*\(|public[[:space:]]+static[[:space:]]+void[[:space:]]+main|@SpringBootApplication|app\.listen\(|createRoot\()' 2>/dev/null
    grep -Ei '(^|/)(main|index|app|server|program|__main__|cli|wsgi|asgi)\.[a-z]+$' "$TMP/src.txt" 2>/dev/null
  } | sort -u | head -25
  echo '```'
} > "$TMP/s2.md"

{
  echo
  echo "## Stack"
  echo
  for m in package.json requirements.txt pyproject.toml pom.xml build.gradle go.mod Cargo.toml Gemfile composer.json; do
    [ -f "$m" ] || continue
    echo "### $m"; echo '```'
    if [ "$m" = "package.json" ] && command -v jq >/dev/null 2>&1; then
      jq -r '[.dependencies//{},.devDependencies//{}]|add|to_entries[]|"\(.key) \(.value)"' "$m" 2>/dev/null | head -40
    else
      head -40 "$m"
    fi
    echo '```'; echo
  done
} > "$TMP/s3.md"

{
  echo
  echo "## Import hubs"
  echo
  echo "Most-imported modules. Changing a hub has a wide blast radius — confirm the real callers"
  echo "with \`grep -rn \"<module>\"\` rather than trusting the count alone."
  echo '```'
  sort "$TMP/imps.raw" 2>/dev/null | uniq -c | sort -rn | head -40 | awk '{printf "%5d  %s\n", $1, $2}'
  echo '```'
} > "$TMP/s4.md"

{
  echo
  echo "## Types — \`path: Name(line)\`"
  echo
  echo "Classes, interfaces, structs, enums, records, traits, type aliases. ${TYPE_COUNT} indexed."
  echo '```'
  group_by_file < "$TMP/types.txt"
  echo '```'
} > "$TMP/s5.md"

{
  echo
  echo "## Functions — \`path: name(line)\`"
  echo
  echo "${FUNC_COUNT} indexed. Declarations only — open the file at the line to read one."
  echo '```'
  group_by_file < "$TMP/funcs.txt"
  echo '```'
} > "$TMP/s6.md"

# --- assemble, degrading by whole sections -------------------------------------------------------
cat "$TMP"/s1.md "$TMP"/s2.md "$TMP"/s3.md "$TMP"/s4.md "$TMP"/s5.md "$TMP"/s6.md > "$TMP/map.md"
SIZE=$(wc -c < "$TMP/map.md" | tr -d ' '); LEVEL="full"

if [ "$SIZE" -gt "$BUDGET" ]; then
  LEVEL="types-only"
  cat "$TMP"/s1.md "$TMP"/s2.md "$TMP"/s3.md "$TMP"/s4.md "$TMP"/s5.md > "$TMP/map.md"
  { echo; echo "## Omitted — function index"; echo
    echo "${FUNC_COUNT} function declarations were left out: the full map exceeded the ${BUDGET_KB}KB"
    echo "budget. This is a deliberate omission, not a truncation — every section above is complete."
    echo
    echo "To locate one: \`grep -rn 'def <name>\\|function <name>\\|fn <name>' .\`. The Types section"
    echo "above usually tells you which file to try first."
  } >> "$TMP/map.md"
  SIZE=$(wc -c < "$TMP/map.md" | tr -d ' ')
fi

if [ "$SIZE" -gt "$BUDGET" ]; then
  LEVEL="shape-only"
  cat "$TMP"/s1.md "$TMP"/s2.md "$TMP"/s3.md "$TMP"/s4.md > "$TMP/map.md"
  { echo; echo "## Omitted — symbol index"; echo
    echo "${SYM_COUNT} symbols were left out; even the type index exceeded the ${BUDGET_KB}KB budget."
    echo "A repository this size warrants a real semantic index. Until then: locate with"
    echo "\`grep -rl\`, read only what it names, never the tree."
  } >> "$TMP/map.md"
  SIZE=$(wc -c < "$TMP/map.md" | tr -d ' ')
fi

mv "$TMP/map.md" "$OUT"
echo "codemap: wrote $OUT"
echo "  commit   ${HEAD_SHA}${DIRTY}"
echo "  files    ${TOTAL_FILES} tracked / ${SRC_FILES} source"
echo "  symbols  ${SYM_COUNT}  (${TYPE_COUNT} types, ${FUNC_COUNT} functions)"
echo "  size     ${SIZE} bytes (~$((SIZE/4)) tokens), detail=${LEVEL}, budget=${BUDGET}"
