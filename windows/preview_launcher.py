"""CI-only preview of the actual Tk UI, with an empty temporary profile."""
from pathlib import Path
import os
import subprocess
import tempfile
import sys

from launcher import Backend, RELEASE_VERSION, VERSION
from launcher_gui import run_gui
from launcher_i18n import LANGUAGES, load_language


def capture(app, target):
    # Screen copy avoids synchronous cross-process paint messages to Tk.
    script = r"""
Add-Type -AssemblyName System.Drawing
$bitmap = New-Object System.Drawing.Bitmap(WIDTH, HEIGHT)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen(X, Y, 0, 0, $bitmap.Size)
$bitmap.Save('TARGET', [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bitmap.Dispose()
""".replace('WIDTH', str(app.winfo_width())).replace('HEIGHT', str(app.winfo_height())).replace('X', str(app.winfo_rootx())).replace('Y', str(app.winfo_rooty())).replace('TARGET', str(target.resolve()).replace("'", "''"))
    # A screenshot is only a preview for review: a stalled PowerShell on the CI desktop must not fail the build.
    try:
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script], check=True, timeout=30)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
        print('Aviso: captura de tela ignorada (%s): %s' % (target.name, error), flush=True)


def main():
    official = '--official' in sys.argv
    out = Path(os.environ.get('D2_PREVIEW_DIR', 'launcher-previews')); out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as root:
        app, show = run_gui(Backend, Path(root) / 'DisgaeaD2Recomp-Graphics-Preview', RELEASE_VERSION if official else VERSION, lambda directory: False, preview=True, official=official)
        try:
            translate, choose_language = app._launcher_i18n
            original_settings = app._launcher_get_settings()
            def all_widgets(widget):
                yield widget
                for child in widget.winfo_children(): yield from all_widgets(child)
            app.geometry('1040x640+0+0'); app.update(); app.update_idletasks()
            language_picker = next(w for w in all_widgets(app) if 'values' in w.keys()
                and tuple(w.cget('values')) == tuple(LANGUAGES.values()))
            picker_bottom = language_picker.winfo_rooty() - app.winfo_rooty() + language_picker.winfo_height()
            assert picker_bottom <= app.winfo_height() - 20, 'Language picker clipped at minimum height'
            # Keep the whole client area above the taskbar on the CI desktop.
            app.geometry('1040x640+0+0')
            for language in LANGUAGES:
                choose_language(language)
                assert load_language(Path(root) / 'DisgaeaD2Recomp-Graphics-Preview') == language
                assert app._launcher_get_settings() == original_settings, 'Language changed graphics values'
                def all_text(widget):
                    values = [str(widget.cget('text'))] if 'text' in widget.keys() else []
                    for child in widget.winfo_children(): values.extend(all_text(child))
                    return values
                assert translate('▶  JOGAR DISGAEA D2') in all_text(app), 'Play button was not localized'
                assert translate('Arquivos e suporte') in all_text(app), 'Navigation was not localized'
                assert translate('Controles') in all_text(app), 'Controls navigation was not localized'
                target = out if language == 'pt-BR' else out / language
                target.mkdir(exist_ok=True)
                for page, name in [('Início', 'inicio'), ('Novidades', 'novidades'), ('Vídeo', 'video'), ('Controles', 'controles'), ('Preparação', 'preparacao'), ('Arquivos e suporte', 'capturas')]:
                    show(page); app.update(); app.update_idletasks()
                    if page == 'Controles':
                        assert translate('Direcional / analógico esquerdo') in all_text(app)
                        assert translate('Cruz (×) — confirmar') in all_text(app)
                        assert translate('Guia de comandos') in all_text(app), 'Page title was not localized'
                    capture(app, target / (name + '.png'))
            # The same pages in the other theme.
            choose_language('pt-BR')
            ui, choose_theme = app._launcher_theme
            other = 'light' if ui.theme == 'dark' else 'dark'
            choose_theme(other)
            (out / other).mkdir(exist_ok=True)
            for language in ('en', 'pt-BR'):
                choose_language(language)
                target = out / other if language == 'pt-BR' else out / other / language
                target.mkdir(exist_ok=True)
                for page, name in [('Início', 'inicio'), ('Novidades', 'novidades'), ('Vídeo', 'video'), ('Arquivos e suporte', 'capturas')]:
                    show(page); app.update(); app.update_idletasks()
                    capture(app, target / (name + '.png'))
            # Glass ISO picker, with a few sparse placeholder files so the list is populated.
            from glass_picker import GlassIsoPicker
            isos = Path(root) / 'ISOs'
            for name, size in (('Disgaea D2 (USA).iso', 4300), ('Disgaea 2 backup.iso', 4300), ('ubuntu-24.04-desktop-amd64.iso', 6200)):
                (isos / name).parent.mkdir(exist_ok=True)
                with open(isos / name, 'wb') as f: f.truncate(size * 1024 * 1024)
            for language in LANGUAGES:
                choose_language(language)
                picker = GlassIsoPicker(app, translate, Path(root) / 'DisgaeaD2Recomp-Graphics-Preview', str(isos / 'Disgaea D2 (USA).iso'), None, [isos])
                picker.win.update()
                for _ in range(60):
                    picker.win.update()
                    if picker.rows: break
                    app.after(50); picker.win.after(50)
                picker.win.update(); picker.win.update_idletasks()
                assert picker.rows, 'ISO list was not populated'
                assert picker.confirm_button._enabled, 'Valid ISO did not enable the confirm button'
                capture(picker.win, out / ('iso-vidro.png' if language == 'pt-BR' else 'iso-vidro-' + language + '.png'))
                picker.cancel()
            choose_language('pt-BR')
            assert app._launcher_get_settings() == original_settings
            assert '▶  JOGAR DISGAEA D2' in all_text(app), 'Portuguese roundtrip failed'
        finally:
            app.destroy()


if __name__ == '__main__':
    main()
