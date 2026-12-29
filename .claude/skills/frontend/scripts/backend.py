#!/usr/bin/env python3
"""Read the existing Drupal paragraph and block types, or create the ones a component needs.

Read only (always allowed, the default way the workflow works):
  backend.py --inspect                 list every paragraph and block type with its fields
  backend.py --inspect banner card     only these types: fields, view modes, where allowed, content count

Create (only when the project allows it, see "Backend mode" below):
  backend.py <spec.json>               create what is missing, then export the touched config
  backend.py <spec.json> --dry-run     show the plan (create / reuse / change / conflict); write nothing
  backend.py <spec.json> --no-export   create, but do not write config files
  backend.py <spec.json> --export-dir config/sync   export into this folder (relative to the project)

It never changes or deletes what exists. An existing type or field is reused; a field name that
already exists with another type is a conflict, and then nothing is written at all.

Spec (written by the /frontend build from the Figma analysis, kept next to the component docs):
  {
    "kind": "paragraph",                 "paragraph" (placed in a node paragraph field) or
                                         "block" (custom block type, placed with Layout Builder)
    "top": "promo_cards",                the type that is placed on the page (default: the last type)
    "host": {"bundle": "page", "field": "field_body"},   optional: where the top paragraph is allowed
    "types": [
      {"type": "promo_card", "label": "Promo card", "fields": [
        {"name": "field_title", "type": "string", "label": "Title", "required": true},
        {"name": "field_text", "type": "text_long"},
        {"name": "field_colour", "type": "list_string", "allowed": {"#1A3180": "Blue"}},
        {"name": "field_icon", "type": "image"}
      ]},
      {"type": "promo_cards", "fields": [
        {"name": "field_cards", "type": "paragraphs", "target": ["promo_card"], "required": true}
      ]}
    ]
  }
Field types: string, string_long, text, text_long, text_with_summary, list_string, boolean,
integer, link, image (a media reference when the site has an image media type, else an image
field), paragraphs (target: paragraph types), taxonomy (target: vocabulary).
List child types before the type that holds them. With "kind": "block" the top type becomes the
block type and the others are paragraph types inside it.

It also allows the top paragraph in the host field, and grants the view permission of each new
paragraph type to anonymous and authenticated users when paragraphs_type_permissions is enabled.

Config export: only the touched items are written, into backend.configDir from
.claude/frontend.config.json, else the site's sync folder when git tracks it, else the one config
folder in git whose system.site.yml has this site's uuid. If none matches, nothing is exported
and it says so.

Backend mode: backend changes are OFF unless the project turns them on. Set
"backend": {"mode": "create"} in .claude/frontend.config.json, or pass --allow-create for one run
(the /frontend build passes it only when you ask for --with-backend). With the mode off, a spec
still gets a --dry-run plan (to show what is missing), but applying it is refused with exit 3.

Exit codes: 0 done (or planned), 1 conflicts or drush error, 2 bad spec, 3 backend changes are off.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from fe_common import load_config, project_root
from test_node import drush_command, last_json, php_body, run_php

HERE = Path(__file__).resolve().parent
TYPE_RE = re.compile(r'^[a-z][a-z0-9_]{0,31}$')
FIELD_RE = re.compile(r'^field_[a-z0-9_]{1,26}$')
FIELD_TYPES = {'string', 'string_long', 'text', 'text_long', 'text_with_summary', 'list_string', 'boolean',
               'integer', 'link', 'image', 'paragraphs', 'taxonomy'}


class SpecError(Exception):
    pass


def validate(spec):
    if not isinstance(spec, dict):
        raise SpecError('the spec must be a JSON object')
    kind = spec.get('kind', 'paragraph')
    if kind not in ('paragraph', 'block'):
        raise SpecError('kind must be "paragraph" or "block"')
    types = spec.get('types')
    if not isinstance(types, list) or not types:
        raise SpecError('types must be a non-empty list')
    names = []
    for t in types:
        if not isinstance(t, dict) or not TYPE_RE.match(str(t.get('type', ''))):
            raise SpecError('each type needs a machine name (lowercase, digits, underscores, max 32): %r' % t)
        if t.get('entity') not in (None, 'paragraph', 'block_content'):
            raise SpecError('%s: entity must be paragraph or block_content' % t['type'])
        seen = set()
        for f in t.get('fields', []):
            name = str(f.get('name', ''))
            if not FIELD_RE.match(name):
                raise SpecError('%s: field name must look like field_x (max 32 characters): %r' % (t['type'], name))
            if name in seen:
                raise SpecError('%s: field %s is listed twice' % (t['type'], name))
            seen.add(name)
            if f.get('type') not in FIELD_TYPES:
                raise SpecError('%s.%s: unknown type %r (use one of: %s)'
                                % (t['type'], name, f.get('type'), ', '.join(sorted(FIELD_TYPES))))
            if f['type'] == 'list_string' and not isinstance(f.get('allowed'), dict):
                raise SpecError('%s.%s: list_string needs "allowed": {"value": "Label"}' % (t['type'], name))
            if f['type'] == 'paragraphs' and not f.get('target'):
                raise SpecError('%s.%s: paragraphs needs "target": [paragraph types]' % (t['type'], name))
        names.append(t['type'])
    if len(set(names)) != len(names):
        raise SpecError('a type is listed twice')
    top = spec.get('top', names[-1])
    if top not in names:
        raise SpecError('top %r is not one of the types' % top)
    for t in types:
        for f in t.get('fields', []):
            if f['type'] == 'paragraphs':
                for target in f['target']:
                    if target in names and names.index(target) > names.index(t['type']):
                        raise SpecError('%s must be listed before %s, which holds it' % (target, t['type']))
    return spec


def docroot_of(root, cfg):
    doc = cfg.get('docroot')
    if doc is not None:
        return root / doc
    for d in ('web', 'docroot', 'html', 'public', '.'):
        if (root / d / 'core' / 'lib' / 'Drupal.php').is_file():
            return root / d
    return root


def site_uuid(path):
    try:
        for line in path.read_text(errors='replace').splitlines():
            m = re.match(r'^uuid:\s*[\'"]?([0-9a-f-]+)', line)
            if m:
                return m.group(1)
    except OSError:
        pass
    return ''


def export_candidates(root, docroot):
    """Config folders tracked by git, as {dir: relative to the Drupal root, uuid}."""
    found = []
    try:
        out = subprocess.run(['git', 'ls-files', '*system.site.yml'], cwd=root, capture_output=True,
                             text=True, timeout=60)
        paths = [root / p for p in out.stdout.splitlines() if p.strip()] if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        paths = []
    for p in paths:
        folder = p.parent
        if any(part in ('files', 'vendor', 'node_modules', 'contrib') for part in folder.relative_to(root).parts):
            continue
        if not (folder / 'core.extension.yml').is_file():
            continue
        found.append({'dir': os.path.relpath(folder, docroot), 'uuid': site_uuid(p)})
    return found


def run(root, data):
    encoded = base64.b64encode(json.dumps(data).encode()).decode()
    code = ("$cfg = json_decode(base64_decode('%s'), true);\ntry {\n" % encoded + php_body(HERE / 'backend.php')
            + "\n}\ncatch (\\Throwable $e) {\n  echo json_encode(['error' => $e->getMessage()]) . PHP_EOL;\n}")
    return last_json(run_php(root, code))


def inspect(root, types, as_json):
    for t in types:
        if not TYPE_RE.match(t):
            print('backend: invalid type name: %s' % t, file=sys.stderr)
            return 2
    drush_command(root)
    result = run(root, {'inspect': True, 'inspectTypes': types})
    if result.get('error'):
        print('backend: drush error: %s' % result['error'], file=sys.stderr)
        return 1
    found = result.get('inspect', [])
    missing = [t for t in types if t not in {e['type'] for e in found}]
    if as_json:
        print(json.dumps({'types': found, 'missing': missing}, indent=2))
    else:
        for e in found:
            where = ', '.join(e.get('allowedIn') or []) or ('Layout Builder' if e['entity'] == 'block_content' else 'not allowed in any node field')
            print('%s %s (%s): %d items, view modes: %s, placed in: %s'
                  % (e['entity'], e['type'], e['label'], e['count'], ', '.join(e['viewModes']) or 'default', where))
            for f in e['fields']:
                extra = ''
                if f.get('bundles'):
                    extra = ' -> %s' % ', '.join(f['bundles'])
                elif f.get('target'):
                    extra = ' -> %s' % f['target']
                if f.get('allowed'):
                    extra += ' [%s]' % ', '.join(map(str, f['allowed']))
                print('    %-32s %-28s%s%s%s' % (f['name'], f['type'], ' required' if f['required'] else '',
                                              ' multiple' if f['cardinality'] != 1 else '', extra))
        for t in missing:
            print('%s: not found on this site' % t)
    return 1 if missing else 0


def describe(result):
    lines = []
    for item in result.get('plan', []):
        lines.append('  %-7s %s' % (item['action'], item['what']))
    for c in result.get('conflicts', []):
        lines.append('  CONFLICT %s' % c)
    for w in result.get('warnings', []):
        lines.append('  warning: %s' % w)
    if result.get('exported'):
        lines.append('  exported %d config files to %s' % (len(result['exported']), result['exportDirShown']))
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('spec', nargs='?', help='backend spec JSON file')
    ap.add_argument('--inspect', nargs='*', metavar='TYPE', help='read only: list types and their fields')
    ap.add_argument('--allow-create', action='store_true', help='allow backend changes for this run')
    ap.add_argument('--dry-run', action='store_true', help='show the plan; write nothing')
    ap.add_argument('--no-export', action='store_true', help='do not write config files')
    ap.add_argument('--export-dir', help='config folder to export into, relative to the project')
    ap.add_argument('--json', action='store_true', help='print JSON')
    args = ap.parse_args(argv)

    root = project_root()
    cfg = load_config(root)
    if args.inspect is not None:
        return inspect(root, args.inspect, args.json)
    if not args.spec:
        ap.error('give a spec file, or --inspect')
    mode = (cfg.get('backend') or {}).get('mode', 'existing')
    if not args.dry_run and mode != 'create' and not args.allow_create:
        print('backend: backend changes are off for this project (backend.mode is "%s"). Nothing was written. '
              'The component must use the existing fields; list anything missing as a backend dependency. '
              'To allow changes, set "backend": {"mode": "create"} in .claude/frontend.config.json.' % mode,
              file=sys.stderr)
        return 3
    try:
        spec = validate(json.loads(Path(args.spec).read_text()))
    except (OSError, ValueError) as e:
        print('backend: cannot read the spec: %s' % e, file=sys.stderr)
        return 2
    except SpecError as e:
        print('backend: %s' % e, file=sys.stderr)
        return 2

    docroot = docroot_of(root, cfg)
    host = spec.get('host') or {}
    tn = cfg.get('testNodes', {})
    if not host and tn.get('contentType'):
        host = {'bundle': tn['contentType'], 'field': tn.get('paragraphField')}

    export_dir = args.export_dir or (cfg.get('backend') or {}).get('configDir') or ''
    if export_dir:
        export_dir = os.path.relpath(root / export_dir, docroot)
    data = {'spec': spec, 'dryRun': args.dry_run, 'host': host, 'export': not args.no_export,
            'exportDir': export_dir, 'candidates': [] if export_dir else export_candidates(root, docroot)}
    drush_command(root)
    result = run(root, data)
    if result.get('error'):
        print('backend: drush error: %s' % result['error'], file=sys.stderr)
        return 1
    shown = result.get('exportDir') or ''
    result['exportDirShown'] = os.path.relpath(os.path.normpath(docroot / shown), root) if shown else ''
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        head = 'plan (dry run, nothing written):' if args.dry_run else 'backend:'
        if result.get('conflicts'):
            head = 'conflicts, nothing was written:'
        print(head)
        print(describe(result))
    return 1 if result.get('conflicts') else 0


if __name__ == '__main__':
    sys.exit(main())
