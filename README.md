# Claude Frontend Workflow

One Claude Code command, **`/frontend`**, for all frontend work on a component, in **any Drupal 9/10/11 project**:

| Drupal setup | Supported |
|---|---|
| **SDC** themes (`components/<name>/<name>.component.yml`, PostCSS/Tailwind/Sass, webpack/vite) | ✅ |
| **Legacy** themes (templates + Sass + gulp + `libraries.yml`, optional rtlcss `-rtl.css` twins) | ✅ |
| **Mixed** (a legacy theme that has started adding SDC) | ✅ per component |
| Docroot at `./`, `web/`, `docroot/` or `html/`; several custom themes; components in custom modules | ✅ |
| Non-Drupal: Next/React, Vue/Nuxt, plain HTML | ✅ (basic) |

What it does:

- **Build** a component from a Figma design, in your project's own structure (an SDC folder + adapter template, or legacy template + Sass + JS + library)
- **Review** it for **accessibility**, **performance** and **coding standards** with three AI reviewers that run **in parallel**
- **Fix** what they find, safely

It combines the three Claude Code building blocks:

| Building block | What it does here |
|---|---|
| **Skill** (`/frontend`) | The playbook: finds the component's files, decides build vs. review, launches the reviewers, merges their results into one report, and applies fixes |
| **Sub-agents** (4) | Specialist reviewers that run side by side: accessibility, performance, coding standards and visual QA against Figma |
| **Hooks** (6) | Automatic guard-rails that run whatever Claude decides: block edits to core/contrib/compiled files, block dangerous commands, scan every edit, check quality before Claude finishes, and send desktop notifications |

```
/frontend strategic-cards [figma-url] [--url page]
        │
        ├─ 1. find all the component's files (templates, partials, SCSS, JS, library entries, preprocess)
        ├─ 2. Figma? build or compare (only when a Figma link is given)
        ├─ 3. ONE parallel batch:  fe-a11y-reviewer │ fe-perf-reviewer │ fe-standards-reviewer │ (fe-visual-qa)
        ├─ 4. merge → report (.md + .json) in <reportsDir>/<component>-<date>/
        └─ 5. "Fix the N auto-fixable findings?" → /frontend fix

Hooks, always on:  SessionStart (project rules) · PreToolUse (guards) · PostToolUse (scan each edit)
                   Stop (quality gate) · Notification (desktop popup)
```

---

## Contents

