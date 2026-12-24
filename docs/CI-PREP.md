# CI integration: plan (not a pipeline)

**Status:** planned. No CI job exists and none is added. It starts only after local testing
and the peer testing of Phase D are complete (see `PROJECT-PLAN.md`).

## Stages, in the order they would run

| # | Stage | Command | Needs | Runs in CI now? |
|---|---|---|---|---|
| 1 | Python tests (no Drupal) | `python3 -m unittest discover -s tests` | Python 3 | Yes, with Node 20+ for the browser tests |
| 2 | Script syntax | `node --check` on each `.mjs`, `php -l` on `test_node.php` and `paragraph_fill.php`, `python3 -m py_compile` on the scripts | Node 20+, PHP CLI | Yes |
| 3 | Browser tests on fixtures | included in stage 1 (interactions, LCP averaging, screenshot failures) | Node 20+, npm install, Chrome | Yes, with Chrome on the runner |
| 4 | Live Drupal tests | `FE_LIVE_PROJECT=<project> FE_LIVE_PAGE=<url> python3 -m unittest tests.test_workflow.LiveDrupalTests` | DDEV site, database, test nodes | **No**, see decision 1 |
| 5 | Component checks | `/frontend <component>` plus the scripts | DDEV site, test nodes | **No**, see decision 1 |

Stages 1 to 3 can run on a clean runner. They test the workflow itself and need no Drupal
site, so they are the first candidates.

## Decisions needed before stages 4 and 5

1. **Where the site runs.** DDEV needs Docker. Options: a runner with Docker that starts the
   site from a database snapshot, or a staging site that CI can reach over HTTPS. The live
   tests need only the project's `drush` access and a page URL.
2. **Test nodes in CI.** `test_node.py` creates nodes in the local database. CI needs either
   a snapshot that already holds the nodes, or a step that runs `test_node.py --all` on a
   fresh site. The second is slow (about one drush call per paragraph type), so it belongs in
   a nightly job, not on every pull request.
3. **What blocks a merge.** Candidates, safest first:
   - a failed interaction check (`interactions.json`, status `failed`);
   - a NEW accessibility violation (`known_issues.py check`, status `new`);
   - a changed screenshot (`regression.json`, result `changed`), reviewed by a person rather
     than failed automatically.
   - Known issues never block.
4. **Screenshot stability.** Rendering depends on fonts and the browser build. Use one runner
   image and pin the Chrome version, or comparisons will flag rendering changes that are not
   design changes.
5. **Performance gating.** LCP on a CI runner varies more than on a developer machine. Report
   it, but do not block merges on it until several runs show a stable baseline.

## What exists already

- **Exit codes.** `playwright_check.mjs` and `interactions.mjs` return 0 on success, 1 on a
  failed check or a page that cannot be loaded, and 3 when their packages are missing.
  `test_node.py` stops with a message when DDEV or `drush` is missing.
- **Machine-readable results.** `checks.json` (accessibility, console, HTTP errors, LCP
  samples and average), `interactions.json` (per width, with step lists), `regression.json`,
  and the output of `known_issues.py check`.
- **Opt-in live tests.** `LiveDrupalTests` skip unless `FE_LIVE_PROJECT` and `FE_LIVE_PAGE`
  are set, so stage 1 never touches a site by accident.
- **Installer.** `install.sh` copies the whole workflow into a project. It was tested on a
  scratch copy of the Global.Upstream theme (see `FINAL-WORKFLOW-VALIDATION.md`).

## Not yet done

- No pipeline file has been written, for any CI system.
- Only three components have interaction checks.
- LCP has not been measured on a CI runner, so its variance there is unknown.
