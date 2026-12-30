import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import update_checker as updates


def release(tag='v1.0.0', **changes):
    return dict(tag_name=tag, draft=False, prerelease=False, **changes)


class UpdateCheckerTests(unittest.TestCase):
    def test_numeric_versions_and_only_newer_stable(self):
        self.assertTrue(updates.parse_release(release('v0.2.10'), '0.2.9')['available'])
        for tag in ('v0.2.4', 'v0.2.3'):
            self.assertFalse(updates.parse_release(release(tag), '0.2.4')['available'])
        for value in ('1.0.0-preview', 'v0.2', '../tag', '1.0.0/extra', None, '9999999.0.0'):
            with self.assertRaises(ValueError): updates.parse_release(release(value), '0.2.4')

    def test_drafts_prereleases_and_invalid_responses_rejected(self):
        for data in ([], {}, {'tag_name':'v1.0.0'}, dict(release(), draft=True),
                     dict(release(), prerelease=True), dict(release(), draft=0)):
            with self.assertRaises(ValueError): updates.parse_release(data, '0.2.4')

    def test_url_is_fixed_to_project_not_response(self):
        result = updates.parse_release(release(html_url='https://example.invalid/install.exe'), '0.2.4')
        self.assertEqual(result['url'], updates.RELEASE_ROOT + 'v1.0.0')

    def test_http_is_bounded_and_has_timeout(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size):
                self.size = size
                return json.dumps(release()).encode()
        response = Response()
        with patch('urllib.request.urlopen', return_value=response) as request:
            self.assertTrue(updates.check_latest('0.2.4')['available'])
        self.assertEqual(response.size, updates.MAX_RESPONSE + 1)
        self.assertEqual(request.call_args.kwargs['timeout'], 8)
        self.assertEqual(request.call_args.args[0].full_url, updates.API_URL)

    def test_network_errors_and_large_responses_propagate_without_files(self):
        with patch('urllib.request.urlopen', side_effect=OSError('offline')):
            with self.assertRaises(OSError): updates.check_latest('0.2.4')
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return b'x' * size
        with patch('urllib.request.urlopen', return_value=Response()):
            with self.assertRaises(ValueError): updates.check_latest('0.2.4')

    def test_preference_is_atomic_and_preserves_saves_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            settings = home / 'launcher-settings.json'; settings.write_bytes(b'video-settings')
            save = home / 'save.bin'; save.write_bytes(b'own-save')
            self.assertTrue(updates.auto_check_enabled(home))
            for enabled in (False, True):
                updates.save_auto_check(home, enabled)
                self.assertEqual(updates.auto_check_enabled(home), enabled)
            self.assertEqual(settings.read_bytes(), b'video-settings')
            self.assertEqual(save.read_bytes(), b'own-save')
            self.assertFalse(list(home.glob('*.tmp')))
            with self.assertRaises(ValueError): updates.save_auto_check(home, 'false')
            for text in ('[]', 'broken', '{"check_on_start":"false"}'):
                (home / 'launcher-updates.json').write_text(text)
                self.assertTrue(updates.auto_check_enabled(home))

    @unittest.skipUnless(os.name == 'nt', 'Actual Win32 launcher UI')
    def test_ui_notifies_translates_opens_safe_release_and_stays_playable_offline(self):
        from launcher import Backend
        from launcher_gui import run_gui
        with tempfile.TemporaryDirectory() as tmp:
            app, _ = run_gui(Backend, Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview',
                             '0.2.4', lambda p:False, preview=True, official=True)
            def widgets(w):
                yield w
                for child in w.winfo_children(): yield from widgets(child)
            def button(text):
                return next(w for w in widgets(app) if w.winfo_class()=='Button' and w.cget('text')==text)
            def wait_for(text):
                until = time.monotonic()+3
                while time.monotonic()<until:
                    app.update()
                    if any('text' in w.keys() and w.cget('text')==text for w in widgets(app)): return
                    time.sleep(.01)
                self.fail('Missing UI text: '+text)
            try:
                with patch('update_checker.check_latest', return_value=updates.parse_release(release(), '0.2.4')):
                    button('Verificar atualizações').invoke()
                    wait_for('Nova versão disponível: 1.0.0')
                self.assertEqual(str(button('INSTALAR JOGO')['state']), 'normal')
                _, language = app._launcher_i18n; language('en');app.update()
                with patch('webbrowser.open') as browser:
                    button('Download update on GitHub').invoke()
                    browser.assert_called_once_with(updates.RELEASE_ROOT+'v1.0.0')
                wait_for('New version available: 1.0.0')
                with patch('update_checker.check_latest', side_effect=OSError('offline')):
                    button('Check for updates').invoke()
                    wait_for('Could not check right now. You can play normally.')
                self.assertEqual(str(button('INSTALL GAME')['state']), 'normal')
            finally:
                app.destroy()


