"""Tests for the /frontend workflow scripts and installer.

Standard library only. Run from the repository root:

    python3 -m unittest discover -s tests -v

Pillow is optional: the image-diff tests are skipped when it is not installed.
Every test works in its own temporary folder, so nothing outside it is touched.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / '.claude' / 'skills' / 'frontend' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import component_doc  # noqa: E402
import component_registry  # noqa: E402
import detect_project  # noqa: E402
import regression  # noqa: E402
import test_node  # noqa: E402

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False


def make_theme_project(root, theme='acme'):
    """A Drupal-shaped project with one custom theme (legacy templates, a build script)."""
    (root / 'web' / 'core').mkdir(parents=True)
    (root / 'web' / 'core' / 'core.services.yml').write_text('services: {}\n')
    t = root / 'web' / 'themes' / 'custom' / theme
    (t / 'templates' / 'paragraphs' / 'Card').mkdir(parents=True)
    (t / f'{theme}.info.yml').write_text('type: theme\nname: Acme\n')
    (t / 'package.json').write_text(json.dumps({'name': theme, 'scripts': {'build': 'gulp'}}))
    return t


def make_no_theme_project(root):
    (root / 'web' / 'core').mkdir(parents=True)
    (root / 'web' / 'core' / 'core.services.yml').write_text('services: {}\n')
    return root


class RegistryTests(unittest.TestCase):
    def test_slug_normalises_names(self):
        for name in ('PricingCard', 'pricing_card', 'Pricing card', 'pricing-card'):
            self.assertEqual(component_registry.slug(name), 'pricing-card', name)

    def test_figma_node_id_uses_colon_form(self):
        url = 'https://www.figma.com/design/LKmHfJyVJF6fseUgY0vt4S/UNW?node-id=2057-1244&t=abc'
        got = component_registry.parse_figma(url)
        self.assertEqual(got['fileKey'], 'LKmHfJyVJF6fseUgY0vt4S')
        self.assertEqual(got['nodeId'], '2057:1244')

    def test_figma_encoded_node_id(self):
        got = component_registry.parse_figma('https://www.figma.com/file/ABC123/x?node-id=12%3A345')
        self.assertEqual(got['nodeId'], '12:345')

    def test_no_url_gives_none(self):
        self.assertIsNone(component_registry.parse_figma(None))

    def test_remove_needs_confirmation_then_deletes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            component_registry.save(root, {'components': {'old-card': {'name': 'old-card'}}, 'updated': 'x'})
            self.assertEqual(component_registry.cmd_remove(root, 'OldCard', False), 2)
            self.assertIn('old-card', component_registry.load(root)['components'])
            self.assertEqual(component_registry.cmd_remove(root, 'OldCard', True), 0)
            self.assertNotIn('old-card', component_registry.load(root)['components'])
            self.assertEqual(component_registry.cmd_remove(root, 'OldCard', True), 1)


class DetectTests(unittest.TestCase):
    def test_theme_project_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            cfg = detect_project.detect(root)
            self.assertEqual(cfg['docroot'], 'web')
            self.assertEqual(cfg['theme']['path'], 'web/themes/custom/acme')
            self.assertEqual(cfg['reportsDir'], 'web/themes/custom/acme/docs/frontend-reviews')
            self.assertNotIn('needsTheme', cfg)

    def test_no_theme_is_flagged_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_no_theme_project(root)
            cfg = detect_project.detect(root)
            self.assertEqual(cfg['docroot'], 'web')
            self.assertTrue(cfg['needsTheme'])
            self.assertIsNone(cfg['theme']['path'])
            self.assertIsNone(cfg['reportsDir'])


class DocTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.theme = make_theme_project(self.root)
        self.cfg = {'theme': {'path': 'web/themes/custom/acme'},
                    'reportsDir': 'web/themes/custom/acme/docs/frontend-reviews'}
        self._write_registry()

    def tearDown(self):
        self._tmp.cleanup()

    def _write_registry(self):
        reg = {'components': {'pricing-card': {
            'name': 'pricing-card', 'figma': {'url': 'https://figma.example/x', 'nodeId': '1:2'},
            'files': ['web/themes/custom/acme/templates/paragraphs/Card/card.html.twig'],
            'variants': ['default', 'featured'], 'lastStatus': 'built', 'lastDate': '2026-12-01',
            'notes': ['2026-12-01: first build']}}}
        p = self.root / '.claude' / 'frontend-registry.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(reg))

    def _report(self, findings, mode='component'):
        d = self.root / self.cfg['reportsDir'] / 'pricing-card-2026-12-01'
        d.mkdir(parents=True)
        path = d / 'report.json'
        path.write_text(json.dumps({'title': 'pricing-card', 'date': '2026-12-01', 'mode': mode,
                                    'findings': findings}))
        return path

    def _readme(self):
        return (self.root / 'web/themes/custom/acme/docs/components/pricing-card/README.md').read_text()

    def test_counts_use_distinct_letters(self):
        counts = {'a11y': {'major': 2, 'minor': 3}}
        self.assertEqual(component_doc.fmt_counts(counts), 'a11y M2, a11y m3')

    def test_critical_is_the_next_step(self):
        report = self._report([{'severity': 'critical', 'area': 'a11y', 'file': 'x', 'issue': 'i', 'fix': 'f'}])
        component_doc.build(self.root, self.cfg, 'pricing-card', report)
        self.assertIn('fix the critical items first.', self._readme())

    def test_majors_block_release(self):
        report = self._report([{'severity': 'major', 'area': 'perf', 'file': 'x', 'issue': 'i', 'fix': 'f'}] * 2)
        component_doc.build(self.root, self.cfg, 'pricing-card', report)
        self.assertIn('fix the 2 major item(s) before release.', self._readme())

    def test_clean_report_has_nothing_open(self):
        report = self._report([])
        component_doc.build(self.root, self.cfg, 'pricing-card', report)
        self.assertIn('nothing open from the last review.', self._readme())

    def test_latest_report_found_in_component_date_folder(self):
        self._report([])
        found = component_doc.latest_report(self.root, self.cfg)
        self.assertEqual(found.name, 'report.json')
        self.assertEqual(found.parent.name, 'pricing-card-2026-12-01')

    def test_relative_report_path_is_accepted(self):
        path = self._report([{'severity': 'critical', 'area': 'a11y', 'file': 'x', 'title': 'Missing alt'}])
        cwd = os.getcwd()
        try:
            os.chdir(self.root)
            rel = os.path.relpath(path, self.root)
            component_doc.build(Path('.'), self.cfg, 'pricing-card', rel)
        finally:
            os.chdir(cwd)
        self.assertIn('fix the critical items first', self._readme())

    def test_unknown_component_fails_with_message(self):
        with self.assertRaises(SystemExit):
            component_doc.build(self.root, self.cfg, 'nope')


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.shots = Path(self._tmp.name) / 'screenshots'
        self.shots.mkdir()
        self.base = Path(self._tmp.name) / '.baseline'

    def tearDown(self):
        self._tmp.cleanup()

    def test_first_capture_becomes_baseline(self):
        (self.shots / 'desktop.png').write_bytes(b'AAAA')
        res = regression.compare(self.shots, self.base, 0.1)
        self.assertEqual(res['desktop.png']['result'], 'baseline created')
        self.assertTrue((self.base / 'desktop.png').exists())

    def test_identical_bytes_are_same_without_pillow(self):
        self.base.mkdir()
        (self.base / 'desktop.png').write_bytes(b'AAAA')
        (self.shots / 'desktop.png').write_bytes(b'AAAA')
        if HAVE_PIL:
            self.skipTest('byte fallback only runs without Pillow')
        self.assertEqual(regression.compare(self.shots, self.base, 0.1)['desktop.png']['result'], 'same')

    @unittest.skipUnless(HAVE_PIL, 'needs Pillow')
    def test_pixel_diff_flags_a_real_change(self):
        from PIL import Image, ImageDraw
        self.base.mkdir()
        base = Image.new('RGB', (400, 300), (255, 255, 255))
        ImageDraw.Draw(base).rectangle((20, 20, 200, 120), fill=(0, 0, 255))
        base.save(self.base / 'desktop.png')
        changed = base.copy()
        ImageDraw.Draw(changed).rectangle((220, 150, 380, 280), fill=(255, 0, 0))
        changed.save(self.shots / 'desktop.png')
        self.assertEqual(regression.compare(self.shots, self.base, 0.1)['desktop.png']['result'], 'changed')

    @unittest.skipUnless(HAVE_PIL, 'needs Pillow')
    def test_pixel_diff_ignores_identical_images(self):
        from PIL import Image
        self.base.mkdir()
        Image.new('RGB', (50, 50), (1, 2, 3)).save(self.base / 'desktop.png')
        Image.new('RGB', (50, 50), (1, 2, 3)).save(self.shots / 'desktop.png')
        self.assertEqual(regression.compare(self.shots, self.base, 0.1)['desktop.png']['result'], 'same')


PLAYWRIGHT_CHECK = SCRIPTS / 'playwright_check.mjs'
CHROME = os.environ.get('FE_CHROME', '/usr/bin/google-chrome')
NODE = os.environ.get('FE_NODE', 'node')


def node_major(binary=NODE):
    try:
        out = subprocess.run([binary, '-p', 'process.versions.node'], capture_output=True, text=True, timeout=20)
        return int(out.stdout.strip().split('.')[0]) if out.returncode == 0 else 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


class PlaywrightCheckTests(unittest.TestCase):
    def test_refuses_to_run_without_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            lone = Path(tmp) / 'playwright_check.mjs'
            lone.write_text(PLAYWRIGHT_CHECK.read_text())
            result = subprocess.run([NODE, str(lone), 'http://localhost:1/', str(Path(tmp) / 'out')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    @unittest.skipUnless(node_major() >= 20 and (SCRIPTS / 'node_modules' / 'playwright-core').is_dir()
                         and Path(CHROME).exists(),
                         'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_keeps_only_three_final_screenshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'page.html'
            page.write_text('<!doctype html><title>t</title><h1>Hello</h1><div style="height:2000px"></div>')
            comp = Path(tmp) / 'comp'
            (comp / 'screenshots').mkdir(parents=True)
            (comp / 'screenshots' / 'current-390.png').write_bytes(b'old')
            run = subprocess.run([NODE, str(PLAYWRIGHT_CHECK), page.as_uri(), str(comp),
                                  '--widths', '390,768,1440', '--chrome', CHROME,
                                  '--report-dir', str(Path(tmp) / 'report')],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            names = sorted(p.name for p in (comp / 'screenshots').iterdir())
            self.assertEqual(names, ['desktop.png', 'mobile.png', 'tablet.png'])
            checks = json.loads((Path(tmp) / 'report' / 'checks.json').read_text())
            self.assertEqual(sorted(checks['widths']), ['desktop', 'mobile', 'tablet'])


class InstallerTests(unittest.TestCase):
    def _install(self, target, *flags):
        return subprocess.run(['bash', str(REPO / 'install.sh'), str(target), *flags],
                              capture_output=True, text=True, cwd=REPO)

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            out = self._install(root, '--dry-run')
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn('Nothing was written', out.stdout)
            self.assertFalse((root / '.claude').exists())

    def test_install_detects_theme_and_keeps_existing_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            out = self._install(root)
            self.assertEqual(out.returncode, 0, out.stderr)
            cfg = json.loads((root / '.claude' / 'frontend.config.json').read_text())
            self.assertEqual(cfg['theme']['path'], 'web/themes/custom/acme')
            self.assertTrue((root / '.claude' / 'skills' / 'frontend' / 'SKILL.md').exists())
            self.assertTrue(os.access(root / '.claude' / 'hooks' / 'guard_paths.py', os.X_OK))

            (root / '.claude' / 'frontend.config.json').write_text('{"mine": true}')
            again = self._install(root)
            self.assertIn('kept', again.stdout)
            self.assertIn('"mine"', (root / '.claude' / 'frontend.config.json').read_text())

    def test_no_theme_warns_in_install_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_no_theme_project(root)
            out = self._install(root)
            self.assertIn('no custom theme was found', out.stdout)

    def test_unknown_option_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._install(tmp, '--nonsense')
            self.assertEqual(out.returncode, 2)


class ComponentFilesTests(unittest.TestCase):
    def test_preprocess_feeding_a_template_variable_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            theme = make_theme_project(root)
            (theme / 'templates' / 'pages').mkdir(parents=True)
            (theme / 'templates' / 'pages' / 'acme-listing.html.twig').write_text(
                '{% for f in acme_filters %}{{ f.label }}{% endfor %}\n')
            (theme / 'acme.theme').write_text(
                '<?php\n\nfunction acme_preprocess_page(&$variables) {\n'
                "  $variables['acme_filters'] = [];\n}\n\n"
                "function acme_unrelated(&$variables) {\n  $variables['other'] = [];\n}\n")
            install = subprocess.run(['bash', str(REPO / 'install.sh'), str(root)], capture_output=True, text=True)
            self.assertEqual(install.returncode, 0, install.stderr)
            script = root / '.claude' / 'skills' / 'frontend' / 'scripts' / 'component_files.py'
            result = subprocess.run([sys.executable, str(script), 'acme listing', '--json'],
                                    capture_output=True, text=True, cwd=root,
                                    env={**os.environ, 'CLAUDE_PROJECT_DIR': str(root)})
            self.assertEqual(result.returncode, 0, result.stderr)
            found = json.loads(result.stdout)['preprocess']
            variables = [p.get('variable') for p in found]
            self.assertIn('acme_filters', variables)
            self.assertNotIn('other', variables)


class TestNodeTests(unittest.TestCase):
    def test_payload_round_trips_the_settings(self):
        import base64
        data = {'type': 'stats_highlight', 'set': {'paragraph_view_mode': 'statement'}, 'languages': ['ar']}
        line = test_node.payload(data)
        encoded = line.split("'")[1]
        self.assertEqual(json.loads(base64.b64decode(encoded)), data)
        self.assertTrue(line.startswith('$cfg = json_decode('))

    def test_last_json_takes_the_final_json_line(self):
        out = 'Warning: something\n{"nid": 1}\nnoise\n{"nid": 672390, "source": "copied"}\n'
        self.assertEqual(test_node.last_json(out)['nid'], 672390)

    def test_parse_sets_splits_on_first_equals(self):
        self.assertEqual(test_node.parse_sets(['paragraph_view_mode=gradient_text_only', 'a=b=c']),
                         {'paragraph_view_mode': 'gradient_text_only', 'a': 'b=c'})

    def test_parse_sets_rejects_missing_equals(self):
        with self.assertRaises(SystemExit):
            test_node.parse_sets(['no_equals_here'])

    def test_type_names_are_restricted(self):
        self.assertTrue(test_node.TYPE_RE.match('colour_illustration_card'))
        self.assertIsNone(test_node.TYPE_RE.match('bad type;drop'))

    def test_php_body_drops_the_open_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'x.php'
            f.write_text('<?php\necho 1;\n')
            self.assertEqual(test_node.php_body(f), 'echo 1;')


class EndToEndTests(unittest.TestCase):
    """Install, record a component, capture, regress, document: the whole flow in one temp project."""

    def test_full_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            theme = make_theme_project(root)
            install = subprocess.run(['bash', str(REPO / 'install.sh'), str(root)], capture_output=True, text=True)
            self.assertEqual(install.returncode, 0, install.stderr)
            env = {**os.environ, 'CLAUDE_PROJECT_DIR': str(root)}
            script = root / '.claude' / 'skills' / 'frontend' / 'scripts'

            def run(*args):
                return subprocess.run([sys.executable, str(script / args[0]), *args[1:]],
                                      capture_output=True, text=True, env=env, cwd=root)

            up = run('component_registry.py', 'upsert', 'PricingCard', '--figma-url',
                     'https://www.figma.com/design/KEY/x?node-id=1-2', '--variants', 'default',
                     '--status', 'built', '--note', 'first build')
            self.assertEqual(up.returncode, 0, up.stderr)
            look = run('component_registry.py', 'lookup', 'pricing_card')
            self.assertIn('node 1:2', look.stdout)

            shots = theme / 'docs' / 'components' / 'pricing-card' / 'screenshots'
            shots.mkdir(parents=True)
            (shots / 'desktop.png').write_bytes(b'AAAA')
            first = run('regression.py', 'pricing-card')
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

            report_dir = theme / 'docs' / 'frontend-reviews' / 'pricing-card-2026-12-01'
            report_dir.mkdir(parents=True)
            (report_dir / 'report.json').write_text(json.dumps({
                'title': 'pricing-card', 'date': '2026-12-01', 'mode': 'component',
                'findings': [{'severity': 'minor', 'area': 'standards', 'file': 'x', 'issue': 'i', 'fix': 'f'}]}))
            doc = run('component_doc.py', 'PricingCard')
            self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)
            readme = (theme / 'docs' / 'components' / 'pricing-card' / 'README.md').read_text()
            self.assertIn('## Summary for stakeholders', readme)
            self.assertIn('m1', readme)
            self.assertIn('nothing blocking', readme)


if __name__ == '__main__':
    unittest.main()
