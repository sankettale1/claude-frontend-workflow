#!/usr/bin/env python3
"""Create or reconcile test nodes that render paragraph types, through DDEV drush.

  test_node.py <type> [<type> ...] [--set field=value ...] [--languages ar] [--json]
  test_node.py --list                  paragraph types the host node accepts (changes nothing)
  test_node.py --all [--languages ar]  one test node per accepted paragraph type

A test node is a node whose title starts with the prefix (default "[FE workflow test] ")
and holds one paragraph of the type. Running it again reuses the node, so nothing is
duplicated. Reconciled on every run: published, domain access copied from the reference
node, and the requested translations.

Settings come from the optional "testNodes" block in .claude/frontend.config.json:
  "testNodes": {
    "contentType": "hq_complex_page",   host node type (optional: detected if missing)
    "paragraphField": "field_builder",  paragraph reference field on that type
    "referenceNode": 672094,            node whose domain access is copied (optional)
    "titlePrefix": "[FE workflow test] ",
    "languages": ["ar"]                 translations to create (optional)
  }
"""
import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from fe_common import load_config, project_root

HERE = Path(__file__).resolve().parent
DEFAULT_PREFIX = '[FE workflow test] '
TYPE_RE = re.compile(r'^[a-z0-9_]+$')


def drush_command(root):
    if (root / '.ddev').is_dir() and shutil.which('ddev'):
        return ['ddev', 'drush']
    if shutil.which('drush'):
        return ['drush']
    sys.exit('test_node: DDEV (or drush) was not found. Start the site with `ddev start` first.')


def php_body(path):
    lines = path.read_text().splitlines()
    if lines and lines[0].startswith('<?php'):
        lines = lines[1:]
    return '\n'.join(lines)


def run_php(root, code):
    cmd = drush_command(root) + ['php:eval', code]
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip().splitlines()[-6:]
        sys.exit('test_node: drush failed:\n  ' + '\n  '.join(tail))
    return result.stdout


def payload(data):
    encoded = base64.b64encode(json.dumps(data).encode()).decode()
    return "$cfg = json_decode(base64_decode('%s'), true);" % encoded


def last_json(output):
    for line in reversed(output.strip().splitlines()):
        line = line.strip()
        if line.startswith('{'):
            return json.loads(line)
    sys.exit('test_node: no JSON in drush output:\n' + output[-800:])


def settings(root):
    cfg = load_config(root)
    tn = cfg.get('testNodes', {})
    host = {}
    if tn.get('contentType'):
        host = {'bundle': tn['contentType'], 'field': tn.get('paragraphField')}
    return {
        'host': host,
        'referenceNode': tn.get('referenceNode'),
        'titlePrefix': tn.get('titlePrefix', DEFAULT_PREFIX),
        'defaultLanguages': tn.get('languages', []),
        'localUrl': cfg.get('localUrl', ''),
    }


def list_types(root, conf):
    data = {'list': True, 'host': conf['host'], 'titlePrefix': conf['titlePrefix'],
            'referenceNode': None, 'set': {}, 'languages': [], 'type': ''}
    out = run_php(root, payload(data) + '\n' + php_body(HERE / 'test_node.php'))
    return last_json(out)


def ensure_node(root, conf, ptype, sets, languages):
    data = {'list': False, 'type': ptype, 'set': sets, 'host': conf['host'],
            'titlePrefix': conf['titlePrefix'], 'referenceNode': conf['referenceNode'],
            'languages': languages}
    result = last_json(run_php(root, payload(data) + '\n' + php_body(HERE / 'test_node.php')))
    if result.get('source') == 'empty':
        fill_types = "$types = ['%s'];" % ptype
        run_php(root, fill_types + '\n' + php_body(HERE / 'paragraph_fill.php'))
        result['filled'] = True
    if not result.get('domainFrom'):
        result['warning'] = ('no published node of this type has domain access; the page will be 403 '
                             'for anonymous users. Set testNodes.referenceNode in frontend.config.json.')
    result['url'] = '%s/%s/node/%d' % (conf['localUrl'].rstrip('/'), 'en', result['nid'])
    result['arUrl'] = ('%s/ar/node/%d' % (conf['localUrl'].rstrip('/'), result['nid'])
                       if 'ar' in result.get('languages', []) else '')
    return result


def parse_sets(items):
    sets = {}
    for item in items:
        if '=' not in item:
            sys.exit('test_node: --set expects field=value, got: ' + item)
        field, value = item.split('=', 1)
        sets[field.strip()] = value.strip()
    return sets


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('types', nargs='*', help='paragraph type(s), e.g. stats_highlight')
    parser.add_argument('--set', action='append', default=[], metavar='FIELD=VALUE',
                        help='set a top-level paragraph field, e.g. paragraph_view_mode=statement')
    parser.add_argument('--languages', default=None, help='comma-separated translations, e.g. ar')
    parser.add_argument('--list', action='store_true', help='list paragraph types the host accepts')
    parser.add_argument('--all', action='store_true', help='one test node per accepted type')
    parser.add_argument('--json', action='store_true', help='print JSON instead of a table')
    args = parser.parse_args(argv)

    root = project_root()
    conf = settings(root)
    languages = args.languages.split(',') if args.languages is not None else conf['defaultLanguages']
    languages = [lang.strip() for lang in languages if lang.strip()]

    if args.list or args.all:
        listing = list_types(root, conf)
        conf['host'] = listing['host']
        if args.list:
            print(json.dumps(listing, indent=2) if args.json else
                  'host: %(bundle)s.%(field)s\n%(types)s' % {
                      'bundle': listing['host']['bundle'], 'field': listing['host']['field'],
                      'types': '\n'.join('  ' + t for t in listing['types'])})
            return 0
        types = listing['types']
        sets = {}
    else:
        if not args.types:
            parser.error('give one or more paragraph types, or --list / --all')
        types = args.types
        sets = parse_sets(args.set)
        if not conf['host']:
            conf['host'] = list_types(root, conf)['host']

    for ptype in types:
        if not TYPE_RE.match(ptype):
            sys.exit('test_node: invalid paragraph type name: ' + ptype)

    results = []
    for ptype in types:
        results.append(ensure_node(root, conf, ptype, sets, languages))

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            extra = ' (filled empty fields)' if r.get('filled') else ''
            ar = '  ar: ' + r['arUrl'] if r['arUrl'] else ''
            print('%-40s nid %-8d %-8s %s%s%s' % (r['type'], r['nid'], r['source'], r['url'], ar, extra))
            if r.get('warning'):
                print('  warning: ' + r['warning'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
