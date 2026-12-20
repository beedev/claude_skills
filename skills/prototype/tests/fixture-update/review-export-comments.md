# Prototype feedback: Demo, version 1

Published 2026-12-20; reviewed 2026-12-20 to 2026-12-20. Reviewers: Anurag, Anurag · HTC, Svenja. 5 comments → 1 item after consolidation.

Each item names the screen, the persona and state it was seen as, and the comments it came from. An item id that comes back in the next round was not addressed.

## Screen: Orders

- **[F-1.1] Change** · as Manager, desktop, state ?
  Bulk delete
  From: 1 comment (Svenja) · at #/orders

## Declined, with the reason

- "test" (Anurag, Home): a test comment

## Not consolidated yet

These comments were not made into items or declined before the export.

- Orders · Change · Svenja: Show the filters side by side
- Orders · Change · Anurag · HTC: Filters should be in one row · please
- Home · Question · Svenja: Do we need the shortcuts?

## Every comment

Every comment of this version, with its id, as the reviewer wrote it. Status: open (nobody has sorted it), in an item, or declined. The prototype update sorts the open ones and reports on each id.

### Screen: Home

- **[RC-1.3] Question** · Svenja · as Manager, desktop, state ? · at #/ · 2026-12-20 06:07 UTC · open
  Do we need the shortcuts?
- **[RC-1.4] Change** · Anurag · as Manager, desktop, state ? · at ? · 2026-12-20 06:07 UTC · declined: a test comment
  test

### Screen: Orders

- **[RC-1.1] Change** · Svenja · as Manager, desktop, state ? · at #/orders · 2026-12-20 06:07 UTC · open
  Show the filters side by side
  In view: heading "Orders"
- **[RC-1.2] Change** · Anurag · HTC · as Manager, desktop, state ? · at #/orders · 2026-12-20 06:07 UTC · open
  Filters should be in one row · please
- **[RC-1.5] Change** · Svenja · as Manager, desktop, state ? · at #/orders · 2026-12-20 06:07 UTC · in F-1.1
  Add bulk delete

```json
[{"id": "RC-1.1", "screen": "Orders", "kind": "change", "reviewer": "Svenja", "persona": "Manager", "device": "desktop", "state": "", "address": "#/orders", "at": "2026-12-20T06:07:29Z", "status": "open", "item": null, "reason": null, "text": "Show the filters side by side", "in_view": "heading \"Orders\""}, {"id": "RC-1.2", "screen": "Orders", "kind": "change", "reviewer": "Anurag · HTC", "persona": "Manager", "device": "desktop", "state": "", "address": "#/orders", "at": "2026-12-20T06:07:29Z", "status": "open", "item": null, "reason": null, "text": "Filters should be in one row · please", "in_view": ""}, {"id": "RC-1.3", "screen": "Home", "kind": "question", "reviewer": "Svenja", "persona": "Manager", "device": "desktop", "state": "", "address": "#/", "at": "2026-12-20T06:07:29Z", "status": "open", "item": null, "reason": null, "text": "Do we need the shortcuts?", "in_view": ""}, {"id": "RC-1.4", "screen": "Home", "kind": "change", "reviewer": "Anurag", "persona": "Manager", "device": "desktop", "state": "", "address": "", "at": "2026-12-20T06:07:29Z", "status": "declined", "item": null, "reason": "a test comment", "text": "test", "in_view": ""}, {"id": "RC-1.5", "screen": "Orders", "kind": "change", "reviewer": "Svenja", "persona": "Manager", "device": "desktop", "state": "", "address": "#/orders", "at": "2026-12-20T06:07:29Z", "status": "item", "item": "F-1.1", "reason": null, "text": "Add bulk delete", "in_view": ""}]
```
