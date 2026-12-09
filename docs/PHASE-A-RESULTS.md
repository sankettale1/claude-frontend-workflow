# Phase A results: core workflow hardening

Date: 2026-12-09. Repository: claude-frontend-workflow (branch main).

## Completed activities

- `/frontend` skill: component, build, review, audit and fix modes (existing; SKILL.md brings the review brief in line with the current scripts).
- Reviewer agents: accessibility, performance, standards and visual QA (existing; all four used on real files in Phase B).
- Safety hooks: session context, path and command guards, edit scan, stop gate, notifications (existing).
- Component registry: lookup, upsert, list, and now remove (`remove <name> --yes`, which deletes the notes too).
- Component docs and review reports: one folder per component, report folders named `<component>-<date>`.
- Screenshot regression: baseline on first capture, tolerant diff with Pillow, exact byte fallback.
- Full-page capture over Chrome DevTools, no npm packages. Now scrolls the page before capturing, so scroll-triggered (AOS-style) reveals are visible.
- Project detection: asks for the theme folder when none is found; recognises core-only Drupal docroots.
- Installer: `--dry-run`, which writes nothing; `--force` updates without overwriting the project config.
- Template-variable preprocess detection: `component_files.py` now lists the preprocess function that sets a variable a component's template reads.
- Tests: 24 standard-library tests (one skipped without Pillow).
- Licence (MIT), contributing guide, README updates.

## Tests performed

- `python3 -m unittest discover -s tests`: 24 run, 23 passed, 1 skipped (Pillow image-diff test, Pillow not installed). Last run: OK.
- Installer dry run against a real project (Global.Upstream): detects the hq theme, keeps the existing config, writes nothing.
- Forced sync of `.claude/` into Global.Upstream: the config was unchanged and settings.json merged, with a backup.
- Template-variable detection on a real project: the procurement listing now reports `hq.theme:2210` as the preprocess that sets `procurement_active_filters`. Before the fix it reported nothing.
- Capture with and without the scroll pass, on a local test page with reveal-on-scroll items. Without it, the revealed items are missing from the screenshot; with it, they are present.

## Issues found and fixed

| Issue | Fix |
|---|---|
| Installer guessed the theme and report folder when none was found | Asks for the folder instead; warning in the installer output |
| Core-only Drupal projects detected as static | `find_docroot` recognises `core/core.services.yml` |
| Figma links with `%3A` parsed as `12%3` | Decodes the URL before parsing (found by unit test) |
| `component_doc.py` printed "M" for both major and minor | Distinct letters (C/M/m) |
| Next-step text said "nothing blocking" with major findings open | Majors now block release |
| Component docs dropped findings from files outside the component's list | Component reports keep all findings |
| `component_doc.py --report` crashed on a relative path | Paths resolved first; test added |
| Preprocess variables missed by `component_files.py` | Template-variable detection added; test added |
| Stale registry entries could not be removed | `remove` command added; tests added |
| Screenshots hid scroll-revealed items | Scroll pass before capture; checked visually |
| Review brief written from memory gave a wrong "no preprocess" claim | SKILL.md tells the agent to copy the brief from script output |

## Open items

- The project copy in Global.Upstream was synced before the latest changes (template-variable detection, registry remove, capture scroll pass, SKILL.md brief). It needs one more `install.sh --force` after this work is complete. Not done, per instruction not to change the project yet.
- Installer tests use temporary fixtures. The only real-project run is the dry run and the earlier forced sync.
- Playwright is Phase C and is not started.
- These changes are not committed yet.
