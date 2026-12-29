#!/usr/bin/env python3
"""Create or reuse test nodes that render one component each, through DDEV drush.

A component is a paragraph type (the node holds it in a paragraph field) or a custom block
type (the node is a Layout Builder page with the block placed as an inline block). The type
name decides which; --kind forces one when a name is both.

  test_node.py <type> [<type> ...]           paragraph or block type(s), e.g. stats_highlight, banner
  test_node.py --component timeline-component  same, with a component name (dashes ok)
  test_node.py <type> --set paragraph_view_mode=statement   a variant of a paragraph type
  test_node.py <block> --set view_mode=compact              a view mode of a block type
  test_node.py <type> --kind block            force paragraph or block
  test_node.py <type> --languages ar          also create translations
  test_node.py <type> --content content.json  show these values (e.g. the Figma texts and icons)
  test_node.py <type> --report-dir <folder>   also record created/reused, node id and URL for the report
  test_node.py <type> --dry-run               show what would happen; change nothing
  test_node.py --list                         paragraph and block types that can be rendered
  test_node.py --all [--languages ar]         one test node per type

A test node is a published node (title "[FE workflow test] <type> [<variant>]") that
holds one paragraph or one block of the type, copied from the newest existing one. With
--content it is built from the given values instead, so the page shows the design's real texts
and images (and a brand-new type with no content yet renders fully). Running it again reuses the
node, so nothing is duplicated; with --content the paragraph or block on it is replaced.

Content file: {"fields": {"field_title": "Four steps", "field_text": "<p>Text</p>",
  "field_icon": {"file": "path/from/project/icon.svg", "alt": ""},
  "field_cards": [{"type": "promo_card", "fields": {"field_title": "One"}}]}} Each run also republishes the node, fixes its domain access and creates
the requested translations. The English URL is registered as the component's test URL
in .claude/frontend-registry.json (use --no-register to skip).

Settings come from the optional "testNodes" block in .claude/frontend.config.json:
  "testNodes": {
    "contentType": "hq_complex_page",   host node type (optional: detected if missing)
    "paragraphField": "field_builder",  paragraph reference field on that type
    "layoutContentType": "component_page",  Layout Builder node type for blocks (optional:
                                        detected: a generic page type first, then the most used)
    "referenceNode": 672094,            node whose domain access is copied (optional)
    "titlePrefix": "[FE workflow test] ",
    "languages": ["ar"]                 translations to create (optional)
  }
"""
import argparse
import base64
import json
import os
from datetime import date
import re
import shutil
import subprocess
import sys
from pathlib import Path

from component_registry import RegistryError, set_test_url, slug
from fe_common import load_config, project_root

HERE = Path(__file__).resolve().parent
DEFAULT_PREFIX = '[FE workflow test] '
TYPE_RE = re.compile(r'^[a-z0-9_]+$')


def fail(message):
    sys.exit('test_node: ' + message)


def drush_command(root):
    if (root / '.ddev').is_dir() and shutil.which('ddev'):
        return ['ddev', 'drush']
    if shutil.which('drush'):
        return ['drush']
    fail('DDEV (or drush) was not found. Install DDEV and run `ddev start` in the project.')


def php_body(path):
    lines = path.read_text().splitlines()
    if lines and lines[0].startswith('<?php'):
        lines = lines[1:]
    return '\n'.join(lines)


def run_php(root, code):
    cmd = drush_command(root) + ['php:eval', code]
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        text = re.sub(r'\x1b\[[0-9;]*m', '', (result.stderr or '') + '\n' + (result.stdout or ''))
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        lines = [line for line in lines if not line.startswith('Failed to run drush')]
        hint = ''
        if cmd[0] == 'ddev' and any('not running' in line.lower() or 'project is not' in line.lower() for line in lines):
            hint = '\n  Start the site first: ddev start'
        fail('drush failed:\n  ' + '\n  '.join(lines[:6] or ['no output']) + hint)
    return result.stdout


def payload(data):
    encoded = base64.b64encode(json.dumps(data).encode()).decode()
    return "$cfg = json_decode(base64_decode('%s'), true);" % encoded


def last_json(output):
    for line in reversed(output.strip().splitlines()):
        line = line.strip()
        if line.startswith('{'):
            return json.loads(line)
    fail('no JSON in drush output:\n' + output[-800:])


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
        'layoutHost': tn.get('layoutContentType'),
        'localUrl': (cfg.get('localUrl') or '').strip(),
    }


