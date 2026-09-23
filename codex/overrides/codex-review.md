# Independent Codex code review

Use a separate Codex review process to inspect changes. This skill does not edit or commit.
Accept mutually exclusive `--base BRANCH`, `--commit SHA`, or default uncommitted scope,
plus optional `--focus AREA` and `--title TITLE`.

1. Check `codex review --help`, repository status, and the requested revision before running.
   A clean working tree is only “nothing to review” for the default uncommitted scope; branch
   or commit reviews may still contain changes.
2. Run `codex review --uncommitted`, `codex review --base BRANCH`, or
   `codex review --commit SHA` with safely quoted arguments. Only use optional combinations
   supported by the installed CLI. If custom prompt text conflicts with scope flags, do not
   combine them; use a supported configuration or a separately scoped read-only review.
3. Give the process sufficient time; monitor its output and tell the user if it fails. Do not
   call this same skill recursively from the review process. An independent process using
   the same model is a second pass, not an independent model family.
4. Present actionable findings with severity, file locations, and evidence. Separate confirmed
   bugs from questions. No findings means no issues were found in this review, not a guarantee.
5. Run fixes only after a request authorizes them. Do not imply a clean review authorizes a commit.
