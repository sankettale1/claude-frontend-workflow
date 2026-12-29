#!/usr/bin/env python3
"""Check that the /frontend workflow is installed correctly in a project. Writes nothing.

Usage:
  python3 .claude/skills/frontend/scripts/verify_install.py [project-root]
  ./install.sh <project-root> --verify

Each check prints one line: PASS, WARN, FAIL or SKIPPED, with the fix for anything that is
not a pass. Exit code 0 when nothing failed (warnings are allowed), 1 otherwise.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED_SCRIPTS = [
    'fe_common.py', 'detect_project.py', 'component_files.py', 'component_registry.py',
    'component_doc.py', 'regression.py', 'render_report.py', 'known_issues.py', 'test_node.py',
    'test_node.php', 'paragraph_fill.php', 'playwright_check.mjs', 'interactions.mjs', 'page_prep.mjs',
    'package.json', 'verify_install.py', 'run_summary.py', 'figma_fetch.py', 'visual_diff.py', 'twig_lint.py',
    'backend.py', 'backend.php',
]
REQUIRED_AGENTS = ['fe-a11y-reviewer.md', 'fe-perf-reviewer.md', 'fe-standards-reviewer.md', 'fe-visual-qa.md']
REQUIRED_HOOKS = ['_common.py', 'guard_bash.py', 'guard_paths.py', 'notify.py', 'post_edit_scan.py',
                  'session_start.py', 'stop_gate.py']


class Report:
    def __init__(self):
        self.failed = 0
        self.lines = []

    def add(self, status, label, detail=''):
        if status == 'FAIL':
            self.failed += 1
        self.lines.append(f"{status:8} {label}" + (f"\n         {detail}" if detail else ''))

    def print(self):
        print('\n'.join(self.lines))
        summary = 'FAILED: fix the items marked FAIL, then run the check again.' if self.failed \
            else 'OK: the workflow is installed (warnings, if any, are optional).'
        print('\n' + summary)


def load_json(path):
    try:
        return json.loads(Path(path).read_text()), None
    except FileNotFoundError:
        return None, 'missing'
    except ValueError as err:
        return None, f'not valid JSON ({err})'


def main(argv):
    root = Path(argv[1] if len(argv) > 1 else '.').resolve()
    out = Report()
    claude = root / '.claude'
    scripts = claude / 'skills' / 'frontend' / 'scripts'

    if sys.version_info < (3, 8):
        out.add('FAIL', 'Python', f'Python {sys.version.split()[0]} is too old; 3.8 or newer is needed')
    else:
        out.add('PASS', f'Python {sys.version.split()[0]}')

    if not (claude / 'skills' / 'frontend' / 'SKILL.md').exists():
        out.add('FAIL', 'skill installed', 'missing .claude/skills/frontend/SKILL.md: run ./install.sh <project>')
    else:
        out.add('PASS', 'skill installed')

    missing = [f for f in REQUIRED_SCRIPTS if not (scripts / f).exists()]
    if missing:
        out.add('FAIL', 'scripts installed', 'missing: ' + ', '.join(missing) + '; rerun install.sh with --force')
    else:
        out.add('PASS', f'scripts installed ({len(REQUIRED_SCRIPTS)} files)')

    missing = [f for f in REQUIRED_AGENTS if not (claude / 'agents' / f).exists()]
    out.add('FAIL' if missing else 'PASS', 'reviewer agents', ('missing: ' + ', '.join(missing)) if missing else '4 of 4')

    missing = [f for f in REQUIRED_HOOKS if not (claude / 'hooks' / f).exists()]
    out.add('FAIL' if missing else 'PASS', 'hook scripts', ('missing: ' + ', '.join(missing)) if missing else '7 of 7')

    settings, err = load_json(claude / 'settings.json')
    if err:
        out.add('FAIL', '.claude/settings.json', err + '; fix it, or move it and run install.sh again')
    else:
        events = (settings or {}).get('hooks', {})
        commands = {h.get('command', '') for groups in events.values() for g in groups for h in g.get('hooks', [])}
        wanted = [c for c in commands if 'frontend' in c or 'hooks/' in c]
        if not wanted:
            out.add('FAIL', 'hooks registered', 'no workflow hooks in settings.json; run install.sh again to merge them')
        else:
            out.add('PASS', f'hooks registered ({len(wanted)} commands)')

    cfg, err = load_json(claude / 'frontend.config.json')
    if err:
        out.add('FAIL', '.claude/frontend.config.json', err + '; run install.sh to create it, then edit it')
        cfg = {}
    else:
        out.add('PASS', 'config readable')
        theme = (cfg.get('theme') or {}).get('path')
        if not theme:
            out.add('FAIL', 'theme.path', 'not set in frontend.config.json')
        elif not (root / theme).is_dir():
            out.add('FAIL', 'theme.path', f'{theme} does not exist in this project; correct it in frontend.config.json')
        else:
            out.add('PASS', f'theme folder exists ({theme})')
        if not cfg.get('localUrl'):
            out.add('WARN', 'localUrl', 'not set: test nodes and page checks cannot run. Set it to the site URL '
                                        '(for DDEV: `ddev describe`).')
        else:
            out.add('PASS', f"localUrl ({cfg['localUrl']})")

    registry, err = load_json(claude / 'frontend-registry.json')
    if err == 'missing':
        out.add('SKIPPED', 'component registry', 'none yet (created on the first /frontend run)')
    elif err:
        out.add('FAIL', 'component registry', err + '. The tools refuse to overwrite it: fix or move the file.')
    else:
        comps = (registry or {}).get('components', {})
        with_url = sum(1 for c in comps.values() if c.get('testUrl'))
        out.add('PASS', f'component registry readable ({len(comps)} components, {with_url} with a test URL)')

    known, err = load_json(claude / 'frontend-known-issues.json')
    if err == 'missing':
        out.add('SKIPPED', 'known accessibility issues', 'none recorded (optional)')
    elif err:
        out.add('FAIL', 'known accessibility issues', err)
    else:
        bad = [i for i, e in enumerate((known or {}).get('accessibility', [])) if not e.get('rule') or not str(e.get('note', '')).strip()]
        if bad:
            out.add('FAIL', 'known accessibility issues', f'entries {bad} need a rule and a note')
        else:
            out.add('PASS', 'known accessibility issues readable')

    configured = os.path.expanduser(str(cfg.get('screenshotNode') or 'node'))
    node = configured if os.path.isfile(configured) else shutil.which(configured)
    if not node:
        out.add('WARN', f'Node.js ({configured})', 'not found: install Node 20+ and set screenshotNode in the config')
    else:
        ver = subprocess.run([node, '-p', 'process.versions.node'], capture_output=True, text=True).stdout.strip()
        if ver and int(ver.split('.')[0]) >= 20:
            out.add('PASS', f'Node.js {ver} (screenshotNode)')
        else:
            out.add('WARN', f'Node.js {ver or "unknown"}', 'screenshots need Node 20+: set screenshotNode in the config')

    if (scripts / 'node_modules' / 'playwright-core').is_dir():
        out.add('PASS', 'Playwright packages installed')
    else:
        out.add('WARN', 'Playwright packages', f'not installed: run npm --prefix {scripts} install')

    chrome = cfg.get('screenshotChrome') or shutil.which('google-chrome') or shutil.which('chromium')
    if chrome and (Path(chrome).exists() or shutil.which(chrome)):
        out.add('PASS', f'Chrome ({chrome})')
    else:
        out.add('WARN', 'Chrome', 'not found: set screenshotChrome in the config, or install Chrome')

    if shutil.which('ddev'):
        out.add('PASS', 'DDEV found')
    else:
        out.add('SKIPPED', 'DDEV', 'not found: needed only for test nodes and the site (ddev start)')

    out.print()
    return 1 if out.failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
