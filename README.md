# Claude Frontend Workflow

One command, **`/frontend`**, for frontend work on a component in a Drupal project. It checks
the component for **coding standards**, **accessibility** and **performance**, takes
**screenshots** at three widths, tests **interactions**, creates a **test page** to look at
the component on, and writes a **documentation** page. It works with legacy themes and SDC themes.

It runs inside Claude Code. Every script it runs is a plain file you can read.

---

## Contents

1. [What you get](#1-what-you-get)
2. [Requirements](#2-requirements)
3. [Install](#3-install)
4. [Configure your project](#4-configure-your-project)
5. [Your first run](#5-your-first-run)
6. [Commands](#6-commands)
7. [Test pages](#7-test-pages)
8. [Reading the report](#8-reading-the-report)
9. [Accessibility and known issues](#9-accessibility-and-known-issues)
10. [Interactions, screenshots and performance](#10-interactions-screenshots-and-performance)
11. [Component documentation](#11-component-documentation)
12. [Troubleshooting](#12-troubleshooting)
13. [Limitations](#13-limitations)
14. [For maintainers](#14-for-maintainers)

---

## 1. What you get

| You ask for | You get |
|---|---|
| `/frontend <component>` | A standards, accessibility and performance review, in one report |
| `/frontend <component> --url <page>` | The same, plus screenshots and browser checks on that page |
| `/frontend build <figma-url>` | A new component built from a Figma design, with your approval at each step |
| `/frontend fix` | Safe fixes from the last report; you approve anything that changes the design |
| A test page for a component | `test_node.py`: a page that shows one component, created once and reused |
| Component documentation | A folder per component: screenshots, results and history |

The workflow never commits, pushes or deletes your work. You review the changes and commit them yourself.

---

## 2. Requirements

| You need | Why | Check |
|---|---|---|
| Claude Code | Runs `/frontend` | `claude --version` |
| Python 3.8 or newer | Runs the scripts | `python3 --version` |
| git | Finds the lines you changed | `git --version` |
| Node.js 20 or newer | Screenshots and browser checks | `node --version` |
| Google Chrome | The browser for the checks | `google-chrome --version` |
| DDEV (or another local site) | Test pages and browser checks | `ddev describe` |
| Figma access token (optional) | Only for Figma builds | see [Figma builds](#figma-builds) |

Nothing is installed globally. The scripts use only Python's standard library. The browser tools
(Playwright and axe-core) are installed into the workflow folder inside your project.

---

## 3. Install

### First install

```bash
git clone https://github.com/sankettale1/claude-frontend-workflow.git
cd claude-frontend-workflow

./install.sh /path/to/your/project                  # 1. copy the workflow into the project
./install.sh /path/to/your/project --verify         # 2. check the install
npm --prefix /path/to/your/project/.claude/skills/frontend/scripts install   # 3. browser tools (Node 20+)
```

Then open `.claude/frontend.config.json` in your project and check it (section 4).

To see what would be added without changing anything:

```bash
./install.sh /path/to/your/project --dry-run
```

### Update an existing install

```bash
./install.sh /path/to/your/project --force
./install.sh /path/to/your/project --verify
```

`--force` replaces the workflow's own files. It keeps everything that belongs to your project:

| Kept, never overwritten | Notes |
|---|---|
| `.claude/frontend.config.json` | Your settings |
| `.claude/frontend-registry.json` | Your component records and test URLs |
| `.claude/frontend-known-issues.json` | Your known issues |
| Review reports and component docs | Your history |
| `.claude/settings.json` | Hooks are added if missing; the original is kept as a backup |

Files the workflow no longer ships are **listed, not deleted**. Do not edit the workflow's own
files (under `.claude/skills/frontend/`) by hand, because `--force` replaces them. Put your
project settings in `frontend.config.json`.

### What the installer checks

- It stops before writing anything if `.claude/settings.json` is not valid JSON.
- It warns if git is missing, or if Node is older than 20.
- It detects your theme and writes `frontend.config.json` the first time.
- It never copies Python cache files into your project.

### Check an install

```bash
./install.sh /path/to/your/project --verify
```

Each line is `PASS`, `WARN`, `FAIL` or `SKIPPED`. Fix every `FAIL`. A `WARN` is optional, for
example no test page yet, or Node older than 20.

---

## 4. Configure your project

The installer fills in `.claude/frontend.config.json`. Check these values first:

| Setting | What it is | Example |
|---|---|---|
| `theme.path` | The theme you build in | `"web/themes/custom/mytheme"` |
| `localUrl` | Your local site address. **Required** for test pages and browser checks | `"https://mysite.ddev.site"` |
| `build` | How to build the theme | `{ "command": "npm run build", "cwd": "web/themes/custom/mytheme" }` |
| `screenshotNode` | Node 20+ binary for the browser checks | `"~/.nvm/versions/node/v22.9.0/bin/node"` |
| `screenshotChrome` | Chrome binary (optional) | `"/usr/bin/google-chrome"` |
| `reviewGate` | `block` or `warn` at the end of a session | `"block"` |

### Test pages (optional, recommended)

The workflow finds the content type that holds your paragraphs automatically. To pin it, add:

```json
"testNodes": {
  "contentType": "hq_complex_page",
  "paragraphField": "field_builder",
  "referenceNode": 672094,
  "titlePrefix": "[FE workflow test] ",
  "languages": ["ar"]
}
```

- `referenceNode` is a published page. Its access settings (for example, which domain can see
  it) are copied to the test pages.
- `languages` adds a translation to each test page.

### Known accessibility issues (optional)

Only needed if your site has accessibility problems you have accepted for now. Create
`.claude/frontend-known-issues.json`. Section 9 explains the format, and the repo includes an
example (`frontend-known-issues.example.json`).

---

## 5. Your first run

This example uses a component called `accordion`. Your site must be running.

```bash
ddev start                                                                   # start the site
python3 .claude/skills/frontend/scripts/test_node.py --component accordion   # create a test page
/frontend accordion                                                          # review, checks, docs
```

`/frontend accordion` finds the test page's URL in the registry automatically. To use another
page, add `--url <page>`.

Each run writes a folder, `<reportsDir>/accordion-<date>/`, containing:

- `report.md`: the findings, to read
- `checks.json`: browser results (accessibility, errors, load times)
- `interactions.json`: interaction results
- `summary.md`: one table with a status for every check

---

## 6. Commands

### `/frontend`

| Command | What it does |
|---|---|
| `/frontend <component>` | Reviews the component (standards, accessibility, performance). Runs the browser checks if it has a page URL |
| `/frontend <component> --url <page>` | The same, on that page |
| `/frontend <component> <figma-url> --url <page>` | Also compares the rendered page with the Figma design |
| `/frontend build <figma-url>` | Builds a new component from Figma, with your approval at each step |
| `/frontend fix` | Applies the safe fixes from the last report; asks before any design change |
| `/frontend review --changed` | Reviews only the lines you changed on this branch |
| `/frontend audit <url>` | Checks a live page |

The page URL is chosen in this order: the `--url` you pass, then the test page registered for the
component, then none. With no URL the browser checks are skipped, and the report says why.

### Test pages

```bash
python3 .claude/skills/frontend/scripts/test_node.py --component accordion      # create or reuse
python3 .claude/skills/frontend/scripts/test_node.py stats_highlight --dry-run  # show, change nothing
python3 .claude/skills/frontend/scripts/test_node.py --list                     # types you can use
python3 .claude/skills/frontend/scripts/test_node.py --all                      # one page per type
python3 .claude/skills/frontend/scripts/test_node.py full_width_banner --set <field>=<value>
```

- Running it again **reuses** the page. It never creates a duplicate.
- `--dry-run` shows what would happen and changes nothing.
- `--no-register` keeps the page's URL out of the registry.
- `--component NAME` works only when the component's name is also a paragraph type. Some
  components are a view mode of another paragraph. For those, give the paragraph type and the
  view mode, then point the component at the page:

```bash
python3 .claude/skills/frontend/scripts/test_node.py strategic_cards --set paragraph_view_mode=colour_illustration_card
python3 .claude/skills/frontend/scripts/component_registry.py test-url colour-illustration-cards --set <url> --nid <nid>
```

- The tool checks the paragraph type before it saves anything. If the type is not accepted by
  the page, it stops and lists the accepted types.

### Registry

```bash
python3 .claude/skills/frontend/scripts/component_registry.py list
python3 .claude/skills/frontend/scripts/component_registry.py test-url accordion
python3 .claude/skills/frontend/scripts/component_registry.py test-url accordion --set <url> --nid <id>
```

The registry (`.claude/frontend-registry.json`) keeps each component's Figma link, files and test
URL. Older registry entries without a test URL still work.

### Figma builds

1. Export your Figma token as `FIGMA_API_KEY` in the shell that starts Claude Code. Never put
   the token in a file in the project (`.mcp.json` included).
2. Check that `framelink-figma-mcp` is connected (type `/mcp`). If it is not, or it returns 403,
   the workflow fetches the design from the Figma API directly with the same token:
   ```bash
   python3 .claude/skills/frontend/scripts/figma_fetch.py "<figma-url>" --out <folder>
   ```
   This writes `node.json`, `summary.json` (colours, fonts, texts) and `figma-<width>.png`.
3. Run `/frontend build <figma-url>`. You approve the plan, the spec, the changes to existing
   files, and the build, one step at a time.

Visual QA measures the difference between Figma and the page with `visual_diff.py`. It compares a
screenshot of the component alone (taken when `--scope` is given) with the Figma PNG, puts
transparent Figma backgrounds on white, finds the alignment itself, and writes a side-by-side
image, a diff image and the share of changed pixels. A few percent is normal when the site font
differs from the design font.

---

## 7. Test pages

A test page shows one component on its own, so the browser checks have something to look at.
It is a published page titled `[FE workflow test] <type>`.

Requirements: DDEV running, and `localUrl` set in the config.

If the paragraph type has no content on the site, the script fills it with sample text, links and
values, so the component renders.

---

## 8. Reading the report

`summary.md` gives each check one of these statuses:

| Status | Meaning |
|---|---|
| **PASS** | The check passed |
| **FAIL** | The check found a problem |
| **WARN** | Worth a look; not a failure |
| **SKIPPED** | Not run. The reason is given |
| **NEW** | An accessibility problem that is not in your known-issues list |
| **KNOWN** | An accepted problem, listed with its note. It is still shown |
| **GREW** | A known problem that now affects more elements than accepted |

Each row also says what kind of problem it is:

| Type | Meaning | What to do |
|---|---|---|
| component defect | The component is wrong | Fix the component |
| workflow failure | A check did not produce its result | Report it to the workflow owner |
| environment | Could not run here (no page, no browser, site not started) | Fix the environment, then run again |
| known issue | An accepted problem for this project | Nothing now; it is tracked in the note |

A `FAIL` is never shown as `KNOWN`.

---

## 9. Accessibility and known issues

Every run checks the page with automated accessibility rules (axe-core) at each width.

Some problems belong to the whole site, not to one component. Record them in
`.claude/frontend-known-issues.json` so they stop blocking every component report:

```json
{
  "accessibility": [
    {
      "rule": "color-contrast",
      "note": "Text contrast below 4.5:1 from the theme palette. Owner: <name>. Ticket: <id>.",
      "maxNodes": 9,
      "recorded": "2026-12-24"
    }
  ]
}
```

- `rule` is the axe rule name. `note` is required and should say why, and who owns it.
- `maxNodes` (optional) is the most elements allowed to fail. More than that is reported as **GREW**.
- `components` (optional) limits the entry to the listed components.
- A known problem is still listed in every report. It is never hidden.
- A file that cannot be read stops the report. It is never ignored.

Check the file with `python3 .claude/skills/frontend/scripts/known_issues.py list`.

---

## 10. Interactions, screenshots and performance

**Interactions** are tested at 390, 768 and 1440 px:

| Component | What is tested |
|---|---|
| Timeline (date tabs) | Clicking a tab shows its panel; arrow keys move between tabs |
| Resource carousel | Next and previous move the slides, and back again |
| Accordion | Before any click, `aria-expanded` matches the open state; opening and closing both work |

A component the page does not have is not reported. One that is on the page but cannot be
tested (for example, a carousel with nothing to scroll) is **SKIPPED**, with the reason.

**Screenshots** are three final images per component: `mobile.png`, `tablet.png` and
`desktop.png`. Each run replaces the old ones. The first run sets the baseline. Later changes
are reported, and you decide whether to accept them:

```bash
python3 .claude/skills/frontend/scripts/regression.py accordion           # compare
python3 .claude/skills/frontend/scripts/regression.py accordion --accept  # accept as the new baseline
```

**Performance** is measured as Largest Contentful Paint (LCP). Each width is loaded three times.
The report shows every load and the average, so one slow load is visible.

---

## 11. Component documentation

Each component gets a folder, `<componentDocs>/<component>/`, containing:

- `README.md`: what the component is, its files, screenshots, regression status, review results and history
- `screenshots/`: the three final images

The README is generated. Do not edit it by hand. Change the registry or run the workflow again.

---

## 12. Troubleshooting

| Problem | What to do |
|---|---|
| `--verify` shows FAIL for scripts | Run `./install.sh <project> --force` |
| `--verify` shows FAIL for `theme.path` | Set it to your theme folder in `frontend.config.json` |
| `localUrl` is empty | Set it to your site address. For DDEV, run `ddev describe` |
| Test page: "DDEV (or drush) was not found" | Start the site with `ddev start` in the project |
| Browser checks: "need Node 20 or newer" | Set `screenshotNode` to a Node 20+ binary |
| Browser checks: "need their packages" | Run `npm --prefix .claude/skills/frontend/scripts install` |
| Browser checks: "Could not load" | The site is not running, or the URL is wrong |
| `frontend-registry.json` is not valid JSON | Fix or move the file. The tools refuse to overwrite it |
| `/frontend` skips the browser checks | No page URL. Pass `--url`, or run `test_node.py --component <name>` |
| Test page: "is not accepted by" | The paragraph type is not one the page accepts. Use the type and `--set paragraph_view_mode=<mode>` (see Test pages) |
| Test page: the title shows, but no component | The test paragraph is empty or of the wrong type. Run `test_node.py` again after the fix; check the page in a browser |
| The console shows 404 errors | Open `checks.json` and read `httpErrors`, which lists each URL |
| An interaction check fails | Try the control in a browser. `interactions.json` lists each step |
| LCP varies between loads | The first load is often a cold cache. Use the average |
| Hooks do not run | Open Claude Code in the project folder. Run `/hooks` to see them |
| Screenshots differ with no design change | Fonts or the browser changed. Use one Chrome version |

---

## 13. Limitations

- **Interaction checks cover three components**: timeline, carousel and accordion.
- **Test pages live in the local database.** CI cannot create them without a site (see `docs/CI-PREP.md`).
- **LCP is measured locally**, without network throttling. It shows change, not real-user speed.
- **Static reviewers** read the code. They miss problems that only appear in a browser; the browser checks catch those.
- **Without Pillow** (`python3 -m pip install Pillow`), screenshot regression is byte-exact, so small rendering noise shows as a change, and `visual_diff.py` is skipped.
- **Figma builds** need a `FIGMA_API_KEY` whose account can open the file. The Figma server is optional: `figma_fetch.py` is the fallback.
- **Twig syntax check** needs a Drush lint command: `twig:lint`, or `twig-tweak:validate` from the Twig Tweak module. Without one it is reported as skipped.
- **Validation** was run step by step in a test copy of a real project. See `docs/FINAL-RELEASE-READINESS.md` for exactly what was run.

---

## 14. For maintainers

Run the workflow's tests from this repository:

```bash
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
```

- Browser tests need Node 20+, the packages installed in `.claude/skills/frontend/scripts`, and Chrome at `/usr/bin/google-chrome` (or the path set in `screenshotChrome`).
- Three live Drupal tests are skipped unless you give them a project and a page:
  `FE_LIVE_PROJECT=<project> FE_LIVE_PAGE=<url>`. Tests that need Pillow, Node 20+ or Chrome are
  skipped, with the reason, when those are missing.

Documents:

| File | What it is |
|---|---|
| `docs/DEVELOPERS.md` | Developer guide: how the workflow works, script reference, config keys, tests, release checklist |
| `docs/FINAL-RELEASE-READINESS.md` | The release report: what was tested, and what was not |
| `docs/FINAL-WORKFLOW-VALIDATION.md` | The validation run on a real component |
| `docs/CI-PREP.md` | Plan for continuous integration (not set up) |
| `docs/PROJECT-KNOWN-ISSUES-PROPOSAL.md` | A proposal for one project's known issues (not applied) |

**Uninstall:** delete `.claude/skills/frontend/`, the four `.claude/agents/fe-*.md` files and the
`.claude/hooks/*.py` files from your project. Then remove the workflow's hook entries from
`.claude/settings.json`, or restore `settings.json.bak`.
