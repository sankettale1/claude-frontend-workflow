# Final validation: AI frontend workflow

**Date:** 2026-12-24. **Written for:** the QED42 frontend team and the developer who
approves this workflow.

> **Superseded in part.** This report predates the installer, verify and summary changes. For
> the current test counts, install results and remaining blockers, see
> [FINAL-RELEASE-READINESS.md](FINAL-RELEASE-READINESS.md).

## A. Executive summary

The workflow runs end to end on a real Drupal component (`accordion`, test node 672320).
Every step ran: registry lookup, file resolution, the three static reviewers, the test node,
screenshots at 390, 768 and 1440 px, the accessibility checks, the interaction checks at
three widths, three-load LCP, the regression baseline, and the component doc.

The workflow itself is **ready with documented limitations**. It works, it reports honestly,
and it caught a real defect in the component: the accordion's toggle starts as
`aria-expanded="true"` while the panel is closed, and the interaction check now fails on it
at all three widths. The component is not ready; the workflow did its job.

Limitations that matter before wider use: the `/frontend` slash command was not invoked as
a command (its steps were run by hand in a scratch copy), the test-node URL was registered
by hand in that copy, the Figma path was not exercised, and the known-issues file for the
project is not applied (see section F).

## B. Feature status

| Feature | Implementation | Test performed | Result |
|---|---|---|---|
| `/frontend` component flow | Complete (skill instructions) | Run by hand, step by step, on `accordion` in a scratch copy | Passed. Slash command itself not invoked |
| Installer on a clean project | Complete | Clean install into a fresh copy with the theme | Passed. Detection right; `localUrl` empty (no `.ddev`) |
| Test-node creation (`test_node.py`) | Complete | Dry run, reuse on the live site, `--component`, `--all` (earlier) | Passed |
| `--dry-run` | Complete | Live dry run on an existing and a missing type; writes nothing | Passed |
| Idempotency (no duplicates) | Complete | Two live runs return the same node id (live test) | Passed |
| `--no-register` | Complete | Live run with the flag; registry mtime unchanged | Passed |
| Automatic URL registration | Complete | Unit test, temporary folder. Not run live (see limits) | Passed (unit); live path not exercised |
| Domain-access fallback and warning | Complete | Earlier live check (403 then 200) | Passed |
| Clear error for missing `localUrl` | Complete (fixed in this round) | Unit test | Passed |
| Registry `test-url` | Complete | Unit tests and CLI in a scratch project | Passed |
| Registry safety (invalid file, atomic write) | Complete | Unit tests | Passed |
| Known issues NEW / known / GREW | Complete | Unit tests; real `checks.json` | Passed |
| Known-issues file for Global.Upstream | **Proposed only** (`docs/PROJECT-KNOWN-ISSUES-PROPOSAL.md`) | Not applied, needs approval | Pending decision |
| Timeline tabs interaction | Complete | Test nodes 672384 and 672382, widths 390/768/1440, with keyboard step | Passed at all widths |
| Carousel interaction | Complete | Test node 672381, widths 390/768/1440 | Passed at all widths |
| Accordion interaction | Complete | Test node 672320, widths 390/768/1440 | **Failed** at all widths: initial `aria-expanded` |
| Initial ARIA state check | Complete (added this round) | Fixture test that must fail, plus real run | Passed (test); real component fails |
| Widths for interactions | Complete (added this round) | Fixture test at 390 and 768 | Passed |
| Three-load LCP with samples and average | Complete | Real run on accordion; fixture test | Passed |
| HTTP error recording (`httpErrors`) | Complete (added this round) | Real run names the 404 URLs | Passed |
| Screenshots (three widths, final only) | Complete | Real run on accordion; viewed desktop image | Passed. Shows accordion, with broken item icons |
| Screenshot failure keeps old files | Complete | Unreachable page: exit 1, old file kept | Passed |
| Regression baseline | Complete | First run creates baseline; rerun 0 changed | Passed |
| Component doc (runtime, interactions, findings) | Complete | Generated for accordion in scratch | Passed |
| Clear unreachable-page message | Complete (added this round) | Real run against a closed port | Passed |
| Reviewers (a11y, perf, standards) | Complete | Three static reviews of accordion files | Passed. 19 merged findings |
| Figma build / compare | Not exercised | No Figma URL given | Not tested |
| CI | Planned only (`docs/CI-PREP.md`) | Not built | Not started, by design |

## C. End-to-end test evidence

**Component:** `accordion` (paragraph type `accordion`). **Test page:**
`https://global.upstream.ddev.site/en/node/672320`. **Widths:** 390, 768, 1440 px.

**Procedure (in a scratch copy, so the project was not touched):**

1. Scratch copy of the theme sources and `frontend.config.json` (with the approved
   `testNodes` block) and `frontend-registry.json`; installed the workflow with `install.sh`.
