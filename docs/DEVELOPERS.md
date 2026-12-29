# Developer guide

**Written for:** developers who maintain or extend this workflow. For using it on a project,
read the [README](../README.md).

## 1. What this repository is

A set of files that `install.sh` copies into a Drupal project. Nothing here runs inside the
project directly. The installed copy lives in the project under `.claude/`.

| Path | What it is |
|---|---|
| `install.sh` | Installer: first install, `--force` update, `--dry-run`, `--verify` |
| `.claude/skills/frontend/SKILL.md` | The `/frontend` command: the steps Claude follows |
| `.claude/skills/frontend/scripts/` | Python (standard library only) and Node (Playwright, axe) tools |
| `.claude/agents/fe-*.md` | Four reviewer sub-agents: accessibility, performance, standards, visual QA |
| `.claude/hooks/*.py` | Session start, command and path guards, edit scan, stop gate, notify |
| `tests/test_workflow.py` | The test suite |
| `docs/` | Release, validation and CI notes |
| `frontend-known-issues.example.json` | Example of the known-issues file |

## 2. How a `/frontend <component>` run flows

1. **Resolve.** `component_registry.py` finds the component's record. `component_files.py`
   lists its templates, libraries, styles and scripts.
2. **Reviews (static).** `fe_scan.py` plus three reviewers (accessibility, performance,
   standards) run in parallel and write JSON. Their findings are merged into `report.json`.
3. **Test page.** `test_node.py` creates or reuses a published node that renders the component
   (section 5).
4. **Browser checks.** `playwright_check.mjs` takes screenshots at 390, 768 and 1440 px, runs
   axe, collects console and HTTP errors, and measures LCP (three loads per width). Each axe
   violation keeps its failing elements (`targets`). With `--scope <component root selector>`
   each violation also gets `scopeNodes` (failures inside the component), each width gets
   `scopeFound` and `componentBox`, and the report folder gets `component-<width>.png`.
   `interactions.mjs` tests tabs, carousels and accordions at the same widths.
   Results go to `checks.json` and `interactions.json`.
5. **Known issues.** `known_issues.py` marks each accessibility problem as new, known or grew.
6. **Summary.** `run_summary.py` writes `summary.md`: one status and one category per check.
   A FAIL is never shown as KNOWN. With a scope, only failures inside the component FAIL;
   failures elsewhere on the page are WARN ("outside component"), and a component missing from
   the page is a FAIL.

Figma steps use the Framelink MCP when it works, and `figma_fetch.py` (Figma REST API,
`FIGMA_API_KEY`) when it is not connected or returns 403. Visual QA measures each pair with
`visual_diff.py`. Reviews run `twig_lint.py` on changed templates.
7. **Documentation.** `component_doc.py` writes the component README and screenshots.
   `regression.py` compares screenshots with the accepted baseline.

**Build mode** (`/frontend build <figma-url>`) is the same run with the creation steps in front,
all in one command with one approval (`references/figma-build.md`):
`figma_fetch.py` (node, summary, PNG, `--export` assets) → analysis and token map →
`backend.py --inspect` (read the existing fields) → plan files `SPEC.md` (field mapping, backend
dependencies) and `content.json` → **the approval** → only with `--with-backend`: `backend.json`,
`backend.py --allow-create` (types, fields, displays, host field, permissions, config export) →
`test_node.py <type> --content content.json` (page with the Figma text and icons) → code, build,
cache clear → visual QA (`visual_diff.py`, up to 2 fix rounds) with the three reviewers in
parallel → auto-fixes → steps 4 to 7 above.

Reports go to `<reportsDir>/<component>-<date>/`. Component docs go to `<componentDocs>/<component>/`.

## 3. Script reference

