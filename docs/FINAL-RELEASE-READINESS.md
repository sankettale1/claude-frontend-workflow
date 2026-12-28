# Release readiness: AI frontend workflow

**Written for:** the developer who approves this workflow and the QED42 frontend team.
**Date:** 2026-12-24. **Repository:** `sankettale1/claude-frontend-workflow`, branch `main`, commits `0d4d702` to `f327569`, plus the gap fixes in section 3b.

## Answer

**Ready for internal use on Drupal legacy themes with the limits below. Not yet ready to roll
out as a standard.** The workflow is tested and installs cleanly on a fresh copy and on an
existing install. The Global.Upstream copy was updated (`--force`) and passes verify. Figma Build
was run end to end in a scratch copy of the project (Common Pledge), with measured visual QA. Figma
Fix has not been run on the live project. The Figma MCP is no longer required: when it returns 403,
the API fallback (`figma_fetch.py`) fetches the design with `FIGMA_API_KEY`.

## 1. Test results

Command (from the repository root):

```bash
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
```

| Result | Count |
|---|---|
| Passed | 84 |
| Failed | 0 |
| Skipped | 0 |
| Total | 84 |

Run with `FE_LIVE_PROJECT=/home/kushal/Global.Upstream` and `FE_LIVE_PAGE` set to a test page, Node
22.9.0, Chrome and Pillow 7.0.0. Without the two live variables, the three live Drupal tests are
skipped (81 pass).

Correction: an earlier version of this report said Pillow was not installed. It is (system
package, 7.0.0). The skipped test was the no-Pillow fallback, which now runs everywhere by blocking
the import.

Syntax checks: `node --check` on the `.mjs` files, `php -l` on the PHP files, `py_compile` on all
Python files. No Python linter is installed, so style was not linted.

## 2. Installation

| Case | How it was tested | Result |
|---|---|---|
| Fresh project (theme present, no config) | Temporary copy of the theme, no `.ddev` | Stack, theme and two compiled pairs detected. `localUrl` empty, reported as a note (expected without DDEV) |
| Update of an existing install | `install.sh --force` on a scratch copy | Config, registry and reports kept byte for byte. `--verify` passes |
| Broken `settings.json` | Installer run | Stops before writing anything, exit 1 |
| Repeat run with hooks already merged | Installer run | No change; backup not overwritten |
| `__pycache__` in source | Installer run | Not copied |
| Stale files after an update | Installer run | Listed, not deleted |

Commands:

```bash
./install.sh /path/to/project --dry-run     # show what would change
./install.sh /path/to/project               # first install
./install.sh /path/to/project --force       # update; keeps your config, registry and reports
./install.sh /path/to/project --verify      # check the install (read-only)
```

Live project status: Global.Upstream was updated with `install.sh --force` (approved) after
commit `f327569`, and `--verify` passed. Its config and registry were unchanged by the update. The
gap fixes in section 3b are not installed there yet; run `install.sh --force` again after they are
committed.

## 3. What changed in this round

- **Installer:** `--dry-run`, `--verify`, preflight that writes nothing on invalid JSON, backup
  naming on repeat merges (`settings.json.bak`, or `.bak-<timestamp>` if one exists), no
  `__pycache__` copies, stale-file report on `--force`.
- **`verify_install.py`:** read-only install check. Each line is PASS, WARN, FAIL or SKIPPED.
- **`run_summary.py`:** writes `summary.md` for every run. Each check has a status (PASS, FAIL,
  WARN, SKIPPED, KNOWN) and a type (component defect, workflow failure, environment, known issue).
  A FAIL is never shown as KNOWN.
- **Interactions** run at 390, 768 and 1440 px. The accordion check also verifies the initial
  `aria-expanded` state. Carousel position is read from the Swiper instance, not `aria-label`.
- **LCP:** three loads per width; the report shows each load and the average.
- **Registry:** an invalid JSON file stops the tools with an error; it is never overwritten. Saves are atomic.
- **Test pages:** a missing `localUrl` gives a clear error. Reruns reuse the page.
- **Documentation:** README rewritten in plain language; `docs/CI-PREP.md` is a plan only.

## 3a. Fixes in this round

