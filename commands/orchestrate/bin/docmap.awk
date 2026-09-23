# docmap.awk — index a notebook of documents: headings and requirement identifiers, with lines.
#
# The forward counterpart of codemap.awk. Where that indexes code so no phase reads the tree, this
# indexes requirements documents so no stage reads the notebook in full. `/build` names that
# fallback itself: "the notebook makes those documents searchable rather than read in full" — and
# without CodeLoom, "read in full" is what is left.
#
# Output:  HEADS  path:line:level:text      REQS  path:line:id

function trim(x) { gsub(/^[ \t#*=_-]+|[ \t#*=_-]+$/, "", x); return x }

{
  line = $0
  if (length(line) > 500) next

  # ---- headings --------------------------------------------------------------------------------
  lvl = 0; txt = ""

  # markdown: #, ##, ###
  if (match(line, /^#{1,6}[ \t]+/)) {
    lvl = RLENGTH; sub(/[ \t]+$/, "", lvl)
    n = 0; for (i = 1; i <= length(line); i++) { if (substr(line,i,1) == "#") n++; else break }
    lvl = n; txt = trim(substr(line, n + 1))
  }
  # numbered: "4.2 Order Validation", "APPENDIX B - Interfaces"
  else if (match(line, /^[ \t]*[0-9]+(\.[0-9]+)*[ \t.)-]+[A-Za-z]/)) {
    d = line; sub(/^[ \t]*/, "", d)
    n = 1; for (i = 1; i <= length(d); i++) if (substr(d,i,1) == ".") n++
    lvl = (n > 6) ? 6 : n; txt = trim(d)
  }
  # underlined (rst / adoc / plain): a short line followed by ===== or -----
  else if (line ~ /^[ \t]*[=_-]{4,}[ \t]*$/ && prev != "" && length(prev) < 90) {
    lvl = (line ~ /=/) ? 1 : 2; txt = trim(prev); hline = FNR - 1
  }
  # ALL CAPS standalone line, 3-70 chars — very common in SOWs and legacy specs
  else if (line ~ /^[ \t]*[A-Z][A-Z0-9 ,&\/()'-]{2,69}[ \t]*$/ && line !~ /[a-z]/) {
    lvl = 2; txt = trim(line)
  }

  if (txt != "" && length(txt) > 1 && length(txt) < 160) {
    ln = (hline != "") ? hline : FNR; hline = ""
    print FILENAME ":" ln ":" lvl ":" txt > HEADS
  }

  # ---- requirement identifiers -----------------------------------------------------------------
  # REQ-114, FR-2.1, US-45, AC-3, BR-7, NFR-12, R-9 — the anchors a spec is actually navigated by.
  rest = line
  while (match(rest, /(^|[^A-Za-z0-9_])(REQ|FR|NFR|US|AC|BR|BRD|UC|R)-[0-9]+(\.[0-9]+)*/)) {
    tok = substr(rest, RSTART, RLENGTH)
    gsub(/^[^A-Za-z]+/, "", tok)
    print FILENAME ":" FNR ":" tok > REQS
    rest = substr(rest, RSTART + RLENGTH)
  }

  prev = line
}