2. Registry lookup: `accordion` not recorded, no test URL.
3. `component_files.py accordion`: 3 templates, 1 library entry pair, 5 review files.
4. Test node: `test_node.py --component accordion --no-register` run from the project
   (DDEV is there), which reused node 672320. The URL was then recorded in the scratch
   registry with `component_registry.py test-url --set`.
5. Three static reviewers in parallel (accessibility, performance, standards). Merged into
   one `report.json` (19 findings) and rendered to `report.md`.
6. `playwright_check.mjs` at 390, 768, 1440 px with `--report-dir`. Screenshots written.
7. `interactions.mjs` at the same widths.
8. `regression.py accordion` (baseline created), `registry upsert`, `component_doc.py`.

**Generated outputs (in the scratch copy, not the project):**
- Screenshots: `themes/custom/hq/docs/components/accordion/screenshots/{mobile,tablet,desktop}.png`
- Report: `themes/custom/hq/docs/frontend-reviews/accordion-2026-12-24/report.md` and `report.json`
- Checks: `checks.json`, `interactions.json`
- Component doc: `themes/custom/hq/docs/components/accordion/README.md`

**Visual check:** the desktop screenshot shows the accordion with two closed items, under the
heading "Accordion in Content Tab". Both item icons are broken images (alt text "a" and "b").

**Interaction results (same URL):**

| Width | Result | Detail |
|---|---|---|
| 390 px | FAILED | initial `aria-expanded="true"` but the panel is closed |
| 768 px | FAILED | same |
| 1440 px | FAILED | same |

Other interaction runs on the same site, all at three widths:
- Carousel (node 672381): PASSED. Next moves the track (0 to -298, -299.2, -292), previous
  returns it to 0.
- Timeline date tabs (node 672384) and timeline component (node 672382): PASSED. Tab 2
  selected and its panel shown, tab 1 hidden; ArrowLeft returns to tab 1.

## D. Test results

**Automated suite** (`python3 -m unittest discover -s tests`, Node 22, Chrome):
- Run: 58
- Passed: 55
- Failed: 0
- Skipped: 3
  - 1: Pillow is not installed, so the image-diff test cannot run (exact byte compare is used).
  - 2: `LiveDrupalTests` skip unless `FE_LIVE_PROJECT` and `FE_LIVE_PAGE` are set.

**Live Drupal tests** (`FE_LIVE_PROJECT=/home/kushal/Global.Upstream`, DDEV running):
- Run: 2. Passed: 2. The dry run wrote nothing; a repeat run reused the same node.

**Checks run outside the suite:**
- `node --check` on all `.mjs` files: passed.
- `php -l` on `test_node.php` and `paragraph_fill.php`: passed.
- `python3 -m py_compile` on the scripts and tests: passed.
- No Python linter is installed (`pyflakes`, `flake8`), so no style lint was run.

## E. Performance results

Three loads per width, on the accordion test page, local DDEV, no throttling.

| Width | Load 1 | Load 2 | Load 3 | Average |
|---|---|---|---|---|
| 390 px | 244 ms | 324 ms | 244 ms | **271 ms** |
| 768 px | 240 ms | 192 ms | 272 ms | **235 ms** |
| 1440 px | 260 ms | 224 ms | 248 ms | **244 ms** |

Notes:
- Three loads are too few to call a trend. The earlier run on a different test page gave a
  first mobile load of 1088 ms against about 250 ms for the other two, so a single slow load
  can skew an average. The individual samples are kept for that reason.
- Local DDEV has no network cost, so these numbers say nothing about field performance.

## F. Remaining issues

### Critical blockers

None in the workflow.

### Component defects found by the workflow (for the accordion owner, not the workflow)

- **Critical (a11y):** the toggle is a `<div>` with `data-toggle` and `href`. It is not
  focusable and has no key handling, so keyboard and screen-reader users cannot use it.
- **Major (a11y, confirmed at runtime):** `aria-expanded="true"` while the panel is closed.
  Interaction check fails at all three widths.
- **Major (perf, confirmed in the file):** `hq.libraries.yml` line 1066. The RTL library path
  starts with `themes/custom/hq/`; the LTR path does not. The RTL stylesheet does not resolve.
- **Major (a11y/standards):** the panel is labelled by its own id; the header id starts with
  a literal `#`; the link `title` is an untranslated string; global SCSS (`[id]`,
  `@at-root`); no reduced-motion handling for the panel transition.
- Full list: 19 findings in `report.md`. Summary: 1 critical, 9 major, 9 minor.

### Site issues

- Colour contrast: 2 to 3 elements on the accordion page, and more on other pages
  (see proposal). Not fixed. Known-issues file not applied.
- Broken images on the test page: the header logo (404) and two SVG files under
  `sites/default/files/2026-09/`. The item icons on the accordion test node are these SVGs,
  so this is test content, not component code. Check against the real site.

### Non-critical limitations (workflow)

