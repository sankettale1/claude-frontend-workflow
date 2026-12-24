#!/usr/bin/env python3
"""Compare a component's final screenshots with its accepted baseline.

Screenshots (written by playwright_check.mjs) live in <componentDocs>/<component>/screenshots/:
  mobile.png, tablet.png, desktop.png   the final captures, replaced on every run
Baseline and results live in <componentDocs>/<component>/.baseline/ (hidden from the docs):
  <same names>.png    accepted state (created on first capture, or with --accept)
  regression.json     result per file, read by component_doc.py

Comparison uses Pillow when it is installed (ignores anti-aliasing noise up to
--tolerance of changed pixels). Without Pillow it falls back to an exact byte
comparison and says so in the result.

Usage:
  regression.py <name>                 compare, write regression.json
  regression.py <name> --accept        make the current screenshots the new baseline
  regression.py <name> --tolerance 0.2 allowed % of changed pixels (default 0.1)
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import load_config, project_root  # noqa: E402
from component_doc import docs_root  # noqa: E402
from component_registry import slug  # noqa: E402


def pixel_diff_percent(a, b):
    """Percent of pixels that differ, or None when Pillow is not installed."""
    try:
        from PIL import Image, ImageChops
        ia, ib = Image.open(a).convert('RGB'), Image.open(b).convert('RGB')
    except (ImportError, OSError):
        return None
    if ia.size != ib.size:
        return 100.0
    diff = ImageChops.difference(ia, ib).convert('L').point(lambda v: 255 if v > 8 else 0)
    changed = sum(1 for v in diff.getdata() if v)
    return 100.0 * changed / (ia.size[0] * ia.size[1])


def compare(shots, baseline, tolerance):
    results = {}
    baseline.mkdir(parents=True, exist_ok=True)
    for cur in sorted(shots.glob('*.png')):
        base = baseline / cur.name
        if not base.exists():
            shutil.copyfile(cur, base)
            results[cur.name] = {'result': 'baseline created'}
            continue
        pct = pixel_diff_percent(base, cur)
        if pct is None:
            same = base.read_bytes() == cur.read_bytes()
            results[cur.name] = {'result': 'same' if same else 'changed', 'method': 'byte compare (install Pillow for tolerant diff)'}
        else:
            changed = pct > tolerance
            results[cur.name] = {'result': 'changed' if changed else 'same', 'changedPercent': round(pct, 3)}
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name')
    ap.add_argument('--accept', action='store_true')
    ap.add_argument('--tolerance', type=float, default=0.1)
    args = ap.parse_args()

    root = project_root()
    cfg = load_config(root)
    folder = docs_root(root, cfg) / slug(args.name)
    shots, baseline = folder / 'screenshots', folder / '.baseline'
    if not shots.is_dir() or not any(shots.glob('*.png')):
        print(f'regression: no screenshots in {shots.relative_to(root)}; capture the page first')
        return 1

    if args.accept:
        baseline.mkdir(parents=True, exist_ok=True)
        for cur in shots.glob('*.png'):
            shutil.copyfile(cur, baseline / cur.name)
        print(f'regression: accepted the current screenshots as the baseline ({baseline.relative_to(root)})')
        return 0

    results = compare(shots, baseline, args.tolerance)
    (baseline / 'regression.json').write_text(json.dumps(results, indent=2) + '\n')
    for name, r in results.items():
        extra = f" ({r['changedPercent']}% changed)" if 'changedPercent' in r else ''
        print(f"  {name:24} {r['result']}{extra}")
    changed = [n for n, r in results.items() if r['result'] == 'changed']
    print(f"regression: {len(changed)} changed of {len(results)}" + (f" -> {', '.join(changed)}" if changed else ''))
    return 2 if changed else 0


if __name__ == '__main__':
    sys.exit(main())
