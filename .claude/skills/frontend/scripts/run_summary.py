#!/usr/bin/env python3
"""Write one summary.md for a /frontend run, from the files the run left in its report folder.

Usage:
  python3 .claude/skills/frontend/scripts/run_summary.py <report-folder> [--component <name>]

Reads, when present: report.json (reviewer findings), test-page.json (test node created or
reused, with node id and URL), checks.json (Playwright: accessibility, console, HTTP errors, LCP)
and interactions.json. Writes summary.md next to them.

Statuses:  PASS  FAIL  WARN  SKIPPED  and, for accessibility, NEW  KNOWN  GREW.
Categories, so a failure is never mistaken for another kind of problem:
  component defect      the component does not behave or meet a rule
  workflow failure      a check that should have produced a file did not
  environment           the check could not run here (no URL, no packages, no site)
  known issue           an inherited problem listed in .claude/frontend-known-issues.json
  outside component     with a scope (playwright_check.mjs --scope), a problem elsewhere on the
                        page, such as the site header; reported as WARN, not as a component FAIL

Known issues are shown with their note. They are never counted as passing.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import known_issues  # noqa: E402
from fe_common import project_root  # noqa: E402


def read(path):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return None


def cell(s):
    return str(s if s is not None else '').replace('|', '\\|').replace('\n', ' ')


def split_by_scope(violations):
    inside, outside = [], []
    for v in violations:
        n_in = v.get('scopeNodes', 0) or 0
        n_out = (v.get('nodes', 0) or 0) - n_in
        within = v.get('scopeTargets') or []
        if n_in:
            inside.append({**v, 'nodes': n_in, 'targets': within})
        if n_out > 0:
            outside.append({**v, 'nodes': n_out, 'targets': [x for x in v.get('targets') or [] if x not in within]})
    return inside, outside


def describe(items):
    return ', '.join(f"{i['id']} ({i.get('nodes')})" for i in items) or '-'


def first_targets(items, limit=3):
    out = []
    for i in items:
        out.extend(i.get('targets') or [])
    return '; '.join(out[:limit])


def accessibility_rows(checks, known):
    rows = []
    scope = checks.get('scope')
    for label, w in (checks.get('widths') or {}).items():
        width = w.get('width')
        violations = w.get('axeViolations', [])
        if scope and w.get('scopeFound') is False:
            rows.append((f'{width}px component on page', 'FAIL', 'environment',
                         f'{scope} is not on the page: the test page does not render the component'))
        component, page = split_by_scope(violations) if scope else (violations, [])
        classified = known_issues.classify(component, known, checks.get('component'))
        new = [i for i in classified if i['status'] in ('new', 'grew')]
        kn = [i for i in classified if i['status'] == 'known']
        if new:
            status, cat = 'FAIL', 'component defect'
        elif kn:
            status, cat = 'KNOWN', 'known issue'
        else:
            status, cat = 'PASS', ''
        where = f' in {scope}' if scope else ''
        detail = f'NEW/GREW{where}: {describe(new)}; known: {describe(kn)}'
        if new and first_targets(new):
            detail += f'; elements: {first_targets(new)}'
        if not (scope and w.get('scopeFound') is False):
            rows.append((f'{width}px accessibility', status, cat, detail))
        if page:
            page_classified = known_issues.classify(page, known, checks.get('component'))
            page_new = [i for i in page_classified if i['status'] in ('new', 'grew')]
            page_known = [i for i in page_classified if i['status'] == 'known']
            rows.append((f'{width}px accessibility outside component',
                         'WARN' if page_new else 'KNOWN', 'outside component' if page_new else 'known issue',
                         f'outside {scope}: {describe(page_new)}; known: {describe(page_known)}'
                         + (f'; elements: {first_targets(page_new)}' if page_new else '')))
        console = len(w.get('consoleErrors', []))
        http = w.get('httpErrors', [])
        if console or http:
            rows.append((f'{w.get("width")}px console and HTTP', 'WARN', 'environment' if http else '',
                         f'{console} console error(s); {len(http)} HTTP error(s)'
                         + (': ' + '; '.join(h.split(' ', 1)[-1] for h in http[:3]) if http else '')))
    return rows


def test_page_rows(page, checks):
    if page:
        verb = 'created' if page.get('action') == 'created' else 'reused existing'
        detail = f"{verb} node {page.get('nid')} ({page.get('type')}); content: {page.get('content')}; {page.get('url')}"
        langs = page.get('translations') or {}
        if langs:
            detail += '; ' + ', '.join(f'{k}: {v}' for k, v in langs.items())
        return [('test page', 'PASS', '', detail)]
    url = (checks or {}).get('url')
    if url:
        return [('test page', 'PASS', '', f'page given for this run (no test node record): {url}')]
    return [('test page', 'SKIPPED', 'environment', 'no test page and no page URL for this run')]


def prep_rows(checks):
    rows = []
    hint = ('add its accept/close button to pagePrep.click (or the element to pagePrep.hide) '
            'in .claude/frontend.config.json')
    for label, w in (checks.get('widths') or {}).items():
        width = w.get('width')
        prep = w.get('pagePrep') or {}
        if prep.get('clicked') or prep.get('hidden'):
            done = [f'clicked {", ".join(prep["clicked"])}'] if prep.get('clicked') else []
            done += [f'hid {", ".join(prep["hidden"])}'] if prep.get('hidden') else []
            rows.append((f'{width}px page prep', 'PASS', '', '; '.join(done)))
        if prep.get('missing'):
            rows.append((f'{width}px page prep', 'WARN', 'environment',
                         f'pagePrep.click not found on the page: {", ".join(prep["missing"])}'))
        overlays = w.get('overlays') or []
        if overlays:
            shown = ', '.join(f'{o.get("selector")} ({o.get("coversPercent")}%)' for o in overlays[:3])
            rows.append((f'{width}px overlay', 'WARN', 'environment',
                         f'still covering the screen: {shown}; screenshots and accessibility results '
                         f'may show it instead of the component; {hint}'))
    return rows


def lcp_rows(checks):
    rows = []
    for label, w in (checks.get('widths') or {}).items():
        samples = w.get('lcpSamples') or []
        if w.get('lcpMs') is None:
            rows.append((f'{w.get("width")}px LCP', 'SKIPPED', 'environment', 'no valid LCP sample'))
        else:
            shown = ', '.join('-' if x is None else str(x) for x in samples)
            rows.append((f'{w.get("width")}px LCP', 'PASS', '',
                         f'average {w["lcpMs"]} ms of {len(samples)} loads: {shown} ms'))
    return rows


def interaction_rows(inter):
    rows = []
    for r in inter.get('results', []):
        label = f"{r.get('width')}px {r['name']}"
        if r['status'] == 'passed':
            rows.append((label, 'PASS', '', ' -> '.join(r.get('steps', [])[:1]) or 'passed'))
        elif r['status'] == 'failed':
            rows.append((label, 'FAIL', 'component defect', r.get('message', '')))
        else:
            rows.append((label, 'SKIPPED', 'environment', r.get('message', 'skipped')))
    if not inter.get('results'):
        rows.append(('interactions', 'SKIPPED', 'environment', 'no interactive components on this page'))
    return rows


def write(folder, component):
    folder = Path(folder)
    root = project_root()
    try:
        known = known_issues.load(root)
    except known_issues.KnownIssuesError as err:
        sys.exit(f'run_summary: {err}')
    report = read(folder / 'report.json') or {}
    checks = read(folder / 'checks.json')
    inter = read(folder / 'interactions.json')
    if checks is not None:
        checks['component'] = component
    name = component or report.get('title') or folder.name

    lines = [f'# Frontend run: {name}', '',
             f'- **Report folder:** `{folder}`',
             f'- **Date:** {(checks or inter or report or {}).get("date", "?")}',
             f'- **URL:** {(checks or inter or report or {}).get("url") or "none: runtime checks skipped"}', '']

    findings = report.get('findings', [])
    lines += ['## Reviews (static)', '']
    if report:
        by = {}
        for f in findings:
            by.setdefault(f.get('area', '?'), [0, 0, 0])
            idx = {'critical': 0, 'major': 1, 'minor': 2}.get(f.get('severity'), 2)
            by[f['area']][idx] += 1
        lines += ['| Area | Critical | Major | Minor |', '|---|---|---|---|']
        for area, c in sorted(by.items()):
            lines.append(f'| {cell(area)} | {c[0]} | {c[1]} | {c[2]} |')
        lines += ['', f"Files reviewed: {len(report.get('files', []))}. Full list: `report.md`.", '']
    else:
        lines += ['SKIPPED: no report.json in this folder (reviews not run).', '']

    rows = test_page_rows(read(folder / 'test-page.json'), checks)
    if checks is not None:
        rows += prep_rows(checks)
        rows += accessibility_rows(checks, known)
        rows += lcp_rows(checks)
    else:
        rows.append(('Playwright checks', 'SKIPPED', 'environment',
                     'not run: no page URL, or the Playwright packages are missing (see the run output)'))
    rows += interaction_rows(inter) if inter is not None else [
        ('interactions', 'SKIPPED', 'environment', 'not run: no page URL, or the packages are missing')]

    lines += ['## Runtime checks', '', '| Check | Status | Type | Detail |', '|---|---|---|---|']
    for label, status, cat, detail in rows:
        lines.append(f'| {cell(label)} | {status} | {cat or "-"} | {cell(detail)} |')
    lines.append('')

    lines += ['## Screenshots', '']
    lines.append('Final screenshots are in the component folder (mobile, tablet, desktop). Regression is in its `.baseline/regression.json`.')
    lines.append('')

    failing = [r for r in rows if r[1] == 'FAIL']
    lines += ['## Summary', '']
    lines.append(f'- Checks: {len(rows)}; PASS {sum(r[1] == "PASS" for r in rows)}, '
                 f'FAIL {len(failing)}, WARN {sum(r[1] == "WARN" for r in rows)}, '
                 f'SKIPPED {sum(r[1] == "SKIPPED" for r in rows)}, KNOWN {sum(r[1] == "KNOWN" for r in rows)}')
    lines.append('- Failures are component defects unless marked otherwise. Environment and workflow problems are marked as such.')
    lines.append('- A FAIL is never converted to KNOWN here: known issues are listed only as known.')
    out = folder / 'summary.md'
    out.write_text('\n'.join(lines) + '\n')
    print(out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--component')
    args = ap.parse_args(argv)
    return write(args.folder, args.component)


if __name__ == '__main__':
    sys.exit(main())
