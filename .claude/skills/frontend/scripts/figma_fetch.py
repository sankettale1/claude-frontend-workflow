#!/usr/bin/env python3
"""Fetch a Figma node straight from the Figma REST API, without the Figma MCP server.

Use it when the MCP is not connected, or returns 403 because its own key is old.

Usage:
  python3 .claude/skills/frontend/scripts/figma_fetch.py <figma-url> --out <dir> [--scale 1]
  python3 .claude/skills/frontend/scripts/figma_fetch.py --file <fileKey> --node <1:2> --out <dir>
  python3 .claude/skills/frontend/scripts/figma_fetch.py <figma-url> --out <dir> \
          --export "12:40=calendar,12:44=lightbulb" [--format svg|png]

The token is read from the FIGMA_API_KEY environment variable only. It is never printed or
written to a file. Writes into <dir>:
  node.json            the node as the API returns it
  figma-<width>.png    the node exported as PNG (transparent areas stay transparent)
  summary.json         colours, fonts, text and layout found in the node, for the token map
  assets/<name>.svg    with --export: the listed child nodes (icons, illustrations, photos), by
                       node id (find the ids in node.json or summary.json "images")

Exit codes: 0 ok, 1 API or network error, 2 bad arguments or no token.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from component_registry import parse_figma  # noqa: E402

API_BASE = os.environ.get('FIGMA_API_BASE', 'https://api.figma.com')

MESSAGES = {
    401: 'Figma returned 401: the token is not valid. Create a new personal access token and '
         'export it as FIGMA_API_KEY.',
    403: 'Figma returned 403: the token is invalid or expired, its account cannot open this file, or '
         'it lacks the file content read scope. Check FIGMA_API_KEY, then ask the file owner to share '
         'the file with that account.',
    404: 'Figma returned 404: the file or node does not exist. Check the link and the node-id.',
    429: 'Figma returned 429: rate limited. Wait a minute and run again.',
}


class FigmaError(Exception):
    pass


def request(url, token, raw=False):
    headers = {'X-Figma-Token': token} if token else {}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        raise FigmaError(MESSAGES.get(e.code, f'Figma returned HTTP {e.code}.'))
    except urllib.error.URLError as e:
        raise FigmaError(f'Could not reach Figma: {e.reason}')
    return data if raw else json.loads(data.decode('utf-8'))


def hex_colour(c):
    return '#%02x%02x%02x' % (round(c['r'] * 255), round(c['g'] * 255), round(c['b'] * 255))


def summarise(doc):
    colours, fonts, texts = Counter(), Counter(), []
    layout, images = [], []

    def walk(node, depth=0):
        if node.get('layoutMode') and node.get('layoutMode') != 'NONE':
            box = node.get('absoluteBoundingBox') or {}
            layout.append({k: v for k, v in {
                'id': node.get('id'), 'name': node.get('name'), 'direction': node['layoutMode'].lower(),
                'gap': node.get('itemSpacing'),
                'padding': [node.get('paddingTop', 0), node.get('paddingRight', 0),
                            node.get('paddingBottom', 0), node.get('paddingLeft', 0)],
                'radius': node.get('cornerRadius'), 'width': box.get('width'), 'height': box.get('height'),
            }.items() if v not in (None, [0, 0, 0, 0])})
        photo = any(f.get('type') == 'IMAGE' for f in node.get('fills') or [])
        named = re.search(r'icon|illustration|logo|image|img|photo|picture', node.get('name', ''), re.I)
        leaf_art = node.get('type') in ('VECTOR', 'BOOLEAN_OPERATION', 'GROUP')
        descend = True
        if depth and (photo or (named and (leaf_art or node.get('type') in ('INSTANCE', 'COMPONENT', 'FRAME')))):
            box = node.get('absoluteBoundingBox') or {}
            images.append({'id': node.get('id'), 'name': node.get('name'), 'type': node.get('type'),
                           'photo': photo, 'width': box.get('width'), 'height': box.get('height')})
            descend = not (leaf_art or node.get('type') == 'INSTANCE')
        for fill in node.get('fills') or []:
            if fill.get('type') == 'SOLID' and fill.get('visible', True):
                colours[hex_colour(fill['color'])] += 1
        for stroke in node.get('strokes') or []:
            if stroke.get('type') == 'SOLID' and stroke.get('visible', True):
                colours[hex_colour(stroke['color'])] += 1
        if node.get('type') == 'TEXT':
            style = node.get('style') or {}
            fonts['%s %s %spx/%s' % (style.get('fontFamily'), style.get('fontWeight'),
                                     style.get('fontSize'), style.get('lineHeightPx'))] += 1
            texts.append(node.get('characters', ''))
        if descend:
            for child in node.get('children') or []:
                walk(child, depth + 1)

    walk(doc)
    box = doc.get('absoluteBoundingBox') or {}
    return {
        'name': doc.get('name'),
        'width': box.get('width'),
        'height': box.get('height'),
        'colours': [{'hex': h, 'count': n} for h, n in colours.most_common()],
        'fonts': [{'font': f, 'count': n} for f, n in fonts.most_common()],
        'texts': texts,
        'layout': layout,
        'images': images,
    }


def export_assets(file_key, wanted, out, token, fmt='svg', scale=1):
    """wanted: {node_id: name}. Writes out/assets/<name>.<fmt> and returns {name: path}."""
    folder = Path(out) / 'assets'
    folder.mkdir(parents=True, exist_ok=True)
    ids = urllib.parse.quote(','.join(wanted), safe='')
    extra = '&svg_include_id=false&svg_simplify_stroke=true' if fmt == 'svg' else '&scale=%s' % scale
    images = request(f'{API_BASE}/v1/images/{file_key}?ids={ids}&format={fmt}{extra}', token)
    if images.get('err'):
        raise FigmaError(f"Figma could not export the assets: {images['err']}")
    urls = images.get('images') or {}
    written = {}
    for node_id, name in wanted.items():
        url = urls.get(node_id)
        if not url:
            raise FigmaError(f'Figma returned no image for node {node_id} ({name}).')
        path = folder / f'{name}.{fmt}'
        path.write_bytes(request(url, None, raw=True))
        written[name] = str(path)
    return written


def parse_export(text):
    wanted = {}
    for part in (text or '').split(','):
        part = part.strip()
        if not part:
            continue
        node_id, _, name = part.partition('=')
        node_id = node_id.strip().replace('-', ':')
        name = re.sub(r'[^a-z0-9_-]+', '-', (name or node_id).strip().lower()).strip('-')
        if not re.match(r'^[0-9]+:[0-9]+$', node_id) or not name:
            raise ValueError(part)
        wanted[node_id] = name
    return wanted


def fetch(file_key, node_id, out, token, scale=1):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ids = urllib.parse.quote(node_id, safe='')
    data = request(f'{API_BASE}/v1/files/{file_key}/nodes?ids={ids}', token)
    nodes = data.get('nodes') or {}
    entry = nodes.get(node_id) or next(iter(nodes.values()), None)
    if not entry or not entry.get('document'):
        raise FigmaError(MESSAGES[404])
    (out / 'node.json').write_text(json.dumps(data, indent=1))
    summary = summarise(entry['document'])
    (out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False))

    images = request(f'{API_BASE}/v1/images/{file_key}?ids={ids}&format=png&scale={scale}', token)
    if images.get('err'):
        raise FigmaError(f"Figma could not export the image: {images['err']}")
    image_url = next(iter((images.get('images') or {}).values()), None)
    if not image_url:
        raise FigmaError('Figma returned no image for this node.')
    width = int(round((summary['width'] or 0) * scale)) or 'node'
    png = out / f'figma-{width}.png'
    png.write_bytes(request(image_url, None, raw=True))
    return {'node': str(out / 'node.json'), 'summary': str(out / 'summary.json'), 'png': str(png),
            'width': summary['width'], 'height': summary['height']}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('url', nargs='?', help='Figma link with node-id')
    ap.add_argument('--file', help='file key, instead of a link')
    ap.add_argument('--node', help='node id, e.g. 8:5484 or 8-5484')
    ap.add_argument('--out', required=True, help='folder for node.json, summary.json and the PNG')
    ap.add_argument('--scale', type=float, default=1, help='PNG export scale (default 1)')
    ap.add_argument('--export', help='child nodes to export as files: "12:40=calendar,12:44=bulb"')
    ap.add_argument('--format', choices=['svg', 'png'], default='svg', help='format for --export (default svg)')
    args = ap.parse_args(argv)

    file_key, node_id = args.file, args.node
    if args.url:
        parsed = parse_figma(args.url) or {}
        file_key = file_key or parsed.get('fileKey')
        node_id = node_id or parsed.get('nodeId')
    if node_id:
        node_id = node_id.replace('-', ':')
    if not file_key or not node_id:
        print('figma_fetch: give a Figma link with node-id, or --file and --node.', file=sys.stderr)
        return 2
    token = os.environ.get('FIGMA_API_KEY', '').strip()
    if not token:
        print('figma_fetch: FIGMA_API_KEY is not set. Export your Figma personal access token in this '
              'shell first; never put it in a file in the repository.', file=sys.stderr)
        return 2
    try:
        wanted = parse_export(args.export)
    except ValueError as e:
        print(f'figma_fetch: --export expects "node-id=name,...", got: {e}', file=sys.stderr)
        return 2
    try:
        result = fetch(file_key, node_id, args.out, token, args.scale)
        if wanted:
            result['assets'] = export_assets(file_key, wanted, args.out, token, args.format, args.scale)
    except FigmaError as e:
        print(f'figma_fetch: {e}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