| Script | Role | Main inputs | Output |
|---|---|---|---|
| `fe_common.py` | Project root and config loading | `.claude/frontend.config.json` | Python values |
| `detect_project.py` | Detects docroot, theme, build, stack | Project tree | Config (`--write` to save) |
| `component_files.py` | Finds files for a component | Name or path | Files (`--json`) |
| `component_registry.py` | Component records, Figma links, test URLs | `frontend-registry.json` | Updated registry (atomic save) |
| `test_node.py` | Creates or reuses test pages (calls drush) | Type, `--set`, `--content`, `--report-dir`, config | JSON or table; `test-page.json` (created/reused, nid, URL, content source) with `--report-dir`; registry `testType`, `testSet`, `testAction`, `testContent` |
| `backend.py` | Reads existing types and fields (`--inspect`); with backend mode `create`, creates missing ones from a spec and exports only the touched config | `--inspect [types]`, or spec JSON with `--dry-run`, `--allow-create`, `--no-export`, `--export-dir` | Field listing or plan lines; exit 1 conflict or unknown type, 2 bad spec, 3 backend changes off |
| `backend.php` | Does the Drupal work for `backend.py` | `$cfg` (base64 JSON) | JSON on stdout |
| `test_node.php` | Creates or reconciles the test node | `$cfg` (base64 JSON) | JSON on stdout |
| `paragraph_fill.php` | Fills empty fields on a test paragraph | `$fillcfg` (base64 JSON) | Text lines |
| `playwright_check.mjs` | Screenshots, axe (with failing elements), errors, LCP | URL, component dir, `--report-dir`, `--scope` | `checks.json`, PNGs, `component-<width>.png` |
| `figma_fetch.py` | Figma node and PNG from the REST API (MCP fallback) | Figma URL, `FIGMA_API_KEY`, `--out`, `--export id=name,...`, `--format` | `node.json`, `summary.json` (colours, fonts, texts, `layout`, `images`), `figma-<width>.png`, `assets/<name>.svg`; exit 2 no token or bad `--export`, 1 API error |
| `visual_diff.py` | Measured Figma vs render comparison (needs Pillow) | Reference PNG, render PNG, `--region` | `visual-diff.json` (`changedPercent`, `matchPercent`), `diff.png`, `side-by-side.png`; exit 3 without Pillow |
| `twig_lint.py` | Twig syntax check with the site's Drush command | Template paths | PASS/FAIL/SKIPPED; exit 0, 1, 2 bad path, 3 no command |
| `interactions.mjs` | Interaction checks at each width | URL, `--widths`, `--report-dir` | `interactions.json` |
| `page_prep.mjs` | Closes popups before checks (shared by both browser scripts) | `pagePrep` config, `--click`, `--hide` | `pagePrep` and `overlays` per width in `checks.json` |
| `known_issues.py` | Loads and classifies known accessibility issues | Known-issues file, axe JSON | Status per issue |
| `regression.py` | Screenshot comparison with baseline | Component docs folder | `regression.json` |
| `component_doc.py` | Writes the component README | Reports, registry | `README.md` |
| `run_summary.py` | Writes `summary.md` | Report folder | Markdown |
| `verify_install.py` | Read-only install check | Project path | PASS/WARN/FAIL/SKIPPED |
| `fe_scan.py` | Static checks on files or changed lines | File paths, `--base` | Findings |
| `changed_files.py` | Files changed on the branch | Git base | File list |

Scripts that call the browser or Drupal must print one clear line when they cannot run, and exit
non-zero. They must not write partial results.

## 4. Configuration

`install.sh` writes `.claude/frontend.config.json` the first time, from detection. It never
overwrites it afterwards. These keys are read by the tools:

