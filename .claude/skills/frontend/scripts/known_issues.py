#!/usr/bin/env python3
"""Separate inherited accessibility problems from new ones, without hiding any of them.

Known issues live in the project: .claude/frontend-known-issues.json

  {
    "accessibility": [
      {
        "rule": "color-contrast",            axe rule id (required)
        "note": "Site-wide text contrast below 4.5:1 from the theme palette; not fixed yet.",
        "maxNodes": 9,                        optional: the count recorded when it was accepted
        "components": ["card-featured"],      optional: only these components (default: all)
        "recorded": "2026-12-24"              optional: when it was accepted
      }
    ]
  }

Classification of each axe violation from checks.json:
  new    the rule is not in the known list (or the component is not in its scope)
  known  the rule is known and the number of affected elements is not above maxNodes
  grew   the rule is known, but more elements fail than when it was accepted

Known violations are never removed from reports: they are listed under "known", with
their note, so reviewers still see them. Every entry must have a note.

Usage:
  known_issues.py list                       show the known issues of this project
  known_issues.py check <checks.json> [--component <slug>]   classify one run
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import project_root  # noqa: E402

FILE = '.claude/frontend-known-issues.json'


class KnownIssuesError(Exception):
    pass


def path_for(root):
    return Path(root) / FILE


def load(root):
    p = path_for(root)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
    except ValueError as err:
        raise KnownIssuesError(f'{p} is not valid JSON ({err})') from err
    entries = data.get('accessibility', [])
    for i, e in enumerate(entries):
        if not e.get('rule') or not str(e.get('note', '')).strip():
            raise KnownIssuesError(f'{p}: entry {i} needs a "rule" and a non-empty "note"')
    return entries


def applies(entry, component):
    scope = entry.get('components')
    return not scope or component in scope


def classify(axe, known, component=None):
    """Return one dict per axe violation, with 'status' and the note when known."""
    out = []
    for v in axe or []:
        match = next((k for k in known if k['rule'] == v.get('id') and applies(k, component)), None)
        item = dict(v)
        if match is None:
            item['status'] = 'new'
        elif match.get('maxNodes') is not None and v.get('nodes', 0) > match['maxNodes']:
            item['status'] = 'grew'
            item['note'] = match['note']
            item['maxNodes'] = match['maxNodes']
        else:
            item['status'] = 'known'
            item['note'] = match['note']
        out.append(item)
    return out


def summarise(checks, known, component=None):
    """Per width: the classified violations and counts. Raw checks are not changed."""
    result = {}
    for label, w in (checks.get('widths') or {}).items():
        items = classify(w.get('axeViolations', []), known, component)
        result[label] = {
            'width': w.get('width'),
            'new': [i for i in items if i['status'] == 'new'],
            'known': [i for i in items if i['status'] == 'known'],
            'grew': [i for i in items if i['status'] == 'grew'],
        }
    return result


def cmd_list(root):
    known = load(root)
    if not known:
        print(f'no known issues recorded in {FILE}')
        return 0
    for k in known:
        scope = ', '.join(k['components']) if k.get('components') else 'all components'
        cap = f", accepted at {k['maxNodes']} element(s)" if k.get('maxNodes') is not None else ''
        print(f"{k['rule']} ({scope}){cap}: {k['note']}")
    return 0


def cmd_check(root, checks_path, component):
    checks = json.loads(Path(checks_path).read_text())
    for label, s in summarise(checks, load(root), component).items():
        print(f"{label} ({s['width']}px): {len(s['new'])} new, {len(s['known'])} known, {len(s['grew'])} grew")
        for item in s['new'] + s['grew']:
            print(f"  [{item['status']}] {item['id']} ({item.get('nodes')} element(s)): {item.get('help', '')}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    p = sub.add_parser('check')
    p.add_argument('checks')
    p.add_argument('--component')
    args = ap.parse_args(argv)
    root = project_root()
    try:
        if args.cmd == 'list':
            return cmd_list(root)
        return cmd_check(root, args.checks, args.component)
    except KnownIssuesError as err:
        print(f'known issues: {err}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
