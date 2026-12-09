# Phase B results: workflow run on three real components

Date: 2026-12-08. Project: Global.Upstream, theme hq (`themes/custom/hq`), branch UNWTNM-285.

## What was run

- Components: strategic cards (theme), icon-text highlight (module `unw_custom`, admin form), procurement listing (theme page template plus JS and SCSS).
- The timeline variation from the earlier test was left out, because its files were removed after review.
- Reviewers: `fe-a11y-reviewer`, `fe-perf-reviewer`, `fe-standards-reviewer`, one of each per component, nine in total, run in parallel. Each reviewer got the exact file list and library names, and was asked for static review only (no page URL, so no Lighthouse or runtime checks).
- Project `.claude/` synced from this repo's phase A version (`install.sh --force`). Config kept. Settings merged, backup at `.claude/settings.json.bak`.

## Time

Not measured. There is no logged time for the same tasks done without the workflow, and it can't be rebuilt from git history. Phase B will log time from the next component onward.

## Results by component

| Component | a11y | perf | standards | Notes |
|---|---|---|---|---|
| Strategic cards | 6 (2 major) | 4 (2 major) | 17 (7 major) | RTL library still loads LTR CSS |
| Icon-text highlight | 3 (1 major, contrast) | 0 | 4 (minor) | Contrast needs a design decision |
| Procurement listing | 6 (3 major) | 4 reported, 1 rejected (3 minor) | 7 (2 major, 5 minor) | Spec and code disagree on Apply button |

## Compared with the November reviews

- **Recalled:** the strategic cards RTL library bug (November "critical", still open). The reveal animation, fixed-height clamps, library dependencies, nesting depth and hard-coded colours were also flagged in November and are still present. The orange gradient contrast (icon-text highlight) matches November finding 1.
- **New or different:** the icon-text admin-form JS was not in the November scope, so its findings are new. Procurement: the placeholder contrast (#87929D, about 3.2:1) and the auto-submit behaviour are new. The label regression is new (see below).
- **Regression:** the November report marked procurement From/To labels as fixed (visible at 14px). They are hidden again at `themes/custom/hq/dev/scss/style/components/ProcurementListing/procurement-listing.scss:397`. The cause is unknown; check git history for that file.

## Claims checked against the code

- Confirmed: the RTL library (`hq.libraries.yml:1150`) loads `strategic-cards.css`, not `strategic-cards-rtl.css`, which exists in the compiled output.
- Confirmed: the procurement-listing libraries depend on `core/drupal.announce` and `hq/hq-listing-page` only. `core/once` and `core/jquery` are not declared.
- Rejected: the procurement performance reviewer said `procurement_active_filters` was undefined. It is set in `hq.theme:2210` (`hook_preprocess_page`).
- Not a bug, a decision: the procurement JS header says the date range applies without an Apply button. The spec (section 6) says there is an Apply button. Both reviewers flagged the mismatch. Someone must decide which one is right.

## Workflow problems found

1. **My brief was wrong:** I told the procurement reviewers there were no preprocess functions. There is one (`hq.theme:2210`). That led to the false performance finding above. Briefs should come from the tool's output, not from memory.
2. **`component_files.py` missed the preprocess:** for procurement listing it returned `preprocess: []`, although `hq.theme` sets a variable that the page template reads. Fixed after this run: the tool now lists preprocess assignments to template variables (with a `variable` field), and a test covers it.
3. **Stale registry entry:** `.claude/frontend-registry.json` still held the timeline component after its files were removed. Fixed after this run: `component_registry.py remove <name> --yes` now exists. The project registry itself was not changed, because the project was out of scope until the workflow is complete.
4. **Specs go stale:** the procurement spec describes an Apply button and an `aside` landmark. Both changed in code. The review should flag spec drift as its own finding type, which it did here.
5. **Reviewer overlap:** the performance and standards reviewers both raised the library dependency gap, and both a11y and standards raised the auto-submit behaviour. Overlap is useful as confirmation, but the merged report should dedupe it.

## Next steps

- Decide the procurement Apply button question and the orange gradient contrast (both need a design decision).
- Fix the RTL library entry and the missing library dependencies. These are auto-fixable and small.
- Find out what hid the procurement labels (git history of the SCSS file).
- Re-run the procurement review once the component is in scope, so its brief uses the fixed `component_files.py` output.
- Phase B continues with time logging on the next component, which will also show whether the report merge works end to end.