1. [Requirements](#1-requirements)
2. [Install](#2-install)
3. [Configure for your project](#3-configure-for-your-project)
4. [Connect Figma (optional)](#4-connect-figma-optional)
5. [Check that it works](#5-check-that-it-works)
6. [Usage](#6-usage)
7. [What the hooks do](#7-what-the-hooks-do)
8. [The reviewers (sub-agents)](#8-the-reviewers-sub-agents)
9. [Reports and fixing](#9-reports-and-fixing)
10. [Customising](#10-customising)
11. [Troubleshooting](#11-troubleshooting)
12. [Uninstall](#12-uninstall)
13. [File reference](#13-file-reference)
14. [Tests, licence and contributing](#14-tests-licence-and-contributing)

---

## 1. Requirements

| Need | Why | Check |
|---|---|---|
| **Claude Code** (CLI, VS Code or JetBrains extension), a recent 2.x | Skills, sub-agents and hooks | `claude --version` |
| **Python 3.8+** | The hooks and scripts (standard library only, nothing to `pip install`) | `python3 --version` |
| **git** | Finding changed lines and files | `git --version` |
| A project that is a **git repository** | "Only new issues" scanning compares with git | `git status` |
| *Optional:* **Node 20+** and **Google Chrome** | Screenshots and runtime checks (Playwright) | `node --version`, `google-chrome --version` |
| *Optional:* **Figma personal access token** | Building from or comparing with Figma | see [step 4](#4-connect-figma-optional) |
| *Optional:* **DDEV** (or any local URL) | Visual QA and Lighthouse on a running page | `ddev describe` |
| *Optional:* `notify-send` (Linux) | Desktop notifications | `which notify-send` |

---

## 2. Install

**Step 2.1: clone this repo** (anywhere, e.g. your home folder):

```bash
git clone https://github.com/sankettale1/claude-frontend-workflow.git
cd claude-frontend-workflow
```

**Step 2.2: install it into your project:**

```bash
./install.sh /path/to/your/project
```

This copies the files into `your-project/.claude/`:

```
.claude/
├── skills/frontend/          the /frontend skill (+ scripts and checklists)
├── agents/fe-*.md            the 4 reviewer sub-agents
├── hooks/*.py                the 6 hooks
├── settings.json             registers the hooks (merged if you already have one)
├── frontend.config.json      YOUR project settings, AUTO-DETECTED, which you check in step 3
└── state/                    runtime data (git-ignored)
```

- The installer **auto-detects your project**: the docroot, custom themes, SDC vs legacy, the build command, which files are compiled from which sources, RTL and the DDEV URL. It writes `.claude/frontend.config.json` and prints a summary:
  ```
    detected       .claude/frontend.config.json
                   stack: drupal-sdc   new components: sdc   docroot: docroot
                   theme: mytheme (docroot/themes/custom/mytheme)
                   build: npm run build (in docroot/themes/custom/mytheme)   compiled pairs: 2   url: https://myproject.ddev.site
  ```
- Existing files are **never overwritten**. Use `./install.sh /path --force` to update to a newer version (your `frontend.config.json` is still kept).
- To see what would happen without writing anything, run `./install.sh /path --dry-run`. It prints the detected stack, theme and build settings, and warns if no custom theme was found (it then asks you to name the theme folder instead of guessing).
- Screenshots and runtime checks use Playwright. After installing, run `npm --prefix <project>/.claude/skills/frontend/scripts install` (Node 20+).
- If `.claude/settings.json` already exists, the hooks are **merged** into it, and a backup is saved as `settings.json.bak`.

**Manual install (instead of the script):** copy the `.claude/` folder of this repo into your project, then run `python3 .claude/skills/frontend/scripts/detect_project.py --write` from the project root (or copy `frontend.config.example.json` to `frontend.config.json` and edit it). If you already have a `.claude/settings.json`, copy the `"hooks"` block into it by hand.

---

## 3. Configure for your project

The installer already filled in **`your-project/.claude/frontend.config.json`**. Open it and **check** the values, especially `theme` (the theme you build in) and `newComponents`. To re-detect at any time:

```bash
python3 .claude/skills/frontend/scripts/detect_project.py            # print only (review it)
python3 .claude/skills/frontend/scripts/detect_project.py --write --force   # overwrite the config
```

Every field:

| Field | Meaning | Example |
|---|---|---|
| `stack` | The theme's main style: `drupal-sdc` (components/), `drupal-legacy` (templates + Sass + libraries), or `next`, `react`, `vue`, `static` | `"drupal-sdc"` |
| `newComponents` | Structure for **new** components: `sdc` or `legacy`. Existing components always keep their own structure, so mixed themes work | `"sdc"` |
| `docroot` | Drupal docroot (`.`, `web`, `docroot`, `html`) | `"web"` |
| `theme.name` | Theme machine name (the name of `<name>.info.yml`) | `"mytheme"` |
| `theme.path` | Theme folder, relative to the project root | `"web/themes/custom/mytheme"` |
| `otherThemes` | Other custom themes (searched for components too) | `["web/themes/custom/admin_x"]` |
| `rtl` | The theme builds RTL CSS (rtlcss/postcss-rtlcss) | `true` |
| `theme.profile` | *Optional* theme-profile JSON (from a theme discovery skill). If it exists, Claude reads facts from it instead of re-scanning the theme. | `".claude/theme-discovery/theme-profile.json"` |
| `localUrl` | Your local site | `"https://myproject.ddev.site"` |
| `build.command` / `build.cwd` | How to compile SCSS/JS, and from which folder | `"npm run build"`, `"themes/custom/mytheme"` |
| `build.node` | Node `bin` folder for the build (the old gulp setup often needs Node 16) | `"~/.nvm/versions/node/v16.18.1/bin"` |
| `screenshotNode` | Node 20+ binary used for Playwright screenshots and checks | `"~/.nvm/versions/node/v22.9.0/bin/node"` |
| `cacheClear` | Cache-clear command | `"ddev drush cr"` |
| `protectedPaths` | Folders Claude may **never edit** | `core/`, `vendor/`, `modules/contrib/` … |
| `askPaths` | Files Claude must **ask before editing** | `settings.php`, `package.json` … |
| `compiled` | Source → compiled-output pairs. Editing a compiled file is blocked when its source exists, and the stop gate flags out-of-date output. Works for separate folders (legacy `dev/scss/` → `css/`) and side-by-side SDC files (`card.pcss` → `card.css`, `card.behavior.js` → `card.js`). `rtlSuffix` covers rtlcss twins like `x-rtl.css`. | see below |
| `reviewRoots` | Folders that count as "your frontend code" for `review --changed` | `["themes/custom/mytheme/", "modules/custom/"]` |
| `reviewGate` | `"block"`: Claude must fix new errors before finishing (once per problem set). `"warn"`: only show a summary. | `"block"` |
| `reportsDir` | Where review reports are written (one folder per component and date, see section 9) | `"themes/custom/mytheme/docs/frontend-reviews"` |
| `componentDocs` | Where each component's folder (README + `screenshots/` with the three final images) is written. Optional; defaults to `<theme>/docs/components`. | `"themes/custom/mytheme/docs/components"` |
| `screenshotWidths` | Widths for page captures, in px. Optional. | `[390, 768, 1440]` |
| `screenshotChrome` | Chrome/Chromium binary for captures. Optional. | `"/usr/bin/google-chrome"` |
| `testNodes` | Settings for test nodes (see [Test nodes](#test-nodes)). Optional: the host type is detected if omitted. | `{ "contentType": "hq_complex_page", "paragraphField": "field_builder", "referenceNode": 672094, "languages": ["ar"] }` |

Examples of `compiled`:

```jsonc
// Legacy theme: separate source and output folders
{ "source": "themes/custom/mytheme/dev/scss/", "sourceExt": ".scss", "output": "themes/custom/mytheme/css/", "outputExt": ".css", "rtlSuffix": "-rtl" }
// SDC theme: compiled file next to its source inside components/
{ "source": "web/themes/custom/mytheme/components/", "sourceExt": ".pcss", "output": "web/themes/custom/mytheme/components/", "outputExt": ".css" }
{ "source": "web/themes/custom/mytheme/components/", "sourceExt": ".behavior.js", "output": "web/themes/custom/mytheme/components/", "outputExt": ".js" }
```

> Using a **non-Drupal** project? Set `stack` (e.g. `"next"`), point `theme.path` at your source folder (e.g. `"src"`), leave `compiled` empty (`[]`) unless you commit build output, and adjust `protectedPaths`.

---

## 4. Connect Figma (optional)

Only needed for `build` and for visual comparison. This uses the [Framelink Figma MCP](https://github.com/GLips/Figma-Context-MCP) server.

**Step 4.1:** create a Figma personal access token: Figma → *Settings* → *Security* → *Personal access tokens* (read access to file content is enough).

**Step 4.2:** put the token in an **environment variable**, not in a file. Add it to `~/.bashrc` or `~/.zshrc`:

```bash
export FIGMA_API_KEY="figd_xxxxxxxxxxxxxxxx"
```

**Step 4.3:** create `your-project/.mcp.json`:

```json
{
  "mcpServers": {
    "framelink-figma-mcp": {
      "command": "npx",
      "args": ["-y", "figma-developer-mcp", "--stdio"],
      "env": { "FIGMA_API_KEY": "${FIGMA_API_KEY}" }
    }
  }
}
```

> ⚠️ **Never commit a real token.** Keep `.mcp.json` in `.gitignore` if anyone ever pastes a key into it directly.

**Step 4.4:** restart Claude Code, run `/mcp`, and check that `framelink-figma-mcp` is **connected**.

---

## 5. Check that it works

Open Claude Code **in your project folder** (hooks use the project's `.claude/settings.json`), then:

| Check | How | Expected |
|---|---|---|
| Hooks loaded | type `/hooks` | SessionStart, PreToolUse (2), PostToolUse, Stop and Notification entries pointing at `.claude/hooks/*.py` |
| Agents loaded | type `/agents` | `fe-a11y-reviewer`, `fe-perf-reviewer`, `fe-standards-reviewer`, `fe-visual-qa` |
| Skill loaded | type `/frontend` (press Tab) | the skill is suggested |
| Guard works | ask: *"add a comment to `<theme>/css/<some compiled file>.css`"* | Blocked: *"is compiled output. Edit … .scss instead"* |
| Scan works | ask: *"create a test twig with `<img src="x.png">`"* | Claude is told about the missing `alt` and fixes it (delete the test file afterwards) |

Test the scripts directly, without Claude:

```bash
python3 .claude/skills/frontend/scripts/component_files.py "my component"   # which files belong to it
python3 .claude/skills/frontend/scripts/fe_scan.py --all-lines path/to/file.html.twig
python3 .claude/skills/frontend/scripts/changed_files.py                   # frontend files changed on your branch
```

---

## Test nodes

A test node is a published page that renders one paragraph type, so Playwright can screenshot and check a component that is not on any real page yet.

```bash
python3 .claude/skills/frontend/scripts/test_node.py --list                          # types the host accepts
python3 .claude/skills/frontend/scripts/test_node.py --component stats-highlight     # one node (dashes are fine)
python3 .claude/skills/frontend/scripts/test_node.py full_width_banner --set paragraph_view_mode=gradient_text_only --languages ar
python3 .claude/skills/frontend/scripts/test_node.py stats_highlight --dry-run       # show what would happen, change nothing
python3 .claude/skills/frontend/scripts/test_node.py --all --languages ar            # one per type
```

- **Needs DDEV running** (`ddev start`). The script calls `ddev drush php:eval`; if the site is down it says so.
- **Idempotent.** A node is found by its title (`[FE workflow test] <type> [<variant>]`). An existing node is reused, never duplicated. Each run also republishes the node, fixes its domain access and creates any missing translations.
- **`--dry-run`** prints, for each type, whether it would create or reuse a node. It writes nothing: no paragraph, no node, no translation, no registry entry.
- **Empty paragraph types** are filled with sample text, links and first list values (`paragraph_fill.php`), so the component renders.
- **Domain access** is copied from `testNodes.referenceNode` if set. Otherwise it comes from the published node of the same type that has the most domains. Without public domain access the page is 403 for anonymous visitors, and the script prints a warning.
- **Registered automatically.** The English URL is written to `.claude/frontend-registry.json` as the component's test URL, so `/frontend <component>` finds it without `--url`. Use `--no-register` to skip this.
- **Output** is one line per node with its English URL, and its Arabic URL if there is one.

In a new project, the host content type and paragraph field are detected automatically. Set `testNodes` only to pin them, or to name a reference node for domain access.

### Automatic URL for `/frontend`

`/frontend <component>` takes its page URL in this order:

1. the `--url` you pass (always wins);
2. the test URL in the registry (`component_registry.py test-url <component>`);
3. none: the runtime checks and screenshots are skipped, and the report says so.

To create the URL for a component that has none, run `test_node.py --component <component>`. To set a URL by hand, use `component_registry.py test-url <component> --set <url>`. The registry keeps its other fields when a URL is set. A registry file that is not valid JSON is never overwritten: the command stops and tells you which file to fix.

---

## End-to-end: the order a developer follows

1. **Backend first** (only if the paragraph type or field does not exist yet). Confirm before changing config.
2. **Test node:** `python3 .claude/skills/frontend/scripts/test_node.py --component <name>` (needs `ddev start`). It registers the page URL.
3. **Frontend:** build or change the component, then run the theme build and `ddev drush cr`.
4. **Checks:** `/frontend <component>`. Without `--url`, it uses the registered test URL.
5. **Read the report:** `report.md` (findings), `checks.json` (accessibility, console, HTTP errors, LCP samples and average), `interactions.json` (step lists), and the README in the component's docs folder (screenshots and regression).
6. **Regression:** accept a new screenshot as the baseline only after looking at it: `regression.py <slug> --accept`.
7. **Commit** yourself. The workflow never commits.

Scripts, for use outside the skill (run from the project root):

```bash
npm --prefix .claude/skills/frontend/scripts install                       # once per machine (Node 20+)
node .claude/skills/frontend/scripts/playwright_check.mjs <url> <docs>/<slug> --widths 390,768,1440 --chrome /usr/bin/google-chrome --report-dir <reports>
node .claude/skills/frontend/scripts/interactions.mjs <url> --widths 390,768,1440 --chrome /usr/bin/google-chrome --report-dir <reports>
python3 .claude/skills/frontend/scripts/known_issues.py check <reports>/checks.json
```

Full validation of the workflow itself is recorded in `docs/FINAL-WORKFLOW-VALIDATION.md`.

## 6. Usage

### The one command: `/frontend <component>`

Works for **any** component, existing or new, SDC or legacy. The name can be written any way you like: `pricing-card`, `PricingCard`, `"Pricing card"`, `pricing_card`, an SDC ID (`mytheme:pricing-card`), or a path. It searches **all custom themes and modules** and finds:

- **SDC**: the component folder (`.component.yml`, `.twig`, style/JS **sources**, stories, README) and the Drupal templates that `include`/`embed` it
- **Legacy**: the templates and partials, the Sass/JS sources behind its library, the `libraries.yml` entries, the templates that attach it, and preprocess functions

If a name matches several components (e.g. "card"), it asks which one.

| You type | What happens |
|---|---|
| `/frontend strategic-cards` | **Existing component, review only.** Finds all its files and runs the 3 reviewers in parallel, giving one report. |
| `/frontend mytheme:pricing-card` | Same, for an SDC component by its ID. |
| `/frontend pricing-table https://www.figma.com/design/KEY/File?node-id=12-345` | **New component with a design.** Builds it from Figma in your structure (with approval steps), then reviews it. |
| `/frontend pricing-table` *(doesn't exist, no Figma)* | Asks whether to scaffold it from your description, then reviews it. |
| `/frontend hero-banner <figma-url> --url https://myproject.ddev.site/node/12` | Review **plus** visual QA against Figma **plus** runtime checks (Lighthouse/a11y) on that page, all in the same parallel batch. |
| `/frontend strategic-cards --changed-only` | Judges only the lines changed on your branch (fast PR check). |

The accessibility, performance and standards reviews **always run**. Figma steps run **only** when you give a Figma link.

Every run also keeps the project's records up to date:

1. **Registry** (`.claude/frontend-registry.json`, per project): which component is built from which Figma node, its files and variants. A repeat request updates the component instead of duplicating it.
2. **Screenshots** (when you give a `--url`): Playwright captures the page at `screenshotWidths` and keeps exactly three final images in the component's `screenshots/` folder: `mobile.png`, `tablet.png`, `desktop.png`. Each run replaces them; older PNGs in that folder are removed. The same run records console errors, failed requests, axe accessibility violations and LCP in `checks.json` next to the review report.
3. **Regression**: the three final images are compared with the hidden `.baseline/` folder. The first capture becomes the baseline; a changed screenshot asks you to accept it or fix it. With Pillow installed the comparison ignores anti-aliasing noise; without it, it's an exact byte compare.
4. **Component doc**: one folder per component, `<componentDocs>/<component>/README.md` (default `<theme>/docs/components`, set `componentDocs` in the config to change it). It holds the stakeholder summary, the Figma node, files, usage, screenshots with regression status, review results and change history. It is regenerated, never edited by hand.
5. **Handoff**: the last message is a short block you can paste to a manager or client.

Scripts you can run yourself: `component_registry.py lookup|upsert|list|remove`, `regression.py <component> [--accept]`, `component_doc.py <component>`.

### Other modes

| Command | Use it for |
|---|---|
| `/frontend review --changed` | Review **every** frontend file changed on your branch (before a PR) |
| `/frontend review path/to/folder` | Review specific files or folders |
| `/frontend audit https://myproject.ddev.site/page` | Runtime audit of a page: Lighthouse + accessibility, plus static review of its templates |
| `/frontend build <figma-url>` | Figma → code only (then it reviews automatically) |
| `/frontend fix` | Apply the fixes from the latest report (see [section 9](#9-reports-and-fixing)) |

Natural language works too: *"check the hero banner component"* or *"build this design: <link>"*.

### Build from Figma: step by step

Claude stops for your approval at every **⏸** step:

1. **Fetch:** reads the Figma node and downloads the frame images (all breakpoints).
2. **Analyse:** element tree, layout per breakpoint, variants and states, what's static text and what's a Drupal field.
3. **Token map:** each Figma colour, font and spacing is matched to your existing tokens: *exact*, *implicit* (a repeated literal), *near* (flagged) or *missing* (becomes a component-scoped CSS variable).
4. **Drupal target:** which paragraph type, view mode, block or view renders it; new template or update; partials to reuse. (It never creates fields or config; missing fields are listed as backend dependencies.)
5. ⏸ **Plan approval**
6. **Spec:** written to `<theme>/docs/components/<name>.md`. ⏸ **Spec approval** (you can edit the file first).
7. **Generate** in your structure (from `newComponents`):
   - **SDC:** `components/<group>/<name>/` with `<name>.component.yml` (props + slots), `<name>.twig`, styles and JS (sources if the theme compiles them), then a thin **adapter** template (`paragraph--<bundle>.html.twig` → `{% embed 'mytheme:<name>' … %}`)
   - **Legacy:** template in `templates/…/<Pascal>/`, Sass in the theme's Sass folder, JS in its JS source folder, and a `libraries.yml` entry (+ `-rtl` twin with rtlcss)
8. ⏸ **Diffs to existing files:** adapter templates, `libraries.yml` entries, preprocess and existing templates are shown as diffs before writing.
9. ⏸ **Build + cache clear:** runs your build command and `drush cr`.
10. **Visual QA:** screenshots at 375/768/1366 compared with the Figma frames, with up to 2 fix rounds. ⏸ **Accept**
11. **Review:** the 3 reviewers in parallel, with critical and major issues fixed.

---

## 7. What the hooks do

Hooks run **automatically**: you don't call them, and Claude can't skip them.

| Hook (event) | File | Behaviour |
|---|---|---|
| **SessionStart** | `session_start.py` | Gives Claude your project's rules at the start of every session: theme path, where files go, the build command, the branch, and the number of uncommitted theme files |
| **PreToolUse**: Edit/Write | `guard_paths.py` | **Denies** edits in `protectedPaths` (core, contrib, vendor …). **Denies** edits to compiled CSS/JS and source maps when the source exists ("edit the .scss instead"). **Asks you** before editing `askPaths` (settings.php, package.json …) |
| **PreToolUse**: Bash | `guard_bash.py` | **Denies** `drush sql-drop` / `site:install`, `git reset --hard`, `git clean -f`, `git push --force`, and `rm -rf` on root folders. **Asks you** before `npm/yarn install`, `composer require/update`, `drush cim/updb/en/pmu`, `git push` |
| **PostToolUse**: Edit/Write | `post_edit_scan.py` | Scans **only the lines Claude just changed** (`fe_scan.py`). Errors (e.g. `<img>` without alt, `jQuery.once`, `attach_library` to a library that doesn't exist) are sent back so Claude fixes them immediately; warnings are added as context |
| **Stop** | `stop_gate.py` | When Claude is about to finish: re-scans the files edited this turn and checks whether compiled CSS/JS is older than its source. With `reviewGate: "block"`, Claude must resolve it first (once per problem set, so it can't loop). Then it shows a summary and sends a desktop notification |
| **Notification** | `notify.py` | Desktop popup when Claude is waiting for your permission or input |

In practice the hooks back each other up: if Claude ignores the post-edit warning, the stop gate catches the same issue before it finishes.

**Scan rules** (`fe_scan.py`) by category:

- **a11y:** img-alt, iframe-title, positive-tabindex, click handler on div/span, `href="#"`, zoom lock, `outline: none`, autoplay without muted
- **perf:** img without width/height, render-blocking `<script src>`, remote `@import`, `document.write`
- **standards / security / Drupal:** `console.log`, `debugger`, jQuery.once, `dump()`/`kint()`/`dpm()`, `|raw`, `target="_blank"` without rel, `!important`, ID selectors, hard-coded colours, `attach_library` with an undefined library, a missing asset file in `libraries.yml`
- **SDC:** `include`/`embed` of a `provider:name` component that doesn't exist, a component template without its `.component.yml`, `props` without `type: object`, `content.*`/entity access or `attach_library` inside a component

---

## 8. The reviewers (sub-agents)

Defined in `.claude/agents/`. They are **read-only** (they never edit) and return JSON that the skill merges.

| Agent | Checks | Model |
|---|---|---|
| `fe-a11y-reviewer` | WCAG 2.2 AA: semantics, headings, names, keyboard, focus, ARIA, contrast (computed), motion, carousels/video, RTL, translatable strings | sonnet |
| `fe-perf-reviewer` | Core Web Vitals: LCP image handling, CLS (reserved space, JS-initialised widgets), INP (listeners, observers, `once`), CSS weight, Drupal library and render-cache patterns. Runs Lighthouse when a URL is given and a Lighthouse script is available | sonnet |
| `fe-standards-reviewer` | Project structure, SDC (component.yml schema, props vs. slots, thin adapters), Twig, SCSS/PostCSS/Tailwind (BEM, tokens, nesting), JS (behaviours + `once`, ES level), `libraries.yml`, PHP preprocess, security | sonnet |
| `fe-visual-qa` | Screenshots at 375/768/1366 vs. Figma frames: layout, spacing, typography, colours, RTL mirroring | sonnet |

Their rules live in `.claude/skills/frontend/references/checklists/` (accessibility, performance, standards). If your team has these skills installed in `~/.claude/skills/`, the reviewers **also** read them as the authoritative source: `accessibility-audit`, `performance-audit`, `drupal-coding-standards`. They are optional.

---

## 9. Reports and fixing

Each review writes one folder per component and date, `<reportsDir>/<component>-<YYYY-MM-DD>/`, with two files in it:

- `report.md`: a readable report (summary table per area, a findings table with file:line, issue, fix and auto-fixable, decisions needed, files reviewed)
- `report.json`: the same findings, as machine-readable input for `/frontend fix`

Reports written before this layout (flat `YYYY-MM-DD-<component>.json`) are still read by `fix` and by the component doc.

Each component's README (section 6, "Every run also keeps the project's records up to date") is written next to its screenshots in `<componentDocs>/<component>/`, so a component's review, screenshots and doc can be found in one place.

`/frontend fix`:
1. **Auto-applies** safe fixes: alt/aria/labels, `rel="noopener"`, `|t` on strings, `once()` migration, `defer` on library JS, selector scoping, swapping a literal for an **existing** token, wrong library paths
2. **Asks you** about anything that changes the design or content: contrast colours, alt text wording, DOM order, new tokens, removing `!important`
3. Edits **source files only**, asks before running the build and cache clear, then re-scans and shows before/after

---

## 10. Customising

| I want to… | Edit |
|---|---|
| Protect more folders or files | `protectedPaths` / `askPaths` in `frontend.config.json` |
| Turn off the blocking stop gate | `"reviewGate": "warn"` |
| Add a scan rule | add a tuple to `RULES` in `.claude/skills/frontend/scripts/fe_scan.py`: `(id, severity, category, extensions, regex, flags, message)` |
| Add or change review rules | `.claude/skills/frontend/references/checklists/*.md` |
| Support another stack's file layout | add `.claude/skills/frontend/references/stacks/<stack>.md` (copy `drupal-legacy.md`) and set `"stack"` |
| Use a stronger or cheaper model for reviewers | the `model:` line in `.claude/agents/fe-*.md` (`sonnet`, `opus`, `haiku`, or `inherit`) |
| Block another dangerous command | `DENY` / `ASK` lists in `.claude/hooks/guard_bash.py` |
| Disable one hook | remove its entry from `.claude/settings.json` (or `/hooks` in Claude Code) |

---

## Runtime checks: LCP, interactions and known issues

**Largest Contentful Paint (LCP).** The page is loaded three times at each width. The first load also gives the screenshot and the accessibility and console results. The report shows the **average** of the three and each sample, so one slow load (for example a cold cache) can be seen. Change the count with `--lcp-runs <n>` on `playwright_check.mjs`.

**HTTP errors.** `checks.json` lists every response with status 400 or above (`httpErrors`), with its URL. Console 404s are then traceable to a file.

**Interaction checks.** `interactions.mjs` finds the components on the page by their markup and exercises only those, at 390, 768 and 1440 px by default (`--widths` to change):

| Component | What is checked | Selectors (from the theme's markup) |
|---|---|---|
| Timeline, date tabs | Clicking a tab selects it and shows its panel; the arrow keys move the selection | `.timeline-tabs__tab` in `[role=tablist]` |
| Resource carousel | Next and previous move the track and return it | `.resource-carousel__arrow--next` / `--prev`, position from the Swiper instance |
| Accordion | Before any click, `aria-expanded` must match the closed or open panel. Then opening and closing an item, with `aria-expanded` matching each state | `.accordion .card-title` and its `.collapse` |

A failed check is a finding. A carousel with nothing to scroll is reported as **skipped**, not passed. A page with none of these components is reported as having none. Each result names its width, and the step list says which step failed.

**Not covered by the interaction checks:** keyboard operation of the accordion trigger (it is not a button in the current markup, so the keyboard step cannot run), and any component other than the three above.

**Known accessibility issues.** Some problems are inherited from the site (for example, colour contrast from the theme palette). Record them in the project's `.claude/frontend-known-issues.json`. See `frontend-known-issues.example.json` in this repo.

```json
{
  "accessibility": [
    {
      "rule": "color-contrast",
      "note": "Site-wide text contrast below 4.5:1 from the theme palette; not fixed yet.",
      "maxNodes": 9,
      "recorded": "2026-12-24"
    }
  ]
}
```

- Every violation is still shown in the report. A known one is listed under **known** with its note; it is never removed or hidden.
- **NEW** means the rule is not in the list (or the component is outside the rule's `components` scope). **GREW** means the rule is known but more elements fail than `maxNodes`.
- Every entry needs a `note`. A file that cannot be read stops the report, instead of being ignored.
- Check a run with `python3 .claude/skills/frontend/scripts/known_issues.py check <checks.json>`.

---

## Known limitations

- **Interaction checks cover three components**: timeline date tabs, the resource carousel, and the accordion. Other components are not exercised.
- **The accordion trigger is not a keyboard-operable button** in the current markup, so keyboard operation cannot be tested there yet.
- **Test nodes are created in the local database** by `test_node.py`. CI cannot create them without a site environment (see `docs/CI-PREP.md`).
- **`test_node.py` must run where DDEV is.** Running it from a copy of the project without the site fails with a clear message.
- **LCP is measured on local DDEV**, with no network throttling. It shows relative change, not field performance.
- **Static reviewers** (accessibility, performance, standards) read the files. They can miss problems that only appear in the browser, which is why the runtime checks exist.
- **Figma steps** need a Figma token in the environment and are not run without a Figma URL.
- **Screenshot comparison without Pillow** is an exact byte compare, so renderer noise shows as a change.

---

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| The wrong theme was detected | Edit `theme` in `.claude/frontend.config.json` (the detector picks the custom theme with the most components/templates and a build). Run `detect_project.py` (no `--write`) to see what it finds |
| New components get the wrong structure | Set `"newComponents": "sdc"` or `"legacy"` |
| `/frontend` isn't suggested | Start Claude Code **from the project root** (where `.claude/` is), and check that `.claude/skills/frontend/SKILL.md` exists |
| Hooks don't fire | Run `/hooks`. Hooks come from the **project** `.claude/settings.json`, so Claude must be opened in that folder. Check `python3` is on PATH. Run `claude --debug hooks` to see each hook run |
| A hook blocks something legitimate | Read its message: it says why. Adjust `protectedPaths`/`askPaths`, or run the command yourself in a terminal |
| The scan reports nothing on an old file | By design it reports only **lines changed** vs. git. Use `fe_scan.py --all-lines <file>`, or `--base auto` for the whole branch |
| `component_files.py` finds too many or too few files | Use a more specific name or a folder path; you can name several things: `/frontend hero-banner "hero video parallax"` |
| Figma tools are missing | `/mcp` must show `framelink-figma-mcp` connected; check `FIGMA_API_KEY` is exported in the shell that starts Claude Code |
| Screenshots fail | `screenshotNode` must be Node 20+. If the script exits with code 3, run `npm --prefix .claude/skills/frontend/scripts install`. Chrome must be installed (or set `screenshotChrome`), and the local site must be reachable (`ddev start`) |
| Build fails after Claude edits JS | Check your ESLint `ecmaVersion`. Old gulp setups (ES2015) fail on `?.`, `??`, `async/await` |
| `test_node.py` says DDEV is not running | Start the site with `ddev start` in the project, then run it again. `--dry-run` works the same way and also needs DDEV |
| A test page returns 403 | Anonymous visitors cannot see it. Set `testNodes.referenceNode` to a public node in `frontend.config.json`, then run `test_node.py` again |
| `component_registry.py` says the registry is not valid JSON | Fix or move `.claude/frontend-registry.json`. The tool stops rather than overwrite it |
| `/frontend` skips the runtime checks | No URL: pass `--url`, or register one with `test_node.py --component <component>` |
| An interaction check fails | Open the page in a browser and try the control yourself. The step list in `interactions.json` says which step failed |
| LCP varies a lot between samples | The first load is often a cold cache. Use the average, or raise `--lcp-runs` |
| The console shows 404 errors | Open `checks.json` and read `httpErrors`: it names each URL. A missing image on test content is not a component bug |
| `--url` and the registry disagree | `--url` always wins. Run `component_registry.py test-url <component>` to see the registered URL |
| The stop gate keeps asking | It blocks only once per identical problem set. Set `"reviewGate": "warn"` to only get summaries |

---

## 12. Uninstall

From your project root:

```bash
rm -rf .claude/skills/frontend .claude/agents/fe-*.md .claude/hooks .claude/state .claude/frontend.config.json
```

Then remove the hook entries from `.claude/settings.json`, or restore `.claude/settings.json.bak` if the installer created one.

---

## 13. File reference

```
.claude/
├── settings.json                         hook registration
├── frontend.config.example.json          copy → frontend.config.json and edit
├── skills/frontend/
│   ├── SKILL.md                          the /frontend playbook (modes, steps, gates)
│   ├── references/
│   │   ├── figma-build.md                Figma → code steps and approval gates
│   │   ├── stacks/detect.md              stack detection + conventions for React/Next/Vue/static
│   │   ├── stacks/drupal-sdc.md          SDC: folder layout, component.yml, Twig, JS, adapter templates
│   │   ├── stacks/drupal-legacy.md       legacy themes: templates, Sass, JS, libraries.yml
│   │   └── checklists/                   accessibility.md · performance.md · standards.md
│   └── scripts/
│       ├── detect_project.py             auto-detects the project → frontend.config.json
│       ├── fe_common.py                  shared helpers (config, compiled-file pairs, themes/modules)
│       ├── component_files.py            finds every file of a component (SDC + legacy, all custom themes/modules)
│       ├── fe_scan.py                    fast static scanner (changed lines, branch, or whole file)
│       ├── changed_files.py              frontend files changed on the branch
│       ├── render_report.py              merged findings JSON → Markdown report
│       ├── component_registry.py         per-project registry: component → Figma node, files, variants
│       ├── component_doc.py              one folder per component: README with summary, screenshots, review
│       ├── regression.py                 screenshots vs stored baseline (Pillow tolerant diff, else byte compare)
│       ├── test_node.py                  creates or reuses a test node per paragraph type (through DDEV drush)
│       ├── test_node.php                 the Drupal side of test_node.py: node, paragraph, domain access, translations
│       ├── paragraph_fill.php            fills empty paragraph fields on test nodes with sample content
│       ├── interactions.mjs              timeline tabs, resource carousel and accordion checks (Playwright)
│       ├── known_issues.py               known accessibility issues: classify NEW / known / GREW
│       ├── playwright_check.mjs          three final screenshots and runtime checks (console, axe, LCP) with Playwright
│       ├── capture.mjs                   raw full-page captures over Chrome DevTools (no npm packages; not used for docs)
│       └── package.json                  Playwright and axe-core, installed with npm in this folder
├── agents/
│   ├── fe-a11y-reviewer.md
│   ├── fe-perf-reviewer.md
│   ├── fe-standards-reviewer.md
│   └── fe-visual-qa.md
└── hooks/
    ├── _common.py                        shared helpers
    ├── session_start.py · guard_paths.py · guard_bash.py
    ├── post_edit_scan.py · stop_gate.py · notify.py
install.sh                                installer (auto-detects config; never overwrites; merges settings.json)
tests/test_workflow.py                    unit and end-to-end tests (standard library)
LICENSE · CONTRIBUTING.md                 MIT licence and contribution guide
```

---

## 14. Tests, licence and contributing

Run the test suite from the repository root. It needs only Python 3:

```bash
python3 -m unittest discover -s tests -v
```

The suite covers the registry, project detection, the installer (dry run, theme detection, config kept on re-install), the component docs, the screenshot regression check and a full run in a temporary project. The Pillow image-diff test is skipped when Pillow is not installed.

The workflow is released under the MIT licence (see `LICENSE`). Read `CONTRIBUTING.md` before opening a pull request.

---

Built with Claude Code. Author: [@sankettale1](https://github.com/sankettale1).
