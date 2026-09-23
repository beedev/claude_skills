# codemap.awk — one pass over every source file; emits symbols and imports to two files.
#
# Deliberately keyword-and-position based rather than a real parser: it must run with nothing but
# awk, because ripgrep, Universal Ctags and every language toolchain are optional on a given
# machine — and worse, can appear present while being unusable.
#
# THE RULE THAT MAKES IT USABLE: a keyword only counts in DECLARATION POSITION — first token on
# the line, or preceded solely by modifiers. Scanning for the keyword anywhere on the line indexed
# English prose out of docstrings ("the record layout decides ..." produced a symbol named
# `layout`), which is worse than no index: it reads like data and is noise.
#
# Output:  SYMS  path:line:name:T|F      IMPS  module

function ismod(w) {
  return w == "export"   || w == "default"  || w == "public"   || w == "private" ||
         w == "protected"|| w == "internal" || w == "static"   || w == "final"   ||
         w == "abstract" || w == "sealed"   || w == "partial"  || w == "async"   ||
         w == "pub"      || w == "open"     || w == "data"     || w == "case"    ||
         w == "override" || w == "virtual"  || w == "inline"   || w == "declare" ||
         w == "const"    || w == "suspend"  || w == "operator"
}
function istype(w) {
  return w == "class" || w == "interface" || w == "enum"  || w == "record" ||
         w == "struct"|| w == "trait"     || w == "namespace"
}
function isfunc(w) {
  return w == "def" || w == "function" || w == "fn" || w == "func" || w == "sub"
}
function badname(w) {
  # a declaration name is never a keyword, and never a single character in practice
  return length(w) < 2 || istype(w) || isfunc(w) || ismod(w) ||
         w == "if" || w == "for" || w == "return" || w == "new" || w == "this"
}
function first_quoted(s,   i, q, rest, e) {
  for (i = 1; i <= length(s); i++) {
    q = substr(s, i, 1)
    if (q == "\"" || q == "'") {
      rest = substr(s, i + 1); e = index(rest, q)
      return (e > 1) ? substr(rest, 1, e - 1) : ""
    }
  }
  return ""
}

{
  line = $0
  if (line ~ /^[[:space:]]*(\/\/|\*|--|\/\*)/) next
  if (line ~ /^[[:space:]]*#[^i]/) next                       # comments, but keep #include
  if (length(line) > 400) next                                # minified / generated
  # A line that OPENS with a quote is string content — a dict key, a docstring continuation, a
  # message. `"type": "file_io|database"` and `"(class-level - one class per module key)."` both
  # put a keyword in first-token position without declaring anything.
  if (line ~ /^[[:space:]]*["']/) next

  # ---- imports -------------------------------------------------------------------------------
  if (line ~ /^[[:space:]]*(import|from|using|#include)[[:space:]]/ ||
      line ~ /require[[:space:]]*\(/ || line ~ /[[:space:]]from[[:space:]]+["']/) {
    mod = first_quoted(line)
    if (mod == "") {
      n = split(line, t, /[^A-Za-z0-9_.@\/-]+/)
      for (i = 1; i < n; i++)
        if (t[i] == "import" || t[i] == "from" || t[i] == "using" || t[i] == "include") {
          if (t[i+1] != "") { mod = t[i+1]; break }
        }
    }
    if (mod != "" && mod !~ /^[0-9]+$/) print mod > IMPS
  }

  # ---- Go methods: `func (r *Repo) Save(` — the receiver sits between keyword and name ---------
  if (line ~ /^func[[:space:]]*\(/) {
    rest = line; sub(/^func[[:space:]]*\([^)]*\)[[:space:]]*/, "", rest)
    if (match(rest, /^[A-Za-z_][A-Za-z0-9_]*/)) {
      nm = substr(rest, RSTART, RLENGTH)
      if (!badname(nm)) print FILENAME ":" FNR ":" nm ":F" > SYMS
    }
    next
  }

  # ---- TS/JS arrow functions: `export const useThing = (` / `: FC = (` ------------------------
  if (line ~ /^[[:space:]]*(export[[:space:]]+)?(const|let)[[:space:]]+[A-Za-z_][A-Za-z0-9_]*[[:space:]]*(:[^=]*)?=[[:space:]]*(async[[:space:]]*)?\(/) {
    rest = line; sub(/^[[:space:]]*(export[[:space:]]+)?(const|let)[[:space:]]+/, "", rest)
    if (match(rest, /^[A-Za-z_][A-Za-z0-9_]*/)) {
      nm = substr(rest, RSTART, RLENGTH)
      if (!badname(nm)) print FILENAME ":" FNR ":" nm ":F" > SYMS
    }
    next
  }

  # ---- everything else: keyword must be in declaration position ------------------------------
  n = split(line, t, /[^A-Za-z0-9_$]+/)
  if (n < 2) next
  i = (t[1] == "") ? 2 : 1
  while (i < n && ismod(t[i])) i++
  k = t[i]; nx = t[i+1]
  if (nx == "" || nx !~ /^[A-Za-z_]/ || badname(nx)) next

  # A real declaration is followed by declaration syntax. Prose is not: in the docstring line
  # "class has no incoming edge) get flagged dead", `class` sits in first position and `has` looks
  # like a name — until you ask what follows it.
  tail = line
  if (!sub("^.*[^A-Za-z0-9_$]" nx "([^A-Za-z0-9_$]|$)", "&", tail)) tail = ""
  rest = line; sub("^.*" nx, "", rest)
  if (rest !~ /^([[:space:]]*$|[[:space:]]*[:({<;=,]|[[:space:]]+(extends|implements|struct|interface|enum|trait|where|of)[[:space:]])/) next

  if (istype(k))      print FILENAME ":" FNR ":" nx ":T" > SYMS
  else if (isfunc(k)) print FILENAME ":" FNR ":" nx ":F" > SYMS
  else if (k == "type" && i == ((t[1] == "") ? 2 : 1))     # `type` only as the FIRST token:
    print FILENAME ":" FNR ":" nx ":T" > SYMS              # too common an English word otherwise
}
