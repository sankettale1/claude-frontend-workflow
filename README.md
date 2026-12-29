# Claude Frontend Workflow

**`/frontend`** is one command in Claude Code that checks your frontend work on a Drupal site.

Give it a Figma link and it builds the component from start to finish in **one command**:
it reads your existing Drupal fields, makes a test page with the design's own text and icons,
writes the code, builds it, measures it against Figma, reviews and fixes it, and documents it.
You approve the plan once; it does the rest. It does **not** change your backend unless you ask.

Give it a component name and it will:

- review the code for **coding standards**, **accessibility** and **performance**
- create a **test page** that shows the component on its own
- open that page in Chrome and take **screenshots** at mobile, tablet and desktop width
- run **accessibility** and **speed** checks in the browser, and test **tabs, carousels and accordions**
- compare the result with the **Figma** design, if you give it a Figma link
- write a **report** and a **documentation page** for the component

It never commits, pushes or deletes your work. You review and commit yourself.

### What's new

- **Build from Figma in one command.** `/frontend build <figma-link>` goes from design to a
  finished, checked component. It asks you one question (the plan), or none with `--yes`.
  See [What happens, in order](#what-happens-in-order).
- **Your backend is safe.** By default it only *reads* your paragraph and block types and fields.
  It never creates or changes them unless you add `--with-backend`. Missing fields are listed for
  the backend owner. See [When the backend is already built](#when-the-backend-is-already-built).
- **The test page is made for you.** You no longer run a separate command. Each run says whether
  the test page was **created** or **reused**, with its node id and link.
- **The test page shows the design's own text and icons**, so the comparison with Figma is fair.
- **Accuracy is measured.** Each width gets a **match %** against the Figma design. See
  [How accurate it is](#how-accurate-it-is).

---

## Contents

1. [Which projects it works with](#1-which-projects-it-works-with)
2. [Set it up](#2-set-it-up)
3. [Check the settings](#3-check-the-settings)
4. [Use it](#4-use-it)
5. [Test pages](#5-test-pages)
6. [Figma](#6-figma)
7. [Read the results](#7-read-the-results)
8. [Accepted accessibility problems](#8-accepted-accessibility-problems)
9. [Update or remove](#9-update-or-remove)
10. [Problems and fixes](#10-problems-and-fixes)
11. [Limits](#11-limits)
12. [For maintainers](#12-for-maintainers)

---

## 1. Which projects it works with

It looks at your project and adapts. You do not need to change your project to use it.

| Your project has | It handles it |
|---|---|
| Drupal 9, 10 or 11 | Yes |
| Docroot named `web`, `docroot`, `html`, `public`, or none | Found automatically |
| A legacy theme (Twig templates + Sass) or SDC components | Follows whichever your theme uses |
| A child theme and a base theme | Uses the theme the site really shows, plus its base theme |
| Many sites and themes in one codebase (multisite) | Reviews only the themes and modules this site has enabled |
| Pages built with **Paragraphs** | Test pages hold one paragraph |
| Pages built with **Layout Builder** blocks | Test pages hold one block, placed like an editor would |
| DDEV on a custom port (for example `:8444`) | Picked up from DDEV |
| A team branch that is not `main` (for example `test-10`) | Set it once in the settings |

**Words used in this guide**

| Word | Meaning |
|---|---|
| Component | One piece of a page, such as a banner or a set of cards |
| Paragraph type | A Drupal building block editors add to a page (Paragraphs module). It has fields |
| Block type | A custom block that editors place with Layout Builder. It has fields too |
| Fields | The editable parts of a paragraph or block: title, text, image, colour |
| Backend | The paragraph or block types and their fields (Drupal config). Usually built by a backend developer |
| SDC | Single Directory Components: a folder with `component.yml`, Twig, CSS and JS for one component |
| Legacy theme | A theme with Twig templates, Sass and a libraries file, without SDC |
| Test page | A page on your local site that shows one component on its own, titled `[FE workflow test] …` |
| Node id (nid) | The number of a Drupal page, as in `/node/515` |
| Match % | How much of the built component looks the same as the Figma design, pixel by pixel |

---

## 2. Set it up

Do this once per project. It takes a few minutes.

**What you need on your computer**

| Tool | Check with | Notes |
|---|---|---|
| Claude Code | `claude --version` | |
| Python 3.8 or newer | `python3 --version` | |
| git | `git --version` | |
| Node.js 20 or newer | `node --version` | Only for screenshots and browser checks. With nvm, it is found even if your default Node is older |
| Google Chrome | `google-chrome --version` | |
| DDEV | `ddev describe` | Your site must be running for test pages and browser checks |

**Steps**

```bash
# 1. Get the workflow (once per computer)
git clone https://github.com/sankettale1/claude-frontend-workflow.git
cd claude-frontend-workflow

# 2. Start your site, so the installer can ask it which theme and modules it uses
cd /path/to/your/project && ddev start && cd -

# 3. Install into your project
./install.sh /path/to/your/project

# 4. Install the browser tools
npm --prefix /path/to/your/project/.claude/skills/frontend/scripts install

# 5. Check everything
./install.sh /path/to/your/project --verify
```

Every line of the check says `PASS`, `WARN`, `FAIL` or `SKIPPED`. Fix any `FAIL`. A `WARN` is
optional. Then restart Claude Code in your project.

Want to see what would be added first? Run `./install.sh /path/to/your/project --dry-run`.
Nothing is written.

The workflow is added in a `.claude/` folder in your project. Your own files are not changed.

---

## 3. Check the settings

The installer writes `.claude/frontend.config.json`. Open it and check these:

| Setting | What it is | Example |
|---|---|---|
| `theme.path` | The theme you work in | `"docroot/themes/custom/mytheme"` |
| `localUrl` | Your local site address | `"https://mysite.ddev.site:8444"` |
| `screenshotNode` | Node 20+ used for screenshots | `"~/.nvm/versions/node/v22.9.0/bin/node"` |
| `baseBranch` | *(optional)* The branch your team works from, if it is not `main`, `master` or `develop` | `"origin/test-10"` |
| `testNodes` | *(optional)* Which content type to use for test pages. See [Test pages](#5-test-pages) | |
| `reviewGate` | `block` or `warn` at the end of a Claude session | `"block"` |
| `backend` | *(optional)* `mode`: `"existing"` (default) never changes Drupal config; `"create"` lets the Figma build add missing types and fields. `configDir`: where new config is written, if it cannot find your config folder by itself | `{"mode": "existing"}` |
| `pagePrep` | *(optional)* Popups to close before screenshots: `click` = buttons to press (age gate, newsletter), `hide` = things to hide (chat widgets). Common cookie banners are accepted automatically | `{"click": ["#av-btn-confirm"], "hide": ["elevenlabs-convai"]}` |

If the theme is wrong, the site was probably not running during install. Fix `theme.path` by
hand, or start the site and install again with `--force`.

---

## 4. Use it

Type these in Claude Code, inside your project:

| Command | What it does |
|---|---|
| `/frontend banner` | Reviews the `banner` component. Adds screenshots and browser checks if it has a test page |
| `/frontend banner --url <page>` | The same, on a page you choose |
| `/frontend banner <figma-link> --url <page>` | Also compares the page with the Figma design |
| `/frontend build <figma-link>` | Builds a new component from Figma, start to finish. You approve the plan once |
| `/frontend build <figma-link> --yes` | The same, without the plan question |
| `/frontend build <figma-link> --with-backend` | Also creates missing paragraph or block types and fields (only if you are allowed to) |
| `/frontend review --changed` | Reviews only what you changed on your branch |
| `/frontend audit <url>` | Checks any page |
| `/frontend fix` | Fixes the safe problems from the last report. Asks before any design change |

**A typical first run**

Start the site (`ddev start`), then in Claude Code type `/frontend banner`. If the component has
no test page yet, it makes one by itself. You never need to run a second command.

---

## 5. Test pages

A test page is a page on your local site that shows **one component on its own**, so the
screenshots and checks are about that component. Its title starts with `[FE workflow test]`.

```bash
python3 .claude/skills/frontend/scripts/test_node.py --list          # what you can make pages for
python3 .claude/skills/frontend/scripts/test_node.py banner          # make or reuse a page
python3 .claude/skills/frontend/scripts/test_node.py banner --dry-run # show what would happen, change nothing
```

**How it works**

- You give the machine name of a **paragraph type** or a **custom block type**. It works out which one it is.
- **Paragraphs:** the page holds one paragraph, in the content type whose paragraph field accepts it.
- **Layout Builder blocks:** the page uses a content type that allows custom layouts (a general
  page type such as `component_page` is preferred), and the block is placed on it like an editor would.
- The content is **copied** from the newest existing paragraph or block of that type, including
  anything nested inside it. Your real content is never shared or changed.
- If there is nothing to copy, a paragraph gets sample text; a block is left empty and you are told
  to add content in Layout Builder.
- With `--content <file>` the page shows the values you give instead (the Figma build uses this
  to show the design's own text and icons). See the top of `test_node.py` for the format.
- Running it again **reuses** the same page. It never makes duplicates.
- Every `/frontend` run says in `summary.md` and in the component README whether the test page
  was **created** or **reused**, with its node id and link.
- The page address comes from Drupal, so language prefixes like `/en/` are right for your site.

**Variants.** If your component is a view mode of another type, give the type and the view mode:

```bash
python3 .claude/skills/frontend/scripts/test_node.py strategic_cards --set paragraph_view_mode=colour_illustration_card
python3 .claude/skills/frontend/scripts/test_node.py banner --set view_mode=compact      # a block view mode
```

If a name is both a paragraph type and a block type, add `--kind block` or `--kind paragraph`.

**Choosing the content type yourself** (optional), in `frontend.config.json`:

```json
"testNodes": {
  "contentType": "landing_page",
  "paragraphField": "field_body",
  "layoutContentType": "component_page",
  "languages": ["ar"]
}
```

`contentType` and `paragraphField` are for paragraphs, `layoutContentType` is for blocks, and
`languages` adds translations. On sites with the Domain module, add `"referenceNode": <nid>` (a
published page) so the test pages get the same domain access.

Test pages live only in your local database. Delete them in the Drupal admin when you no longer need them.

---

## 6. Figma

**Before the first build**, create a Figma personal access token and put it in your shell before
starting Claude Code: `export FIGMA_API_KEY=...` (add it to `~/.bashrc` to keep it). **Never put
the token in a file inside the project.** If the Figma connection in Claude Code (`/mcp`) is
missing or refused, the workflow downloads the design straight from Figma with this token.

Then type `/frontend build <figma-link>`. To compare an existing component instead:
`/frontend <component> <figma-link>`.

### What happens, in order

All of this runs from that one command. You answer one question (step 4), or none with `--yes`.

| # | Step | What it does |
|---|---|---|
| 1 | **Read the design** | Downloads the Figma frame: exact colours, fonts (family, weight, size, line height), spacing, corner radius, all texts, and a picture of the frame. Exports the icons and images as files |
| 2 | **Understand it** | Works out the HTML structure, the layout on mobile, tablet and desktop, colour variants, and what needs JavaScript (carousel, tabs, accordion) |
| 3 | **Match your tokens** | Matches each Figma colour, size and spacing to the variables your theme already has |
| 4 | **Plan** (your one approval) | Reads the existing paragraph or block type and its fields, maps the design onto them, and writes the spec and the test page content. Lists any field the design needs that the backend does not have |
| 5 | **Backend** | **Skipped by default.** Only with `--with-backend`: creates the missing type and fields, allows it on pages, sets view permissions, exports just that config |
| 6 | **Test page** | Makes a page that shows the component with the **Figma text and icons**, or reuses the one that already exists. The report says which (created or reused, with the node id and link) |
| 7 | **Code** | Writes the template, styles, JavaScript and library in your theme's own structure, then builds and clears the cache |
| 8 | **Compare with Figma** | Screenshots the component and measures it against the Figma picture. Fixes differences and measures again (up to 2 rounds) |
| 9 | **Review and fix** | Accessibility, performance and coding-standards reviewers check the code; safe fixes are applied |
| 10 | **Check and document** | Browser checks at three widths, a baseline for later comparisons, the component page, and a summary |

### When the backend is already built

This is the normal case, and the default. The workflow **only reads** your backend:

- It lists the existing types and fields (`backend.py --inspect`) and builds the component on
  top of them. For an SDC theme that means the `component.yml`, Twig, CSS and JS, plus the
  template that passes the existing fields to the component.
- It never creates, changes or deletes a type, field, permission or config file. The backend
  script refuses to write unless the project allows it.
- If the design needs something the backend does not have (say, a colour choice), it is written
  in the spec under **Backend dependencies** for whoever owns the backend, and the component is
  built so it works once that field exists.
- The test page is local content in your own database (not config). It uses the existing fields.

To see what your site has: `python3 .claude/skills/frontend/scripts/backend.py --inspect`
(or `--inspect <type>` for one type).

It only stops early if something conflicts (for example a field name that already exists with a
different type), and then it changes nothing. Questions about design or wording (like a colour
that fails contrast) are collected and asked once, at the end.

### How accurate it is

**What it copies exactly.** It does not guess from a picture. It reads the design's real values
from Figma: hex colours, font sizes, weights and line heights, padding, gaps, radius and texts.
These go into the code through your theme's tokens, so a colour is either your exact token or
listed as a difference.

**How it is measured.** The component is screenshotted on the test page (which shows the same
text as the design) and compared with the Figma picture pixel by pixel. The result is a
**match percentage** per width, plus an image that marks what differs. A pixel counts as different
when its colour is visibly off (more than 48 of 255 in red, green or blue).

**Results so far.** On the Common Pledge pilot the built component matched the Figma design at
**98.4% on desktop** and **96.8 to 97.7% on mobile**. The remaining 2 to 3% was font rendering
(the browser draws text slightly differently from Figma), not layout or colour.

**What lowers the score**
- A font the site does not load (it falls back to another font): a few percent.
- Content longer or shorter than in the design, which is why the test page uses the Figma text.
- Widths between the designed frames: the layout there is judged by eye, not measured.
- Hover, focus and animation states are not in a static Figma frame, so they are not measured.

---

## 7. Read the results

### Browser checks (Playwright)

Playwright is the part of the workflow that **opens your page in a real Chrome browser and checks
it like a visitor would**. The reviews read the code; Playwright looks at the finished page. It
only looks, clicks and records: it never changes code or the site. It needs your site running
(`ddev start`) and Node 20 or newer.

**Screenshots and page checks** (`playwright_check.mjs`). It opens the test page at **390px**
(mobile), **768px** (tablet) and **1440px** (desktop). At each width:

| Step | What it does | Why |
|---|---|---|
| Speed (LCP) | Loads the page 3 times and times how long the main content takes to appear, then averages them | Shows if the component made the page slower |
| Close popups | Presses cookie banners, age checks and anything listed in `pagePrep`, and hides chat widgets | So screenshots show the component, not a popup |
| Overlay check | Warns if something still covers 40% or more of the screen | You know a screenshot may be blocked |
| Screenshots | The full page (`mobile.png`, `tablet.png`, `desktop.png`) and the component alone (`component-<width>.png`) | For the docs, the baseline and the Figma comparison |
| Accessibility (axe) | Scans the page for WCAG problems and counts which are inside your component | Problems in the component FAIL; header or footer problems are only WARN |
| Errors | Records JavaScript errors and files that failed to load (404s) | Catches broken scripts and missing files |

It also checks that the component is really on the page; if not, that is a FAIL. Results go to
`checks.json`.

**Clicks and keyboard** (`interactions.mjs`). At the same widths it clicks carousel arrows, tabs
and accordion buttons, and tries them with the keyboard, then checks the right thing happened
(the slide moved, the tab opened, the panel expanded). Results go to `interactions.json`. Other
kinds of widgets are reported as SKIPPED, not failed.

**Where the results go**
- `summary.md`: each check becomes one PASS, FAIL, WARN or SKIPPED line (see below).
- Figma comparison: the component screenshot is measured against the Figma picture (match %).
- Regression: the screenshots become the baseline; later runs that look different ask you to
  accept or fix.
- The component README shows the three screenshots.

For example, on one site an age-check popup covered every screenshot until its button was added
to `pagePrep`; on another, the checks confirmed the carousel arrows and keyboard worked with no
JavaScript errors and no accessibility problems inside the component.

### The summary

Each run makes a folder, `<reportsDir>/<component>-<date>/`. Start with **`summary.md`**: one line
per check.

| Status | Meaning |
|---|---|
| **PASS** | Fine |
| **FAIL** | A problem to fix |
| **WARN** | Worth a look, not a failure |
| **SKIPPED** | Could not run here. The reason is given |
| **KNOWN** | An accessibility problem your team has accepted (see section 8) |
| **NEW / GREW** | An accessibility problem that is new, or affects more elements than accepted |

Each line also says **whose problem it is**:

| Type | Meaning | What to do |
|---|---|---|
| component defect | The component is wrong | Fix the component |
| outside component | A problem elsewhere on the page (header, footer, breadcrumb) | Not this component's fault; fix it separately |
| environment | The check could not run (site stopped, no browser) | Fix the setup and run again |
| known issue | Accepted by your team | Nothing now |
| workflow failure | The workflow itself failed | Tell the workflow owner |

The first line is always the **test page**: whether it was created or reused, its node id, where
its content came from, and its link. For example:

```
| test page | PASS | - | reused existing node 515 (colour_illustration_cards); content: kept as it was; https://... |
```

Other files in the folder: `report.md` (code review findings), `checks.json` (browser results,
including which elements failed), `interactions.json` (tabs, carousels, accordions) and
`test-page.json` (the test page details).

After a Figma build, the comparison for each width is in the component folder under
`.qa/diff-<width>/`: `visual-diff.json` (the match %), `side-by-side.png` (design and build next to each other) and `diff.png` (white
marks what differs). The spec, `SPEC.md`, lists how the design maps to the fields and any
**Backend dependencies**.

The component also gets a documentation page, `<componentDocs>/<component>/README.md`, with its
files, screenshots and history. It is generated; don't edit it by hand.

**Screenshots** are kept as `mobile.png`, `tablet.png` and `desktop.png`. The first run is the
baseline. If a later run looks different, you are asked whether to accept it:
`python3 .claude/skills/frontend/scripts/regression.py <component> --accept`.

---

## 8. Accepted accessibility problems

Some problems belong to the whole site and can't be fixed now. List them in
`.claude/frontend-known-issues.json`, with a reason, so they show as KNOWN instead of failing
every report:

```json
{
  "accessibility": [
    { "rule": "color-contrast", "note": "Brand colours below 4.5:1. Owner: design team. Ticket: ABC-12.", "maxNodes": 9 }
  ]
}
```

- `rule` is the axe rule name, from the report. `note` is required.
- `maxNodes` (optional): if more elements fail than this, it shows as **GREW**.
- Accepted problems are still listed in every report. They are never hidden.
- A starting example is in `frontend-known-issues.example.json` in this repository.

---

## 9. Update or remove

**Update** (when the workflow repository has a new version):

```bash
cd claude-frontend-workflow && git pull
./install.sh /path/to/your/project --force
./install.sh /path/to/your/project --verify
```

An update replaces only the workflow's own files. It **keeps** your settings, components list,
accepted problems, reports and documentation. Don't edit files under `.claude/skills/frontend/`
by hand, because an update replaces them.

**Remove:** delete `.claude/skills/frontend/`, `.claude/agents/fe-*.md` and the workflow's
`.claude/hooks/*.py` files, then remove its hook entries from `.claude/settings.json` (or restore
`settings.json.bak`).

---

## 10. Problems and fixes

| You see | Do this |
|---|---|
| `--verify` says FAIL for scripts | `./install.sh <project> --force` |
| Wrong theme in `frontend.config.json` | Start the site and reinstall with `--force`, or set `theme.path` by hand |
| `localUrl` is empty or has no port | Set it to the address from `ddev describe` |
| "need Node 20 or newer" | Install Node 20+ (for example with nvm) and set `screenshotNode` |
| "need their packages" | `npm --prefix .claude/skills/frontend/scripts install` |
| "Could not load" the page | Start the site (`ddev start`) or check the address |
| Browser checks were skipped | No paragraph or block type can show this component. Pass a page with `--url` |
| "backend changes are off for this project" | Normal: the workflow only reads your backend. Ask the backend owner to add the fields listed under Backend dependencies in `SPEC.md`, or, if you are allowed to change the backend, run with `--with-backend` |
| Test page is missing a part of the design | That field does not exist yet. See Backend dependencies in `SPEC.md` |
| Test page: "is not a paragraph type … nor a custom block type" | Run `test_node.py --list` to see the names you can use |
| Test page shows the title but no component | Nothing to copy for a block type: add content to it in Layout Builder |
| Test page gives "403" (Domain sites) | Set `testNodes.referenceNode` to a published page |
| "Changed files" lists thousands of files | Set `baseBranch` to your team branch, for example `"origin/test-10"` |
| Twig check SKIPPED | The site has no Twig lint command. Install the Twig Tweak module to enable it |
| Figma: 403 | The token is wrong, or its Figma account can't open the file |
| Screenshots differ with no design change | Fonts or Chrome changed. Look at the images, then accept or fix |
| Screenshots show a popup (age check, cookie banner, newsletter) | Add its button to `pagePrep.click`, or the element to `pagePrep.hide`. The summary's "overlay" line names the element |
| The report says FAIL for the header or footer | Look at the type: "outside component" is not this component's problem |

---

## 11. Limits

- Interaction tests cover tabs (timeline), carousels and accordions only.
- Test pages are made in your local database; CI cannot make them without a running site.
- Speed (LCP) is measured on your computer, so use it to compare runs, not as real-user speed.
- Without Pillow (`python3 -m pip install Pillow`), screenshot comparison is exact-bytes only, and the Figma pixel comparison is skipped.
- If DDEV is stopped during install, theme and scope detection fall back to a best guess. Check `theme.path`.
- The Figma build creates common field types (text, list, image, link, number, yes/no, paragraphs,
  taxonomy). Anything more special (date, address, a view) is listed in the spec for a developer.
- Tested on three real projects: Global.Upstream (Drupal 10, Paragraphs, Domain, Arabic),
  nicotinell-uk (Drupal 9 multisite, Layout Builder, child theme, custom port) and altnews
  (Drupal 9, UI Patterns design system, Tailwind, Layout Builder, English and Hindi). Details in
  `docs/FINAL-RELEASE-READINESS.md`.

---

## 12. For maintainers

Run the tests from this repository:

```bash
FE_NODE=~/.nvm/versions/node/v22.9.0/bin/node python3 -m unittest discover -s tests
```

Add `FE_LIVE_PROJECT=<project> FE_LIVE_PAGE=<test page url>` to also run the tests against a real
Drupal site. Tests that need Node 20+, Chrome or Pillow are skipped, with the reason, when those are missing.

| Document | What it is |
|---|---|
| `docs/DEVELOPERS.md` | How the workflow works inside: scripts, settings, tests, release checklist |
| `docs/FINAL-RELEASE-READINESS.md` | What was tested, on which projects, and what is still open |
| `docs/FINAL-WORKFLOW-VALIDATION.md` | A full validation run on a real component |
| `docs/CI-PREP.md` | A plan for running checks in CI (not set up) |
