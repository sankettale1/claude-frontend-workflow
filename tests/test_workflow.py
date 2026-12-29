"""Tests for the /frontend workflow scripts and installer.

Standard library only. Run from the repository root:

    python3 -m unittest discover -s tests -v

Pillow is optional: the image-diff tests are skipped when it is not installed.
Every test works in its own temporary folder, so nothing outside it is touched.
"""
import contextlib
import io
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
import known_issues  # noqa: E402
import component_registry  # noqa: E402
import detect_project  # noqa: E402
import regression  # noqa: E402
import test_node  # noqa: E402
import backend  # noqa: E402
import figma_fetch  # noqa: E402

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
        from unittest import mock
        with mock.patch.dict(sys.modules, {'PIL': None}):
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
            (Path(tmp) / 'page_prep.mjs').write_text((SCRIPTS / 'page_prep.mjs').read_text())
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


class GuardBashTests(unittest.TestCase):
    HOOK = REPO / '.claude' / 'hooks' / 'guard_bash.py'

    def decision(self, command):
        out = subprocess.run([sys.executable, str(self.HOOK)], input=json.dumps({'tool_input': {'command': command}}),
                             capture_output=True, text=True, cwd=str(self.HOOK.parent))
        if not out.stdout.strip():
            return None
        return json.loads(out.stdout)['hookSpecificOutput']['permissionDecision']

    def test_force_push_is_denied(self):
        self.assertEqual(self.decision('git push --force origin main'), 'deny')
        self.assertEqual(self.decision('git push -f'), 'deny')

    def test_force_flag_in_a_later_command_is_not_a_force_push(self):
        self.assertEqual(self.decision('git push origin main; ./install.sh /p --force'), 'ask')
        self.assertEqual(self.decision('git push origin main && ./install.sh /p --force'), 'ask')

    def test_drush_rules_stay_within_one_command(self):
        self.assertEqual(self.decision('ddev drush sql:drop -y'), 'deny')
        self.assertIsNone(self.decision('ddev drush cr; echo si'))


class InstallerSafetyTests(unittest.TestCase):
    def _install(self, target, *flags):
        return subprocess.run(['bash', str(REPO / 'install.sh'), str(target), *flags],
                              capture_output=True, text=True, cwd=REPO)

    def test_repeat_install_keeps_the_original_settings_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            (root / '.claude').mkdir()
            original = {'hooks': {}, 'mine': True}
            (root / '.claude' / 'settings.json').write_text(json.dumps(original))
            self.assertEqual(self._install(root).returncode, 0)
            backup = (root / '.claude' / 'settings.json.bak').read_text()
            self.assertEqual(json.loads(backup), original)
            again = self._install(root)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertEqual((root / '.claude' / 'settings.json.bak').read_text(), backup)
            self.assertIn('unchanged', again.stdout)

    def test_no_python_bytecode_is_copied_into_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            self.assertEqual(list((root / '.claude').rglob('__pycache__')), [])

    def test_broken_settings_json_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            (root / '.claude').mkdir()
            (root / '.claude' / 'settings.json').write_text('{not json')
            out = self._install(root)
            self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
            self.assertIn('not valid JSON', out.stderr)
            self.assertFalse((root / '.claude' / 'skills').exists())
            self.assertFalse((root / '.claude' / 'frontend.config.json').exists())

    def test_force_keeps_config_registry_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            (root / '.claude' / 'frontend.config.json').write_text('{"mine": true}')
            (root / '.claude' / 'frontend-registry.json').write_text('{"components": {"x": {"testUrl": "https://keep"}}}')
            report = root / 'web' / 'themes' / 'custom' / 'acme' / 'docs' / 'frontend-reviews' / 'x' / 'report.md'
            report.parent.mkdir(parents=True)
            report.write_text('kept')
            out = self._install(root, '--force')
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn('"mine"', (root / '.claude' / 'frontend.config.json').read_text())
            self.assertIn('https://keep', (root / '.claude' / 'frontend-registry.json').read_text())
            self.assertEqual(report.read_text(), 'kept')

    def test_force_reports_files_no_longer_shipped_without_deleting_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            old = root / '.claude' / 'skills' / 'frontend' / 'scripts' / 'retired_tool.py'
            old.write_text('print(1)\n')
            out = self._install(root, '--force')
            self.assertIn('retired_tool.py', out.stdout)
            self.assertTrue(old.exists())

    def test_verify_passes_on_an_installed_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            out = self._install(root, '--verify')
            self.assertIn('scripts installed', out.stdout)
            self.assertIn('hooks registered', out.stdout)
            self.assertNotIn('FAIL ', out.stdout)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_verify_checks_the_configured_screenshot_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            fake = root / 'node22'
            fake.write_text('#!/bin/sh\necho 22.1.0\n')
            fake.chmod(0o755)
            cfg_path = root / '.claude' / 'frontend.config.json'
            cfg = json.loads(cfg_path.read_text())
            cfg['screenshotNode'] = str(fake)
            cfg_path.write_text(json.dumps(cfg))
            out = self._install(root, '--verify')
            self.assertIn('Node.js 22.1.0 (screenshotNode)', out.stdout)

    def test_verify_fails_on_an_unreadable_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            (root / '.claude' / 'frontend-registry.json').write_text('{broken')
            out = self._install(root, '--verify')
            self.assertEqual(out.returncode, 1)
            self.assertIn('component registry', out.stdout)

    def test_verify_warns_when_local_url_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_theme_project(root)
            self.assertEqual(self._install(root).returncode, 0)
            out = self._install(root, '--verify')
            self.assertIn('WARN', out.stdout)
            self.assertIn('localUrl', out.stdout)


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

    def test_plural_name_finds_view_mode_files_and_skips_generated_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            theme = make_theme_project(root)
            tpl = theme / 'templates' / 'paragraphs' / 'Cards'
            tpl.mkdir(parents=True)
            (tpl / 'paragraph--cards--colour-card.html.twig').write_text('<div class="colour-cards"></div>\n')
            docs = theme / 'docs' / 'components' / 'colour-cards'
            docs.mkdir(parents=True)
            (docs / 'README.md').write_text('generated\n')
            (theme / 'acme.theme').write_text(
                "<?php\n\nfunction acme_theme_suggestions_paragraph_alter(array &$s, array $v) {\n"
                "  if ($mode === 'colour_card') {\n    $s[] = 'x';\n  }\n}\n")
            install = subprocess.run(['bash', str(REPO / 'install.sh'), str(root)], capture_output=True, text=True)
            self.assertEqual(install.returncode, 0, install.stderr)
            script = root / '.claude' / 'skills' / 'frontend' / 'scripts' / 'component_files.py'
            result = subprocess.run([sys.executable, str(script), 'colour-cards', '--json'],
                                    capture_output=True, text=True, cwd=root,
                                    env={**os.environ, 'CLAUDE_PROJECT_DIR': str(root)})
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertTrue(any(f.endswith('paragraph--cards--colour-card.html.twig') for f in data['templates']))
            self.assertFalse(any('/docs/components/' in f for f in data['reviewFiles']))
            self.assertEqual([p['function'] for p in data['preprocess']], ['acme_theme_suggestions_paragraph_alter'])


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


