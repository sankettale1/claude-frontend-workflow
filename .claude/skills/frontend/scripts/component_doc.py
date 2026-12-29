#!/usr/bin/env python3
"""Write one self-contained documentation folder per component.

Output (per project, configurable with "componentDocs" in frontend.config.json):
  <componentDocs>/<component>/README.md          the single file people read
  <componentDocs>/<component>/screenshots/        mobile.png, tablet.png, desktop.png (final only)
  <componentDocs>/<component>/.baseline/          accepted screenshots and regression.json (hidden)

Default <componentDocs> is <theme.path>/docs/components, or docs/components when no theme
is configured. The README is regenerated from the registry, the latest review report and
the screenshot regression result, so it never goes stale by hand.

Usage:
  component_doc.py <name> [--report path.json]
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import load_config, project_root  # noqa: E402
from component_registry import load as load_registry, slug  # noqa: E402
import known_issues  # noqa: E402

SHOT_ORDER = ['mobile', 'tablet', 'desktop']


def docs_root(root, cfg):
    if cfg.get('componentDocs'):
        return Path(root) / cfg['componentDocs']
    theme = (cfg.get('theme') or {}).get('path')
    return Path(root) / theme / 'docs' / 'components' if theme else Path(root) / 'docs' / 'components'


def latest_report(root, cfg):
    d = Path(root) / cfg['reportsDir'] if cfg.get('reportsDir') else None
    if not d or not d.is_dir():
        return None
    # Reports live in <reportsDir>/<component>-<date>/report.json (flat *.json still read).
    reports = sorted(d.glob('*/report.json')) + sorted(d.glob('*.json'))
    return reports[-1] if reports else None


def findings_for(report_path, files):
    if not report_path:
        return None, []
    data = json.loads(Path(report_path).read_text())
    scoped = data.get('mode') == 'component'
    mine = [f for f in data.get('findings', []) if scoped or f.get('file') in files or not files]
    return data, mine


def counts(findings):
    out = {}
    for f in findings:
        out.setdefault(f.get('area', 'other'), {}).setdefault(f.get('severity', 'minor'), 0)
        out[f['area']][f['severity']] += 1
    return out


SEV_LETTER = {'critical': 'C', 'major': 'M', 'minor': 'm'}


def fmt_counts(c):
    if not c:
        return 'none'
    return ', '.join(f"{area} {SEV_LETTER.get(sev, '?')}{n}" for area, sevs in sorted(c.items())
                     for sev, n in sorted(sevs.items(), key=lambda kv: list(SEV_LETTER).index(kv[0])
                                          if kv[0] in SEV_LETTER else 9))


def screenshot_section(shots_dir, regression):
    pngs = sorted(shots_dir.glob('*.png'), key=lambda p: SHOT_ORDER.index(p.stem) if p.stem in SHOT_ORDER else 9)
    rows = []
    for png in pngs:
        state = (regression or {}).get(png.name, {}).get('result', 'no baseline')
        rows.append(f"| {png.stem} | ![{png.stem}](screenshots/{png.name}) | {state} |")
    if not rows:
        return ['_No screenshots yet. Run `/frontend <component> --url <page>` on a page that renders it._']
    return ['| View | Screenshot | vs baseline |', '|---|---|---|', *rows]


def checks_summary(report_path, component=None, known=None):
    if not report_path:
        return []
    folder = Path(report_path).parent
    lines = []
    checks = folder / 'checks.json'
    if checks.exists():
        data = json.loads(checks.read_text())
        summary = known_issues.summarise(data, known or [], component)
        lines += ['', f"**Runtime checks** (Playwright, {data.get('date', '?')}):"]
        for label, w in (data.get('widths') or {}).items():
            s = summary.get(label, {'new': [], 'known': [], 'grew': []})
            line = f"- {label} ({w.get('width')}px): {len(w.get('consoleErrors', []))} console error(s), " \
                   f"accessibility: {len(s['new'])} new, {len(s['grew'])} grew, {len(s['known'])} known"
            samples = w.get('lcpSamples')
            if w.get('lcpMs'):
                line += f", LCP {w['lcpMs']} ms" + (f" (average of {', '.join(str(x) for x in samples if x)})" if samples else '')
            lines.append(line)
            for item in s['new'] + s['grew']:
                lines.append(f"  - {'NEW' if item['status'] == 'new' else 'GREW'}: {item['id']} "
                             f"({item.get('nodes')} element(s)): {item.get('help', '')}")
            for item in s['known']:
                lines.append(f"  - known: {item['id']} ({item.get('nodes')} element(s)); {item.get('note', '')}")
    inter = folder / 'interactions.json'
    if inter.exists():
        data = json.loads(inter.read_text())
        lines += ['', f"**Interaction checks** ({data.get('date', '?')}):"]
        for r in data.get('results', []):
            where = f"{r['width']}px " if r.get('width') else ''
            lines.append(f"- {where}{r['name']}: {r['status']}" + (f" ({r['message']})" if r.get('message') else ''))
    return lines


def known_for(root):
    try:
        return known_issues.load(root)
    except known_issues.KnownIssuesError as err:
        raise SystemExit(f'component_doc: {err}')


def test_page_line(entry):
    if not entry.get('testUrl'):
        return 'none yet'
    parts = [f"node {entry['testNid']}" if entry.get('testNid') else 'page']
    if entry.get('testAction'):
        parts.append(f"{entry['testAction']} on {entry.get('testUpdated', '?')}")
    if entry.get('testType'):
        parts.append(f"type `{entry['testType']}`")
    line = ', '.join(parts) + f": {entry['testUrl']}"
    if entry.get('testContent'):
        line += f" (content: {entry['testContent']})"
    return line


def build(root, cfg, name, report_path=None):
    key = slug(name)
    entry = load_registry(root)['components'].get(key)
    if not entry:
        raise SystemExit(f'{key}: not in the registry. Run the build/review first.')

    folder = docs_root(root, cfg) / key
    shots = folder / 'screenshots'
    shots.mkdir(parents=True, exist_ok=True)
    regression = None
    reg_file = folder / '.baseline' / 'regression.json'
    if reg_file.exists():
        regression = json.loads(reg_file.read_text())

    report_path = Path(report_path).resolve() if report_path else latest_report(root, cfg)
    if report_path:
        report_path = Path(report_path).resolve()
    report, mine = findings_for(report_path, entry.get('files', []))
    crit = [f for f in mine if f.get('severity') == 'critical']
    regressed = [k for k, v in (regression or {}).items() if v.get('result') == 'changed']
    figma = entry.get('figma') or {}
    report_rel = ''
    if report_path:
        try:
            report_rel = str(report_path.relative_to(Path(root).resolve()))
        except ValueError:
            report_rel = str(report_path)
    if regressed:
        regression_line = f"{len(regressed)} screenshot(s) changed since baseline: {', '.join(regressed)}"
    else:
        regression_line = 'no change since baseline' if regression else 'not checked yet'
    majors = [f for f in mine if f.get('severity') == 'major']
    if crit:
        next_line = 'fix the critical items first.'
    elif majors:
        next_line = f'fix the {len(majors)} major item(s) before release.'
    elif regressed:
        next_line = 'check the changed screenshots; accept them as the new baseline or fix the regression.'
    elif mine:
        next_line = 'nothing blocking; review the items below before release.'
    else:
        next_line = 'nothing open from the last review.'

    handoff = [
        f"**Status:** {entry.get('lastStatus', 'built')} on {entry.get('lastDate', '?')}.",
        f"**Open review items:** {fmt_counts(counts(mine))}" + (f" ({len(crit)} critical)" if crit else ''),
        f"**Visual regression:** {regression_line}.",
        f"**Next:** {next_line}",
    ]
    files = entry.get('files', [])
    file_lines = [f"- `{f}`" for f in files] or ['- _No files recorded._']
    usage_lines = ([f"- {u}" for u in entry['usedBy']] if entry.get('usedBy')
                   else ['- _Not recorded. Run the resolver to fill this in._'])

    lines = [
        f"# {key}",
        '',
        f"_Last updated {date.today()} · generated by `/frontend`. Edit the registry or re-run the skill to refresh this file._",
        '',
        '## Summary for stakeholders',
        '',
        *[f'- {h}' for h in handoff],
        '',
        '## Design',
        '',
        f"- **Figma:** {figma.get('url', 'not linked')}" + (f" (node `{figma['nodeId']}`)" if figma.get('nodeId') else ''),
        f"- **Variants:** {', '.join(entry.get('variants', [])) or 'none recorded'}",
        f"- **Test page:** {test_page_line(entry)}",
        '',
        '## Implementation',
        '',
        *file_lines,
        '',
        '## Usage',
        '',
        *usage_lines,
        '',
        '## Screenshots',
        '',
        *screenshot_section(shots, regression),
        *checks_summary(report_path, key, known_for(root)),
        '',
        '## Review results',
        '',
    ]
    if report:
        lines += [f"Source: `{report_rel}` ({report.get('date', '?')}).", '']
        if mine:
            lines += ['| Severity | Area | File:line | Issue | Fix |', '|---|---|---|---|---|']
            for f in sorted(mine, key=lambda x: ['critical', 'major', 'minor'].index(x.get('severity', 'minor'))):
                loc = f"`{f.get('file')}:{f.get('line', '?')}`"
                lines.append(f"| {f.get('severity')} | {f.get('area')} | {loc} | "
                             f"{str(f.get('issue', '')).replace('|', chr(92) + '|')} | "
                             f"{str(f.get('fix', '')).replace('|', chr(92) + '|')} |")
        else:
            lines.append('No open findings for this component.')
        if report.get('lighthouse'):
            lh = report['lighthouse']
            lines += ['', '**Lighthouse:** ' + ' · '.join(f"{k} {v}" for k, v in lh.items())]
    else:
        lines.append('_No review report yet. Run `/frontend <component>`._')
    lines += ['', '## Change history', '']
    lines += [f'- {n}' for n in entry.get('notes', [])] or ['- _No changes recorded yet._']
    lines.append('')

    readme = folder / 'README.md'
    readme.write_text('\n'.join(lines))
    print(f'doc: {readme.relative_to(root)}')
    return readme


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name')
    ap.add_argument('--report')
    args = ap.parse_args()
    root = project_root()
    build(root, load_config(root), args.name, args.report)
    return 0


if __name__ == '__main__':
    sys.exit(main())