- **Test pages on view-mode components.** `test_node.py --component colour-illustration-cards` turned
  the name into a paragraph type that does not exist. It created an empty paragraph and reported
  success. Now `test_node.php` refuses any type the host field does not accept, and lists the
  accepted types. The check also runs in `--dry-run`. A live test covers it.
- **Error messages.** `test_node.py` now shows the actual drush error. It used to cut it off.
- **Fill on variants.** `paragraph_fill.php` looked up test nodes by the bare type name, so variant
  pages were never filled. It now uses the exact title and the configured host field. The
  hardcoded `field_builder` is gone.
- **Docroot detection.** A `public/` docroot was not found when Drupal core was not installed.
  Added, with a layout test for `web`, `docroot`, `html`, `public` and the project root.
- **Docs.** New developer guide (`docs/DEVELOPERS.md`). README and `SKILL.md` now explain the
  view-mode case.

## 3b. Gap fixes (found by the Common Pledge Figma build)

| Gap | Fix | Tested by |
|---|---|---|
| Figma MCP returns 403 (old key in `.mcp.json`), which blocked every Figma step | New `figma_fetch.py`: fetches the node, a summary (colours, fonts, texts) and the PNG from the Figma REST API, token from `FIGMA_API_KEY` only. Clear messages for 401, 403, 404 and 429. `SKILL.md`, `figma-build.md` and `fe-visual-qa` use it when the MCP fails | Fake local API (no token, 403, success; the token is never sent to the image host or written to a file). Live run on the Common Pledge node: 1264x770 PNG, 4 colours, 11 texts |
| `checks.json` kept only axe counts, so a failure could not be located, and page-wide problems (header, breadcrumb) failed the component | `playwright_check.mjs` keeps up to 25 failing selectors and a failure summary per rule. New `--scope <selector>`: failures inside the component (`scopeNodes`), `scopeFound`, `componentBox`, and `component-<width>.png`. `run_summary.py` fails only on problems inside the component, shows others as WARN "outside component", and fails when the component is not on the page | Browser test on a fixture page; three summary tests. Live run on the scratch page: component 0 violations; breadcrumb and Donate contrast reported as WARN outside the component |
| A Figma PNG with a transparent background read as 97% different | New `visual_diff.py`: puts both images on white, finds the alignment, writes `visual-diff.json` (overall and per region), `diff.png` and `side-by-side.png`. Exit 3 without Pillow | RGBA fixture with a known offset; no-Pillow test. Live: Common Pledge at 1440 gives offset 80,0 and 5.34% changed, the same as the manual measurement |
| `drush twig:lint` does not exist on this site | New `twig_lint.py`: asks Drush which command exists and uses `twig:lint`, else `twig-tweak:validate`. No command gives SKIPPED (exit 3), never a pass | Fake `drush` on `PATH` (valid, syntax error, no command, bad path). Live on the scratch site: valid templates pass, a broken one fails with the Twig error |

The three new scripts and `run_summary.py` are in `REQUIRED_SCRIPTS`, so `--verify` reports them
when missing.

## 3c. Second project: nicotinell-uk (Drupal 9, Acquia multisite, Layout Builder)

Installing on a second, very different project found these workflow problems. All are fixed and
tested; the project's own files were not changed.

| Problem | Fix |
|---|---|
| Wrong theme picked from 50 themes; on Global.Upstream the default theme (`unw_theme`) is not the one served (`hq`) | With DDEV running: the default theme when it or its base theme renders the home page, else the theme the home page loads assets from |
| Site address without the DDEV router port (`:8444`) | Address from `ddev describe`, port kept; config fallback reads the port too |
| Build folders `assets/scss` → `css`, `assets/js` → `js` not detected | Added |
| Review scope and component lookup covered every site's themes and modules | Enabled custom themes and modules only (from Drupal) |
| "Changed files" compared with `main` (21,343 files) on a branch cut from `test-10` | `baseBranch` setting; without it, the closest of upstream, main, master, develop |
| Twig check: "not readable" (Drush runs from the docroot) | Absolute paths |
| `--verify` ignored `screenshotNode` | Checks the configured Node |
| Test pages: paragraph only; `/en` and `en` hardcoded; false domain warning; noisy errors | Layout Builder blocks supported (inline block on a generic page type, nested paragraphs copied, node saved before the layout so usage is tracked); URLs from Drupal; warning only with Domain; errors as clean JSON |
| Scoped accessibility listed page elements in the component row | `scopeTargets` keeps the component's own elements |

