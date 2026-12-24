# Phase C results: Playwright evaluation against the Chrome DevTools capture

Date: 2026-12-24. Site: local DDEV site of Global.Upstream (`https://global.upstream.ddev.site`). Evaluation scripts ran from a scratch folder outside the project. Nothing in the project was changed.

## What was compared

- Tool A: `capture.mjs` (Chrome DevTools protocol, the current workflow capture).
- Tool B: Playwright (`playwright-core` 1.66.1, using the system Chrome, no browser download).
- Pages: `/en` (home) and `/en/about-us/procurement`.
- Widths: 390 and 1440 CSS px. Three runs per page and width.

The procurement listing page itself was not reachable by any URL I could find on the local site, so the evaluation used the two pages above.

## Results

"Unique shots" counts distinct screenshot hashes across the three runs. 1 means all three runs were identical.

| Page | Width | DevTools unique shots | Playwright unique shots | Playwright console errors per run | Playwright axe violations | Playwright LCP (ms, one run) |
|---|---|---|---|---|---|---|
| `/en` | 390 | 1 of 3 | 1 of 3 | 5 | 6 (serious: color-contrast, frame-title, label-content-name-mismatch, list) | 464 |
| `/en` | 1440 | 2 of 3 | 1 of 3 | 8 | 5 (serious: color-contrast, label-content-name-mismatch, list) | 292 |
| `/en/about-us/procurement` | 390 | 2 of 3 | 1 of 3 | 1 | 3 (no serious or critical) | 908 |
| `/en/about-us/procurement` | 1440 | 3 of 3 | 1 of 3 | 1 | 4 (serious: color-contrast) | 684 |

## Findings

1. **Screenshot stability:** Playwright gave identical screenshots in all 12 runs. The DevTools capture changed between runs in 3 of 4 page-and-width cases. A baseline built from a single DevTools run can therefore show false regressions.
2. **Stability is not caused by the animation setting:** a separate check without `animations: 'disabled'` gave identical screenshots in all three runs on the procurement page at 1440. The difference is in how Playwright captures, not in that option. The cause of the DevTools instability was not isolated.
3. **Runtime checks the current capture cannot do:** Playwright reports console errors (1 to 8 per run), axe runtime violations, and LCP. The DevTools capture reports none of these.
4. **Accessibility findings:** axe found serious colour-contrast issues on both pages at 1440, and a `frame-title` issue on the home page at 390. Not every axe finding has been checked by hand; some may come from third-party embeds (YouTube, ads).
5. **LCP is noisy:** one run per page and width. The values are not reliable enough to set budgets. A future run needs at least five samples per page.

## Setup cost

- Playwright needs Node 20 or later. The screenshot Node already set in `screenshotNode` (v22) meets this. The project's build Node (v16) does not.
- `playwright-core` is about 18 MB installed. Using the system Chrome avoids a browser download of about 150 MB.
- Extra dependency: one npm package in the workflow, to be vendored or installed on first run. This is a decision for the team.

## Not evaluated yet

- Interaction checks (timeline navigation, carousel, filter accordion). These were planned for Phase C and have not been run.
- Stability on component-level pages, where the capture would be scoped to the component rather than the full page.
- A manual check of axe findings for false positives.
- Repeated LCP runs (five or more samples per page).

## Decision

Approved on 2026-12-24 by the workflow owner. Playwright is integrated:
- `playwright_check.mjs` writes the three final screenshots (mobile, tablet, desktop) and records console errors, failed requests, axe violations and LCP into `checks.json` in the report folder.
- Each run replaces the previous final screenshots. The regression baseline and results live in a hidden `.baseline/` folder, so the docs show only the three finals.
- Figma references live in a hidden `.figma/` folder; visual QA writes to the same `screenshots/` folder.
- `capture.mjs` remains as a raw DevTools capture with no npm packages. It is not used for the docs.
- Dependencies: `playwright-core` 1.66.1 and `axe-core` 4.14.1, installed with `npm --prefix .claude/skills/frontend/scripts install` (Node 20+). Playwright uses the system Chrome, so no browser download is needed.

Still open from this phase: interaction checks (timeline, carousel, filter accordion), a manual check of axe findings for false positives, and repeated LCP runs.

## Storybook question

Storybook can document SDC components. For legacy Twig templates (the hq theme's pattern), it would need the Twig rendered outside Drupal with mock data, which duplicates the template and drifts from it. Keeping component docs in the repo (Markdown plus screenshots) is simpler. Storybook is worth a pilot only for SDC components.
