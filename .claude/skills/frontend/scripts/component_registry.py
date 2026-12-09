#!/usr/bin/env python3
"""Per-project registry: which component maps to which Figma node and which files.

The registry lives in the project (.claude/frontend-registry.json), so it works for
any project and survives theme changes. The /frontend skill reads it before building
(exists? which node?) and writes it after building (node, files, variants, date).

Usage:
  component_registry.py lookup <name> [--json]
  component_registry.py upsert <name> [--figma-url URL] [--files a,b] [--variants x,y]
                                      [--status built|updated|reviewed] [--note "..."]
  component_registry.py list [--json]
  component_registry.py remove <name> --yes    (deletes the entry and its notes)

<name> is normalised the same way as component_files.py (PricingCard = pricing-card).
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import project_root  # noqa: E402

FILE_KEY = re.compile(r'figma\.com/(?:design|file|board|proto)/([A-Za-z0-9]+)')
NODE_ID = re.compile(r'[?&]node-id=([0-9]+(?:[-:%][0-9]+)*)')


def slug(name):
    """'Pricing card' / PricingCard / pricing_card -> pricing-card."""
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1-\2', name.strip())
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def parse_figma(url):
    """Return {'fileKey', 'nodeId'} from a Figma link; nodeId uses Figma's '1:2' form."""
    if not url:
        return None
    decoded = unquote(url)  # links may carry an encoded colon (12%3A345)
    key = FILE_KEY.search(decoded)
    node = NODE_ID.search(decoded)
    return {
        'fileKey': key.group(1) if key else None,
        'nodeId': node.group(1).replace('-', ':') if node else None,
        'url': url,
    }


def registry_path(root):
    return Path(root) / '.claude' / 'frontend-registry.json'


def load(root):
    p = registry_path(root)
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {'components': {}}


def save(root, data):
    p = registry_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + '\n')


def cmd_lookup(root, name, as_json):
    entry = load(root)['components'].get(slug(name))
    if as_json:
        print(json.dumps({'name': slug(name), 'entry': entry}, indent=2))
    elif entry:
        print(f"{slug(name)}: figma node {entry.get('figma', {}).get('nodeId')} · "
              f"{len(entry.get('files', []))} file(s) · last {entry.get('lastStatus')} {entry.get('lastDate')}")
    else:
        print(f'{slug(name)}: not in the registry (new component, or not yet recorded)')
    return 0


def cmd_upsert(root, name, args):
    data = load(root)
    key = slug(name)
    entry = data['components'].get(key, {'name': key, 'created': str(date.today()), 'notes': []})
    figma = parse_figma(args.figma_url)
    if figma:
        entry['figma'] = figma
    if args.files is not None:
        entry['files'] = [f for f in args.files.split(',') if f]
    if args.variants is not None:
        entry['variants'] = [v for v in args.variants.split(',') if v]
    entry['lastStatus'] = args.status or entry.get('lastStatus', 'built')
    entry['lastDate'] = str(date.today())
    if args.note:
        entry.setdefault('notes', []).append(f"{entry['lastDate']}: {args.note}")
    data['components'][key] = entry
    data['updated'] = str(date.today())
    save(root, data)
    print(f'registry: {key} ({entry["lastStatus"]}) -> {registry_path(root).relative_to(root)}')
    return 0


def cmd_remove(root, name, confirmed):
    data = load(root)
    key = slug(name)
    if key not in data['components']:
        print(f'{key}: not in the registry', file=sys.stderr)
        return 1
    if not confirmed:
        print(f'{key}: not removed. Pass --yes to delete the entry and its notes.', file=sys.stderr)
        return 2
    del data['components'][key]
    data['updated'] = str(date.today())
    save(root, data)
    print(f'registry: removed {key}')
    return 0


def cmd_list(root, as_json):
    comps = load(root)['components']
    if as_json:
        print(json.dumps(comps, indent=2))
        return 0
    for key, e in sorted(comps.items()):
        node = (e.get('figma') or {}).get('nodeId') or '-'
        print(f"{key:30} node {node:12} {e.get('lastStatus', '-'):9} {e.get('lastDate', '')}")
    return 0 if comps else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('lookup')
    p.add_argument('name')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('upsert')
    p.add_argument('name')
    p.add_argument('--figma-url')
    p.add_argument('--files')
    p.add_argument('--variants')
    p.add_argument('--status', choices=['built', 'updated', 'reviewed'])
    p.add_argument('--note')
    p = sub.add_parser('list')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('remove')
    p.add_argument('name')
    p.add_argument('--yes', action='store_true')
    args = ap.parse_args()

    root = project_root()
    if args.cmd == 'lookup':
        return cmd_lookup(root, args.name, args.json)
    if args.cmd == 'upsert':
        return cmd_upsert(root, args.name, args)
    if args.cmd == 'remove':
        return cmd_remove(root, args.name, args.yes)
    return cmd_list(root, args.json)


if __name__ == '__main__':
    sys.exit(main())