Found while testing the block copy: the first version shared the copied block's nested paragraph
with the original block and moved its parent. The local data was repaired (paragraph restored to
its block on the same revision; the test block and node removed) before the fix was made.

## 4. Backward compatibility

| Situation | Behaviour |
|---|---|
| Registry entries with no test URL | Still read; shown as "-" in `list` |
| Missing known-issues file | Treated as none recorded |
| `localUrl` empty | Browser checks and test pages skip with a clear message |
| Unreadable registry | Tools stop; the file is not changed |
| Old reports and component docs | Kept on update |

Changes that existing users will notice:

- Interaction checks now run at three widths by default. `--width` is still accepted.
- LCP takes three loads per width, so each run is slower.
- Repeat installs write `settings.json.bak-<timestamp>` when `.bak` already exists.
- `--verify` is new.

## 5. Findings from the test run

The accordion component on Global.Upstream fails the interaction check (initial `aria-expanded`
does not match the open state). The accordion also has accessibility and standards findings. These
are **component defects** and are reported as such. They were not fixed, as instructed. The workflow
correctly reports them; its own pass does not depend on them.

## 6. Remaining blockers

| # | Blocker | Owner / next step |
|---|---|---|
| 1 | Figma Fix not run on the live project; compare found colour differences on `colour-illustration-cards` (they come from taxonomy colour values, not the theme) | Needs approval to change the component or the content |
| 2 | Figma token rotation: the token was pasted into chat; the MCP config still has the old key | Rotate in Figma; point `.mcp.json` at `FIGMA_API_KEY` |
| 3 | Project copy predates the gap fixes (section 3b) | Re-run `install.sh --force` after they are committed |
| 4 | Broken test node 672391 (`[FE workflow test] colour_illustration_cards`) still in the database | Owner to delete or unpublish; not deleted by the workflow |
| 5 | Common Pledge build exists only in a scratch copy, as a patch | Owner decides whether to apply it to the project |

## 7. Limitations (not blockers)

- Interaction checks cover three components: timeline, carousel, accordion.
- LCP is measured locally, without throttling. It shows change, not real-user speed.
- Without Pillow, screenshot regression is byte-exact and `visual_diff.py` is skipped.
- The Twig syntax check needs `twig:lint` or Twig Tweak on the site.
- Test pages live in the local database; CI cannot create them without a running site.
- Two Drupal projects tested: Global.Upstream (paragraphs, Domain, Arabic) and nicotinell-uk (Layout Builder, multisite). See section 3c.

## 8. Files changed

Workflow repository (commits `0d4d702` to `f327569`, then the gap fixes in section 3b, not yet committed):

- `install.sh`, `README.md`, `.claude/skills/frontend/SKILL.md`
- `.claude/skills/frontend/scripts/verify_install.py` (new), `run_summary.py` (new)
- `.claude/skills/frontend/scripts/test_node.py`, `test_node.php`, `paragraph_fill.php`, `detect_project.py`
- `.claude/skills/frontend/scripts/figma_fetch.py`, `visual_diff.py`, `twig_lint.py` (new), `playwright_check.mjs`, `run_summary.py`, `verify_install.py`
- `.claude/skills/frontend/references/figma-build.md`, `.claude/agents/fe-visual-qa.md`
- `tests/test_workflow.py`
- `docs/DEVELOPERS.md` (new), `docs/FINAL-RELEASE-READINESS.md` (this report)

Global.Upstream: no changes in this round. The only earlier project change was the approved
`testNodes` block in `.claude/frontend.config.json`.

## 9. Commands to run the workflow

```bash
# install (once)
./install.sh /path/to/project
npm --prefix /path/to/project/.claude/skills/frontend/scripts install

# check
./install.sh /path/to/project --verify

# test page, then review
python3 .claude/skills/frontend/scripts/test_node.py --component accordion
/frontend accordion
```

The report is written to `<reportsDir>/accordion-<date>/`. Read `summary.md` first.