def php_run(root, data):
    code = (payload(data) + '\ntry {\n' + php_body(HERE / 'test_node.php') + '\n}\ncatch (\\Throwable $e) {\n'
            "  echo json_encode(['error' => $e->getMessage()]) . PHP_EOL;\n}")
    result = last_json(run_php(root, code))
    if result.get('error'):
        fail(result['error'])
    return result


def list_types(root, conf):
    return php_run(root, {'list': True, 'host': conf['host'], 'layoutHost': conf['layoutHost'],
                          'titlePrefix': conf['titlePrefix'], 'referenceNode': None, 'set': {},
                          'languages': [], 'type': ''})


def root_from_drupal(root):
    cfg = load_config(root)
    doc = cfg.get('docroot')
    if doc is None:
        for d in ('web', 'docroot', 'html', 'public', '.'):
            if (root / d / 'core' / 'lib' / 'Drupal.php').is_file():
                doc = d
                break
    return os.path.relpath(root, root / (doc or '.'))


def load_content(path):
    try:
        content = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        fail('cannot read the content file: %s' % e)
    if not isinstance(content, dict) or not isinstance(content.get('fields'), dict):
        fail('the content file must look like {"fields": {"field_x": "value"}}')
    return content


def ensure_node(root, conf, ptype, sets, languages, dry_run, kind=None, content=None):
    if not conf['localUrl']:
        fail('localUrl is not set in .claude/frontend.config.json. Set it to the site URL (for DDEV, see `ddev describe`).')
    data = {'list': False, 'dryRun': dry_run, 'type': ptype, 'set': sets, 'host': conf['host'],
            'layoutHost': conf['layoutHost'], 'kind': kind or '',
            'titlePrefix': conf['titlePrefix'], 'referenceNode': conf['referenceNode'],
            'languages': languages, 'content': content, 'rootFromDrupal': root_from_drupal(root)}
    result = php_run(root, data)
    base = conf['localUrl'].rstrip('/')
    if result.get('nid') is not None:
        result['url'] = base + (result.get('path') or '/node/%d' % result['nid'])
        paths = result.get('paths') or {}
        result['translationUrls'] = {lang: base + p for lang, p in paths.items()}
        result['arUrl'] = result['translationUrls'].get('ar', '')
    else:
        result['url'] = result['arUrl'] = ''
    if result.get('domainModule') and not result.get('domainFrom'):
        result['warning'] = ('no published node of this type has domain access, so anonymous visitors '
                             'get 403. Set testNodes.referenceNode in .claude/frontend.config.json.')
    if dry_run:
        return result
    if result.get('source') == 'empty' and result.get('kind') == 'block':
        result['warning'] = ('the site has no %s block to copy, so the placed block is empty. Add content '
                             'to it in Layout Builder (node/%s/layout).' % (ptype, result['nid']))
    elif result.get('source') == 'empty':
        title = conf.get('titlePrefix', '[FE workflow test] ') + label_for(ptype, sets)
        fill = {'types': [ptype], 'field': result['host']['field'], 'titles': {ptype: title}}
        encoded = base64.b64encode(json.dumps(fill).encode()).decode()
        run_php(root, "$fillcfg = json_decode(base64_decode('%s'), true);\n" % encoded
                + php_body(HERE / 'paragraph_fill.php'))
        result['filled'] = True
    return result


def label_for(ptype, sets):
    return ' '.join([ptype] + list(sets.values()))


CONTENT_WORDS = {
    'existing': 'kept as it was',
    'content': 'from the content file (the design texts and images)',
    'copied': 'copied from the newest existing item of this type',
    'empty': 'empty (nothing to copy)',
}


def page_record(result, sets):
    content = CONTENT_WORDS.get(result.get('source'), result.get('source'))
    if result.get('filled'):
        content = 'sample text (nothing to copy)'
    return {
        'type': result['type'], 'kind': result.get('kind'), 'set': sets, 'nid': result['nid'],
        'title': result.get('title'), 'url': result['url'],
        'action': 'created' if result.get('created') else 'reused',
        'content': content, 'translations': result.get('translationUrls') or {},
        'date': str(date.today()),
    }


def write_record(report_dir, record):
    folder = Path(report_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'test-page.json').write_text(json.dumps(record, indent=1))


def register(root, ptype, sets, result):
    name = slug(label_for(ptype, sets))
    record = page_record(result, sets)
    set_test_url(root, name, result['url'], result['nid'], {
        'testType': ptype, 'testSet': sets, 'testAction': record['action'], 'testContent': record['content']})
    return name


def parse_sets(items):
    sets = {}
    for item in items:
        if '=' not in item:
            fail('--set expects field=value, got: ' + item)
        field, value = item.split('=', 1)
        sets[field.strip()] = value.strip()
    return sets


