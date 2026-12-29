# Build mode: Figma → working component, in one command

`/frontend build <figma-url> [--yes] [--with-backend]` (and `/frontend <name> <figma-url>` for a component that does not exist yet) runs **every step below in one go**: design, backend, test page, code, build, comparison with Figma, reviews, fixes, browser checks, docs. The user never runs a second command (no separate backend, test-node, build or screenshot command).

There is **one approval**, the plan (step 4). `--yes` skips it. After it, do not stop to ask. Stop only for:
- a conflict the scripts report (for example a field name already used with another type): nothing was written; rename it in `backend.json` yourself and dry-run again, and ask only if no sensible name exists
- a step that fails twice: report it, keep the results so far, and continue with the steps that do not depend on it
- design or content decisions found by the reviews (contrast colour changes, alt text wording): collect them and ask **once, at the end**

The output follows the project's structure: `newComponents: "sdc"` → an SDC folder + a thin adapter template (`stacks/drupal-sdc.md`); `"legacy"` → templates + Sass + JS + libraries.yml (`stacks/drupal-legacy.md`); other stacks → `stacks/detect.md` (skip the Drupal steps 5 and 6).

Read first (skip any that are missing): `.claude/docs/simplified-mcp-format.md`, `.claude/docs/figma-to-code.md`, `.claude/docs/deviation-rules.md`, and the stack reference chosen in SKILL.md Step 0.2.

**Backend is read-only by default.** Most projects arrive with the paragraph or block types already built, and the frontend developer may not change them. Unless the user passes `--with-backend` or the config has `"backend": {"mode": "create"}`, the build **never changes Drupal config**: it reads the existing fields with `backend.py --inspect` and builds the component on top of them (for SDC: `component.yml`, Twig, CSS, JS and the adapter template that maps the existing fields to props and slots). Anything the design needs that the backend does not have is written down as a **backend dependency**, not created. `backend.py` refuses to write in this mode (exit 3).

Work folder: `<componentDocs>/<name>/` (`componentDocs` defaults to `<theme>/docs/components`). Figma files go in its hidden `.figma/` folder.

## 1. Fetch the design

- Parse the URL: `fileKey` from `/design/<key>/` or `/file/<key>/`, `nodeId` from `node-id=12-345` → `12:345`.
- Use `mcp__framelink-figma-mcp__get_figma_data` when it works. If the MCP is missing or returns 403 (an old key in `.mcp.json`), use the REST API with the `FIGMA_API_KEY` environment variable:
  `python3 .claude/skills/frontend/scripts/figma_fetch.py "<figma-url>" --out <componentDocs>/<name>/.figma`
  It writes `node.json` (the exact values), `summary.json` (colours; fonts with family, weight, size and line height; texts; auto-layout padding, gap and radius per frame; the image and icon nodes with their ids) and `figma-<width>.png`. Exit 2: no token, ask the user to export it in their shell (never in a file). Exit 1: the reason is printed (401/403/404/429).
- Fetch each breakpoint frame (mobile, tablet, desktop siblings) the same way, into the same folder.
- **Export the assets** the design uses, by the node ids in `summary.json` `images`:
  `figma_fetch.py "<figma-url>" --out <...>/.figma --export "12:40=calendar,12:44=lightbulb" --format svg` (photos: `--format png --scale 2`). They land in `.figma/assets/`.

## 2. Analyse

Write down, before any code:
- the element tree (semantic tag per layer: section/h2/p/ul/li/button/a/figure)
- layout per breakpoint (flex/grid, gaps, columns, paddings from `summary.json` `layout`) mapped to the theme grid
- variants and states (colour variants → a list field + modifier or custom property; hover/focus/disabled)
- what is editable content (fields) and what is fixed UI text (`|t`)
- interactions that need JS (carousel, accordion, tabs)

## 3. Token map

Match every colour, font, size, spacing, radius and shadow against the project's tokens (`theme-profile.json.tokens`, the Sass variables partial, `tailwind.config.*` / `@theme`, CSS custom properties):
`exact` → use it · `near` (within the deviation-rules tolerance) → use the token and list it · `missing` → a component-scoped custom property `--<block>-<purpose>`.

## 4. Plan (the only approval)

First read the backend: `python3 .claude/skills/frontend/scripts/backend.py --inspect` lists every paragraph and block type with its fields, view modes, where it can be placed and how many items exist; `--inspect <type> ...` shows only those. Pick the type that renders this design (the user may name it; otherwise match the Figma texts and repeated items to the fields). Map each Figma element to an existing field; elements with no field become fixed text, a prop default, or a backend dependency.

