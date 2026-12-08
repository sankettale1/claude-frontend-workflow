# Objective

Build and validate a reusable, AI-assisted frontend workflow for Drupal projects (legacy and SDC themes), so QED42 frontend developers can go from a Figma design to a reviewed, documented, regression-checked component with one command. Validate it on real project work, improve it from feedback, and contribute the finished workflow to the QED42 Agent Arsenal for wider team use.

The workflow is project-agnostic: it works in any Drupal project, keeps each project's conventions, and stores per-project state (component registry, component docs, review reports) inside that project.

# Current State (what exists)

| Area | Status |
|---|---|
| `/frontend` skill: component, build, review, audit and fix modes | Working. Used on one real component (timeline "option 01"). |
| Reviewer sub-agents: accessibility, performance, standards, visual QA | Working. All three ran on real files; findings were verified and acted on. |
| Hooks: session context, path and command guards, edit scan, stop gate, notifications | Working. |
| Component registry (component → Figma node, files, variants, status) | Working. Tested in a temp project. |
| Component docs (one folder per component: README, screenshots, review, history) | Working. Tested. |
| Screenshot regression (baseline, tolerant diff with Pillow, exact fallback) | Working. Tested. |
| Full-page capture script (Chrome DevTools, no npm packages) | Working on the local DDEV site. |
| Installer and project detection | Fixed in phase A: asks for the theme folder instead of guessing; `--dry-run` added. |
| Tests | Phase A: 22 standard-library unit and end-to-end tests (one skipped without Pillow). |
| Licence and contribution guide | Phase A: MIT `LICENSE` and `CONTRIBUTING.md` added. |

# Planned Activities

## 1. Harden the core (Phase A, 2–3 days)

- Fix project detection so it asks instead of guessing when no theme is found.
- Add `--dry-run` to the installer: it lists what would be copied and changed, and writes nothing.
- Add automated tests (standard-library `unittest`, no extra dependencies) covering the registry, the regression check, the doc generator, the report renderer, and a full run in a sample Drupal project fixture.
- Add `LICENSE` (MIT) and `CONTRIBUTING.md`.
- Bring `SKILL.md` and the README into line with the current behaviour, including the report folder layout.

## 2. Validate on real work (Phase B, 3–4 days)

- Run the workflow on three real components: the timeline variation, the procurement listing, and the strategic cards.
- For each run, record: time spent with the workflow, time spent on the same task before it, issues found, issues fixed, and anything the workflow got wrong.
- Keep a list of gaps and false positives, and fix the top ones.

## 3. Playwright evaluation (Phase C, 2–3 days, decision gate)

- Compare Playwright against the current Chrome DevTools capture on the same pages: screenshot consistency, accessibility scan coverage, and runtime checks (LCP, console errors, interaction).
- Decision rule: integrate Playwright only if it measurably improves accuracy (fewer missed runtime issues, more stable screenshots) without making setup harder for a new developer.
- If integrated: keep the current capture as a zero-install fallback. Generate one test file per component from its spec and registry entry; a human reviews it and commits it. The tests run without the AI model.

## 4. Peer testing (Phase D, 2 days)

- Two or three QED42 developers use the workflow on their own Drupal tickets.
- Collect feedback with a short form: usefulness, accuracy, setup problems, and what they would change.
- Fix the top issues. Re-run the Phase B checks on anything changed.

## 5. Package for the QED42 Agent Arsenal (Phase E, 2 days)

- Setup wizard that asks for paths, the Figma token source (environment variable only, never stored in the repo) and the local site URL.
- Installation and usage guide, with a five-step quickstart and one sample output per command.
- Demo: a short walkthrough on a sample component, with the generated component doc as the example output.
- Final test run, then submission to the Agent Arsenal.

# Guidelines and Validation

- Every AI-generated output is reviewed by the developer before it is used. The workflow prints what it checked and what it did not check, so reviewers know where to look.
- Commits, pushes, comments, ticket updates and status changes stay under the developer's control. The workflow never commits, pushes or merges on its own.
- Figma and other tokens are read from environment variables and are never written to the repository, reports or logs.
- Contributions follow the QED42 Agent Arsenal rules and the Drupal AI contribution policy where they apply, including AI disclosure in any public comment or contribution.
- The workflow uses only free tools: Node, Python, Chrome or Chromium, Pillow (optional), Playwright (if approved in Phase C). Claude Code is the one paid dependency and is required for the AI parts.
- Each phase ends with a short written result: what was tested, what passed, what failed, and what changed.

# Expected Outcomes

- A reusable frontend workflow that covers Figma build, component review, documentation and visual regression in one command.
- Less time spent on component analysis, review writing, screenshot checks and documentation. Measured against the same tasks done without the workflow (Phase B).
- Repeatable results: a fixed test suite, and a sample project that anyone can run.
- A documented workflow in the QED42 Agent Arsenal, with installation and usage guides.
- Measured quality: number of components built or reviewed, number of findings raised and accepted, regressions caught, and peer feedback scores.

# Success Measures

| Measure | Target |
|---|---|
| Time per component (build and review), with versus without the workflow | at least 30% lower with the workflow, on the same kind of task |
| Findings accepted by the developer | at least 70% of raised findings accepted |
| Regressions caught before review | every visual change to an existing component is flagged |
| Peer usefulness rating | average of 4 out of 5 or higher |
| Setup time for a new developer | under 30 minutes, following the guide only |

# Estimated Effort

| Phase | Activity | Estimate |
|---|---|---|
| A | Harden the core: detection fix, installer dry run, tests, licence, documentation | 2–3 days |
| B | Validate on three real components and measure | 3–4 days |
| C | Playwright evaluation and integration if approved | 2–3 days |
| D | Peer testing and fixes | 2 days |
| E | Packaging, guides, demo, Agent Arsenal submission | 2 days |
| | **Total** | **about 11–14 working days** |

Effort already spent (not logged; estimated from commit and file timestamps): about 13–18 hours on the workflow build, registry and docs, timeline validation and testing. Logged time starts from this document.

# Audience

- QED42 frontend and Drupal developers (primary).
- QED42 Agent Arsenal maintainers (for the contribution review).