1. **Slash command not invoked.** The steps were run by hand, following the skill's
   instructions, in a scratch copy. The `/frontend` command itself has not been run end to
   end in the project.
2. **Automatic URL registration not exercised live.** `test_node.py` writes the registry
   only where DDEV runs. The live test used `--no-register`; registration was tested in a
   temporary folder.
3. **Figma not exercised.** No Figma URL was used, and no token was needed or read.
4. **Build and fix modes not exercised.** No implementation was requested; the workflow's
   fix step was not run.
5. **Keyboard test not possible for the accordion** until its trigger is a button.
6. **Only three components have interaction checks.**
7. **Accordion RTL behaviour not tested.** The RTL path is broken, so RTL cannot be tested.
8. **No Pillow** in this environment: screenshot comparison is a byte compare.
9. **Installed scripts are a copy.** A project keeps its own copy of the scripts, so a project
   must re-run `install.sh --force` to get updates. Projects that installed earlier versions
   (the Global.Upstream copy predates this work) will not have these changes.

### Future improvements

- Keyboard checks for the accordion once it is a button.
- Interaction checks for more components (tabs, filters, slider).
- Run the three reviewers from the skill itself, not by hand, and check that their JSON
  merges without manual editing.
- Average LCP over more loads once a stable baseline is known.
- A pipeline (see `docs/CI-PREP.md`), after peer testing.

## G. Files changed

**Workflow repository (`~/claude-frontend-workflow`), not committed:**

Changed:
- `.claude/skills/frontend/SKILL.md`: page URL order, runtime and interaction steps, known-issue labels, test-URL step.
- `.claude/skills/frontend/scripts/component_doc.py`: runtime section with new, grew and known; LCP average; interaction widths.
- `.claude/skills/frontend/scripts/component_registry.py`: `test-url` command; safe load (refuses invalid JSON); atomic write.
- `.claude/skills/frontend/scripts/playwright_check.mjs`: three-load LCP with samples; HTTP error recording; clearer unreachable-page message.
- `.claude/skills/frontend/scripts/test_node.php`: `dryRun` path; domain-access fallback reports its source.
- `.claude/skills/frontend/scripts/test_node.py`: `--component`, `--dry-run`, `--no-register`, automatic registration, clear `localUrl` error.
- `README.md`: test-node usage, URL order, end-to-end order, runtime checks, known issues, limitations, troubleshooting.
- `tests/test_workflow.py`: new tests for registry, known issues, test-node helpers, interactions, LCP, failures, live Drupal (opt-in).

Added:
- `.claude/skills/frontend/scripts/interactions.mjs`: timeline, carousel and accordion checks at each width.
- `.claude/skills/frontend/scripts/known_issues.py`: NEW, known and GREW classification.
- `docs/CI-PREP.md`: CI plan (rewritten).
- `docs/PROJECT-KNOWN-ISSUES-PROPOSAL.md`: proposal for the Global.Upstream contrast issue (not applied).
- `docs/FINAL-WORKFLOW-VALIDATION.md`: this report.
- `frontend-known-issues.example.json`: example file.

Deleted: none.

**Global.Upstream project:**
- `.claude/frontend.config.json`: `testNodes` block added (approved). No other key changed.
- Test nodes: reused or reconciled in the local database (no content changed). Reconcile only republishes and sets domain access to the reference node's values.
- Nothing else changed. The project registry was last written at 14:00, before this round.

**Scratch copy (outside both repos):** all project-like outputs of this validation
(screenshots, reports, registry, component doc) were written under the session scratchpad,
so the project was not changed by them.

## H. Final recommendation

**Ready with documented limitations.**

The workflow works end to end on a real component, reports real failures, and states what it
did not run. Before wider use:

1. Run `/frontend accordion --url <test URL>` in the real project (not a scratch copy) once,
   to confirm the slash command matches the hand-run steps. Writes docs and reports into the
   project; approve that first.
2. Decide on the known-issues proposal for the contrast issue.
3. Fix the accordion defects listed in section F. The interaction check will then pass.
4. Re-run `install.sh --force` in the project so it has these scripts.

## Exact commands

From the project root (after `install.sh` and `npm --prefix .claude/skills/frontend/scripts install`):

```bash
ddev start
python3 .claude/skills/frontend/scripts/test_node.py --component accordion
python3 .claude/skills/frontend/scripts/component_registry.py test-url accordion
/frontend accordion
node .claude/skills/frontend/scripts/interactions.mjs "$(python3 .claude/skills/frontend/scripts/component_registry.py test-url accordion)" --report-dir <reports>/accordion-$(date +%F)
python3 .claude/skills/frontend/scripts/known_issues.py check <reports>/accordion-$(date +%F)/checks.json
```

From the workflow repository (tests):

```bash
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
FE_LIVE_PROJECT=<project> FE_LIVE_PAGE=<url> FE_NODE=<node20+> python3 -m unittest tests.test_workflow.LiveDrupalTests
```