def normalise_component(name):
    return name.strip().lower().replace('-', '_')


def describe(result):
    if result.get('dryRun'):
        return '%-40s %s (nid %s)' % (result['type'], result['action'], result.get('nid') or '-')
    extra = ' (filled empty fields)' if result.get('filled') else ''
    extra = (' created' if result.get('created') else ' reused') + extra
    ar = ''.join('  %s: %s' % (lang, url) for lang, url in (result.get('translationUrls') or {}).items())
    return '%-40s nid %-8d %-8s %s%s%s' % (result['type'], result['nid'], result['source'], result['url'], ar, extra)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('types', nargs='*', help='paragraph or block type(s), e.g. stats_highlight')
    parser.add_argument('--kind', choices=['paragraph', 'block'], help='force paragraph or block')
    parser.add_argument('--component', action='append', default=[], metavar='NAME',
                        help='component name, e.g. timeline-component (same as a paragraph type)')
    parser.add_argument('--set', action='append', default=[], metavar='FIELD=VALUE',
                        help='set a top-level paragraph field, e.g. paragraph_view_mode=statement')
    parser.add_argument('--report-dir', metavar='DIR',
                        help='write test-page.json (created or reused, node id, URL) into this report folder')
    parser.add_argument('--content', metavar='FILE', help='JSON with the field values to show')
    parser.add_argument('--languages', default=None, help='comma-separated translations, e.g. ar')
    parser.add_argument('--dry-run', action='store_true', help='show what would happen; write nothing')
    parser.add_argument('--no-register', action='store_true', help='do not record the URL in the registry')
    parser.add_argument('--list', action='store_true', help='list the paragraph and block types that can be rendered')
    parser.add_argument('--all', action='store_true', help='one test node per accepted type')
    parser.add_argument('--json', action='store_true', help='print JSON instead of a table')
    args = parser.parse_args(argv)

    root = project_root()
    conf = settings(root)
    languages = args.languages.split(',') if args.languages is not None else conf['defaultLanguages']
    languages = [lang.strip() for lang in languages if lang.strip()]

    if args.list or args.all:
        listing = list_types(root, conf)
        layout = listing.get('layout') or {}
        if args.list:
            if args.json:
                print(json.dumps(listing, indent=2))
                return 0
            if listing.get('host'):
                print('paragraphs, in %s.%s:' % (listing['host']['bundle'], listing['host']['field']))
                print('\n'.join('  ' + t for t in listing['types']))
            if layout:
                print('blocks, placed in a Layout Builder %s page:' % layout['bundle'])
                print('\n'.join('  ' + t for t in layout['blockTypes']))
            if not listing.get('host') and not layout:
                print('no paragraph field and no Layout Builder page type: test pages cannot be created here')
            return 0
        kinds = {t: 'paragraph' for t in listing['types']}
        if not args.kind or args.kind == 'block':
            kinds.update({t: 'block' for t in layout.get('blockTypes', []) if t not in kinds or args.kind == 'block'})
        if args.kind == 'paragraph':
            kinds = {t: k for t, k in kinds.items() if k == 'paragraph'}
        types, sets = list(kinds), {}
    else:
        names = list(args.types) + [normalise_component(c) for c in args.component]
        if not names:
            parser.error('give a paragraph or block type, or --component NAME, or use --list / --all')
        types, sets = names, parse_sets(args.set)
        kinds = {t: args.kind for t in types}

    for ptype in types:
        if not TYPE_RE.match(ptype):
            fail('invalid paragraph type name: ' + ptype)
    content = load_content(args.content) if args.content else None
    if content and len(types) != 1:
        fail('--content works with one type at a time')
    if args.report_dir and len(types) != 1:
        fail('--report-dir works with one type at a time')

    results = []
    for ptype in types:
        result = ensure_node(root, conf, ptype, sets, languages, args.dry_run, kinds.get(ptype), content)
        if not args.dry_run and not args.no_register and result.get('url'):
            try:
                result['registeredAs'] = register(root, ptype, sets, result)
            except RegistryError as err:
                fail('node created, but the registry could not be updated: %s' % err)
        if not args.dry_run and args.report_dir and result.get('nid') is not None:
            write_record(args.report_dir, page_record(result, sets))
        results.append(result)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            print(describe(r))
            if r.get('registeredAs'):
                print('  registered as: ' + r['registeredAs'])
            if r.get('warning'):
                print('  warning: ' + r['warning'])
        if args.dry_run:
            print('dry run: nothing was written.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