| Key | Used by | Notes |
|---|---|---|
| `stack` | SKILL, installer | `drupal-legacy`, `drupal-sdc` or another stack |
| `docroot` | Detection, paths | `web`, `docroot`, `html`, `public` or `.` |
| `theme.path` | Everything that reads the theme | Relative to the project root |
| `theme.name` | Reports | Theme machine name |
| `otherThemes` | Review scope | Other custom themes |
| `localUrl` | Browser checks, test pages | Site address, from `ddev describe` (keeps a custom router port). Empty means those checks cannot run |
| `build` | Build mode | `{ "command", "cwd", "node" }` |
| `compiled` | Build detection | Source and output pairs for Sass and JS |
| `rtl` | Build and review | Whether RTL twins exist |
| `screenshotNode` | Browser checks, `--verify` | Node 20+ binary (newest nvm Node 20+ on install). Node 16 fails |
| `screenshotChrome` | Browser checks | Optional path to Chrome |
| `backend` | `backend.py` | `mode`: `"existing"` (default when missing) refuses every write with exit 3, so only `--inspect` and `--dry-run` work; `"create"` allows writes (or `--allow-create` per run, which the skill passes only for `--with-backend`). `configDir`: config folder for exports, relative to the project. Without it: the site's sync folder when git tracks it, else the one git-tracked folder whose `system.site.yml` uuid matches the site, else no export (it warns) |
| `testNodes` | `test_node.py` | `contentType`, `paragraphField`, `layoutContentType`, `referenceNode`, `titlePrefix`, `languages` |
| `reportsDir` | Reports | Where review folders go |
| `componentDocs` | Component docs | Defaults to `<theme>/docs/components` |
| `reviewRoots` | Review scope | Directories the reviewers may read |
| `protectedPaths`, `askPaths` | Guard hooks | Paths that are blocked or need approval |
| `reviewGate` | Stop hook | `block` or `warn` |
| `baseBranch` | `changed_files.py`, `fe_scan.py --base auto` | Branch the work starts from. Without it, the closest of the upstream, `main`, `master`, `develop` (fewest commits to `HEAD`) |
| `cacheClear` | After changes | Command to clear Drupal cache |
| `pagePrep` | `playwright_check.mjs`, `interactions.mjs` | `{ "click": [selectors], "hide": [selectors] }`. Clicks each `click` selector when it appears (waits up to 4 s), hides `hide` selectors with `display: none`, and accepts common cookie banners (OneTrust, Cookiebot, EU Cookie Compliance, CookieYes, TrustArc). Runs after the LCP measurement, so LCP is not affected. A fixed element still covering 40% or more of the screen is recorded as `overlays` and shown as WARN (environment) in `summary.md` |

Rules:
- Never overwrite a user's value. Add a new key with a default instead.
- A missing key must fall back to a safe default or produce a clear SKIPPED message.

## 5. Test pages

A test page is a published node titled `<titlePrefix><label>`, holding one paragraph or one
inline block. The label is the type plus any `--set` values.

**Kinds.** `test_node.php` decides from the type name (or `--kind`):
- **paragraph**: a node type with a paragraph field that accepts the type (the field accepting
  the most types wins, or `testNodes.contentType`/`paragraphField`). The newest paragraph of the
  type is duplicated (Paragraphs duplicates nested paragraphs).
- **block**: a custom block type, placed on a node type whose default display allows Layout
  Builder overrides (`testNodes.layoutContentType`, else a generic page type by name, else the
  type with the most custom layouts). The newest block of the type is duplicated, its nested
  paragraphs are duplicated explicitly (Drupal before 10.2 does not), and it is placed as an
  inline block in a one-column section. The node is saved before the layout is added, as in the
  Layout Builder UI, so `inline_block_usage` links the block to the node.

URLs come from Drupal (`toUrl()`), so language prefixes and aliases are right for each site.

**Type resolution.** `test_node.py` takes paragraph or block types, not component names.
`--component NAME` is a shortcut that turns the name into a type. It works only when the
component name is also a paragraph type. A component that is a view mode of another paragraph
must use that paragraph type plus `--set paragraph_view_mode=<mode>`.

Example: `colour-illustration-cards` is a view mode of `strategic_cards`:

```bash
python3 .claude/skills/frontend/scripts/test_node.py strategic_cards --set paragraph_view_mode=colour_illustration_card
python3 .claude/skills/frontend/scripts/component_registry.py test-url colour-illustration-cards \
  --set https://<site>/en/node/<nid> --nid <nid>
```

**Validation.** Before anything is saved, `test_node.php` checks that the type is a paragraph
type some paragraph field accepts, or a block type with a Layout Builder page type to place it
on. If not, it fails and lists both. This check runs in `--dry-run` too. Errors are returned as
JSON from a `try`/`catch` around the script, so Drush log noise never hides them.

