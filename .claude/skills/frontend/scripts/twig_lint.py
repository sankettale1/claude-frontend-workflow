#!/usr/bin/env python3
"""Check Twig templates for syntax errors with whatever lint command the site's Drush has.

Usage:
  python3 .claude/skills/frontend/scripts/twig_lint.py <template-or-folder> [...] [--json]

Sites differ: some have `drush twig:lint`, others only Twig Tweak's `drush twig-tweak:validate`
(alias `twig-validate`). This script asks Drush which commands exist and uses the first of:
  twig:lint, twig-tweak:validate, twig-validate
Runs through `ddev drush` when the project has .ddev, otherwise `drush`. Paths are relative to
the project root; they are passed to Drush as absolute paths (inside the DDEV container for
`ddev drush`), because Drush runs from the docroot.

Exit codes: 0 all valid, 1 syntax error found, 2 bad arguments, 3 skipped (no Drush, or no lint
command on this site). A skip is reported as SKIPPED with the reason, never as a pass.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import project_root  # noqa: E402

CANDIDATES = ['twig:lint', 'twig-tweak:validate', 'twig-validate']
ANSI = re.compile(r'\x1b\[[0-9;]*m')


def drush(root):
    if (Path(root) / '.ddev').is_dir() and shutil.which('ddev'):
        return ['ddev', 'drush']
    if shutil.which('drush'):
        return ['drush']
    return None


def available(cmd, root):
    result = subprocess.run(cmd + ['list', '--format=json'], cwd=root, capture_output=True, text=True)
    names = set()
    if result.returncode == 0:
        try:
            data = json.loads(result.stdout)
            for c in data.get('commands', []):
                names.add(c.get('name'))
                names.update(c.get('aliases') or [])
        except ValueError:
            pass
    if not names:
        plain = subprocess.run(cmd + ['list'], cwd=root, capture_output=True, text=True)
        names = set(re.findall(r'^\s+([a-z][\w:-]+)', ANSI.sub('', plain.stdout), re.M))
        names.update(re.findall(r'\(([\w:-]+)\)', ANSI.sub('', plain.stdout)))
    return next((c for c in CANDIDATES if c in names), None)


def lint(paths, root=None):
    root = Path(root or project_root())
    cmd = drush(root)
    if not cmd:
        return {'status': 'SKIPPED', 'reason': 'Drush was not found (no DDEV project and no drush on PATH).',
                'results': []}
    command = available(cmd, root)
    if not command:
        return {'status': 'SKIPPED', 'reason': 'This site has no Twig lint command (twig:lint or '
                'twig-tweak:validate). Install the Twig Tweak module to enable it.', 'results': []}
    results = []
    for p in paths:
        target = '/var/www/html/' + Path(p).as_posix() if cmd[0] == 'ddev' else str((root / p).resolve())
        run = subprocess.run(cmd + [command, target], cwd=root, capture_output=True, text=True)
        output = ANSI.sub('', (run.stdout or '') + (run.stderr or '')).strip()
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        results.append({'path': p, 'ok': run.returncode == 0,
                        'message': lines[-1] if run.returncode == 0 and lines else '\n'.join(lines[:8])})
    status = 'PASS' if all(r['ok'] for r in results) else 'FAIL'
    return {'status': status, 'command': ' '.join(cmd + [command]), 'results': results}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    root = Path(project_root())
    missing = [p for p in args.paths if not (root / p).exists()]
    if missing:
        print('twig_lint: not found (paths are relative to the project root): ' + ', '.join(missing),
              file=sys.stderr)
        return 2
    report = lint(args.paths, root)
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        if report['status'] == 'SKIPPED':
            print(f"twig_lint: SKIPPED: {report['reason']}")
        else:
            print(f"twig_lint: using {report['command']}")
            for r in report['results']:
                print(f"  {'OK  ' if r['ok'] else 'FAIL'} {r['path']}" + ('' if r['ok'] else f"\n    {r['message']}"))
            print(f"twig_lint: {report['status']}")
    return {'PASS': 0, 'FAIL': 1, 'SKIPPED': 3}[report['status']]


if __name__ == '__main__':
    sys.exit(main())