Write these files in the work folder:
1. `SPEC.md`: overview + Figma link, markup outline (BEM block, elements, modifiers), field → Twig mapping (legacy) or props/slots + adapter mapping (SDC), token map, responsive behaviour, accessibility notes, JS behaviour, files to create and to change.
2. **Read-only mode (default):** no `backend.json`. Put the field → markup mapping in `SPEC.md`, and a **Backend dependencies** section listing what is missing (field name, type, why), for whoever owns the backend.
   **`--with-backend` only:** `backend.json`, the types and fields in the format at the top of `scripts/backend.py`. Reuse existing field names where the type matches (`field_title`, `field_body`, ...). Paragraph sites → `"kind": "paragraph"`; Layout Builder sites → `"kind": "block"`.
3. `content.json`: the test page content **taken from the Figma texts and the exported assets**, using the existing field names, in the format at the top of `scripts/test_node.py` (images: `{"file": "<path from project root>/.figma/assets/x.svg", "alt": ""}`). Real Figma text is what makes the measured comparison in step 8 fair. This is local test content only, never config.

With `--with-backend`, run `python3 .claude/skills/frontend/scripts/backend.py <work>/backend.json --dry-run --allow-create`. On a CONFLICT, rename the field in `backend.json` and dry-run again.

Then one `AskUserQuestion` (skipped with `--yes`). Show: component name, the existing type it uses (or, with `--with-backend`, the backend plan lines), the backend dependencies, files to create, the exact entries that will be added to existing files (libraries.yml, .theme), and the token summary (exact/near/missing). Options: **Build it** / Change something / Stop.

From here on, run to the end without asking.

## 5. Backend (only with `--with-backend`)

Read-only mode: skip this step entirely.

`python3 .claude/skills/frontend/scripts/backend.py <work>/backend.json --allow-create`

It creates only what is missing (types, field storages, fields, form and view displays), allows the top paragraph in the host field, grants the view permission to anonymous and authenticated users when `paragraphs_type_permissions` is on, and writes only the touched config items into the project's config folder in git (it prints which). It never changes or deletes existing config. Skip it when the dry run showed only `reuse`.

## 6. Test page

`python3 .claude/skills/frontend/scripts/test_node.py <top type> --content <work>/content.json --report-dir <reportsDir>/<name>-<YYYY-MM-DD>`

It creates the `[FE workflow test]` page, or reuses it when one exists for this type (the paragraph or block on it is replaced with the Figma content), registers its URL for the component, and writes `test-page.json` into the report folder: **created or reused**, node id, URL and where the content came from. `summary.md`, the README and the handoff show it. That URL is the page for steps 8 to 10. For a variant of an existing type, add `--set paragraph_view_mode=<mode>`.

## 7. Code, build, cache

Create the files as the stack reference shows, copying the header, imports and conventions of a sibling. Add the approved entries to existing files (add only; never delete or reorder). Write accessible, performant code from the start (`references/checklists/*`).

Run the theme build and the cache clear from the config (`cd <build.cwd> && PATH=<build.node>:$PATH <build.command>`, then `<cacheClear>`). Build only if `node_modules/` exists; otherwise report the build as pending and still clear the cache. Confirm the compiled files exist.

## 8. Compare with Figma (measured)

Launch `fe-visual-qa` with the test page URL, the component's root selector, the Figma PNGs (`.figma/figma-*.png`) and the work folder. It takes the three final screenshots and measures each Figma frame against a screenshot of the component alone with `visual_diff.py`: `matchPercent` is the share of pixels that look the same (a pixel differs when a colour channel differs by more than 48 of 255), plus `diff.png` and `side-by-side.png`.

Fix mismatches in the **source** (spacing, sizes, colours, order), rebuild, and measure again, **up to 2 rounds, without asking**. Font rendering alone usually leaves 1 to 4% (for example a different font than the design's); say so instead of chasing it.

## 9. Review and fix

In the same message as step 8, launch `fe-a11y-reviewer`, `fe-perf-reviewer` and `fe-standards-reviewer` on all created and changed files (SKILL.md, Mode: review). Merge, write the report, apply every `autoFixable` finding in project source (Mode: fix, step 2) without asking, rebuild once, and re-run `fe_scan.py`.

## 10. Browser checks, docs, summary

Continue with SKILL.md component mode steps 6 to 11 on the test page URL: Playwright checks and interactions, regression baseline, registry upsert, component README, `run_summary.py`, handoff. Put the `matchPercent` per width in the handoff.

Last, ask once about anything collected for the user (design or content decisions from the reviews), as one `AskUserQuestion` with up to 4 questions.