**Reuse.** A run looks for an existing node with the exact title and reuses it. It never
creates a second node with the same title.

**Recording.** `test_node.php` returns `created` (true only when the node was new). With
`--report-dir`, `test_node.py` writes `test-page.json` into the run's report folder;
`run_summary.py` turns it into the first "test page" row (created or reused, node id, type,
content source, URL), and `component_doc.py` shows the same from the registry. Component mode
re-runs `test_node.py` with the registered `testType`/`testSet` every time, so a reused page is
recorded too. A page given with `--url` shows as "page given for this run".

**Content (`--content`).** With a content file the paragraph or block is built from the given
values instead of copied, so a brand-new type renders fully and the page matches the Figma text
for the measured comparison. On an existing test node the paragraph or block is replaced; the node
is reused. Text gets the first available of `basic_html`, `full_html`, `restricted_html`. Image
values (`{"file", "alt"}`, path relative to the project) are copied to `public://fe-workflow/`
and wrapped in a media item when the field references media. Nested paragraphs are created
unsaved and saved with the host, so their parent fields are set. File paths are resolved inside
the PHP process through `rootFromDrupal` (the project relative to the Drupal root), which works
in DDEV and on a plain host.

**Backend (`backend.py`).** Read-only by default: `--inspect` lists types, fields (type,
required, cardinality, targets, allowed values), view modes, the node fields a paragraph is
allowed in, and the content count. The mode check runs before the spec is even read, so a
project in `existing` mode can never be written by accident. In `create` mode: two phases in one drush call: plan everything, then write only if
there is no conflict and it is not a dry run. Existing types and fields are always reused; an
existing storage with another type (or another reference target) is a conflict. A list field
that exists without some of the spec's values is a warning, never changed. The top paragraph is
added to the host field (`spec.host`, else `testNodes`, else the node paragraph field that already
accepts the most types); a host using `negate` gets the type removed from its exclude list. View
permissions are granted only when `paragraphs_type_permissions` is on. The export reads from
`config.storage.export` (so config_split and config_ignore still apply) and writes only the
touched names with `FileStorage`; it never deletes files. The export folder rule is in section 4
(`backend`).

**Fill.** When a page is newly created, `paragraph_fill.php` fills empty fields with sample
content. It finds the node by the exact title and uses the configured host field. It never
changes a field that already has a value.

**Registry side effect.** `test_node.py` registers the URL under a name made from the label.
A view-mode label therefore creates a new registry entry. Pass `--no-register` and set the URL
on the real component with `component_registry.py test-url` when that is not wanted.

**Never delete** a `[FE workflow test]` node. Unpublish or leave it, and tell the project owner.

## 6. Supported project layouts

Detection (`detect_project.py`) accepts:
- a docroot named `web`, `docroot`, `html`, `public` or `.` (the project root). It is found from
  `core/lib/Drupal.php`, or from `core/core.services.yml`, `themes/custom` or `modules/custom` when
  core is not installed yet.
- a theme in `<docroot>/themes/custom/<name>`, or in `themes/custom/<name>` at the project root.
- `needsTheme: true` in the config when no theme is found. Nothing is guessed.

`tests/test_workflow.py::LayoutTests` checks each docroot name. Add a case there when you
support a new layout.

Not yet covered by tests: themes under `themes/contrib`, themes nested deeper than one folder,
projects where the theme has no `package.json`, and Drupal 7. Check these with a real project
before claiming support.

## 7. Tests

```bash
cd <this repository>
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
```

- Standard library only. Browser tests need Node 20+ with the Playwright packages installed, and
  Chrome at `/usr/bin/google-chrome` (or the path in `FE_CHROME` if your test uses it).
- Live Drupal tests run only with `FE_LIVE_PROJECT=<project>` and `FE_LIVE_PAGE=<url>`. They
  use a real site and create one test node if needed. Without these variables they are skipped.