class LayoutTests(unittest.TestCase):
    """Detection must work for the common Drupal layouts, not only web/."""

    def make(self, root, docroot):
        base = root if docroot == '.' else root / docroot
        (base / 'core').mkdir(parents=True)
        (base / 'core' / 'core.services.yml').write_text('services: {}\n')
        theme = base / 'themes' / 'custom' / 'acme'
        (theme / 'templates' / 'paragraphs' / 'Card').mkdir(parents=True)
        (theme / 'acme.info.yml').write_text('type: theme\nname: Acme\n')
        return theme

    def test_theme_is_found_in_each_docroot_layout(self):
        for docroot in ('web', 'docroot', 'html', 'public', '.'):
            with self.subTest(docroot=docroot), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                theme = self.make(root, docroot)
                cfg = detect_project.detect(root)
                self.assertEqual(cfg['docroot'], docroot)
                self.assertEqual(cfg['theme']['path'], theme.relative_to(root).as_posix())
                self.assertNotIn('needsTheme', cfg)

    def test_ddev_url_keeps_a_custom_router_port(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'site'
            (root / '.ddev').mkdir(parents=True)
            home = Path(tmp) / 'home'
            (home / '.ddev').mkdir(parents=True)
            (home / '.ddev' / 'global_config.yaml').write_text('router_https_port: "443"\n')
            with mock.patch.object(Path, 'home', return_value=home):
                (root / '.ddev' / 'config.yaml').write_text('name: Shop-UK\nrouter_https_port: "8444"\n')
                self.assertEqual(detect_project.ddev_url(root), 'https://shop-uk.ddev.site:8444')
                (root / '.ddev' / 'config.yaml').write_text('name: shop\n')
                self.assertEqual(detect_project.ddev_url(root), 'https://shop.ddev.site')
                (home / '.ddev' / 'global_config.yaml').write_text('router_https_port: 9443\nproject_tld: test\n')
                self.assertEqual(detect_project.ddev_url(root), 'https://shop.test:9443')
            self.assertEqual(detect_project.ddev_url(root, {'primary_url': 'https://x.ddev.site:8444/'}),
                             'https://x.ddev.site:8444')

    def test_assets_scss_compiled_to_css_is_a_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            theme = self.make(root, 'docroot')
            for d in ('assets/scss', 'css', 'assets/js', 'js'):
                (theme / d).mkdir(parents=True)
            pairs = {(p['source'], p['output']) for p in detect_project.compiled_pairs(root, theme)}
            rel = theme.relative_to(root).as_posix()
            self.assertIn((f'{rel}/assets/scss/', f'{rel}/css/'), pairs)
            self.assertIn((f'{rel}/assets/js/', f'{rel}/js/'), pairs)


class MinifiedOutputTests(unittest.TestCase):
    def test_min_js_output_maps_back_to_its_source(self):
        import fe_common
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 't' / 'assets' / 'js').mkdir(parents=True)
            (root / 't' / 'assets' / 'js' / 'cards.js').write_text('x')
            cfg = {'compiled': [{'source': 't/assets/js/', 'sourceExt': '.js', 'output': 't/js/', 'outputExt': '.js'}]}
            self.assertEqual(fe_common.compiled_source('t/js/cards.min.js', cfg, root), 't/assets/js/cards.js')
            self.assertEqual(fe_common.compiled_source('t/js/cards.js', cfg, root), 't/assets/js/cards.js')
            self.assertTrue(fe_common.is_generated('t/js/cards.min.js', cfg, root))
            self.assertIsNone(fe_common.compiled_source('t/js/other.min.js', cfg, root))


class ThemeChoiceTests(unittest.TestCase):
    def themes(self):
        def t(name, base=None, templates=0, pkg=False):
            return {'name': name, 'base': base, 'templates': templates, 'components': 0, 'pkg': {'x': 1} if pkg else {}}
        return [t('site_child', 'site_base', 5), t('site_base', None, 40, True), t('other', None, 300, True),
                t('hq', None, 200, True), t('default_theme', None, 10)]

    def pick(self, live, rendered):
        return detect_project.choose_theme(self.themes(), live, rendered, live)['name']

    def test_default_theme_wins_when_it_or_its_base_renders(self):
        self.assertEqual(self.pick('site_child', {'site_base': 4}), 'site_child')

    def test_rendered_theme_wins_over_an_unused_default(self):
        self.assertEqual(self.pick('default_theme', {'hq': 15}), 'hq')

    def test_without_a_site_the_scoring_is_used(self):
        self.assertEqual(self.pick(None, {}), 'other')

    def test_collapse_keeps_only_top_folders(self):
        self.assertEqual(detect_project.collapse(['a/b/', 'a/', 'c/d/', 'c/d/e/']), ['a/', 'c/d/'])


class MergeBaseTests(unittest.TestCase):
    def git(self, root, *args):
        subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True,
                       env={**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't',
                            'GIT_COMMITTER_EMAIL': 't@t'})

    def test_closest_base_wins_and_base_branch_overrides(self):
        import fe_common
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.claude').mkdir()
            (root / '.claude' / 'frontend.config.json').write_text('{}')
            self.git(root, 'init', '-q', '-b', 'master')
            self.git(root, 'commit', '-q', '--allow-empty', '-m', 'm1')
            self.git(root, 'checkout', '-q', '-b', 'test-10')
            for i in range(5):
                self.git(root, 'commit', '-q', '--allow-empty', '-m', f'i{i}')
            self.git(root, 'checkout', '-q', '-b', 'develop', 'master')
            self.git(root, 'commit', '-q', '--allow-empty', '-m', 'd1')
            self.git(root, 'checkout', '-q', '-b', 'feature', 'test-10')
            self.git(root, 'commit', '-q', '--allow-empty', '-m', 'f1')
            ref, _ = fe_common.merge_base(root)
            self.assertEqual(ref, 'master')
            (root / '.claude' / 'frontend.config.json').write_text('{"baseBranch": "test-10"}')
            ref, sha = fe_common.merge_base(root)
            self.assertEqual(ref, 'test-10')
            out = subprocess.run(['git', '-C', str(root), 'rev-parse', 'test-10'], capture_output=True, text=True)
            self.assertEqual(sha, out.stdout.strip())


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



ACCORDION_FIXTURE = """<!doctype html><title>accordion</title>
<div class="accordion"><div class="card">
<div class="card-title" role="button" tabindex="0" aria-expanded="false">Item</div>
<div class="collapse line-body" id="c1">Body text</div></div></div>
<script>
var t = document.querySelector('.card-title'), c = document.querySelector('.collapse');
t.addEventListener('click', function () {
  var open = !c.classList.contains('show');
  c.classList.toggle('show', open);
  %s
});
</script>"""

PLAIN_FIXTURE = '<!doctype html><title>plain</title><h1>No widgets here</h1>'


def can_run_browser():
    return node_major() >= 20 and (SCRIPTS / 'node_modules' / 'playwright-core').is_dir() and Path(CHROME).exists()


class RegistryTestUrlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / '.claude').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_registry(self, data):
        (self.root / '.claude' / 'frontend-registry.json').write_text(json.dumps(data))

    def test_set_test_url_keeps_existing_fields(self):
        self.write_registry({'components': {'hero-banner': {
            'name': 'hero-banner', 'files': ['a.twig'], 'notes': ['2026-01-01: built'], 'lastStatus': 'built'}}})
        component_registry.set_test_url(self.root, 'Hero banner', 'https://x.ddev.site/en/node/1', 1)
        entry = component_registry.load(self.root)['components']['hero-banner']
        self.assertEqual(entry['testUrl'], 'https://x.ddev.site/en/node/1')
        self.assertEqual(entry['testNid'], 1)
        self.assertEqual(entry['files'], ['a.twig'])
        self.assertEqual(entry['notes'], ['2026-01-01: built'])
        self.assertEqual(entry['lastStatus'], 'built')

    def test_missing_url_prints_how_to_create_one(self):
        self.write_registry({'components': {}})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = component_registry.cmd_test_url(self.root, 'stats-highlight', None, None, False)
        self.assertEqual(code, 1)
        self.assertIn('test_node.py stats_highlight', err.getvalue())

    def test_registered_url_is_printed(self):
        component_registry.set_test_url(self.root, 'stats-highlight', 'https://x/en/node/9', 9)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = component_registry.cmd_test_url(self.root, 'Stats highlight', None, None, False)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), 'https://x/en/node/9')

    def test_unreadable_registry_is_not_overwritten(self):
        path = self.root / '.claude' / 'frontend-registry.json'
        path.write_text('{not json')
        with self.assertRaises(component_registry.RegistryError):
            component_registry.set_test_url(self.root, 'x', 'https://x', 1)
        self.assertEqual(path.read_text(), '{not json')

    def test_old_records_without_test_url_still_work(self):
        self.write_registry({'components': {'card': {'name': 'card', 'lastStatus': 'built', 'files': []}}})
        self.assertIsNone(component_registry.load(self.root)['components']['card'].get('testUrl'))


class KnownIssuesTests(unittest.TestCase):
    axe = [
        {'id': 'color-contrast', 'impact': 'serious', 'nodes': 9, 'help': 'contrast'},
        {'id': 'link-name', 'impact': 'serious', 'nodes': 1, 'help': 'links'},
    ]

    def test_unknown_rule_is_new(self):
        out = known_issues.classify(self.axe, [], 'card')
        self.assertEqual({i['id']: i['status'] for i in out}, {'color-contrast': 'new', 'link-name': 'new'})

    def test_known_rule_without_limit_is_known_and_keeps_note(self):
        known = [{'rule': 'color-contrast', 'note': 'site palette'}]
        out = {i['id']: i for i in known_issues.classify(self.axe, known, 'card')}
        self.assertEqual(out['color-contrast']['status'], 'known')
        self.assertEqual(out['color-contrast']['note'], 'site palette')
        self.assertEqual(out['link-name']['status'], 'new')

    def test_more_elements_than_accepted_is_grew(self):
        known = [{'rule': 'color-contrast', 'note': 'site palette', 'maxNodes': 4}]
        status = known_issues.classify(self.axe, known, 'card')[0]['status']
        self.assertEqual(status, 'grew')

    def test_scope_limits_the_known_issue_to_listed_components(self):
        known = [{'rule': 'color-contrast', 'note': 'only hero', 'components': ['hero']}]
        self.assertEqual(known_issues.classify(self.axe, known, 'card')[0]['status'], 'new')
        self.assertEqual(known_issues.classify(self.axe, known, 'hero')[0]['status'], 'known')

    def test_nothing_is_dropped(self):
        checks = {'widths': {'mobile': {'width': 390, 'axeViolations': self.axe}}}
        known = [{'rule': 'color-contrast', 'note': 'site palette'}]
        summary = known_issues.summarise(checks, known, 'card')['mobile']
        self.assertEqual(len(summary['new']) + len(summary['known']) + len(summary['grew']), 2)

    def test_entry_without_note_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            Path(tmp, '.claude', 'frontend-known-issues.json').write_text(
                json.dumps({'accessibility': [{'rule': 'color-contrast', 'note': '  '}]}))
            with self.assertRaises(known_issues.KnownIssuesError):
                known_issues.load(Path(tmp))


class TestNodeHelperTests(unittest.TestCase):
    def test_component_names_become_type_names(self):
        self.assertEqual(test_node.normalise_component('Timeline-Component'), 'timeline_component')

    def test_sets_are_parsed_and_checked(self):
        self.assertEqual(test_node.parse_sets(['paragraph_view_mode=statement']), {'paragraph_view_mode': 'statement'})
        with self.assertRaises(SystemExit):
            test_node.parse_sets(['bad'])

    def test_variant_registers_under_its_own_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            key = test_node.register(Path(tmp), 'full_width_banner', {'paragraph_view_mode': 'gradient_text_only'},
                                     {'type': 'full_width_banner', 'url': 'https://x/en/node/5', 'nid': 5})
            self.assertEqual(key, 'full-width-banner-gradient-text-only')
            data = component_registry.load(Path(tmp))['components']
            self.assertEqual(data[key]['testUrl'], 'https://x/en/node/5')
            self.assertEqual(data[key]['testNid'], 5)


class MissingKnownIssuesFileTests(unittest.TestCase):
    def test_project_without_known_issues_file_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            self.assertEqual(known_issues.load(Path(tmp)), [])
            out = known_issues.classify([{'id': 'color-contrast', 'nodes': 2}], [], 'card')
            self.assertEqual(out[0]['status'], 'new')


class RunSummaryTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'run_summary.py'

    def make_run(self, tmp, known=None):
        root = Path(tmp)
        (root / '.claude').mkdir()
        (root / '.claude' / 'frontend.config.json').write_text('{}')
        if known is not None:
            (root / '.claude' / 'frontend-known-issues.json').write_text(json.dumps(known))
        folder = root / 'reports' / 'card-2026-12-24'
        folder.mkdir(parents=True)
        (folder / 'checks.json').write_text(json.dumps({
            'url': 'https://x/en/node/1', 'date': '2026-12-24',
            'widths': {'mobile': {'width': 390, 'consoleErrors': [], 'failedRequests': [], 'httpErrors': [],
                                  'axeViolations': [{'id': 'color-contrast', 'impact': 'serious', 'nodes': 2},
                                                    {'id': 'label', 'impact': 'critical', 'nodes': 1}],
                                  'lcpMs': 300, 'lcpSamples': [280, 300, 320]}}}))
        (folder / 'interactions.json').write_text(json.dumps({
            'url': 'https://x/en/node/1', 'date': '2026-12-24', 'widths': [390],
            'results': [{'name': 'accordion', 'width': 390, 'status': 'failed', 'message': 'aria wrong', 'steps': []}]}))
        return root, folder

    def run_summary(self, root, folder):
        out = subprocess.run([sys.executable, str(self.SCRIPT), str(folder), '--component', 'card'],
                             cwd=root, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return (folder / 'summary.md').read_text()

    def test_new_and_known_are_kept_apart_and_a_fail_is_never_known(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, folder = self.make_run(tmp, known={'accessibility': [
                {'rule': 'color-contrast', 'note': 'site palette'}]})
            md = self.run_summary(root, folder)
            self.assertIn('NEW/GREW: label (1); known: color-contrast (2)', md)
            self.assertIn('| 390px accessibility | FAIL | component defect |', md)
            self.assertIn('| 390px accordion | FAIL | component defect | aria wrong |', md)
            self.assertIn('| 390px LCP | PASS |', md)
            self.assertIn('average 300 ms of 3 loads: 280, 300, 320 ms', md)

    def test_missing_checks_are_skipped_with_a_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, folder = self.make_run(tmp)
            (folder / 'checks.json').unlink()
            (folder / 'interactions.json').unlink()
            md = self.run_summary(root, folder)
            self.assertIn('| Playwright checks | SKIPPED | environment |', md)
            self.assertIn('| interactions | SKIPPED | environment |', md)

    def test_invalid_known_issues_file_stops_the_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, folder = self.make_run(tmp, known={'accessibility': [{'rule': 'color-contrast', 'note': ' '}]})
            out = subprocess.run([sys.executable, str(self.SCRIPT), str(folder)], cwd=root, capture_output=True, text=True)
            self.assertNotEqual(out.returncode, 0)
            self.assertIn('needs a "rule" and a non-empty "note"', out.stderr)


class InteractionTests(unittest.TestCase):
    INTERACTIONS = SCRIPTS / 'interactions.mjs'

    def run_on(self, html, tmp):
        page = Path(tmp) / 'page.html'
        page.write_text(html)
        return subprocess.run([NODE, str(self.INTERACTIONS), page.as_uri(), '--chrome', CHROME,
                               '--report-dir', str(Path(tmp) / 'report')],
                              capture_output=True, text=True, timeout=120)

    def test_refuses_to_run_without_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            lone = Path(tmp) / 'interactions.mjs'
            lone.write_text(self.INTERACTIONS.read_text())
            (Path(tmp) / 'page_prep.mjs').write_text((SCRIPTS / 'page_prep.mjs').read_text())
            result = subprocess.run([NODE, str(lone), 'http://localhost:1/'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_accordion_passes_when_state_and_aria_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_on(ACCORDION_FIXTURE % "t.setAttribute('aria-expanded', String(open));", tmp)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            data = json.loads((Path(tmp) / 'report' / 'interactions.json').read_text())
            self.assertEqual([(r['width'], r['name'], r['status']) for r in data['results']],
                             [(390, 'accordion', 'passed'), (768, 'accordion', 'passed'), (1440, 'accordion', 'passed')])

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_accordion_fails_when_aria_expanded_is_wrong(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_on(ACCORDION_FIXTURE % '', tmp)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            data = json.loads((Path(tmp) / 'report' / 'interactions.json').read_text())
            self.assertEqual(data['results'][0]['status'], 'failed')

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_accordion_fails_when_initial_aria_is_wrong(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = ACCORDION_FIXTURE % "t.setAttribute('aria-expanded', String(open));"
            html = html.replace('aria-expanded="false"', 'aria-expanded="true"', 1)
            run = self.run_on(html, tmp)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            data = json.loads((Path(tmp) / 'report' / 'interactions.json').read_text())
            self.assertIn('initial aria-expanded', data['results'][0]['message'] if 'message' in data['results'][0] else run.stdout)

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_page_without_widgets_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_on(PLAIN_FIXTURE, tmp)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('no interactive components', run.stdout)


class LcpRunsTests(unittest.TestCase):
    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_lcp_is_the_average_of_every_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'page.html'
            page.write_text('<!doctype html><title>t</title><h1>Hello</h1>')
            comp = Path(tmp) / 'comp'
            run = subprocess.run([NODE, str(PLAYWRIGHT_CHECK), page.as_uri(), str(comp), '--widths', '390',
                                  '--chrome', CHROME, '--lcp-runs', '2', '--report-dir', str(Path(tmp) / 'r')],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            data = json.loads((Path(tmp) / 'r' / 'checks.json').read_text())
            w = data['widths']['w390']
            self.assertEqual(len(w['lcpSamples']), 2)
            known = [x for x in w['lcpSamples'] if x is not None]
            self.assertEqual(w['lcpMs'], round(sum(known) / len(known)))


class ScopedAxeTests(unittest.TestCase):
    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_targets_and_scope_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'page.html'
            page.write_text('<!doctype html><html lang="en"><title>t</title><main>'
                            '<header class="site"><img src="data:," id="outside-img"></header>'
                            '<section class="card"><img src="data:," id="inside-img"></section></main></html>')
            report = Path(tmp) / 'report'
            run = subprocess.run([NODE, str(PLAYWRIGHT_CHECK), page.as_uri(), str(Path(tmp) / 'comp'),
                                  '--widths', '390', '--chrome', CHROME, '--report-dir', str(report),
                                  '--scope', '.card'], capture_output=True, text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            checks = json.loads((report / 'checks.json').read_text())
            self.assertEqual(checks['scope'], '.card')
            w = next(iter(checks['widths'].values()))
            self.assertTrue(w['scopeFound'])
            alt = next(v for v in w['axeViolations'] if v['id'] == 'image-alt')
            self.assertEqual(alt['nodes'], 2)
            self.assertEqual(alt['scopeNodes'], 1)
            self.assertIn('#inside-img', alt['targets'])
            self.assertEqual(alt['scopeTargets'], ['#inside-img'])
            self.assertTrue(alt['summary'])
            self.assertEqual(w['componentBox']['width'], 390 - 16)
            self.assertTrue((report / 'component-390.png').exists())


class PagePrepTests(unittest.TestCase):
    PAGE = ('<!doctype html><html lang="en"><title>t</title><main><section class="card"><h2>Card</h2></section>'
            '<chat-widget style="position:fixed;right:0;bottom:0;width:60px;height:60px;display:block"></chat-widget>'
            '</main><script>setTimeout(function () {'
            'var g = document.createElement("div"); g.id = "gate";'
            'g.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.6)";'
            'g.innerHTML = \'<button id="gate-ok" type="button">Yes</button>\';'
            'g.querySelector("button").onclick = function () { g.remove(); };'
            'document.body.appendChild(g); }, 300);</script></html>')

    def run_check(self, tmp, prep):
        root = Path(tmp)
        (root / '.claude').mkdir()
        (root / '.claude' / 'frontend.config.json').write_text(json.dumps({'pagePrep': prep} if prep else {}))
        page = root / 'page.html'
        page.write_text(self.PAGE)
        report = root / 'report'
        run = subprocess.run([NODE, str(PLAYWRIGHT_CHECK), page.as_uri(), str(root / 'comp'), '--widths', '390',
                              '--chrome', CHROME, '--report-dir', str(report), '--lcp-runs', '1', '--scope', '.card'],
                             cwd=root, capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return next(iter(json.loads((report / 'checks.json').read_text())['widths'].values())), run.stderr

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_configured_popup_is_closed_and_widget_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            w, err = self.run_check(tmp, {'click': ['#gate-ok'], 'hide': ['chat-widget']})
            self.assertEqual(w['pagePrep']['clicked'], ['#gate-ok'])
            self.assertEqual(w['pagePrep']['hidden'], ['chat-widget'])
            self.assertEqual(w['pagePrep']['missing'], [])
            self.assertEqual(w['overlays'], [])
            self.assertNotIn('covers', err)

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_unconfigured_popup_is_reported_as_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            w, err = self.run_check(tmp, None)
            self.assertEqual([o['selector'] for o in w['overlays']], ['div#gate'])
            self.assertEqual(w['overlays'][0]['coversPercent'], 100)
            self.assertIn('div#gate still covers 100% of the screen', err)
            self.assertIn('pagePrep.click', err)


class ScopedSummaryTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'run_summary.py'

    def summary(self, width_data, scope='.card'):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.claude').mkdir()
            (root / '.claude' / 'frontend.config.json').write_text('{}')
            folder = root / 'r'
            folder.mkdir()
            base = {'width': 390, 'consoleErrors': [], 'failedRequests': [], 'httpErrors': [], 'lcpMs': 100,
                    'lcpSamples': [100]}
            (folder / 'checks.json').write_text(json.dumps({'url': 'u', 'date': 'd', 'scope': scope,
                                                            'widths': {'mobile': {**base, **width_data}}}))
            out = subprocess.run([sys.executable, str(self.SCRIPT), str(folder)], cwd=root,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            return (folder / 'summary.md').read_text()

    def test_overlay_and_missing_prep_selector_are_environment_warnings(self):
        md = self.summary({'scopeFound': True, 'axeViolations': [],
                           'pagePrep': {'clicked': [], 'hidden': ['chat-widget'], 'missing': ['#gate-ok']},
                           'overlays': [{'selector': 'div#gate', 'coversPercent': 100}]})
        self.assertIn('| 390px page prep | PASS | - | hid chat-widget |', md)
        self.assertIn('| 390px page prep | WARN | environment | pagePrep.click not found on the page: #gate-ok |', md)
        self.assertIn('| 390px overlay | WARN | environment | still covering the screen: div#gate (100%)', md)

    def test_page_problems_are_warnings_and_component_problems_fail(self):
        md = self.summary({'scopeFound': True, 'axeViolations': [
            {'id': 'color-contrast', 'impact': 'serious', 'nodes': 3, 'scopeNodes': 0, 'targets': ['.site a']},
            {'id': 'image-alt', 'impact': 'critical', 'nodes': 2, 'scopeNodes': 1,
             'targets': ['.card img', '.site img'], 'scopeTargets': ['.card img']}]})
        self.assertIn('| 390px accessibility | FAIL | component defect | NEW/GREW in .card: image-alt (1)', md)
        self.assertIn('elements: .card img |', md)
        self.assertIn('elements: .site a; .site img', md)
        self.assertIn('| 390px accessibility outside component | WARN | outside component |', md)
        self.assertIn('color-contrast (3), image-alt (1)', md)

    def test_clean_component_passes_despite_page_problems(self):
        md = self.summary({'scopeFound': True, 'axeViolations': [
            {'id': 'color-contrast', 'impact': 'serious', 'nodes': 3, 'scopeNodes': 0}]})
        self.assertIn('| 390px accessibility | PASS |', md)
        self.assertIn('| 390px accessibility outside component | WARN |', md)

    def test_missing_component_fails_instead_of_passing(self):
        md = self.summary({'scopeFound': False, 'axeViolations': []})
        self.assertIn('| 390px component on page | FAIL | environment | .card is not on the page', md)
        self.assertNotIn('| 390px accessibility |', md)


class FigmaFetchTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'figma_fetch.py'
    NODE_DOC = {'nodes': {'8:5484': {'document': {
        'name': 'Pledge', 'type': 'FRAME', 'absoluteBoundingBox': {'width': 100, 'height': 50},
        'fills': [{'type': 'SOLID', 'color': {'r': 1, 'g': 1, 'b': 1}}],
        'children': [{'type': 'TEXT', 'characters': 'Hello', 'fills': [{'type': 'SOLID', 'color': {'r': 0, 'g': 0, 'b': 0}}],
                      'style': {'fontFamily': 'Roboto', 'fontWeight': 700, 'fontSize': 36, 'lineHeightPx': 44}}]}}}}

    def serve(self, status=200):
        import http.server
        import threading
        doc = self.NODE_DOC
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get('X-Figma-Token')))
                if status != 200:
                    self.send_response(status)
                    self.end_headers()
                    return
                if self.path.startswith('/v1/files/'):
                    body = json.dumps(doc).encode()
                elif self.path.startswith('/v1/images/'):
                    body = json.dumps({'err': None, 'images': {
                        '8:5484': f'http://127.0.0.1:{self.server.server_port}/img.png'}}).encode()
                else:
                    body = b'\x89PNG fake'
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_port}', seen

    def run_fetch(self, out, base='http://127.0.0.1:1', token='test-token'):
        env = {k: v for k, v in os.environ.items() if k != 'FIGMA_API_KEY'}
        env['FIGMA_API_BASE'] = base
        if token:
            env['FIGMA_API_KEY'] = token
        return subprocess.run([sys.executable, str(self.SCRIPT),
                               'https://www.figma.com/design/ABC123/Name?node-id=8-5484', '--out', str(out)],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_no_token_stops_with_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_fetch(Path(tmp) / 'o', token=None)
            self.assertEqual(run.returncode, 2)
            self.assertIn('FIGMA_API_KEY is not set', run.stderr)

    def test_403_is_explained(self):
        base, _ = self.serve(403)
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_fetch(Path(tmp) / 'o', base)
            self.assertEqual(run.returncode, 1)
            self.assertIn('403', run.stderr)
            self.assertNotIn('test-token', run.stderr + run.stdout)

    def test_writes_node_summary_and_png(self):
        base, seen = self.serve()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'o'
            run = self.run_fetch(out, base)
            self.assertEqual(run.returncode, 0, run.stderr)
            summary = json.loads((out / 'summary.json').read_text())
            self.assertEqual(summary['width'], 100)
            self.assertEqual({c['hex'] for c in summary['colours']}, {'#ffffff', '#000000'})
            self.assertEqual(summary['fonts'][0]['font'], 'Roboto 700 36px/44')
            self.assertEqual(summary['texts'], ['Hello'])
            self.assertEqual((out / 'figma-100.png').read_bytes(), b'\x89PNG fake')
            self.assertIn('ids=8%3A5484', seen[0][0])
            self.assertEqual(seen[0][1], 'test-token')
            self.assertIsNone(seen[-1][1], 'the token must not be sent to the image host')
            self.assertNotIn('test-token', ''.join(p.read_text(errors='ignore') for p in out.iterdir()))


class BackendSpecTests(unittest.TestCase):
    GOOD = {'kind': 'paragraph', 'types': [
        {'type': 'promo_card', 'fields': [
            {'name': 'field_title', 'type': 'string', 'required': True},
            {'name': 'field_colour', 'type': 'list_string', 'allowed': {'#1A3180': 'Blue'}},
            {'name': 'field_icon', 'type': 'image'}]},
        {'type': 'promo_cards', 'fields': [
            {'name': 'field_cards', 'type': 'paragraphs', 'target': ['promo_card']}]}]}

    def spec(self, change):
        data = json.loads(json.dumps(self.GOOD))
        change(data)
        return data

    def test_a_good_spec_passes(self):
        self.assertIs(backend.validate(self.GOOD), self.GOOD)

    def test_bad_specs_are_refused_with_a_reason(self):
        cases = {
            'field name must look like field_x': lambda d: d['types'][0]['fields'][0].update(name='title'),
            "unknown type 'date'": lambda d: d['types'][0]['fields'][0].update(type='date'),
            'list_string needs "allowed"': lambda d: d['types'][0]['fields'][1].pop('allowed'),
            'paragraphs needs "target"': lambda d: d['types'][1]['fields'][0].pop('target'),
            'must be listed before': lambda d: d['types'].reverse(),
            'is not one of the types': lambda d: d.update(top='missing'),
            'kind must be': lambda d: d.update(kind='node'),
            'listed twice': lambda d: d['types'][0]['fields'].append({'name': 'field_title', 'type': 'string'}),
        }
        for message, change in cases.items():
            with self.subTest(message):
                with self.assertRaises(backend.SpecError) as ctx:
                    backend.validate(self.spec(change))
                self.assertIn(message, str(ctx.exception))

    def test_bad_spec_file_exits_2_without_touching_drupal(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / 'spec.json'
            spec.write_text(json.dumps({'types': []}))
            run = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec), '--dry-run'],
                                 cwd=tmp, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 2)
            self.assertIn('types must be a non-empty list', run.stderr)

    def test_writes_are_refused_unless_the_project_allows_backend_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / '.claude').mkdir()
            spec = Path(tmp) / 'spec.json'
            spec.write_text(json.dumps(self.GOOD))
            for config in ({}, {'backend': {'mode': 'existing'}}):
                (Path(tmp) / '.claude' / 'frontend.config.json').write_text(json.dumps(config))
                run = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec)],
                                     cwd=tmp, capture_output=True, text=True, timeout=60)
                self.assertEqual(run.returncode, 3, run.stdout + run.stderr)
                self.assertIn('backend changes are off', run.stderr)
                self.assertIn('Nothing was written', run.stderr)

    def test_export_candidates_are_git_config_folders_relative_to_the_docroot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder, uuid in (('config/sync', 'aaa-1'), ('config/sites/b/sync', 'bbb-2'),
                                 ('web/sites/default/files/sync', 'ccc-3')):
                (root / folder).mkdir(parents=True)
                (root / folder / 'system.site.yml').write_text("uuid: %s\nname: X\n" % uuid)
                (root / folder / 'core.extension.yml').write_text('module: {}\n')
            (root / 'web').mkdir(exist_ok=True)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            subprocess.run(['git', 'add', '-A'], cwd=root, check=True)
            found = backend.export_candidates(root, root / 'web')
            self.assertEqual(sorted((c['dir'], c['uuid']) for c in found),
                             [('../config/sites/b/sync', 'bbb-2'), ('../config/sync', 'aaa-1')])


class TestNodeContentTests(unittest.TestCase):
    def test_content_file_must_have_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / 'c.json'
            good.write_text(json.dumps({'fields': {'field_title': 'Hi'}}))
            self.assertEqual(test_node.load_content(good)['fields']['field_title'], 'Hi')
            bad = Path(tmp) / 'bad.json'
            bad.write_text(json.dumps({'field_title': 'Hi'}))
            with self.assertRaises(SystemExit):
                test_node.load_content(bad)

    def test_root_from_drupal_follows_the_docroot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.claude').mkdir()
            (root / '.claude' / 'frontend.config.json').write_text(json.dumps({'docroot': 'docroot'}))
            self.assertEqual(test_node.root_from_drupal(root), '..')
            (root / '.claude' / 'frontend.config.json').write_text(json.dumps({'docroot': '.'}))
            self.assertEqual(test_node.root_from_drupal(root), '.')


class FigmaAssetTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'figma_fetch.py'
    DOC = {'nodes': {'1:1': {'document': {
        'id': '1:1', 'name': 'Cards with images', 'type': 'COMPONENT', 'absoluteBoundingBox': {'width': 300, 'height': 200},
        'layoutMode': 'HORIZONTAL', 'itemSpacing': 24, 'paddingTop': 48, 'paddingBottom': 48,
        'children': [
            {'id': '1:2', 'name': 'Card', 'type': 'FRAME', 'layoutMode': 'VERTICAL', 'itemSpacing': 8,
             'cornerRadius': 12, 'children': [
                 {'id': '1:3', 'name': 'Icon / calendar', 'type': 'INSTANCE', 'absoluteBoundingBox': {'width': 64, 'height': 64},
                  'children': [{'id': '1:4', 'name': 'Vector', 'type': 'VECTOR'}]},
                 {'id': '1:5', 'name': 'Title', 'type': 'TEXT', 'characters': 'Set a date',
                  'style': {'fontFamily': 'Inter', 'fontWeight': 700, 'fontSize': 24, 'lineHeightPx': 32}}]},
            {'id': '1:6', 'name': 'Photo', 'type': 'RECTANGLE', 'fills': [{'type': 'IMAGE'}]}]}}}}

    def test_summary_lists_layout_and_exportable_images_but_not_the_root(self):
        summary = figma_fetch.summarise(self.DOC['nodes']['1:1']['document'])
        self.assertEqual([i['id'] for i in summary['images']], ['1:3', '1:6'])
        self.assertEqual(summary['layout'][0]['gap'], 24)
        self.assertEqual(summary['layout'][0]['padding'], [48, 0, 48, 0])
        self.assertEqual(summary['layout'][1]['radius'], 12)
        self.assertEqual(summary['texts'], ['Set a date'])

    def test_parse_export(self):
        self.assertEqual(figma_fetch.parse_export('12-40=Calendar Icon, 12:44'),
                         {'12:40': 'calendar-icon', '12:44': '12-44'})
        with self.assertRaises(ValueError):
            figma_fetch.parse_export('not-an-id=x')

    def test_export_writes_assets_without_sending_the_token_to_the_file_host(self):
        import http.server
        import threading
        import urllib.parse as up
        doc, seen = self.DOC, []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get('X-Figma-Token')))
                port = self.server.server_port
                if self.path.startswith('/v1/files/'):
                    body = json.dumps(doc).encode()
                elif self.path.startswith('/v1/images/'):
                    q = up.parse_qs(up.urlparse(self.path).query)
                    ids = q['ids'][0].split(',')
                    body = json.dumps({'err': None, 'images': {
                        i: f'http://127.0.0.1:{port}/file/{i.replace(":", "-")}.{q["format"][0]}' for i in ids}}).encode()
                else:
                    body = ('<svg id="%s"/>' % self.path).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        env = {**os.environ, 'FIGMA_API_BASE': f'http://127.0.0.1:{server.server_port}', 'FIGMA_API_KEY': 'test-token'}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'o'
            run = subprocess.run([sys.executable, str(self.SCRIPT), 'https://www.figma.com/design/K/N?node-id=1-1',
                                  '--out', str(out), '--export', '1:3=calendar,1-6=photo'],
                                 capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('/file/1-3.svg', (out / 'assets' / 'calendar.svg').read_text())
            self.assertIn('/file/1-6.svg', (out / 'assets' / 'photo.svg').read_text())
            self.assertEqual(json.loads(run.stdout)['assets']['calendar'], str(out / 'assets' / 'calendar.svg'))
            for path, token in seen:
                self.assertEqual(token, 'test-token' if path.startswith('/v1/') else None, path)

    def test_bad_export_exits_2(self):
        env = {**os.environ, 'FIGMA_API_KEY': 'x', 'FIGMA_API_BASE': 'http://127.0.0.1:1'}
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, str(self.SCRIPT), 'https://www.figma.com/design/K/N?node-id=1-1',
                                  '--out', tmp, '--export', 'oops'], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 2)
            self.assertIn('--export expects', run.stderr)


