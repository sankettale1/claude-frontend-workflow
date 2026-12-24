# Proposal: known accessibility issues for Global.Upstream (not applied)

**Status:** proposal only. It has **not** been added to the Global.Upstream project. Adding
it needs your approval. Written for: the developer who owns the hq theme.

## What is observed

Measured with `playwright_check.mjs` (axe-core 4.14.1, three loads per width, 390/768/1440 px):

| Test page (component) | Rule | Elements, mobile / tablet / desktop | Other rules seen |
|---|---|---|---|
| accordion (node 672320) | `color-contrast` | 2 / 2 / 3 | `aria-allowed-attr` 2 / 2 / 2 |
| colour illustration cards (node 672389) | `color-contrast` | 6 / 7 / 9 | none |
| illustration cards (node 672388) | `color-contrast` | 2 / 2 / 3 | none |
| full-width banner, gradient text only (node 672390) | `color-contrast` | 2 / 2 / 3 | none |

Earlier scans of the site's public pages also showed `color-contrast` on almost every page
(serious impact). The cause is the theme palette, not one component.

## Proposed entry

```json
{
  "accessibility": [
    {
      "rule": "color-contrast",
      "note": "Text and background pairs below 4.5:1 inherited from the hq theme palette (serious). Known and not fixed yet. Owner: <name>. Ticket: <id>.",
      "recorded": "2026-12-24"
    }
  ]
}
```

Why this shape:

- The rule is site-wide, so no `components` list is given. Scoping it to one component would
  hide the same palette failure elsewhere.
- The note names the cause, the owner and the ticket. Fill those in before applying it. An
  entry with no owner or ticket is a rule nobody will retire.
- The entry is accepted for the whole site, not per page.

## The trade-off to decide

Without `maxNodes`, **any** number of contrast failures is "known". A new component that adds
ten more failing text pairs would still be labelled known. That is the rule the note
describes, and it is the reason to prefer a per-component limit.

Options:

1. **Accept the rule without a limit** (as above). Simple. New contrast failures are still
   listed, but labelled known.
2. **Set `maxNodes` per test page** after a palette fix plan exists. Stricter, but the
   limits must be re-measured each time the theme changes.
3. **Fix the palette first** and do not add a known entry at all. Best outcome, slowest.

Recommendation: option 1 now, so reports stop being dominated by one issue, plus a ticket to
fix the palette. Move to option 2 once the palette ticket is scheduled.

## What this does not hide

- Every contrast violation still appears in the report, under **known**, with the note.
- A different rule (for example `aria-allowed-attr` on the accordion) is reported as **NEW**.
- An interaction failure is never affected by this file.

## Other findings to review (not known issues, not proposed for the file)

- Accordion `aria-expanded` starts as `"true"` while the panel is closed. This fails the
  interaction check at all three widths. It is a component bug, not a site issue.
- The accordion RTL stylesheet path in `hq.libraries.yml` (line 1066) starts with
  `themes/custom/hq/`, unlike the LTR entry. Verified in the file.
- Broken images on the local site (404): the header logo and two SVG icons under
  `sites/default/files/2026-09/`. They appear on the accordion test page as broken icons. They
  are test content, not component code, but they should be checked against the real site.
