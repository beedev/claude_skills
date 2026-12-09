# UI patterns: the layout a kind of screen should borrow

Read by `prompts/prototype-generate.md`. A design system decides colour, type and spacing; it says nothing about
layout. Without a pattern every screen falls back to a form or a list of rows with buttons, which is what the
generated prototypes of 2026-11 and 2026-12 did (PromoEngine, CRM, Study Anchors). Name the pattern of each primary
screen in DESIGN-BRIEF.md and keep its conventions unless a scenario gives a reason not to; write the reason.

Each pattern: **when** it fits, its **layout**, its **conventions** (what users of such screens already expect), the
**mistakes** generated screens make with it, and **reference apps** whose screens show it well (study the idea, never
copy a brand).

## Reader (long text, read in order, with notes beside it)
- **When:** the person's main time is spent reading: documents, scripture, contracts, articles, code review, reports.
- **Layout:** three columns on a wide screen. A slim contents list on the left (sections with counts), the text in
  the middle at a reading width (60 to 75 characters a line), and a side panel on the right for what belongs to the
  selected passage (notes, comments, references). Under about 1,100 pixels the contents become a drawer; under about
  860 the panel becomes a bottom sheet.
- **Conventions:** continuous text, not one card per paragraph with buttons; the selected passage is tinted and its
  material shows in the panel; previous and next at the top and the foot; reading settings (size, theme, what shows)
  behind one "Display" control; the place is remembered and offered as "Continue"; selecting words offers actions.
- **Mistakes:** a form ("choose a source, type a reference") as the way in; every note stacked open under every
  passage; buttons on every row; the text in a narrow card with sans-serif type.
- **Reference apps:** Kindle and Apple Books, the Sefaria library, Readwise Reader, Google Docs' comment margin.

## Work queue (items arrive, a person handles each)
- **When:** approvals, support tickets, leads to call, claims to check, orders to pick.
- **Layout:** a list of items on the left (or a table), the selected item's detail on the right; the list keeps its
  place while items are handled. Filters as tabs with counts ("Waiting for me 12", "Waiting for others 4").
- **Conventions:** the next item opens after one is done; the main action (Approve, Reply, Assign) is one obvious
  button on the detail; keyboard moves through items; bulk actions appear only when items are ticked.
- **Mistakes:** a separate page per item with a Back button; the main action hidden in a menu; status as free text.
- **Reference apps:** Gmail and Superhuman, Linear's inbox, Zendesk's agent view, GitHub's pull request list.

## Record (one thing, its facts, its history, edited in place)
- **When:** a customer, a product, a promotion, a project: something with fields, related records and a timeline.
- **Layout:** a header with the record's name, status and two or three key facts and its main actions; below it
  tabs or sections (Overview, related lists, Activity); a timeline of what happened.
- **Conventions:** fields edit in place; related records are short lists with "See all"; every change shows in the
  activity with who and when; the status is a badge, and changing it is an action, not a field.
- **Mistakes:** one long form with Save at the bottom; related records as separate menu items; no history.
- **Reference apps:** HubSpot and Salesforce Lightning record pages, Stripe's customer page, Linear's issue page.

## Builder or wizard (a person creates something with many parts)
- **When:** setting up a promotion, a campaign, an application, a configuration with rules.
- **Layout:** steps down the left (or across the top) with their state; the current step's fields in the middle; a
  live preview or summary on the right that shows the result as it is built.
- **Conventions:** saved as a draft all the time; a step can be revisited; validation at the field, explained in the
  person's words; the last step is a review with "what will happen" before the commit.
- **Mistakes:** one form with forty fields; validation only on submit; no preview, so the person cannot see what
  they made.
- **Reference apps:** Shopify's discount builder, Mailchimp's campaign builder, Stripe's product setup.

## Dashboard (a person checks how things stand, then goes somewhere)
- **When:** the person opens the app to see whether anything needs them.
- **Layout:** at most four to six headline numbers with their change; below them the lists that need action
  ("3 approvals waiting"); charts only where a trend matters. Each number links to the list behind it.
- **Conventions:** the first line answers "does anything need me?"; numbers say against what (last week, target);
  empty and all-clear states say so plainly.
- **Mistakes:** a wall of charts with no action; numbers without a comparison; a dashboard as the only way in when
  the person's real work is in a queue.
- **Reference apps:** Stripe's home, Vercel's project overview, GitHub's home feed.

## Search and browse (find one among many)
- **When:** catalogues, libraries, directories, knowledge bases.
- **Layout:** one search box that also understands ids and references (it jumps when the query is a place); results
  grouped or filtered by kind, with counts; the matched words marked; browse as cards or a grid of the top-level
  groups for people who do not know what to type.
- **Conventions:** the query stays in the box; "/" focuses search; a result says why it matched and where it lives;
  no result explains what was searched and suggests something.
- **Mistakes:** a dropdown of every item; search results without context; a form with a Search button for one field.
- **Reference apps:** Algolia's demo stores, Notion's search, Sefaria's search, GitHub's code search.

## Board (items move through stages)
- **When:** work with a few fixed stages that people move along: a pipeline, a sprint, a hiring funnel.
- **Layout:** one column per stage with counts and, where it matters, a total; cards with the two or three facts
  that decide what to do next; drag to move, with the same move as a menu for keyboards.
- **Mistakes:** a board for a flow with fifteen stages; cards that repeat every field.
- **Reference apps:** Trello, Linear's board view, Pipedrive's pipeline.

## Calendar or schedule (things happen at times)
- **When:** bookings, shifts, appointments, events, releases.
- **Layout:** day, week and month views; a side list of what is unscheduled; the selected slot's detail beside it.
- **Reference apps:** Google Calendar, Calendly, Cal.com.

## Settings and administration (rarely visited, must be safe)
- **When:** the owner or an admin configures, imports, manages users or permissions.
- **Layout:** sections down the left, one section's settings at a time, each with a sentence saying what it changes;
  dangerous actions in a marked area at the foot with a confirm that names the effect.
- **Conventions:** kept out of the main navigation of people who never use it (a menu under the person's name, or a
  "View as" or role switch); long-running work (an import, an upload) shows progress and can be left.
- **Reference apps:** GitHub repository settings, Vercel project settings, Slack admin.

## Checkout or commit (a person confirms something that costs or cannot be undone)
- **When:** paying, submitting, publishing, sending, deleting.
- **Layout:** what will happen, in a summary the person can check line by line; one primary button that names the
  action ("Pay 1,240.00", "Publish to 3 stores"); the way back always visible.
- **Reference apps:** Stripe Checkout, Apple's purchase sheet, GitHub's merge box.

## Choosing and combining
Most apps are one pattern for the main persona's primary screen and Settings for the owner. Pick the pattern from
the scenario (what does the person spend the most time doing?), not from the data (a table in the database is not a
reason for a table on the screen). Where no pattern fits, say so in DESIGN-BRIEF.md and describe the layout you chose
with the same four headings.