NOTES = '''# Disgaea D2 — 1.0.2

![banner](https://example.invalid/a.png)

## Novidades da 1.0.2 (Windows)

- **Save** corrigido: veja [o guia](https://example.invalid).
- Testado com `git` isolado.

## Novidades da 1.0.1 (Windows)

- Correção antiga.

## Instalação

- Não é novidade.

# Disgaea D2 — 1.0.2 (English)

## What's new in 1.0.2 (Windows)

- Save **fixed**.

## What's new in 1.0.1 (Windows)

- Old fix.
'''


class NewsTests(unittest.TestCase):
    def test_home_page_items(self):
        self.assertEqual(updates.news_items(NOTES, 'pt-BR'), ('Novidades da 1.0.2 (Windows)', [
            ('Save', 'Corrigido: veja o guia.'), ('', 'Testado com git isolado.')]))
        mixed = "# A\n## Novidades da 2.0.0\n### Android\n- **App:** celular.\n### Windows\n- **Barra:** mostra `tudo`.\n\n**Aviso:** leia.\n### Outro\n- não\n"
        self.assertEqual(updates.news_items(mixed, 'en'), ('Novidades da 2.0.0', [('Barra', 'Mostra tudo.'), ('Aviso', 'Leia.')]))
        self.assertIsNone(updates.news_items('nada', 'en'))

    def test_notes_of_this_version_have_the_same_items_in_both_languages(self):
        from launcher import RELEASE_VERSION
        note = (Path(updates.__file__).resolve().parents[1] / ('docs/RELEASE-%s.md' % RELEASE_VERSION)).read_text(encoding='utf-8')
        (_, portuguese), (_, english) = updates.news_items(note, 'pt-BR'), updates.news_items(note, 'en')
        self.assertGreater(len(portuguese), 3)
        self.assertEqual(len(portuguese), len(english))
        self.assertTrue(all(details for _, details in portuguese + english))

    def test_sections_follow_language_and_installed_version(self):
        self.assertEqual(updates.news_sections(NOTES, 'pt-BR'), [
            ('Novidades da 1.0.2 (Windows)', ['•  Save corrigido: veja o guia.', '•  Testado com git isolado.']),
            ('Novidades da 1.0.1 (Windows)', ['•  Correção antiga.'])])
        self.assertEqual(updates.news_sections(NOTES, 'en', newer_than='1.0.1'),
                         [("What's new in 1.0.2 (Windows)", ['•  Save fixed.'])])
        self.assertEqual([title for title, _ in updates.news_sections(NOTES, 'es')],
                         ["What's new in 1.0.2 (Windows)", "What's new in 1.0.1 (Windows)"])
        self.assertEqual(updates.news_sections('', 'pt-BR'), [])
        self.assertEqual(updates.news_sections('texto solto sem seções', 'en'), [])

    def test_release_notes_are_bounded(self):
        parsed = updates.parse_release(release(body='x' * (updates.MAX_NOTES + 10)), '0.0.1')
        self.assertEqual(len(parsed['notes']), updates.MAX_NOTES)
        self.assertEqual(updates.parse_release(release(body=None), '0.0.1')['notes'], '')

    def test_seen_version_keeps_other_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertIsNone(updates.seen_version(home))
            updates.save_auto_check(home, False)
            updates.save_seen_version(home, '1.0.2')
            self.assertEqual(updates.seen_version(home), '1.0.2')
            self.assertFalse(updates.auto_check_enabled(home))
            (home / 'launcher-updates.json').write_text('{quebrado', encoding='utf-8')
            self.assertIsNone(updates.seen_version(home))

    @unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'Launcher UI needs a display')
    def test_ui_announces_new_launcher_once_and_not_on_fresh_install(self):
        from launcher import Backend
        from launcher_gui import run_gui
        def banner_shown(home, open_news=False):
            app, show = run_gui(Backend, home, '1.0.2', lambda p: False, preview=True, official=True)
            try:
                app.update()
                def widgets(w):
                    yield w
                    for child in w.winfo_children(): yield from widgets(child)
                banner = next(w for w in widgets(app) if w.winfo_class() == 'Button'
                              and w.cget('text') == 'Ver novidades').master
                shown = banner.winfo_manager() == 'pack'
                if open_news:
                    show('Novidades'); app.update()
                    self.assertEqual(banner.winfo_manager(), '')
                return shown
            finally:
                app.destroy()
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / 'fresh'
            self.assertFalse(banner_shown(fresh))
            self.assertEqual(updates.seen_version(fresh), '1.0.2')
            existing = Path(tmp) / 'existing'; existing.mkdir()
            (existing / 'build-atual.json').write_text('{}', encoding='utf-8')
            updates.save_seen_version(existing, '1.0.1')
            self.assertTrue(banner_shown(existing, open_news=True))
            self.assertEqual(updates.seen_version(existing), '1.0.2')
            self.assertFalse(banner_shown(existing))