class TestPageRecordTests(unittest.TestCase):
    def test_record_says_created_or_reused_and_where_content_came_from(self):
        base = {'type': 'promo_cards', 'kind': 'paragraph', 'nid': 9, 'title': 't', 'url': 'https://x/node/9'}
        created = test_node.page_record({**base, 'created': True, 'source': 'content'}, {})
        self.assertEqual(created['action'], 'created')
        self.assertIn('content file', created['content'])
        reused = test_node.page_record({**base, 'created': False, 'source': 'existing'}, {})
        self.assertEqual(reused['action'], 'reused')
        self.assertEqual(reused['content'], 'kept as it was')
        sample = test_node.page_record({**base, 'created': True, 'source': 'empty', 'filled': True}, {})
        self.assertIn('sample text', sample['content'])

    def summary_for(self, page=None, checks=None):
        import run_summary
        with tempfile.TemporaryDirectory() as tmp:
            if page:
                (Path(tmp) / 'test-page.json').write_text(json.dumps(page))
            if checks:
                (Path(tmp) / 'checks.json').write_text(json.dumps(checks))
            with contextlib.redirect_stdout(io.StringIO()):
                run_summary.write(tmp, 'promo')
            return (Path(tmp) / 'summary.md').read_text()

    def test_summary_shows_the_test_page(self):
        text = self.summary_for({'action': 'reused', 'nid': 514, 'type': 'promo_cards', 'content': 'kept as it was',
                                 'url': 'https://x/promo', 'translations': {'ar': 'https://x/ar/promo'}})
        self.assertIn('| test page | PASS | - | reused existing node 514 (promo_cards)', text)
        self.assertIn('ar: https://x/ar/promo', text)
        text = self.summary_for({'action': 'created', 'nid': 7, 'type': 'promo_cards', 'content': 'c', 'url': 'u'})
        self.assertIn('created node 7', text)
        self.assertIn('page given for this run', self.summary_for(checks={'url': 'https://x/p', 'widths': {}}))
        self.assertIn('| test page | SKIPPED |', self.summary_for())

    def test_readme_line_shows_the_test_page(self):
        import component_doc
        line = component_doc.test_page_line({'testUrl': 'https://x/p', 'testNid': 5, 'testAction': 'created',
                                             'testUpdated': '2026-12-29', 'testType': 'promo_cards',
                                             'testContent': 'kept as it was'})
        self.assertEqual(line, 'node 5, created on 2026-12-29, type `promo_cards`: https://x/p (content: kept as it was)')
        self.assertEqual(component_doc.test_page_line({}), 'none yet')

    def test_register_keeps_type_and_action_for_the_next_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            key = test_node.register(Path(tmp), 'strategic_cards', {'paragraph_view_mode': 'statement'},
                                     {'type': 'strategic_cards', 'url': 'https://x/n/3', 'nid': 3, 'created': False,
                                      'source': 'existing'})
            entry = component_registry.load(Path(tmp))['components'][key]
            self.assertEqual((entry['testType'], entry['testSet'], entry['testAction']),
                             ('strategic_cards', {'paragraph_view_mode': 'statement'}, 'reused'))


