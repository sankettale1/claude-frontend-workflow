#!/usr/bin/env python3
"""Find every source file that belongs to a component, in any Drupal structure.

Usage:
  component_files.py <name-or-path> [--json]

Works for SDC components (components/**/<name>/<name>.component.yml), legacy
themes (templates + Sass/JS + libraries.yml), and mixed projects, across all
custom themes and modules. <name> can be written any way: PricingCard,
pricing-card, pricing_card, "Pricing card", an SDC id (mytheme:pricing-card)
or a file/folder path. Compiled output is never returned; review the sources.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fe_common import (SDC_REF, extensions, is_generated, load_config, project_root,  # noqa: E402
                       search_roots, walk_files)

SRC_EXT = ('.twig', '.scss', '.sass', '.pcss', '.css', '.less', '.js', '.ts', '.jsx', '.tsx', '.vue', '.yml', '.json', '.md')


TWIG_BLOCK = re.compile(r'\{[{%](.*?)[}%]\}', re.S)
TWIG_SET = re.compile(r'\{%-?\s*set\s+(\w+)')
TWIG_NAME = re.compile(r'(?<![\w.|])([a-z_]\w*)(?!\s*\()')
VAR_ASSIGN = re.compile(r"\$variables\[\s*['\"](\w+)['\"]\s*\]\s*=")
FUNC_DEF = re.compile(r'^function\s+(\w+)\s*\(')
TWIG_WORDS = {'if', 'elseif', 'else', 'endif', 'for', 'endfor', 'in', 'and', 'or', 'not', 'is',
              'set', 'as', 'true', 'false', 'null', 'none', 'block', 'endblock', 'include',
              'embed', 'extends', 'with', 'only', 'trans', 'endtrans', 'filter', 'endfilter',
              'spaceless', 'verbatim', 'macro', 'import', 'from', 'do', 'apply', 'endapply'}


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def variants(key):
    out = {key}
    if key.endswith('ies') and len(key) > 5:
        out.add(key[:-3] + 'y')
    elif key.endswith('s') and len(key) > 4:
        out.add(key[:-1])
    return out


def registry_files(root, query):
    try:
        from component_registry import load, slug
        entry = load(root)['components'].get(slug(query)) or {}
    except Exception:
        return []
    return [root / f for f in entry.get('files', [])
            if not f.endswith(('.libraries.yml', '.theme', '.module')) and (root / f).is_file()]


def tiered(candidates, key, name_of):
    """Exact match first, then prefix/suffix, then substring, so 'card' doesn't swallow everything."""
    for test in (lambda n: n == key, lambda n: n.endswith(key) or n.startswith(key), lambda n: key in n):
        hits = [c for c in candidates if test(norm(name_of(c)))]
        if hits:
            return hits
    return []


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    query = ' '.join(args)
    root = project_root()
    cfg = load_config(root)
    exts = extensions(cfg, root)
    relp = lambda p: Path(p).resolve().relative_to(root.resolve()).as_posix()

    files, notes = set(), []
    target = Path(query) if Path(query).is_absolute() else root / query
    if ':' in query and not target.exists():          # SDC id: provider:name
        query = query.split(':', 1)[1]
    if target.exists():
        items = target.rglob('*') if target.is_dir() else [target]
        files.update(p for p in items if p.is_file())
        name = target.name if target.is_dir() else target.name.split('.')[0]
        key = norm(re.sub(r'^(paragraph|block|node|field|views-view)-+', '', name))
    else:
        key = norm(query)
    if len(key) < 3:
        sys.exit('Name too short to match safely.')
    keys = variants(key)
    has = lambda s: any(k in s for k in keys)

    theme_path = (cfg.get('theme') or {}).get('path')
    generated_dirs = [d.rstrip('/') + '/' for d in (cfg.get('reportsDir'), cfg.get('componentDocs')
                      or (f'{theme_path}/docs/components' if theme_path else None)) if d]
    all_files = [f for base in search_roots(cfg, root) for f in walk_files(base)
                 if not any(relp(f).startswith(d) for d in generated_dirs)]
    files.update(registry_files(root, query))

    # 1. SDC components: folders that contain <folder>.component.yml.
    sdc_dirs = [f.parent for f in all_files if f.name == f'{f.parent.name}.component.yml']
    sdc_hits = next((h for h in (tiered(sdc_dirs, k, lambda d: d.name) for k in sorted(keys, key=len, reverse=True)) if h), [])
    components = []
    for d in sdc_hits:
        provider = next((n for n, p in exts.items() if p in d.parents), '?')
        components.append({'id': f'{provider}:{d.name}', 'dir': relp(d)})
        files.update(p for p in d.rglob('*') if p.is_file())

    # 2. Legacy pieces: files whose name or parent folder matches.
    for f in all_files:
        if f.suffix not in SRC_EXT or f.name.endswith(('.info.yml', '.libraries.yml', '.component.yml')):
            continue
        parts = [norm(x) for x in f.parent.parts[-3:]]
        if has(norm(f.name.split('.html')[0].split('.')[0])) or keys & set(parts):
            files.add(f)

    # 3. Library entries + their source files + templates attaching them.
    libraries, attach_patterns = [], []
    for ext, ext_dir in exts.items():
        lib_file = ext_dir / f'{ext}.libraries.yml'
        if not lib_file.exists():
            continue
        text = lib_file.read_text(errors='ignore')
        blocks = re.findall(r'^([\w.-]+):\s*\n((?:[ \t]+.*\n?|[ \t]*\n)*)', text, re.M)
        for name, body in blocks:
            if has(norm(name)) or has(norm(body)):
                line = text[:text.find(f'\n{name}:') + 1].count('\n') + 1 if not text.startswith(f'{name}:') else 1
                libraries.append({'name': f'{ext}/{name}', 'file': relp(lib_file), 'line': line})
                attach_patterns.append(f'{ext}/{name}')
                for asset in re.findall(r'([\w./-]+\.(?:css|js)):', body):
                    a = ext_dir / asset
                    if a.exists():
                        files.add(a)

    # 4. Templates that use the component (SDC include/embed or attach_library) = adapters to review.
    sdc_ids = {c['id'] for c in components}
    used_by, uses = set(), set()
    for f in all_files:
        if not f.name.endswith('.twig'):
            continue
        text = f.read_text(errors='ignore')
        refs = {f'{a}:{b}' for a, b in SDC_REF.findall(text)}
        if refs & sdc_ids or any(f"'{p}'" in text or f'"{p}"' in text for p in attach_patterns):
            if f not in files:
                used_by.add(f)
        if f in files:
            uses.update(r for r in refs if r not in sdc_ids)

    # 5. Twig partials included by legacy templates (one level, by file name).
    by_name = {}
    for f in all_files:
        if f.name.endswith('.twig'):
            by_name.setdefault(f.name, []).append(f)
    for f in [f for f in files | used_by if f.name.endswith('.twig')]:
        for ref in re.findall(r'''(?:include|embed|extends)\s*\(?\s*["']([^"':]+\.twig)["']''', f.read_text(errors='ignore')):
            files.update(by_name.get(Path(ref).name, []))

    # 6. Preprocess/hooks in .theme/.module files.
    preprocess = []
    for ext, ext_dir in exts.items():
        for php in (ext_dir / f'{ext}.theme', ext_dir / f'{ext}.module'):
            if php.exists():
                func, func_line, added = None, 0, set()
                for i, line in enumerate(php.read_text(errors='ignore').splitlines(), 1):
                    m = re.match(r'^function\s+(\w+)\s*\(', line)
                    if m:
                        func, func_line = m.group(1), i
                        if has(norm(func)):
                            preprocess.append({'function': func, 'file': relp(php), 'line': i})
                            added.add(func)
                    elif func and func not in added and has(norm(line)):
                        preprocess.append({'function': func, 'file': relp(php), 'line': func_line, 'mentions': i})
                        added.add(func)

    # 7. Preprocess that feeds a variable the templates read, e.g. $variables['x'] in hook_preprocess_page.
    # Only variables sharing a word (4+ letters) with the query are kept, so unrelated theme-wide data is ignored.
    query_words = {w for w in re.split(r'[\s_-]+', query.lower()) if len(w) >= 4}
    twig_vars = set()
    for f in files | used_by:
        if not f.name.endswith('.twig'):
            continue
        text = f.read_text(errors='ignore')
        local = set(TWIG_SET.findall(text))
        for block in TWIG_BLOCK.findall(text):
            expr = re.sub(r'"[^"]*"|\'[^\']*\'', '', block)
            twig_vars.update(TWIG_NAME.findall(expr))
        twig_vars -= local
    twig_vars -= TWIG_WORDS
    seen = {(p['file'], p['line']) for p in preprocess}
    for ext, ext_dir in exts.items():
        for php in (ext_dir / f'{ext}.theme', ext_dir / f'{ext}.module'):
            if not php.exists():
                continue
            func = None
            for i, line in enumerate(php.read_text(errors='ignore').splitlines(), 1):
                m = FUNC_DEF.match(line)
                if m:
                    func = m.group(1)
                a = VAR_ASSIGN.search(line)
                if a and a.group(1) in twig_vars and any(w in a.group(1) for w in query_words):
                    if (relp(php), i) not in seen:
                        preprocess.append({'function': func, 'file': relp(php), 'line': i,
                                           'variable': a.group(1)})
                        seen.add((relp(php), i))

    src = sorted({relp(f) for f in files | used_by if f.is_file()} - {None})
    reports = (cfg.get('reportsDir') or '\0').rstrip('/') + '/'
    src = [f for f in src if not is_generated(f, cfg, root) and not f.startswith(reports)
           and not f.endswith(('.png', '.jpg', '.svg', '.gif', '.webp'))]
    lib_files = sorted({l['file'] for l in libraries})
    kind = 'sdc' if components and not any(f.endswith('.html.twig') for f in src if relp(root / f) not in
                                            {relp(u) for u in used_by}) else ('mixed' if components else 'legacy')
    result = {
        'query': query, 'key': key, 'exists': bool(src or libraries), 'kind': kind if src else None,
        'components': components,
        'templates': [f for f in src if f.endswith('.twig') and root / f not in used_by],
        'usedBy': sorted(relp(u) for u in used_by),
        'styles': [f for f in src if f.endswith(('.scss', '.sass', '.pcss', '.css', '.less'))],
        'scripts': [f for f in src if f.endswith(('.js', '.ts', '.jsx', '.tsx', '.vue'))],
        'definitions': [f for f in src if f.endswith(('.component.yml', '.stories.js', '.stories.json', '.md'))],
        'libraries': libraries, 'preprocess': preprocess,
        'usesComponents': sorted(uses),
        'reviewFiles': sorted(set(src) | set(lib_files)),
        'tooBroad': len(src) > 40,
    }
    if '--json' in sys.argv:
        print(json.dumps(result, indent=2))
        return
    print(f"Component '{query}' (key: {key}) — {'found, ' + str(result['kind']) if result['exists'] else 'NOT FOUND'}")
    for c in components:
        print(f"  sdc       {c['id']}  ({c['dir']})")
    for g in ('definitions', 'templates', 'styles', 'scripts', 'usedBy'):
        for f in result[g]:
            print(f'  {g[:9]:9} {f}')
    for l in libraries:
        print(f"  library   {l['file']}:{l['line']}  {l['name']}")
    for p in preprocess:
        via = f"  sets $variables['{p['variable']}']" if p.get('variable') else ''
        via = via or (f"  (mentions it at line {p['mentions']})" if p.get('mentions') else '')
        print(f"  preproc   {p['file']}:{p['line']}  {p['function']}(){via}")
    if uses:
        print(f"  uses      {', '.join(sorted(uses))}")
    if result['tooBroad']:
        print('  WARNING: more than 40 files matched; use a more specific name, an SDC id or a path.')


if __name__ == '__main__':
    main()
