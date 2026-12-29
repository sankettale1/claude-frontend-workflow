#!/usr/bin/env python3
"""Compare a rendered screenshot with a Figma reference image.

Usage:
  python3 .claude/skills/frontend/scripts/visual_diff.py <reference.png> <render.png> --out <dir>
        [--offset X,Y] [--search-y 80] [--threshold 48] [--region name=x0,y0,x1,y1 ...]

Both images are placed on a white background first, so a Figma export with a transparent
background is compared as the page shows it (otherwise transparency reads as black and every
pixel differs). The render is cropped to the reference size at the offset. Without --offset the
best offset is searched for (any x; y up to --search-y), so a full-width component screenshot can
be compared with a frame-sized reference. For a full-page screenshot, raise --search-y or give
--offset. A pixel counts as different when its largest channel difference exceeds --threshold.

matchPercent is 100 minus changedPercent: the share of pixels that look the same as the design.
Writes <dir>/visual-diff.json, <dir>/diff.png (white = different) and <dir>/side-by-side.png.
Needs Pillow. Without it, prints SKIPPED and exits 3, so callers can report it as skipped.
Exit codes: 0 compared, 2 bad arguments, 3 skipped (no Pillow).
"""
import argparse
import json
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageStat
except ImportError:
    Image = None


def on_white(path):
    img = Image.open(path)
    if img.mode in ('RGBA', 'LA', 'P'):
        img = img.convert('RGBA')
        base = Image.new('RGBA', img.size, (255, 255, 255, 255))
        base.alpha_composite(img)
        return base.convert('RGB')
    return img.convert('RGB')


def crop_at(render, size, x, y):
    canvas = Image.new('RGB', size, (255, 255, 255))
    canvas.paste(render.crop((x, y, min(render.width, x + size[0]), min(render.height, y + size[1]))), (0, 0))
    return canvas


def mean_diff(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean)


def best_offset(ref, render, max_y=80):
    scale = 4
    small_ref = ref.resize((max(1, ref.width // scale), max(1, ref.height // scale)))
    small_render = render.resize((max(1, render.width // scale), max(1, render.height // scale)))
    span_x = max(0, small_render.width - small_ref.width)
    span_y = min(max(0, small_render.height - small_ref.height), max_y // scale)
    best = (None, 0, 0)
    for y in range(0, span_y + 1):
        for x in range(0, span_x + 1):
            score = mean_diff(small_ref, crop_at(small_render, small_ref.size, x, y))
            if best[0] is None or score < best[0]:
                best = (score, x, y)
    _, cx, cy = best
    best = (None, 0, 0)
    for y in range(max(0, cy * scale - scale), min(render.height - 1, cy * scale + scale) + 1):
        for x in range(max(0, cx * scale - scale), min(render.width - 1, cx * scale + scale) + 1):
            score = mean_diff(ref, crop_at(render, ref.size, x, y))
            if best[0] is None or score < best[0]:
                best = (score, x, y)
    return best[1], best[2]


def changed_share(mask, box=None):
    region = mask.crop(box) if box else mask
    hist = region.histogram()
    total = region.width * region.height
    return round(100.0 * hist[255] / total, 2) if total else 0.0


def compare(reference, render, out, offset=None, threshold=48, regions=None, search_y=80):
    ref = on_white(reference)
    ren = on_white(render)
    x, y = offset if offset else best_offset(ref, ren, search_y)
    crop = crop_at(ren, ref.size, x, y)
    diff = ImageChops.difference(ref, crop)
    channels = diff.split()
    biggest = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    mask = biggest.point(lambda v: 255 if v > threshold else 0)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    mask.save(out / 'diff.png')
    side = Image.new('RGB', (ref.width * 2 + 20, ref.height), (255, 255, 255))
    side.paste(ref, (0, 0))
    side.paste(crop, (ref.width + 20, 0))
    side.save(out / 'side-by-side.png')
    result = {
        'reference': str(reference),
        'render': str(render),
        'referenceSize': list(ref.size),
        'renderSize': list(ren.size),
        'offset': [x, y],
        'threshold': threshold,
        'changedPercent': changed_share(mask),
        'matchPercent': round(100 - changed_share(mask), 2),
        'regions': {name: changed_share(mask, box) for name, box in (regions or {}).items()},
        'diff': str(out / 'diff.png'),
        'sideBySide': str(out / 'side-by-side.png'),
    }
    (out / 'visual-diff.json').write_text(json.dumps(result, indent=1))
    return result


def parse_pair(text):
    a, b = text.split(',')
    return int(a), int(b)


def parse_region(text):
    name, box = text.split('=', 1)
    values = tuple(int(v) for v in box.split(','))
    if len(values) != 4:
        raise ValueError(text)
    return name, values


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('reference')
    ap.add_argument('render')
    ap.add_argument('--out', required=True)
    ap.add_argument('--offset', help='X,Y of the reference inside the render; searched when omitted')
    ap.add_argument('--search-y', type=int, default=80, help='how far down to search for the reference')
    ap.add_argument('--threshold', type=int, default=48)
    ap.add_argument('--region', action='append', default=[], help='name=x0,y0,x1,y1 in reference pixels')
    args = ap.parse_args(argv)
    if Image is None:
        print('visual_diff: SKIPPED: needs Pillow (python3 -m pip install --user pillow).')
        return 3
    for p in (args.reference, args.render):
        if not Path(p).is_file():
            print(f'visual_diff: no such image: {p}', file=sys.stderr)
            return 2
    try:
        offset = parse_pair(args.offset) if args.offset else None
        regions = dict(parse_region(r) for r in args.region)
    except ValueError:
        print('visual_diff: --offset is X,Y and --region is name=x0,y0,x1,y1', file=sys.stderr)
        return 2
    result = compare(args.reference, args.render, args.out, offset, args.threshold, regions, args.search_y)
    print(json.dumps({k: result[k] for k in ('offset', 'changedPercent', 'matchPercent', 'regions')}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