def has_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


class VisualDiffTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'visual_diff.py'

    @unittest.skipUnless(has_pillow(), 'needs Pillow')
    def test_transparent_reference_is_compared_on_white_and_offset_found(self):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            ref = Image.new('RGBA', (200, 100), (0, 0, 0, 0))
            ImageDraw.Draw(ref).rectangle([20, 20, 80, 60], fill=(3, 151, 214, 255))
            ref.save(Path(tmp) / 'ref.png')
            render = Image.new('RGB', (260, 120), 'white')
            ImageDraw.Draw(render).rectangle([50, 30, 110, 70], fill=(3, 151, 214))
            render.save(Path(tmp) / 'render.png')
            run = subprocess.run([sys.executable, str(self.SCRIPT), str(Path(tmp) / 'ref.png'),
                                  str(Path(tmp) / 'render.png'), '--out', str(Path(tmp) / 'o'),
                                  '--region', 'box=20,20,80,60'], capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            result = json.loads((Path(tmp) / 'o' / 'visual-diff.json').read_text())
            self.assertEqual(result['offset'], [30, 10])
            self.assertLess(result['changedPercent'], 1)
            self.assertEqual(result['matchPercent'], round(100 - result['changedPercent'], 2))
            for name in ('diff.png', 'side-by-side.png'):
                self.assertTrue((Path(tmp) / 'o' / name).exists())

    def test_without_pillow_it_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            block = Path(tmp) / 'block' / 'PIL'
            block.mkdir(parents=True)
            (block / '__init__.py').write_text('raise ImportError("blocked for test")\n')
            env = {**os.environ, 'PYTHONPATH': str(block.parent)}
            run = subprocess.run([sys.executable, str(self.SCRIPT), 'a.png', 'b.png', '--out', tmp],
                                 capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 3)
            self.assertIn('SKIPPED', run.stdout + run.stderr)


class TwigLintTests(unittest.TestCase):
    SCRIPT = SCRIPTS / 'twig_lint.py'
    FAKE_DRUSH = '''#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args[:1] == ['list']:
    cmds = [{"name": "cache:rebuild", "aliases": ["cr"]}]
    if HAS_LINT:
        cmds.append({"name": "twig-tweak:validate", "aliases": ["twig-validate"]})
    print(json.dumps({"commands": cmds}))
    sys.exit(0)
if args[0] == 'twig-tweak:validate':
    if not args[1].startswith('/'):
        print('File or directory "%%s" is not readable.' %% args[1])
        sys.exit(1)
    text = open(args[1]).read()
    if '{%% if' in text and 'endif' not in text:
        print('Unexpected end of template in "%%s".' %% args[1])
        sys.exit(1)
    print('The template is valid.')
    sys.exit(0)
sys.exit(9)
'''

    def project(self, tmp, has_lint=True):
        root = Path(tmp)
        (root / '.claude').mkdir()
        (root / '.claude' / 'frontend.config.json').write_text('{}')
        (root / 'good.html.twig').write_text('{% if a %}x{% endif %}')
        (root / 'bad.html.twig').write_text('{% if a %}x')
        bindir = root / 'bin'
        bindir.mkdir()
        drush = bindir / 'drush'
        drush.write_text((self.FAKE_DRUSH % ()).replace('HAS_LINT', str(has_lint)))
        drush.chmod(0o755)
        env = {**os.environ, 'PATH': f'{bindir}{os.pathsep}{os.environ["PATH"]}'}
        env.pop('CLAUDE_PROJECT_DIR', None)
        return root, env

    def lint(self, root, env, *paths):
        return subprocess.run([sys.executable, str(self.SCRIPT), *paths, '--json'], cwd=root, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_falls_back_to_twig_tweak_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, env = self.project(tmp)
            ok = self.lint(root, env, 'good.html.twig')
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertEqual(json.loads(ok.stdout)['command'], 'drush twig-tweak:validate')
            bad = self.lint(root, env, 'good.html.twig', 'bad.html.twig')
            self.assertEqual(bad.returncode, 1)
            report = json.loads(bad.stdout)
            self.assertEqual(report['status'], 'FAIL')
            self.assertIn('Unexpected end of template', report['results'][1]['message'])

    def test_skips_when_the_site_has_no_lint_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, env = self.project(tmp, has_lint=False)
            run = self.lint(root, env, 'good.html.twig')
            self.assertEqual(run.returncode, 3)
            self.assertEqual(json.loads(run.stdout)['status'], 'SKIPPED')

    def test_missing_path_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, env = self.project(tmp)
            self.assertEqual(self.lint(root, env, 'nope.html.twig').returncode, 2)


LIVE_PROJECT = os.environ.get('FE_LIVE_PROJECT')
LIVE_PAGE = os.environ.get('FE_LIVE_PAGE')


class FailureHandlingTests(unittest.TestCase):
    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_unreachable_page_keeps_old_screenshots_and_explains(self):
        with tempfile.TemporaryDirectory() as tmp:
            comp = Path(tmp) / 'comp'
            (comp / 'screenshots').mkdir(parents=True)
            (comp / 'screenshots' / 'desktop.png').write_bytes(b'old')
            run = subprocess.run([NODE, str(PLAYWRIGHT_CHECK), 'http://127.0.0.1:9/', str(comp), '--chrome', CHROME],
                                 capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn('Could not load', run.stderr)
            self.assertEqual((comp / 'screenshots' / 'desktop.png').read_bytes(), b'old')

    @unittest.skipUnless(can_run_browser(), 'needs Node 20+, npm install in the scripts folder, and Chrome (FE_CHROME)')
    def test_interactions_run_at_every_requested_width(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'page.html'
            page.write_text(ACCORDION_FIXTURE % "t.setAttribute('aria-expanded', String(open));")
            run = subprocess.run([NODE, str(SCRIPTS / 'interactions.mjs'), page.as_uri(), '--widths', '390,768',
                                  '--chrome', CHROME, '--report-dir', str(Path(tmp) / 'r')],
                                 capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            data = json.loads((Path(tmp) / 'r' / 'interactions.json').read_text())
            self.assertEqual(data['widths'], [390, 768])
            self.assertEqual(sorted(r['width'] for r in data['results']), [390, 768])


class LocalUrlTests(unittest.TestCase):
    def test_missing_local_url_gives_a_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            Path(tmp, '.claude', 'frontend.config.json').write_text(json.dumps({'localUrl': None}))
            conf = test_node.settings(Path(tmp))
            self.assertEqual(conf['localUrl'], '')
            with self.assertRaises(SystemExit) as ctx:
                test_node.ensure_node(Path(tmp), conf, 'accordion', {}, [], True)
            self.assertIn('localUrl is not set', str(ctx.exception))


class RegistryAtomicTests(unittest.TestCase):
    def test_save_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.claude').mkdir()
            component_registry.set_test_url(Path(tmp), 'card', 'https://x/en/node/2', 2)
            names = sorted(p.name for p in (Path(tmp) / '.claude').iterdir())
            self.assertEqual(names, ['frontend-registry.json'])
            self.assertEqual(component_registry.load(Path(tmp))['components']['card']['testNid'], 2)


@unittest.skipUnless(LIVE_PROJECT and LIVE_PAGE, 'set FE_LIVE_PROJECT (a DDEV project with testNodes) and FE_LIVE_PAGE')
class LiveDrupalTests(unittest.TestCase):
    """Runs against a real site. Needs DDEV running. Reuses existing test nodes only."""
    SCRIPT = SCRIPTS / 'test_node.py'

    def run_node(self, *args):
        return subprocess.run([sys.executable, str(self.SCRIPT), *args, '--json'], cwd=LIVE_PROJECT,
                              capture_output=True, text=True, timeout=600)

    def test_dry_run_writes_nothing(self):
        registry = Path(LIVE_PROJECT) / '.claude' / 'frontend-registry.json'
        before = registry.read_bytes() if registry.exists() else None
        run = subprocess.run([sys.executable, str(self.SCRIPT), 'stats_highlight', '--dry-run'], cwd=LIVE_PROJECT,
                             capture_output=True, text=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn('dry run: nothing was written', run.stdout)
        self.assertEqual(registry.read_bytes() if registry.exists() else None, before)

    def test_repeat_run_reuses_the_same_node(self):
        first = self.run_node('stats_highlight', '--no-register')
        second = self.run_node('stats_highlight', '--no-register')
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        nid1, nid2 = json.loads(first.stdout)[0]['nid'], json.loads(second.stdout)[0]['nid']
        self.assertEqual(nid1, nid2)
        self.assertEqual(json.loads(second.stdout)[0]['source'], 'existing')

    def test_unknown_paragraph_type_is_refused(self):
        run = subprocess.run([sys.executable, str(self.SCRIPT), 'colour_illustration_cards', '--dry-run'],
                             cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
        self.assertNotEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("'colour_illustration_cards' is not a paragraph type", run.stdout + run.stderr)


    def test_backend_dry_run_plans_a_new_type_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / 'spec.json'
            spec.write_text(json.dumps({'types': [{'type': 'fe_dry_probe', 'fields': [
                {'name': 'field_fe_dry_probe_text', 'type': 'string'}]}]}))
            for _ in range(2):
                run = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec), '--dry-run', '--json'],
                                     cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                plan = json.loads(run.stdout)['plan']
                self.assertIn({'action': 'create', 'what': 'paragraph type fe_dry_probe'}, plan)

    def test_backend_conflict_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / 'spec.json'
            probe = {'types': [{'type': 'fe_dry_probe', 'fields': [{'name': 'field_fe_dry_probe_text', 'type': 'string'}]}]}
            spec.write_text(json.dumps(probe))
            listing = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec), '--dry-run', '--json'],
                                     cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
            self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
            existing = subprocess.run(['ddev', 'drush', 'php:eval',
                                       'foreach (\\Drupal::service("entity_field.manager")->getFieldStorageDefinitions("paragraph") as $n => $d) '
                                       '{ if (strpos($n, "field_") === 0 && $d->getType() === "string") { echo $n; break; } }'],
                                      cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600).stdout.strip().splitlines()[-1]
            probe['types'][0]['fields'] = [{'name': existing, 'type': 'text_long'}]
            spec.write_text(json.dumps(probe))
            run = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec), '--allow-create'],
                                 cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn('CONFLICT', run.stdout)
            self.assertIn('nothing was written', run.stdout)
            again = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), str(spec), '--dry-run', '--json'],
                                   cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
            self.assertIn({'action': 'create', 'what': 'paragraph type fe_dry_probe'}, json.loads(again.stdout)['plan'])

    def test_backend_inspect_reads_existing_types(self):
        run = subprocess.run([sys.executable, str(SCRIPTS / 'backend.py'), '--inspect', 'stats_highlight', '--json'],
                             cwd=LIVE_PROJECT, capture_output=True, text=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(data['missing'], [])
        self.assertEqual(data['types'][0]['type'], 'stats_highlight')
        self.assertTrue(data['types'][0]['fields'])

    def test_report_dir_records_a_reused_page(self):
        self.run_node('stats_highlight', '--no-register')
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_node('stats_highlight', '--no-register', '--report-dir', tmp)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            record = json.loads((Path(tmp) / 'test-page.json').read_text())
            self.assertEqual(record['action'], 'reused')
            self.assertEqual(record['nid'], json.loads(run.stdout)[0]['nid'])
            self.assertTrue(record['url'].startswith('http'))

if __name__ == '__main__':
    unittest.main()
