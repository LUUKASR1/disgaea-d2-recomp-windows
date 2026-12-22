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
                    for page in ('Início', 'Novidades', 'Controles', 'Preparação', 'Arquivos e suporte', 'Vídeo'):
                        show(page); settle()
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


if __name__ == '__main__':
    unittest.main()
