---
name: frontend
description: One entry point for all frontend work in this project, for any Drupal 9/10/11 project (SDC components, legacy templates+Sass themes, or both) and other stacks (React/Next, Vue, plain HTML/CSS). Covers building UI from a Figma node in the project's own structure, reviewing changed code for accessibility, performance and coding standards with parallel reviewer subagents, auditing a live URL, and applying fixes. Use whenever the user asks to build/implement a design or Figma link, create or change a component, template, SCSS, JS or library, review or audit frontend code, check WCAG, Lighthouse or Core Web Vitals, or "check my FE changes".
argument-hint: "<component> [figma-url] [--url <page>] [--changed-only] | build <figma-url> [--yes] [--with-backend] | review [--changed | <paths>] | audit <url> | fix [report]"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, Agent, AskUserQuestion, mcp__framelink-figma-mcp__get_figma_data, mcp__framelink-figma-mcp__download_figma_images
---

# /frontend: Figma → code → review → fix

## Input

$ARGUMENTS

| Mode | Trigger | What happens |
|---|---|---|
| **`<component>`** (default) | any argument that isn't a mode keyword: a name like `strategic-cards`, `"Four cards"`, or a path | **One command for any component, new or existing.** Resolve its files → (Figma build or compare, only if a Figma URL is given) → a11y + perf + standards reviewers **in one parallel batch** → one report → offer fix |
| `build <figma-url>` | a Figma link, "build/implement this design" | **One command, one approval**: Figma → plan → backend → test page with the Figma content → code → build → measured Figma comparison → reviews and fixes → browser checks → docs |
| `review [--changed \| paths]` | "review", "check my changes" | Static scan + 3 reviewer subagents in parallel → merged report |
| `audit <url>` | a URL, "Lighthouse", "is this page accessible" | Runtime a11y + performance (+ static review of the templates behind it) |
| `fix [report]` | "fix the findings" | Apply safe fixes from the latest report, ask about the rest, re-scan |

Routing: if the first word is `build`, `review`, `audit` or `fix`, use that mode. Any other argument means **component** mode (a figma.com URL among the arguments is the component's design; `--url` is the page that renders it). No arguments: ask which component, or offer `review --changed`. Infer from natural language when it's clear ("check the hero banner" → component mode).

## Step 0: Context (every mode)

1. Read `.claude/frontend.config.json`. If it's missing, run `python3 .claude/skills/frontend/scripts/detect_project.py` (it prints a config without writing), show the key values (stack, theme, build, compiled pairs), and on approval re-run it with `--write`. If no theme was detected, ask which folder to use.
2. **Pick the conventions per component, not just per project.** Drupal projects can mix both styles:
   - an existing component the resolver reports as `kind: "sdc"` → `references/stacks/drupal-sdc.md`
   - an existing `kind: "legacy"` component → `references/stacks/drupal-legacy.md`
   - a **new** component → the style in `newComponents` (`sdc` or `legacy`) from the config
   - non-Drupal stacks → `references/stacks/detect.md`
   That reference is the source of truth for **where files go and how they're wired**.
3. If `theme.profile` exists (theme-profile.json from a discovery skill), read **sections as needed** (templates, tokens, breakpoints, libraries, JS) instead of re-scanning. If it doesn't exist, learn conventions from 2 sibling components plus the token source (Sass variables, `tailwind.config.*`, CSS custom properties).
4. Hooks already protect core/contrib/compiled files and scan each edit. Don't fight them: if a guard denies an edit, follow its instruction.

## Mode: component (default; one command for any component)

`/frontend <component> [figma-url] [--url <page>] [--changed-only]`

**Page URL, in this order:** the `--url` you pass (override) → the test page of the component → none.

**Test page, in the same run, recorded in the report.** Unless `--url` is given, always run `test_node.py` in this run with `--report-dir <reportsDir>/<slug>-<YYYY-MM-DD>`: it reuses the node when one exists (and creates it when not), and writes `test-page.json` (created or reused, node id, URL, where the content came from) for `summary.md` and the README. When the component already has a test page, `component_registry.py test-url <component> --json` gives its `testType` and `testSet`: run `test_node.py <testType> [--set k=v for each testSet entry] --report-dir ...`. If the component has no test page yet, **create it yourself in the same run** (never tell the user to run another command): run `test_node.py <type> --report-dir <reportsDir>/<slug>-<YYYY-MM-DD>` for the paragraph or block type that renders the component (`test_node.py --list` shows them), or `test_node.py <type> --set paragraph_view_mode=<mode>` for a view-mode component (its template is named `paragraph--<type>--<mode>.html.twig`, with dashes for underscores: `paragraph--strategic-cards--colour-illustration-card` gives `strategic_cards` and `colour_illustration_card`), then `component_registry.py test-url <component> --set <url> --nid <nid>`. It registers the URL, so later runs find it. Skip the runtime checks only if no type can render it (say so). `--component <name>` works only when the name is also a paragraph or block type. On a Layout Builder page, pass `--scope` with the block's wrapper (for example `.layout--onecol` on a test page, or the block template's root class).

