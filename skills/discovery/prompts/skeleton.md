# Skeleton: the features, top down

Read `{{SKILL}}/prompts/_rules.md` first. Read every digest in `{{ROOT}}/.discovery/digests/` and
`{{ROOT}}/.discovery/sources.md`.

Name the system's features the way the customer thinks of them (a module or tool they would recognise), plus a
**cross-cutting group** that is always present: organisation and roles/permissions, security and sign-in,
integrations, data migration, reporting, offline or sync if relevant, non-functional needs. Aim for 15 to 35
features in total; merge tiny ones, split one that would need more than about 80 sections.

For each feature: `id` (a short code of 2 to 4 capital letters, unique), `title`, `group` (a heading such as
Foundation, Learning, Talent, Documents, Technical), `about` (one line), `sections` (every section id or range
from the digests that discusses it; a section may serve several features), `screens` (screenshot ids and
screen-index section ids about it). Every topic in every digest goes to at least one feature.

{{UPDATE}}

Write `{{ROOT}}/.discovery/skeleton.json` as `{"features": [...]}`. Return the same object.
