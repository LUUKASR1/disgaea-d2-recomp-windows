"""The launcher's theme: saved choice, sprite sheets and the glass widgets."""
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest

import glass_sprites as sprites
from glass_ui import THEMES, load_theme, save_theme

ASSETS = Path(__file__).parent / 'assets'


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    a, b = sorted((luminance(first), luminance(second)), reverse=True)
    return (a + 0.05) / (b + 0.05)


class ThemeTests(unittest.TestCase):
    def test_choice_is_saved_apart_and_bad_files_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'área do usuário'
            self.assertIn(load_theme(home), THEMES)
            for theme in THEMES:
                save_theme(home, theme)
                self.assertEqual(load_theme(home), theme)
            self.assertEqual([p.name for p in home.iterdir()], ['launcher-theme.json'])
            for broken in ('[]', '{"theme":[]}', '{"theme":"rosa"}', 'broken'):
                (home / 'launcher-theme.json').write_text(broken)
                self.assertIn(load_theme(home), THEMES)
            with self.assertRaises(ValueError):
                save_theme(home, 'rosa')

    def test_sprites_do_not_overlap_and_sheets_have_the_expected_size(self):
        boxes = list(sprites.SPRITES.values())
        for index, (x, y, w, h) in enumerate(boxes):
            self.assertLessEqual(x + w, sprites.SHEET[0]); self.assertLessEqual(y + h, sprites.SHEET[1])
            for a, b, c, d in boxes[index + 1:]:
                self.assertTrue(x + w <= a or a + c <= x or y + h <= b or b + d <= y)
        for theme in THEMES:
            for name, size in (('glass', sprites.SHEET), ('wall', sprites.WALL)):
                data = (ASSETS / ('%s-%s.png' % (name, theme))).read_bytes()
                self.assertEqual(struct.unpack('>II', data[16:24]), size)

    def test_text_is_readable_on_the_cards_of_both_themes(self):
        self.assertEqual(set(THEMES['dark']), set(THEMES['light']))
        for theme, colors in THEMES.items():
            for ink in ('TEXT', 'MUTED', 'GOLD'):
                self.assertGreaterEqual(contrast(colors[ink], colors['CARD']), 4.5, (theme, ink))


@unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'Launcher UI needs a display')
class GlassLauncherTests(unittest.TestCase):
    def test_theme_language_and_disabled_controls_in_the_real_window(self):
        from glass_ui import GlassButton, GlassScale, GlassSwitch
        from launcher import Backend
        from launcher_gui import run_gui
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview'
            save_theme(home, 'light')
            app, show = run_gui(Backend, home, '1.0.2', lambda p: False, preview=True, official=True)
            errors = []
            app.report_callback_exception = lambda *details: errors.append(details[1])
            try:
                ui, choose_theme = app._launcher_theme
                translate, choose_language = app._launcher_i18n
                settings = app._launcher_get_settings()

                def widgets(widget):
                    yield widget
                    for child in widget.winfo_children(): yield from widgets(child)

                def settle():
                    for _ in range(6): app.update(); app.after(20); app.update()
                show('Vídeo'); settle()
                for theme, language in (('dark', 'en'), ('light', 'es'), ('dark', 'pt-BR')):
                    choose_theme(theme); choose_language(language); settle()
                    self.assertEqual(json.loads((home / 'launcher-theme.json').read_text())['theme'], theme)
                    for page in ('Início', 'Novidades', 'Controles', 'Saves', 'Preparação', 'Arquivos e suporte', 'Vídeo'):
                        show(page); settle()
                        if page == 'Início': continue   # drawn on a canvas over the artwork
                        shown = [w for w in widgets(app) if w.winfo_class() == 'Label' and w.winfo_viewable() and w.cget('text')]
                        self.assertTrue(shown)
                        self.assertTrue(all(w.cget('image') for w in shown), 'a text lost the glass behind it on ' + page)
                self.assertEqual(app._launcher_get_settings(), settings)
                switch = next(w for w in widgets(app) if isinstance(w, GlassSwitch) and w.cget('text').startswith('VSync'))
                scale = next(w for w in widgets(app) if isinstance(w, GlassScale))
                save = next(w for w in widgets(app) if isinstance(w, GlassButton) and w.cget('text') == 'Salvar configurações')
                for widget in (switch, scale, save):
                    widget.configure(state='disabled')
                    self.assertEqual(str(widget['state']), 'disabled')
                scale._move(1.0); save.invoke(); app.update()
                self.assertEqual(app._launcher_get_settings(), settings)
                self.assertFalse((home / 'launcher-settings.json').exists())
                for widget in (switch, scale, save): widget.configure(state='normal')
                switch.invoke(); scale._move(1.0); save.invoke(); app.update()
                saved = json.loads((home / 'launcher-settings.json').read_text(encoding='utf-8'))
                self.assertEqual((saved['vsync'], saved['fsr_sharpness']), (not settings['vsync'], 1.0))
                self.assertEqual(errors, [])
            finally:
                app.destroy()

    def test_home_follows_the_android_app(self):
        """State, colour of the big button, edition and the trophy strip, which used to fail in silence at 0%."""
        from types import SimpleNamespace
        from unittest.mock import patch
        from glass_ui import PlayButton
        from launcher import Backend
        from launcher_gui import run_gui
        info = SimpleNamespace(count=lambda: 4, get=lambda number: SimpleNamespace(icon=(ASSETS / 'launcher-icon.png').read_bytes(), grade='B'))
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview'
            home.mkdir()
            for build, text, sprite, edition in ((None, 'INSTALAR JOGO', 'play-install-n', 'DX12  •  WINDOWS'),
                                                 ({'workspace': tmp, 'game_root': tmp, 'profile': 'eu100'}, 'JOGAR', 'play-ready-n', 'EU  •  BLES01939')):
                if build: (home / 'build-atual.json').write_text(json.dumps(build))
                app, show = run_gui(Backend, home, '1.0.2', lambda p: False, preview=True, official=True)
                try:
                    app._launcher_i18n[1]('pt-BR'); app.update()
                    play = app._launcher_buttons[0]
                    self.assertIsInstance(play, PlayButton)
                    self.assertEqual((play.cget('text'), play._picture()[0]), (text, sprite))
                    hero, refresh = app._launcher_home
                    texts = lambda: [hero.itemcget(i, 'text') for i in hero.find_all() if hero.type(i) == 'text' and hero.itemcget(i, 'state') != 'hidden']
                    self.assertIn(edition, texts())
                    self.assertFalse(any('%' in line for line in texts()))   # no trophy list yet: no strip
                    with patch('trophies.load_info', return_value=info), patch('trophies.earned_trophies', return_value={2: 5}):
                        refresh(); app.update()
                    self.assertIn('1/4  •  25%', texts())
                finally:
                    app.destroy()

    def test_progress_bar_and_the_news_of_the_home_page(self):
        from launcher import Backend
        from launcher_gui import run_gui
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview'
            home.mkdir()
            app, show = run_gui(Backend, home, '1.0.2', lambda p: False, preview=True, official=True)
            try:
                app.geometry('1040x640'); app._launcher_i18n[1]('pt-BR')
                for _ in range(8): app.update(); app.after(20)
                bar, events, status = app._launcher_progress
                self.assertEqual(bar.itemcget(bar.track.fill, 'state'), 'hidden')
                bar.show(118 << 20, 750 << 20, 'MB'); app.update()
                self.assertEqual(bar.itemcget(bar._share, 'text'), '15%  •  118 / 750 MB')
                left, _, right, _ = bar.coords(bar.track.covers[1])
                self.assertAlmostEqual((left - bar.track.left) / bar.track.width, 118 / 750, delta=0.01)
                status.set('Uma mensagem comprida demais para uma linha só. ' * 8); app.update()
                self.assertLess(bar.bbox(bar._text)[2], bar.bbox(bar._share)[0])
                bar.show(0, 0); before = bar.track.step
                for _ in range(8): app.after(20); app.update()
                self.assertGreater(bar.track.step, before)            # size unknown: it keeps moving
                bar.stop(); app.update()
                self.assertIsNone(bar.track._timer)
                self.assertTrue(all(bar.itemcget(item, 'state') == 'hidden' for item in (*bar.track.items, bar._share)))
                hero, _ = app._launcher_home
                scroll, state, items = app._launcher_news
                self.assertGreaterEqual(len(items), 5)
                shown = lambda: [n for n, entry in enumerate(items) if hero.itemcget(entry[2], 'state') == 'normal']
                self.assertEqual(shown()[0], 0)
                seen = set(shown())
                for _ in range(len(items) + 3):
                    scroll(1); seen |= set(shown())
                    self.assertLess(max(hero.bbox(items[n][2])[3] for n in shown()), hero.winfo_height())
                self.assertEqual(seen, set(range(len(items))))        # every item can be read
                for _ in range(len(items) + 3): scroll(-1)
                self.assertEqual(shown()[0], 0)
                app._launcher_i18n[1]('en'); app.update()
                self.assertTrue(app._launcher_get_settings()['quality_preset'] == 'auto', 'a change of language is not a choice')
                self.assertIn("What's new in", ' '.join(hero.itemcget(i, 'text') for i in hero.find_all() if hero.type(i) == 'text'))
            finally:
                app.destroy()

    def test_every_button_works_and_play_starts_the_game(self):
        """Clicks everything in the real window. The first glass version locked itself on Play."""
        import time
        import tkinter as tk
        from unittest.mock import MagicMock, patch
        from glass_ui import GlassButton
        import launcher_gui
        for answer, chosen in ((False, ''), (True, 'x/escolhido')):
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview'
                home.mkdir()
                (home / 'build-atual.json').write_text(json.dumps({'workspace': tmp, 'game_root': tmp, 'profile': 'eu100', 'standalone': True}))
                backend = MagicMock(capture_session=None, last_capture_report=None)
                backend.storage_report.return_value = []
                backend.prepare_android_core.return_value = Path(tmp) / 'core/libd2core.so'
                dialogs = {name: MagicMock(return_value=answer) for name in ('askyesno', 'askyesnocancel', 'askokcancel')}
                dialogs.update({name: MagicMock(return_value='ok') for name in ('showinfo', 'showerror', 'showwarning')})
                files = MagicMock(**{'askopenfilename.return_value': chosen, 'askdirectory.return_value': chosen,
                                     'askopenfilenames.return_value': (chosen,) if chosen else (), 'asksaveasfilename.return_value': ''})
                with patch.object(launcher_gui, 'raw_messagebox', MagicMock(**dialogs)), patch.object(launcher_gui, 'raw_filedialog', files), \
                        patch('glass_picker.ask_iso', return_value=chosen), patch('webbrowser.open'), patch('os.startfile', create=True), \
                        patch('update_checker.check_latest', side_effect=OSError('offline')):
                    app, show = launcher_gui.run_gui(lambda *a, **k: backend, home, '1.0.2', lambda p: True, preview=True, official=True)
                    errors, clicked = [], []
                    app.report_callback_exception = lambda *details: errors.append((clicked[-1:], details[1]))
                    try:
                        def widgets(widget):
                            yield widget
                            for child in widget.winfo_children(): yield from widgets(child)

                        def close_windows():
                            for child in app.winfo_children():
                                if isinstance(child, tk.Toplevel): child.destroy()
                            app.after(50, close_windows)
                        close_windows()
                        play = app._launcher_buttons[next(i for i, w in enumerate(app._launcher_buttons) if not isinstance(w, GlassButton))]

                        def wait_until_free():
                            limit = time.time() + 5
                            while time.time() < limit:
                                app.update()
                                if str(play['state']) == 'normal': return
                                time.sleep(.01)
                            self.fail('the launcher stayed locked after ' + str(clicked[-1:]))
                        clicked.append('JOGAR'); play.invoke(); wait_until_free()
                        backend.play.assert_called_once_with()
                        every = list(dict.fromkeys(app._launcher_buttons + [w for w in widgets(app) if isinstance(w, GlassButton)]))
                        self.assertGreater(len(every), 25)
                        for widget in every:
                            if not widget.winfo_exists() or str(widget['state']) != 'normal': continue
                            clicked.append(str(widget.cget('text'))); widget.invoke()
                            app.update(); time.sleep(.02); wait_until_free()
                        self.assertEqual(errors, [])
                    finally:
                        app.destroy()


    def first_run(self, tmp, profile, dialogs, files):
        """The real window over an empty profile, with a real Backend. Returns (backend, play button, wait)."""
        import time
        from unittest.mock import MagicMock, patch
        from glass_ui import GlassButton
        import launcher, launcher_gui
        home = Path(tmp) / profile
        backend = launcher.Backend(lambda text: None, home=home)
        for name in ('install_plan', 'play', 'prepare_and_play'): setattr(backend, name, MagicMock())
        for name, value in (('raw_messagebox', dialogs), ('raw_filedialog', files)):
            patcher = patch.object(launcher_gui, name, value); patcher.start(); self.addCleanup(patcher.stop)
        app, show = launcher_gui.run_gui(lambda *a, **k: backend, home, '1.0.2', lambda p: True, preview=True, official=profile.endswith('Preview'))
        self.addCleanup(app.destroy)
        errors = []
        app.report_callback_exception = lambda *details: errors.append(details[1])
        play = next(w for w in app._launcher_buttons if not isinstance(w, GlassButton))
        def click():
            play.invoke()
            limit = time.time() + 5
            while time.time() < limit:
                app.update()
                if str(play['state']) == 'normal': break
                time.sleep(.01)
            self.assertEqual(errors, [])
        return backend, click

    def test_first_play_installs_every_chosen_file_and_offers_the_update(self):
        from unittest.mock import MagicMock
        from test_native_preparation import package
        from test_launcher import game_fixture
        with tempfile.TemporaryDirectory() as tmp:
            game, dlc = Path(tmp) / 'game', Path(tmp) / 'dlc.pkg'
            game_fixture(game); dlc.write_bytes(package())
            executable = game / 'PS3_GAME/USRDIR/EBOOT.BIN'
            executable.write_bytes(b'SCE\0' + bytes(40)); (game / 'PS3_GAME/PARAM.SFO').write_bytes(b'\0PSF BLUS31313')
            dialogs = MagicMock(**{'askyesnocancel.return_value': True, 'askyesno.return_value': True})
            files = MagicMock(**{'askopenfilenames.return_value': (str(executable), str(dlc))})
            backend, click = self.first_run(tmp, 'DisgaeaD2Recomp-Graphics-Preview', dialogs, files)
            backend.install_plan.return_value = False
            def finish(plan, download):   # what the real one leaves for the window to read
                backend.save({'workspace': tmp, 'game_root': str(game), 'profile': 'eu100'}); return False
            backend.install_plan.side_effect = finish
            click()
            (plan, download), _ = backend.install_plan.call_args
            self.assertEqual((plan.game.kind, plan.game.path, [s.path.name for s in plan.dlc], download),
                             ('folder', game.resolve(), ['dlc.pkg'], True))
            self.assertIn('01.40', dialogs.askyesnocancel.call_args.args[1])
            self.assertIn('dlc.pkg', dialogs.askyesno.call_args.args[1])

    def test_refusing_or_choosing_nothing_useful_installs_nothing(self):
        from unittest.mock import MagicMock
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / 'notes.txt'; other.write_text('hello')
            dialogs, files = MagicMock(), MagicMock(**{'askopenfilenames.return_value': (str(other),)})
            backend, click = self.first_run(tmp, 'DisgaeaD2Recomp-Graphics-Preview', dialogs, files)
            click()
            self.assertIn('notes.txt', dialogs.showerror.call_args.args[1])
            backend.install_plan.assert_not_called(); backend.play.assert_not_called()

    def test_wrong_folder_is_asked_again_instead_of_staying_chosen(self):
        from unittest.mock import MagicMock
        from test_launcher import game_fixture
        with tempfile.TemporaryDirectory() as tmp:
            wrong, game = Path(tmp) / 'wrong', Path(tmp) / 'game'
            wrong.mkdir(); game_fixture(game)
            update = Path(tmp) / 'update.pkg'
            files = MagicMock(**{'askdirectory.side_effect': [str(wrong), str(game)], 'askopenfilenames.return_value': (str(update),)})
            dialogs = MagicMock()
            backend, click = self.first_run(tmp, 'DisgaeaD2Recomp', dialogs, files)
            def finish(*arguments): backend.save({'workspace': tmp, 'game_root': str(game)})
            backend.prepare_and_play.side_effect = finish
            click()
            self.assertEqual(files.askdirectory.call_count, 2)
            dialogs.showerror.assert_called_once()
            self.assertEqual(backend.prepare_and_play.call_args.args[:2], (str(game), [str(update)]))


if __name__ == '__main__':
    unittest.main()