The reviews (accessibility, performance, coding standards) **always** run for every component. Figma and visual QA run **only** when a Figma URL is given.

0. **Registry check**: `python3 .claude/skills/frontend/scripts/component_registry.py lookup "<component>" --json`. The registry is per project (`.claude/frontend-registry.json`), so this works in any project. If the component is recorded, say so in one line (built from node `<id>`, N files, last `<status>`) and reuse that node, so a repeat request updates the component instead of creating a duplicate. If a Figma URL is given and its node differs from the recorded one, ask which is the source (`AskUserQuestion`).
1. **Resolve the component**: `python3 .claude/skills/frontend/scripts/component_files.py "<component>" --json`. It searches every custom theme and module and returns: SDC components (`components`, with their IDs), templates and partials, adapter templates that use the component (`usedBy`), style/script **sources** (compiled output is excluded), library entries, preprocess functions and the components it uses. Accepts an SDC ID (`mytheme:card`) too. If it matches several SDC components or `tooBroad` is true, ask which one (`AskUserQuestion`, up to 4 options). If the user named several things, run it for each and merge.
2. **Decide the path** (no question needed when it's obvious):

   | Found? | Figma URL? | Do this |
   |---|---|---|
   | yes | no | Review only (step 3) |
   | yes | yes | Fetch the Figma frames; if `--url` is given, run visual QA in the same batch as the reviews (step 3). Implementation changes come from the findings, through `fix`. |
   | no | yes | **New component**: run **Mode: build** end to end (it already includes steps 3 to 11). |
   | no | no | **New component, no design**: ask (`AskUserQuestion`) whether to scaffold it from a description (follow `references/stacks/<stack>.md`; show the file list first) or stop. If yes, follow Mode: build from step 4 (backend.json, content.json, backend, test page, code), then continue at step 3. |

3. **Review: one parallel batch.** Print the resolved file list (one line each), then in a **single message** launch all of these `Agent` calls together, never one after another:
   - `fe-a11y-reviewer`, `fe-perf-reviewer` and `fe-standards-reviewer`: always
   - `fe-visual-qa`: only if there's a Figma URL **and** a page URL (`--url`, or one the user gave earlier)

   Give every agent the same brief: stack, theme path, the component name, the exact `reviewFiles` list, the library names and preprocess functions with line numbers (copy them from the `component_files.py --json` output, never from memory; an entry with a `variable` is a preprocess that sets that template variable), the spec path (`<componentDocs>/<name>/SPEC.md`, if it exists), the page URL if any (the perf and a11y agents then also run their runtime checks), and the instruction to return their JSON block. By default reviewers judge **whole files** (this is a component review); with `--changed-only` tell them to judge only lines changed on the branch (`fe_scan.py --base auto`).
4. **Merge and report** exactly as in Mode: review steps 4–6, with slug = the component name, `mode: "component"`, and `files` = the resolved list.
5. **Offer fix**: `AskUserQuestion`: "Fix the N auto-fixable findings now?" with the options Fix now / Show me first / Not now. On "Fix now", run **Mode: fix** with this report, then re-run only the scan (not the agents) to show before/after.
6. **Screenshots and runtime checks** (only when a page URL is given, see the page URL order above): run Playwright with the Node from `screenshotNode` (Node 20+). Use the three breakpoints from `screenshotWidths` (default `390,768,1440`), and pass the report folder of this run so the checks are kept with the review:
   `node .claude/skills/frontend/scripts/playwright_check.mjs <url> <componentDocs>/<slug> --widths <widths> --chrome <screenshotChrome> --report-dir <reportsDir>/<slug>-<YYYY-MM-DD> --scope "<component root selector>"`
   Popups (age gates, cookie banners, chat widgets) are closed first with `pagePrep` from the config; if `summary.md` shows an **overlay** WARN, add the named element's button to `pagePrep.click` (or the element to `pagePrep.hide`), tell the user, and run again. This writes exactly three final images, `screenshots/mobile.png`, `tablet.png` and `desktop.png`, and replaces the previous ones; any other PNG in that folder is removed. It also writes `checks.json` (console errors, failed requests, axe violations, and LCP per width: the average of three loads plus each sample) into the report folder. Each axe violation lists the failing elements (`targets`, up to 25 selectors) and a `summary` of the first failure. Always pass `--scope` with the component's root class (for example `.common-pledge`): axe still scans the whole page, but each violation gets `scopeNodes`, the count inside the component, and each width gets `scopeFound`. The run summary then fails only on problems inside the component, reports problems elsewhere on the page (site header, footer) as WARN, and fails if the component is not on the page at all. Then run the interaction checks on the same URL: `node .claude/skills/frontend/scripts/interactions.mjs <url> --chrome <screenshotChrome> --report-dir <reportsDir>/<slug>-<YYYY-MM-DD>`. It finds the timeline tabs, the resource carousel and the accordion on the page and exercises only those; it writes `interactions.json`. A failed interaction is a finding (fix it); a skipped one is reported as skipped. If the packages are missing, it exits with code 3: run `npm --prefix .claude/skills/frontend/scripts install` and retry. Do not capture the whole site; use the page that renders the component.
7. **Regression**: `python3 .claude/skills/frontend/scripts/regression.py <slug>`. It compares the three final images with the hidden `.baseline/` folder. The first capture becomes the baseline. On a later run, any changed width is reported; ask (`AskUserQuestion`): accept as the new baseline (`regression.py <slug> --accept`), or fix the regression. Never accept silently. Without Pillow the check is an exact byte compare, which the result says.
8. **Registry update**: `python3 .claude/skills/frontend/scripts/component_registry.py upsert "<slug>" --figma-url <url> --files <comma-separated files> --variants <variants> --status <built|updated|reviewed> --note "<one line: what changed and why>"`. Run it after every build, change or review. Variants come from the Figma component set (or the SDC variants); if there are none, omit the flag. To drop a component that no longer exists in the project, run `component_registry.py remove "<slug>" --yes`; it deletes the notes too, so confirm with the user first.
9. **Component doc**: `python3 .claude/skills/frontend/scripts/component_doc.py <slug> --report <the report .json from step 4>`. Accessibility violations from `checks.json` are shown as **NEW** or **GREW** (not in the project's known list, or more elements than accepted) and as **known** (listed with their note, never removed). This writes one folder per component, `<componentDocs>/<slug>/README.md`, with the summary for stakeholders, Figma node, files, usage, screenshots and regression status, review results and change history. Never edit the README by hand; change the registry or re-run.
10. **Run summary** (always, after steps 6 to 9): `python3 .claude/skills/frontend/scripts/run_summary.py <reportsDir>/<slug>-<YYYY-MM-DD> --component <slug>`. It writes `summary.md` next to the report, with one row per check: PASS, FAIL, WARN or SKIPPED, the type of problem (component defect, workflow failure, environment, known issue, outside component), NEW, KNOWN or GREW for accessibility, the failing elements, and the LCP samples and average. Show that summary to the user. A FAIL is never shown as known.
11. **Handoff** (last thing you say): a short paste-ready block for the manager or client: what changed, the status, the test page (created or reused, node id, URL), the open items, the regression result, and the link to the README. Plain language, no file-by-file detail. Then end with the one-line next step the user should take.

## Mode: build

`/frontend build <figma-url> [--yes] [--with-backend]`: **one command does everything**, with one approval (the plan). Follow `references/figma-build.md` end to end.

**Backend is read-only unless the user passes `--with-backend`** (or the config has `"backend": {"mode": "create"}`). By default the build reads the existing types with `backend.py --inspect`, builds only frontend files on top of them (for SDC: `component.yml`, Twig, CSS, JS, adapter template), and lists any missing field as a backend dependency. Never create or change config in that mode; `backend.py` refuses anyway (exit 3).

1. **Fetch** the Figma node (MCP, or `figma_fetch.py` with `FIGMA_API_KEY` when the MCP is missing or returns 403) and export its icons and images (`--export`).
2. **Analyse** the layers, layout, variants and interactions.
3. **Token map** against the project's tokens.
4. **Plan**: `backend.py --inspect` to read the existing fields, then write `SPEC.md` (with the field mapping and any backend dependencies) and `content.json` (Figma texts and assets in the existing fields); with `--with-backend` also `backend.json` and a dry run. Then the **only** `AskUserQuestion` (skipped with `--yes`).
5. **Backend**: only with `--with-backend`: `backend.py <work>/backend.json --allow-create` creates the missing types and fields and exports only that config. Otherwise skipped.
6. **Test page**: `test_node.py <type> --content <work>/content.json --report-dir <reportsDir>/<slug>-<YYYY-MM-DD>` creates the page (or reuses the existing one) with the Figma content, registers its URL, and records created/reused, node id and URL for the report.
7. **Code, build, cache clear.**
8. **Measured Figma comparison** (`fe-visual-qa` + `visual_diff.py`, `matchPercent` per width), fixed and re-measured up to 2 rounds without asking.
9. **Reviews** in the same batch as 8, auto-fixes applied.
10. **Browser checks, regression baseline, registry, README, summary, handoff** (component mode steps 6 to 11).

Never tell the user to run a script themselves; run it. Stop only for a conflict, a step that fails twice, or the design decisions collected for the end.

> Follow `newComponents`: in a legacy theme (`legacy`) **never generate SDC** unless the user explicitly asks; use the template + Sass + JS + library pattern. In an SDC theme (`sdc`) **never add legacy per-component libraries**; build `components/<name>/` and a thin adapter template.

## Mode: review

1. **Collect files**: with `--changed` or no paths, run `python3 .claude/skills/frontend/scripts/changed_files.py`, which lists uncommitted and branch-changed frontend files, skipping compiled output. Otherwise use the given paths (expand directories with Glob). If there are none, say so and stop.
2. **Fast scan**: `python3 .claude/skills/frontend/scripts/fe_scan.py --base auto <files>`. This reports only lines changed on this branch; use `--all-lines` instead when the user asks for a full-file audit. If any `.twig` files are in the list, also run `python3 .claude/skills/frontend/scripts/twig_lint.py <twig files>`. It uses whichever lint command the site's Drush has (`twig:lint`, else Twig Tweak's `twig-tweak:validate`). A syntax error (exit 1) is a critical finding. Exit 3 means no lint command on this site: report it as SKIPPED, never as a pass.
3. **Parallel reviewers**: in a **single message**, launch three `Agent` calls (for many files, group them per component first with `component_files.py` so each reviewer gets the related files together):
   - `fe-a11y-reviewer`, `fe-perf-reviewer` and `fe-standards-reviewer`
   - Give each one: the stack, theme path, exact file list, the spec path if this came from build mode, and the URL if one is known. Tell them to return their JSON block.
4. **Merge**: parse the three JSON blocks plus the scan. Dedupe findings with the same file, line and issue (keep the higher severity and note both sources). Sort by critical → major → minor. Drop low-confidence findings you can't confirm by reading the line yourself.
5. **Report (mandatory, two files)**: first write the merged findings to `<reportsDir>/<slug>-<YYYY-MM-DD>/report.json` (one folder per component and date; the folder keeps the report, its Markdown and any screenshots together) in the shape documented at the top of `scripts/render_report.py` (every finding has severity, area, ref, file, line, issue, fix, autoFixable, sources). Then run `python3 .claude/skills/frontend/scripts/render_report.py <that.json>`, which writes the `.md` report next to it. Never hand-write the `.md`; `fix` mode reads the `.json`.
6. **Reply**: a short summary (counts per area, the top 5 issues with `file:line`), the report path, and an offer to run `/frontend fix`.

## Mode: audit <url>

1. Check the URL is reachable: `curl -sk -o /dev/null -w '%{http_code}' <url>`. Local DDEV must be running; if it isn't, tell the user `ddev start`.
2. In one message, launch `fe-a11y-reviewer` and `fe-perf-reviewer` with the `url`. If you can map the page to templates (via the theme profile, or the paragraph types the user mentions), also pass those files and launch `fe-standards-reviewer` on them.
3. Merge and report exactly as in review (same files and format, with the Lighthouse scores at the top).

## Mode: fix

1. Load the newest `<reportsDir>/*/report.json` (or `<reportsDir>/*.json` for reports written before the folder layout), or the one named.
2. **Auto-apply** findings where `autoFixable` is true and the fix stays inside project source files (alt/aria/label attributes, `rel="noopener"`, `|t` on strings, `once()` migration, `defer` on library JS, scoping a selector, replacing a literal with an **existing** token).
3. **Ask** with `AskUserQuestion` (batch them, up to 4 per question) for anything that changes the design or content: colours that fail contrast, alt text wording, DOM order, new tokens, removing `!important` that may change rendering.
4. Edit **sources only**. Then ask whether to run the build + cache clear, re-run `fe_scan.py` on the touched files, and show a before/after count.

## Always (also when no mode is invoked but you write frontend code here)

- Put files where `references/stacks/<stack>.md` says; copy the header and pattern of a sibling file.
- Accessibility, performance and standards rules: `references/checklists/*.md`. Apply them while writing, not only in review.
- RTL: if `rtl` is true in the config (or the site has RTL languages), check that nothing breaks when the layout mirrors; with rtlcss, write physical properties and let it flip them, otherwise use logical properties.
- Never install dependencies, never commit, never edit compiled assets.

## Final summary format

```
Mode: build | review | audit | fix
Files created: …   Files changed: …
Findings: a11y C/M/m · perf C/M/m · standards C/M/m (fixed N)
Build: run / pending (`cd <build.cwd> && <build.command>`)   Cache: cleared / pending
Report: <path>
Next: …
```
