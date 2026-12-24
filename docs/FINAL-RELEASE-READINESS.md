# Release readiness: AI frontend workflow

**Written for:** the developer who approves this workflow and the QED42 frontend team.
**Date:** 2026-12-24. **Repository:** `sankettale1/claude-frontend-workflow`, branch `main`, commit `0d4d702`.

## Answer

**Ready for internal use on Drupal legacy themes with the limits below. Not yet ready to roll
out as a standard.** The workflow is tested and installs cleanly on a fresh copy and on an
existing install. Two things are still open: the live project copy is stale, and the Figma and
build/fix paths have not been run end to end.

## 1. Test results

Command (from the repository root):

```bash
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
```

| Result | Count |
|---|---|
| Passed | 67 |
| Failed | 0 |
| Skipped | 3 |
| Total | 70 |

Skipped by design:

| Test | Reason |
|---|---|
| Image-diff test | Pillow is not installed on this machine. The regression check falls back to byte comparison |
| Live Drupal test (dry run) | Needs `FE_LIVE_PROJECT` and `FE_LIVE_PAGE` |
| Live Drupal test (reuse node) | Needs `FE_LIVE_PROJECT` and `FE_LIVE_PAGE` |

Live Drupal tests were run earlier against Global.Upstream (`FE_LIVE_PAGE` on node 672379): 2 of 2
passed. They were not re-run after the last round of edits, so treat that result as previous.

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

Live project status (read-only check, nothing changed):

| Check | Result |
|---|---|
| Installed scripts | **FAIL**: the project has an older copy. Missing `test_node.py`, `interactions.mjs`, `playwright_check.mjs`, `known_issues.py`, `verify_install.py` and others |
| Reviewer agents, hooks, config, theme, `localUrl`, registry | PASS (registry: 12 components, none with a test URL yet) |
| Node.js | WARN: 16.18.1 on the default path. Set `screenshotNode` to a Node 20+ binary |
| Playwright packages | WARN: not installed in the project |
| Chrome, DDEV | PASS |

Fixing the FAIL means running `./install.sh /home/kushal/Global.Upstream --force` in the project.
That changes the project's workflow folder, so it needs your approval. It has not been done.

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
| 1 | Project copy is stale (FAIL on scripts) | Approve `install.sh --force` on Global.Upstream |
| 2 | Figma build, compare and fix modes not run end to end | Run one component through each, with a Figma token |
| 3 | Default Node on the project is 16 | Set `screenshotNode` in the project config |

## 7. Limitations (not blockers)

- Interaction checks cover three components: timeline, carousel, accordion.
- LCP is measured locally, without throttling. It shows change, not real-user speed.
- Byte-exact screenshot comparison without Pillow shows rendering noise as change.
- Test pages live in the local database; CI cannot create them without a running site.
- Only one Drupal project has been tested.

## 8. Files changed in this round

Workflow repository, commit `0d4d702`:

- `install.sh`, `README.md`, `.claude/skills/frontend/SKILL.md`
- `.claude/skills/frontend/scripts/verify_install.py` (new), `run_summary.py` (new)
- `tests/test_workflow.py`
- `docs/FINAL-RELEASE-READINESS.md` (this report)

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