- Pillow is optional. Tests that need it are skipped when it is missing. The no-Pillow paths are
  tested by blocking the import, so they run on every machine.
- `figma_fetch.py` is tested against a local fake API (`FIGMA_API_BASE`), and `twig_lint.py`
  against a fake `drush` on `PATH`; neither needs network or a site.
- Do not weaken a test to make it pass. If a behaviour changes on purpose, update the test and say
  why in the commit message.

Each new behaviour needs a test. Each bug fix needs a test that fails without the fix.

## 8. Changing the workflow

1. Edit the file in this repository.
2. Run the test suite. Run `python3 -m py_compile` on changed Python files and `node --check` on
   changed `.mjs` files. Run `php -l` on changed PHP files.
3. Test on a copy of a real project: `./install.sh <copy>` for a first install, then
   `./install.sh <copy> --force` for an update, then `./install.sh <copy> --verify`.
4. If you add a script, add it to `REQUIRED_SCRIPTS` in `verify_install.py`. If you add a
   reviewer or hook, add it to the matching list too.
5. Update the README (users) or this guide (developers) when behaviour changes.
6. Commit with a clear message and push only when the owner asks.

Code style for scripts:
- Python 3.8 compatible, standard library only.
- Keep scripts runnable on their own, with `--help`.
- Write explanations in the docs or the commit message, not as comments in code.

## 9. Installer behaviour

- `--dry-run` prints what would change and writes nothing.
- A first install copies the skill, agents and hooks, and writes the config from detection.
- `--force` replaces the workflow's own files. It never overwrites `frontend.config.json`,
  `frontend-registry.json`, known-issues files, reports or component docs. Files that the
  workflow no longer ships are listed, not deleted.
- `.claude/settings.json` gets the hook entries it lacks. The original is kept as
  `settings.json.bak` (or `settings.json.bak-<timestamp>` if that exists).
- An invalid `settings.json` stops the install before anything is written.
- `--verify` checks the installed project and never changes it.

## 10. Release checklist

- [ ] Test suite passes, with live tests run against a real project (note the counts).
- [ ] `install.sh` tested on a fresh copy, on an existing install (`--force`), and with `--verify`.
- [ ] Layout tests pass for every docroot name the project lists.
- [ ] Browser checks run on a real test page with Node 20+ (note the Node and Chrome versions).
- [ ] Figma Build, Compare and Fix each run on at least one component, or the gap is stated.
- [ ] README and this guide match the behaviour.
- [ ] Release report updated in `docs/FINAL-RELEASE-READINESS.md`.
- [ ] Commit and push, with the approval of the owner.

## 11. Known limitations

- `--component` works only when the component name is also a paragraph or block type. Use the explicit
  form for view modes (section 5).
- Figma Build, Compare and Fix need a token that can read the file. A 403 from the API means the
  token is invalid or its account cannot see the file. A 403 from the MCP alone usually means an
  old key in `.mcp.json`; `figma_fetch.py` then works with `FIGMA_API_KEY`.
- The Twig syntax check depends on the site having `twig:lint` or Twig Tweak.
- LCP is measured without throttling, so it shows change, not real-user speed.
- Detection asks the running DDEV site for its default theme. With DDEV stopped it falls back to
  the theme with the most templates, which can be wrong in a multisite codebase: check
  `theme.path` after install.
- Test pages pick a host type automatically (section 5). If it is not a neutral page type on
  your site, set `testNodes.contentType` (paragraphs) or `testNodes.layoutContentType` (blocks).
- Theme detection: with DDEV running, the theme is the default theme when it (or its base
  theme) renders the home page, else the theme the home page loads assets from (Domain sites
  can serve a theme other than the default). Review scope is the enabled custom themes and
  modules. With DDEV stopped, detection falls back to file scoring and all custom folders.
- Run end to end on Global.Upstream (Drupal 10, paragraphs, legacy theme, Domain, Arabic) and on
  nicotinell-uk (Drupal 9 Acquia multisite with 50 themes, Layout Builder blocks, a child theme,
  a custom DDEV port, no Domain, no language prefix).
