"""Disgaea-themed desktop UI using bundled Tk and user-provided branding artwork."""
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import sys
import re
import threading
import tkinter as tk
from tkinter import ttk, filedialog as raw_filedialog, messagebox as raw_messagebox
import shutil
import webbrowser

from display_settings import DEFAULTS, RESOLUTIONS, RENDER_RESOLUTIONS, REFRESH_RATES, QUALITY_PRESETS, preset_render, load_settings, save_settings
from launcher_i18n import LANGUAGES, Localizer, Dialogs, load_language, save_language, text_variable_class, widget_bindings
from controls_guide import build_controls_guide
from profile_home import GRAPHICS, is_standalone, profile_kind
from glass_ui import (FONT, ButtonRow, GlassButton, GlassCanvas, GlassRadio, GlassScale, GlassSwitch, GlassUI, NavButton, ScrollThumb, StatusBar, Surface,
                      dark_title_bar, load_theme, save_theme)

# Names of the theme's colours (glass_ui.THEMES), not colour values: widgets follow the light/dark choice.
BG, PANEL, CARD = 'BG', 'PANEL', 'CARD'
TEXT, MUTED, RED, GOLD, EDGE = 'TEXT', 'MUTED', 'RED', 'GOLD', 'EDGE'
SIDEBAR = 232


class CartoonButton(tk.Button):
    """A real (never shown) Tk button used as the model, drawn as a cartoon button on a canvas.

    The hidden button keeps text translation, enabling/disabling and tests working through the normal widget API;
    the canvas items are only the view. `alt` = (kind, edge) is the look used while the button is selected.
    """
    SHADOW = ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2), (0, 3), (0, 0))

    def __init__(self, canvas, art, x, y, kind, text, command, size, edge, shift=0, alt=None):
        super().__init__(canvas, text=text, command=command)
        self._cv, self._art, self._x, self._y, self._shift = canvas, art, x, y, shift
        self._base, self._alt, self._selected = (kind, edge), alt, False
        self._kind, self._edge = kind, edge
        self._bw, self._bh = art[kind + 'n'].width(), art[kind + 'n'].height()
        self._image = canvas.create_image(x, y, image=art[kind + 'n'], anchor='nw')
        font = ('Segoe UI Black', size)
        self._shadow = [canvas.create_text(0, 0, text=self._shown(text), fill=edge, font=font) for _ in self.SHADOW[:-1]]
        self._label = canvas.create_text(0, 0, text=self._shown(text), fill='#ffffff', font=font)
        self._look = 'n'
        self._layout(0)

    @staticmethod
    def _shown(text):
        return text.lstrip('▶ ').strip()

    def _layout(self, lift):
        cx, cy = self._x + self._bw // 2 + self._shift, self._y + (self._bh - 9) // 2 + lift
        for item, (dx, dy) in zip(self._shadow + [self._label], self.SHADOW):
            self._cv.coords(item, cx + dx, cy + dy)

    def contains(self, px, py):
        return self._x <= px < self._x + self._bw and self._y <= py < self._y + self._bh - 8

    def look(self, which):
        self._look = which
        self._cv.itemconfigure(self._image, image=self._art[self._kind + which])
        self._layout(2 if which == 'p' else 0)
        self._cv.itemconfigure(self._label, fill='#c9cddc' if which == 'd' else '#ffffff')

    def select(self, selected):
        if self._alt is None or selected == self._selected:
            return
        self._selected = selected
        self._kind, edge = self._alt if selected else self._base
        for item in self._shadow:
            self._cv.itemconfigure(item, fill=edge)
        self.look('n')

    def configure(self, cnf=None, **kw):
        result = super().configure(cnf, **kw) if (cnf or kw) else super().configure()
        if hasattr(self, '_label'):
            if 'text' in kw:
                for item in self._shadow + [self._label]:
                    self._cv.itemconfigure(item, text=self._shown(kw['text']))
            if 'state' in kw:
                self.look('d' if kw['state'] == 'disabled' else 'n')
        return result
    config = configure

    def enabled(self):
        return str(self['state']) != 'disabled'


def wire_cartoon(canvas):
    """Hover/press/click handling for the CartoonButtons of one canvas; returns the list to append them to."""
    items, state = [], {'hover': None, 'down': None}

    def hit(event):
        return next((item for item in items if item.contains(event.x, event.y)), None)

    def rest(item):
        item.look('n')

    def motion(event):
        found, previous = hit(event), state['hover']
        if previous is not found:
            if previous is not None and previous.enabled() and state['down'] is not previous:
                rest(previous)
            state['hover'] = found
        if found is not None and found.enabled() and state['down'] is None:
            found.look('h')
        canvas.configure(cursor='hand2' if found is not None and found.enabled() else '')

    def leave(event):
        for item in items:
            if item.enabled(): rest(item)
        state['hover'] = None
        canvas.configure(cursor='')

    def press(event):
        found = hit(event)
        if found is not None and found.enabled():
            state['down'] = found
            found.look('p')

    def release(event):
        pressed, state['down'] = state['down'], None
        if pressed is None or not pressed.enabled():
            return
        inside = pressed.contains(event.x, event.y)
        pressed.look('h' if inside else 'n')
        if inside:
            pressed.invoke()
    canvas.bind('<Motion>', motion)
    canvas.bind('<Leave>', leave)
    canvas.bind('<ButtonPress-1>', press)
    canvas.bind('<ButtonRelease-1>', release)
    return items


def run_gui(Backend, home, version, firmware_present, preview=False, official=False):
    translate = Localizer(load_language(home))
    filedialog, messagebox = Dialogs(raw_filedialog, translate), Dialogs(raw_messagebox, translate)
    TextVariable = text_variable_class(tk, translate)
    app = tk.Tk()
    standalone = is_standalone(home)
    clean = standalone or home.name == 'DisgaeaD2Recomp-ISO-Clean'
    title_source = 'Disgaea D2 • ' + ('Windows • Stable • ' + version if official else ('Standalone • ' if standalone else 'Teste ISO limpo • ' if clean else 'Windows Launcher • ') + version)
    if Path(home).parent.name == 'dados-teste':   # test channel: a separate profile next to the executable
        title_source += ' • TESTE'
    app.title(translate(title_source))
    app.geometry('1040x680')
    app.minsize(1040, 640)   # the home picture's full width
    assets = (Path(sys._MEIPASS) / 'windows/assets' if getattr(sys, 'frozen', False)
              else Path(__file__).resolve().parent / 'assets')
    ui = GlassUI(app, assets, load_theme(home))
    ui.track(app, bg=BG)
    logo_image = tk.PhotoImage(file=str(assets / 'logo-winport.png'))
    icon_image = tk.PhotoImage(file=str(assets / 'launcher-icon.png'))
    sidebar_image = icon_image.subsample(2, 2)
    app._branding_images = (logo_image, icon_image, sidebar_image)
    app.iconphoto(True, icon_image)
    if os.name == 'nt':
        app.iconbitmap(default=str(assets / 'launcher.ico'))
    style = ttk.Style(app)
    style.theme_use('clam')

    def style_theme():
        panel, text, edge = ui.color(PANEL), ui.color(TEXT), ui.color(EDGE)
        style.configure('D2.TCombobox', fieldbackground=panel, background=panel, foreground=text, arrowcolor=ui.color(GOLD), bordercolor=edge,
                        lightcolor=panel, darkcolor=panel, insertcolor=text, padding=8, arrowsize=14)
        style.map('D2.TCombobox', fieldbackground=[('disabled', ui.color(CARD)), ('readonly', panel)],
                  background=[('disabled', ui.color(CARD)), ('active', edge)], foreground=[('disabled', ui.color('DISABLED')), ('readonly', text)],
                  selectbackground=[('readonly', panel)], selectforeground=[('readonly', text)], bordercolor=[('focus', ui.color(GOLD))])
        for option, value in (('background', panel), ('foreground', text), ('selectBackground', ui.color(RED)), ('selectForeground', '#ffffff')):
            app.option_add('*TCombobox*Listbox.' + option, value)
        for widget in entries:   # lists that were already opened keep the old colours otherwise
            if isinstance(widget, ttk.Combobox):
                popup = str(app.tk.call('ttk::combobox::PopdownWindow', widget)) + '.f.l'
                app.tk.call(popup, 'configure', '-background', panel, '-foreground', text, '-selectbackground', ui.color(RED), '-selectforeground', '#ffffff')
        dark_title_bar(app, ui.theme == 'dark')
    events, buttons, entries = queue.Queue(), [], []
    style_theme()
    ui.listeners.append(style_theme)
    busy = False
    backend = Backend(lambda message: events.put(('status', message)), home=home)
    config = {}
    try:
        config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    inputs = {}
    try:
        candidate = json.loads((home / 'preparacao-inputs.json').read_text(encoding='utf-8'))
        if (isinstance(candidate, dict) and isinstance(candidate.get('game_root'), str) and
                isinstance(candidate.get('firmware'), str) and isinstance(candidate.get('packages'), list) and
                all(isinstance(value, str) for value in candidate['packages'])):
            inputs = candidate
    except (OSError, ValueError):
        pass
    folder = tk.StringVar(value=inputs.get('game_root', config.get('game_root', '')))
    firmware = tk.StringVar(value=inputs.get('firmware', ''))
    firmware_text = TextVariable(value='Firmware disponível no auxiliar local.' if firmware_present(home / 'auxiliar-rpcs3') else 'Firmware: resolvido durante a primeira preparação.')
    packages = list(inputs.get('packages', []))
    package_text = TextVariable(value=' • '.join(Path(value).name for value in packages) or 'Nenhum pacote selecionado.')
    ready = bool(config.get('workspace'))
    initial_error = ''
    try:
        settings = load_settings(home)
    except (OSError, ValueError) as error:
        settings, initial_error = dict(DEFAULTS), str(error)
    resolution = tk.StringVar(value=settings['resolution'])
    graphics_api = tk.StringVar(value='d3d12' if official else settings['graphics_api'])
    mode = TextVariable(choice=True, value='Janela' if settings['mode'] == 'windowed' else 'Tela cheia sem bordas')
    vsync = tk.BooleanVar(value=settings['vsync'])
    intro_movie = tk.BooleanVar(value=settings['intro_movie'])
    LANGUAGE_LABELS = {'original': 'Original (inglês)', 'pt-BR': 'Português do Brasil (prévia)'}
    game_language = TextVariable(choice=True, value=LANGUAGE_LABELS[settings['game_language']])
    refresh_rate = TextVariable(choice=True, value='Nativo' if settings['refresh_rate']=='native' else settings['refresh_rate']+' Hz')
    fps_unlimited = tk.BooleanVar(value=settings['fps_unlimited'])
    vrr = tk.BooleanVar(value=settings['vrr'])
    PRESET_LABELS = {'custom': 'Personalizado', 'native': 'Nativo — sem upscaling', 'ssaa2': 'Nítido — supersampling 2x',
                     'fsr_quality': 'FSR 1 — Qualidade', 'fsr_balanced': 'FSR 1 — Equilibrado', 'fsr_performance': 'FSR 1 — Desempenho'}
    quality_preset = TextVariable(choice=True, value=PRESET_LABELS[settings['quality_preset']])
    render_resolution = tk.StringVar(value=settings['render_resolution'])
    upscaler = TextVariable(choice=True, value='FSR 1 — espacial' if settings['upscaler'] == 'fsr1' else 'Desligado')
    sharpness = tk.DoubleVar(value=settings['fsr_sharpness'])
    hud_after_upscale = tk.BooleanVar(value=settings['hud_after_upscale'])
    frame_log = tk.BooleanVar(value=settings['frame_log'])
    capture_enabled = tk.BooleanVar(value=False)
    capture_goal = TextVariable(choice=True, value="Cenário — girar câmera")
    capture_status = TextVariable(value='Captura desativada.')
    status = TextVariable(value=initial_error or ('Sua build está pronta. Clique em Jogar.' if ready else 'Clique em Jogar e selecione os arquivos da sua cópia.'))
    build_status = TextVariable(value='BUILD LOCAL DISPONÍVEL' if ready else 'PRIMEIRA PREPARAÇÃO')
    summary = TextVariable()
    from update_checker import auto_check_enabled
    update_status = TextVariable(value='Atualizações: ainda não verificadas.')
    auto_updates = tk.BooleanVar(value=auto_check_enabled(home))
    update_state = {'busy': False, 'url': None}

    def check_updates():
        if update_state['busy']:
            return
        update_state['busy'] = True
        update_status.set('Verificando atualizações…')
        def execute():
            try:
                from update_checker import check_latest
                events.put(('update_result', check_latest(version)))
            except Exception:
                events.put(('update_error', ''))
        threading.Thread(target=execute, daemon=True).start()

    def download_update():
        if update_state['url']:
            webbrowser.open(update_state['url'])

    def update_preference():
        try:
            from update_checker import save_auto_check
            save_auto_check(home, auto_updates.get())
        except OSError as error:
            messagebox.showerror('Atualizações', str(error))


    def label(parent, text='', size=11, color=TEXT, bold=False, variable=None, wrap=660):
        widget = tk.Label(parent, text=text, font=(FONT, size, 'bold' if bold else 'normal'), anchor='w', justify='left',
                          wraplength=wrap, bd=0, padx=0, pady=0, highlightthickness=0, compound='center')
        if variable is not None:
            widget.configure(textvariable=variable)
            variable.trace_add('write', lambda *_: ui.schedule())
        ui.track(widget, bg=CARD, fg=color)
        widget.pack(anchor='w', pady=(0, 8))
        return widget

    def heading(parent, eyebrow, title, subtitle=''):
        label(parent, eyebrow, 10, GOLD, True).pack_configure(pady=(4, 2))
        label(parent, title, 26, bold=True).pack_configure(pady=(0, 4))
        if subtitle:
            label(parent, subtitle, color=MUTED)

    def button(parent, text, command, primary=False, while_playing=False):
        widget = GlassButton(ui, parent, text=text, command=command, primary=primary)
        widget.pack(anchor='w', pady=5)
        if not while_playing: buttons.append(widget)
        return widget

    def button_row(parent, *items):
        """Buttons side by side: (text, command) pairs."""
        row = ButtonRow(ui, parent)
        row.pack(anchor='w', pady=(4, 6))
        made = [GlassButton(ui, row, text=text, command=command) for text, command in items]
        buttons.extend(made)
        return made

    def card(parent, kind='card'):
        widget = tk.Frame(parent, padx=22, pady=16)
        ui.track(widget, bg=CARD)
        widget._card = kind
        widget.pack(fill='x', pady=9)
        return widget

    def switch(parent, text, variable, command=None, size=11):
        widget = GlassSwitch(ui, parent, text=text, variable=variable, command=command, size=size)
        widget.pack(anchor='w', pady=6)
        entries.append(widget)
        return widget

    def choice(parent, variable, values, width=32):
        widget = ttk.Combobox(parent, textvariable=variable, values=values, state='readonly', style='D2.TCombobox', width=width, font=(FONT, 10))
        widget.pack(anchor='w', pady=(0, 10))
        entries.append(widget)
        return widget

    art = {}
    for name in ('play', 'iso', 'gear'):
        for state in 'nhpd':
            art[name + state] = tk.PhotoImage(file=str(assets / ('btn-%s-%s.png' % (name, state))))
    hero_images = [tk.PhotoImage(file=str(assets / ('hero-%d.png' % number))) for number in range(1, 6)]
    def round_corners(picture, radius):
        width, height = picture.width(), picture.height()
        for row in range(radius):
            inset = radius - int((radius * radius - (radius - row - 0.5) ** 2) ** 0.5)
            for x in range(inset):
                for y in (row, height - 1 - row):
                    picture.transparency_set(x, y, True)
                    picture.transparency_set(width - 1 - x, y, True)

    def slide_picture(path):
        """A picture file cropped and scaled to cover the slide, or None."""
        from home_slides import cover_scale
        source = tk.PhotoImage(master=app, file=str(path))
        step = cover_scale(source.width(), source.height())
        if not step:
            return None
        x0, y0 = (source.width() - 760 * step) // 2, (source.height() - 430 * step) // 2
        picture = tk.PhotoImage(master=app, width=760, height=430)
        picture.tk.call(picture, 'copy', source, '-from', x0, y0, x0 + 760 * step, y0 + 430 * step, '-subsample', step, step)
        round_corners(picture, 20)
        return picture

    def player_logo():
        """The game's own logo (PS3_GAME/ICON0.PNG of the player's copy): (home, sidebar) pictures, or None. Never shipped."""
        try:
            import base64
            from home_slides import shrink_png
            from player_art import find_game_icon
            path = find_game_icon(home, config.get('game_root'), config.get('iso_path'))
            if not path:
                return None
            data = path.read_bytes()
            load = lambda width: tk.PhotoImage(master=app, data=base64.b64encode(shrink_png(data, width)))
            return load(310), load(196)
        except Exception:
            return None

    glass_overlay = tk.PhotoImage(file=str(assets / 'glass-panel.png'))
    logo_game, pill_image = tk.PhotoImage(file=str(assets / 'logo-disgaea.png')), tk.PhotoImage(file=str(assets / 'pill.png'))
    sidebar_logo = tk.PhotoImage(file=str(assets / 'logo-sidebar.png'))
    app._home_art = (art, hero_images, logo_game, pill_image, sidebar_logo, glass_overlay)

    # Sidebar: one floating glass panel with the logo, the pages, the language and the light/dark choice.
    sidebar = tk.Canvas(app, width=SIDEBAR, highlightthickness=0, bd=0)
    ui.track(sidebar, bg=BG)
    sidebar.pack(side='left', fill='y')
    sidebar_back = sidebar.create_image(0, 0, anchor='nw')
    sidebar_logo_item = sidebar.create_image(118, 24, image=sidebar_logo, anchor='n')
    side_cartoon = wire_cartoon(sidebar)
    language_choice = tk.StringVar(value=LANGUAGES[translate.language])
    language_combo = ttk.Combobox(sidebar, textvariable=language_choice, font=(FONT, 10),
        values=tuple(LANGUAGES.values()), state='readonly', style='D2.TCombobox', width=20)
    language_window = sidebar.create_window(24, 540, window=language_combo, anchor='nw', width=188); entries.append(language_combo)
    language_text = sidebar.create_text(26, 520, text='Idioma / Language', anchor='nw', font=(FONT, 9))
    theme_track = sidebar.create_image(24, 470, anchor='nw')
    footer_text = sidebar.create_text(118, 600, anchor='n', justify='center', font=(FONT, 9),
        text=version.split('-')[0] + '  •  ' +   # the window title has the full name
         ('Stable / DX12' if official else 'Experimental') + '\nLUUKASR1  •  Windows x64')

    main = tk.Frame(app)
    ui.track(main, bg=BG)
    main.pack(side='right', fill='both', expand=True)
    progress = StatusBar(ui, main, status, SIDEBAR)
    progress.pack(side='bottom', fill='x')
    content = tk.Frame(main)
    ui.track(content, bg=BG)
    content.pack(fill='both', expand=True)
    pages, bodies, canvases, nav_buttons = {}, {}, {}, {}
    active_page = ['Início']
    page_hooks = []   # called with the page name each time a page is shown

    def show(name):
        if active_page[0] != name:
            surfaces[active_page[0]].release()   # one page of pictures in memory at a time
        for page in pages.values():
            page.pack_forget()
        pages[name].pack(fill='both', expand=True)
        active_page[0] = name
        canvases[name].yview_moveto(0)
        for key, widget in nav_buttons.items():
            widget.select(key == name)
        for hook in page_hooks:
            hook(name)
        content.update_idletasks()
        surfaces[name].paint()

    surfaces = {}
    for name, icon in (('Início', 'home'), ('Novidades', 'news'), ('Vídeo', 'video'), ('Controles', 'pad'), ('Troféus', 'cup'), ('Preparação', 'tools'),
                       ('Arquivos e suporte', 'folder')):
        page = tk.Frame(content)
        pages[name] = page
        canvas = tk.Canvas(page, highlightthickness=0, bd=0)
        ui.track(canvas, bg=BG)
        canvas.pack(fill='both', expand=True)
        body = tk.Frame(canvas, padx=24, pady=20)
        ui.track(body, bg=BG)
        item = canvas.create_window((0, 0), window=body, anchor='nw')
        ScrollThumb(ui, canvas)
        canvas.bind('<Configure>', lambda event: ui.schedule(30))
        body.bind('<Configure>', lambda event: ui.schedule(30))
        bodies[name], canvases[name] = body, canvas
        surfaces[name] = Surface(ui, canvas, body, item, SIDEBAR)
        nav = NavButton(ui, sidebar, 24, 176 + 41 * len(nav_buttons), icon, name, lambda n=name: show(n))
        side_cartoon.append(nav)
        nav_buttons[name] = nav

    def choose_theme(theme):
        if theme == ui.theme:
            return
        try:
            save_theme(home, theme)
        except OSError as error:
            messagebox.showerror('Configurações', str(error)); return
        ui.set_theme(theme)
        sync_theme()

    theme_buttons = {theme: NavButton(ui, sidebar, x, 474, icon, text=text, command=lambda t=theme: choose_theme(t), sprites=('segment', None), size=10)
                     for theme, x, icon, text in (('light', 26, 'sun', 'Claro'), ('dark', 118, 'moon', 'Escuro'))}
    side_cartoon.extend(theme_buttons.values())

    def sync_theme():
        for theme, widget in theme_buttons.items():
            widget.select(theme == ui.theme)
        sidebar.itemconfigure(theme_track, image=ui.sprite('track'))
        for item in (language_text, footer_text):
            sidebar.itemconfigure(item, fill=ui.color(MUTED))
        paint_sidebar()

    sidebar_state = {}
    def paint_sidebar(event=None):
        height = max(event.height if event else sidebar.winfo_height(), 640)
        bottom = height - 12
        sidebar.coords(footer_text, 118, bottom - 44)
        sidebar.coords(language_window, 24, bottom - 90)
        sidebar.coords(language_text, 26, bottom - 110)
        sidebar.coords(theme_track, 24, bottom - 156)
        for widget in theme_buttons.values():
            widget.move(bottom - 152)
        if sidebar_state.get('key') != (ui.theme, height):
            sidebar_state['key'] = (ui.theme, height)
            picture = sidebar_state['picture'] = ui.wallpaper(0, 0, SIDEBAR, height)
            sidebar_glass(picture, height)
            sidebar.itemconfigure(sidebar_back, image=picture)

    def sidebar_glass(picture, height):
        # the card's shadow is wider than the sidebar's margins: draw it apart and keep the part that fits
        layer = tk.PhotoImage(width=SIDEBAR + 20, height=height + 16)
        ui.card(layer, 'card', 20, 20, SIDEBAR - 20, height - 24)
        picture.tk.call(picture, 'copy', layer, '-from', 8, 8, 8 + SIDEBAR, 8 + height, '-to', 0, 0, '-compositingrule', 'overlay')
    sidebar.bind('<Configure>', paint_sidebar, add='+')

    def get_settings():
        return {'graphics_api': graphics_api.get(), 'resolution': resolution.get(), 'mode': 'windowed' if mode.get() == 'Janela' else 'borderless', 'vsync': vsync.get(), 'refresh_rate': 'native' if refresh_rate.get()=='Nativo' else refresh_rate.get().split()[0], 'fps_unlimited': fps_unlimited.get(), 'vrr': vrr.get(), 'render_resolution': render_resolution.get(),
                'upscaler': 'fsr1' if upscaler.get().startswith('FSR 1') else 'native',
                'fsr_sharpness': sharpness.get(), 'frame_generation': False,
                'hud_after_upscale': hud_after_upscale.get(), 'frame_log': frame_log.get(), 'intro_movie': intro_movie.get(),
                'game_language': next(key for key, text in LANGUAGE_LABELS.items() if text == game_language.get()),
                'quality_preset': next(key for key, text in PRESET_LABELS.items() if text == quality_preset.get())}

    def update_summary(*unused):
        display = resolution.get().replace('x', ' × ') if mode.get() == 'Janela' else 'Resolução do monitor'
        summary.set(display + '  •  ' + mode.get() + '  •  VSync ' + ('ligado' if vsync.get() else 'desligado'))
        resolution_combo.configure(state='disabled' if busy or mode.get() != 'Janela' else 'readonly')

    def persist():
        save_settings(home, get_settings())
        status.set('Configurações salvas. Serão aplicadas na próxima abertura do jogo.')

    def task(operation):
        nonlocal busy
        if busy:
            return
        busy = True
        backend.capture_enabled = capture_enabled.get()
        backend.capture_goal = "draw" if capture_goal.get().startswith("Desenho") else "shaders" if capture_goal.get().startswith("Shaders") else "sprites" if capture_goal.get().startswith("Sprites") else "scenery"
        def execute():
            try:
                operation()
            except Exception as error:
                events.put(('error', str(error)))
            finally:
                events.put(('done', ''))
        # The work starts first: a drawing problem below must not leave the launcher locked with nothing running.
        threading.Thread(target=execute, daemon=False).start()
        for widget in buttons + entries:
            widget.configure(state='disabled')
        progress.start()

    def auto_backup_saves():
        try:
            import save_slots
            save_slots.auto_backup(home)
        except (OSError, ValueError):
            pass  # a failed safety copy must never stop the game from opening

    def play():
        auto_backup_saves()
        if ready and config.get('profile') in ('eu100', 'jp130') and not packages and not firmware.get():
            # European/Japanese previews are already built from the game folder: just launch them.
            try: save_settings(home, get_settings())
            except (OSError, ValueError) as error:
                messagebox.showerror('Configurações', str(error)); return
            task(backend.play); return
        if ready and config.get('iso_path') and not packages and not firmware.get():
            try: save_settings(home, get_settings())
            except (OSError, ValueError) as error:
                messagebox.showerror('Configurações', str(error)); return
            task(backend.play); return
        if clean and (not ready or packages):
            # Ready: only the packages picked in Preparação are missing. Otherwise the game is chosen too.
            quick_install(list(packages) if ready else None, open_after=True); return
        try:
            save_settings(home, get_settings())
        except (OSError, ValueError) as error:
            messagebox.showerror('Configurações', str(error))
            return
        # A wrong folder is asked again: it used to stay chosen, and every click repeated the same error.
        while True:
            if not folder.get():
                choose_folder()
                if not folder.get():
                    return
            try:
                backend.check_game_files(folder.get()); break
            except (OSError, ValueError) as error:
                folder.set('')
                messagebox.showerror('Pasta do jogo', str(error))
        if not ready and not packages and not (home / ('hdd0/game/BLUS31313/USRDIR/Data/START_7.dat' if standalone else 'auxiliar-rpcs3/dev_hdd0/game/BLUS31313/USRDIR/Data/START_7.dat')).is_file():
            choose_packages()
            if not packages:
                status.set('Selecione a atualização USA 1.40 para a primeira preparação.')
                return
        game, pkgs, fw = folder.get(), list(packages), firmware.get()
        if ready and game == config.get('game_root') and not pkgs and not fw:
            task(backend.play)
        else:
            task(lambda: backend.prepare_and_play(game, pkgs, fw, lambda: events.put(('prepared', ''))))

    def browse_iso(initial_dir=''):
        options = {'initialdir': initial_dir} if initial_dir and os.path.isdir(initial_dir) else {}
        return filedialog.askopenfilename(title='Selecionar ISO de Disgaea D2 USA',
            filetypes=[('Imagem ISO', '*.iso'), ('Todos os arquivos', '*.*')], **options)

    def prepare_europe():
        use_folder = messagebox.askyesnocancel('Versão europeia',
            'Usar a pasta do jogo (PS3_GAME)?\nSim = pasta do jogo. Não = imagem ISO.')
        if use_folder is None: return
        if use_folder:
            source = filedialog.askdirectory(title='Pasta do jogo europeu (BLES01939) ou PS3_GAME')
        else:
            source = filedialog.askopenfilename(title='ISO de Disgaea D2 Europa (BLES01939)',
                filetypes=[('Imagem ISO', '*.iso'), ('Todos os arquivos', '*.*')])
        if source: quick_install([source])

    def prepare_japan():
        messagebox.showinfo('Versão japonesa',
            'Escolha a pasta do disco japonês (BLJS10206, com PS3_GAME). As TRÊS atualizações do disco (1.10, 1.20 e 1.30) são '
            'obrigatórias: o launcher pode baixá-las da Sony ou usar os seus arquivos .pkg.')
        source = filedialog.askdirectory(title='Pasta do jogo japonês (BLJS10206) ou PS3_GAME')
        if source: quick_install([source])

    def quick_install(paths=None, open_after=False):
        """Pick every file at once (game, update, DLC, disc key); each one is recognized by its content."""
        from game_files import make_plan
        paths = list(paths or filedialog.askopenfilenames(title='Arquivos da sua cópia: jogo, atualização e DLCs',
            filetypes=[('Arquivos do jogo', '*.iso *.pkg *.bin *.elf *.dkey *.key'), ('Todos os arquivos', '*.*')]))
        if not paths: return
        plan = make_plan([*paths, *packages])
        problems = '\n'.join('• ' + path.name + ': ' + translate(reason) for path, reason in plan.problems)
        if plan.game is None and (plan.problems or not backend.saved_build('us140')):
            messagebox.showerror('Instalação rápida', problems or 'Escolha também o jogo (ISO, pasta ou PKG) na primeira vez.')
            return
        download = False
        missing = plan.missing_updates if plan.game and not (plan.edition == 'us140' and backend.update_installed()) else []
        if missing:
            answer = messagebox.askyesnocancel('Atualização do jogo',
                'Falta a atualização {versions}. Baixar agora do servidor oficial da Sony?\nSim = baixar. Não = escolher o seu arquivo .pkg.'.format(
                    versions=', '.join(missing)))
            if answer is None: return
            if not answer:
                values = filedialog.askopenfilenames(title='Atualização do jogo', filetypes=[('Pacotes PS3', '*.pkg')])
                if values: quick_install([*paths, *values], open_after)
                return
            download = True
        kinds = {'iso': 'ISO', 'folder': 'pasta', 'game_pkg': 'PKG'}
        lines = []
        if plan.game:
            lines.append('• ' + translate('Jogo') + ' (' + translate(kinds[plan.game.kind]) + '): ' + plan.game.path.name)
            if plan.key: lines.append('• ' + translate('ISO criptografada: será feita uma cópia descriptografada na pasta do launcher.'))
        lines += ['• ' + translate('Atualização') + ' ' + (source.version or '') + ': ' + source.path.name for source in plan.updates]
        if download: lines.append('• ' + translate('Atualização') + ' ' + ', '.join(missing) + ': ' + translate('baixar da Sony'))
        lines += ['• DLC: ' + source.path.name for source in plan.dlc]
        text = '\n'.join(lines)
        if problems: text += '\n\n' + translate('Estes arquivos não serão usados:') + '\n' + problems
        text += '\n\n' + translate('Instalar agora? Os seus arquivos não são alterados.')
        if not messagebox.askyesno('Instalação rápida', text): return
        auto_backup_saves()
        try:
            save_settings(home, get_settings())
        except (OSError, ValueError) as error:
            messagebox.showerror('Configurações', str(error)); return
        def work():
            if backend.install_plan(plan, download):
                events.put(('prepared', '')); backend.play()
            elif plan.game:
                events.put(('eu_ready', ''))
                if plan.updates or plan.dlc: events.put(('packages_ready', ''))
            else:
                events.put(('packages_ready', ''))
                if open_after: backend.play()
        task(work)

    def use_profile(name):
        def work():
            backend.activate_profile(name)
            events.put(('eu_ready', ''))
        task(work)

    def choose_iso():
        """Glass picker first; the plain system dialog if the custom window cannot open for any reason."""
        try:
            from glass_picker import ask_iso
            return ask_iso(app, translate, home, config.get('iso_path', ''), browse_iso)
        except Exception:
            return browse_iso()

    def play_iso():
        selected = choose_iso()
        if not selected: return
        auto_backup_saves()
        try:
            save_settings(home, get_settings())
        except (OSError, ValueError) as error:
            messagebox.showerror('Configurações', str(error)); return
        from player_art import iso_profile
        edition = iso_profile(selected)
        if edition and backend.saved_build(edition) and not packages and not firmware.get():
            task(lambda: backend.play_iso(selected, edition, lambda: events.put(('iso_saved', '')))); return
        if edition == 'eu100':
            quick_install([selected]); return
        if edition == 'jp130':
            prepare_japan(); return
        if not backend.saved_build('us140') and not firmware.get():
            quick_install([selected]); return
        # An active European/Japanese build is not a US build: the ISO must still be prepared.
        if not ready or config.get('profile') in ('eu100', 'jp130') or packages or firmware.get():
            if not packages and not (home / ('hdd0/game/BLUS31313/USRDIR/Data/START_7.dat' if standalone else 'auxiliar-rpcs3/dev_hdd0/game/BLUS31313/USRDIR/Data/START_7.dat')).is_file():
                choose_packages()
                if not packages:
                    status.set('Selecione a atualização USA 1.40; DLCs são opcionais.'); return
            task(lambda: backend.prepare_iso_and_play(selected, list(packages), firmware.get(),
                 lambda: events.put(('prepared', ''))))
        else:
            task(lambda: backend.play_iso(selected, None, lambda: events.put(('iso_saved', ''))))

    def open_saves():
        try:
            from save_access import open_save_directory
            open_save_directory(home)
        except OSError as error:
            messagebox.showerror('Meus saves', str(error))

    def offer_folder_saves():
        """Once: saves made with 1.0.64 to 1.0.68, which kept them in another folder. Nothing is copied without a yes."""
        import save_slots
        try:
            count = save_slots.folder_preview_saves(home)
            if not count or busy:
                return
            if messagebox.askyesno('Meus saves', 'Encontrei {count} save(s) feitos nas versões 1.0.64 a 1.0.68, que usavam outra pasta. Trazer para esta versão? Os saves atuais ficam guardados em Backups de saves.'.format(count=count)):
                save_slots.bring_folder_preview_saves(home)
                messagebox.showinfo('Meus saves', 'Saves copiados. Abra o jogo e use Carregar.')
            save_slots.folder_preview_answered(home)
        except (OSError, ValueError) as error:
            messagebox.showerror('Meus saves', str(error))

    def manage_saves():
        import save_slots
        win = tk.Toplevel(app)
        win.title(translate('Backups de saves'))
        win.geometry('660x470')
        win.resizable(False, False)
        win.transient(app)
        ui.track(win, bg=BG)
        dark_title_bar(win, ui.theme == 'dark')
        canvas = tk.Canvas(win, highlightthickness=0, bd=0)
        ui.track(canvas, bg=BG)
        canvas.pack(fill='both', expand=True)
        box = tk.Frame(canvas, padx=24, pady=18)
        ui.track(box, bg=BG)
        Surface(ui, canvas, box, canvas.create_window((0, 0), window=box, anchor='nw'), 0)
        canvas.bind('<Configure>', lambda event: ui.schedule())
        label(box, translate('Backups de saves'), 18, bold=True).pack_configure(pady=(0, 2))
        label(box, translate('Uma cópia automática é feita ao abrir o jogo (as 5 últimas ficam guardadas). Restaurar guarda antes os saves atuais.'),
              10, MUTED, wrap=600)
        frame = card(box)
        frame.pack_configure(pady=(4, 10))
        listbox = tk.Listbox(frame, activestyle='none', borderwidth=0, highlightthickness=0, selectforeground='#ffffff', height=15, font=('Consolas', 10))
        ui.track(listbox, bg=CARD, fg=TEXT, selectbackground=RED)
        listbox.pack(fill='both', expand=True)
        listbox.bind('<MouseWheel>', lambda event: listbox.yview_scroll(-int(event.delta / 120), 'units') or 'break')
        entries_ = []

        def refresh():
            entries_[:] = save_slots.list_backups(home)
            listbox.delete(0, 'end')
            for _path, name, count in entries_:
                listbox.insert('end', f'{name}   ({count} save{"s" if count != 1 else ""})')

        def selected_backup():
            sel = listbox.curselection()
            if not sel:
                messagebox.showinfo(translate('Backups de saves'), translate('Selecione um backup na lista.'), parent=win)
                return None
            return entries_[sel[0]][0]

        def do_create():
            try:
                target = save_slots.create_backup(home, 'manual')
            except OSError as error:
                messagebox.showerror(translate('Backups de saves'), str(error), parent=win); return
            if target is None:
                messagebox.showinfo(translate('Backups de saves'), translate('Ainda não há saves para copiar.'), parent=win)
            refresh()

        def do_restore():
            target = selected_backup()
            if not target: return
            if not messagebox.askyesno(translate('Restaurar backup'),
                    translate('Substituir os saves atuais por este backup? Os saves atuais serão guardados em um novo backup antes.'), parent=win):
                return
            try:
                save_slots.restore_backup(home, target)
            except (OSError, ValueError) as error:
                messagebox.showerror(translate('Backups de saves'), str(error), parent=win); return
            refresh()
            messagebox.showinfo(translate('Backups de saves'), translate('Backup restaurado.'), parent=win)

        def do_delete():
            target = selected_backup()
            if not target: return
            if not messagebox.askyesno(translate('Apagar backup'), translate('Apagar este backup definitivamente?'), parent=win):
                return
            try:
                save_slots.delete_backup(home, target)
            except (OSError, ValueError) as error:
                messagebox.showerror(translate('Backups de saves'), str(error), parent=win); return
            refresh()

        row = ButtonRow(ui, box, 612)
        row.pack(anchor='w')
        for text, command in (('Criar backup agora', do_create), ('Restaurar selecionado', do_restore), ('Apagar selecionado', do_delete),
                              ('Abrir pasta', lambda: open_path(save_slots.backups_directory(home)))):
            GlassButton(ui, row, text=translate(text), command=command, size=10, pad=14)
        refresh()

    def save_help():
        from save_access import save_directory, SAVE_HELP
        messagebox.showinfo('Como usar meu save', translate(SAVE_HELP).format(path=save_directory(home)))

    page = bodies['Início']
    # Notice banner: a newer launcher is out, or this one was just updated. Hidden otherwise.
    banner = card(page, 'notice')
    banner_text = TextVariable(value='')
    label(banner, variable=banner_text, color='NOTICE', bold=True, wrap=500).pack_configure(side='left', pady=0)
    banner_button = GlassButton(ui, banner, text='Ver novidades', command=lambda: show('Novidades'), primary=True, size=10)
    banner_button.pack(side='right')
    banner.pack_forget()
    # Home: in-game screenshot banner with the Disgaea logo and cartoon buttons drawn on the canvas. Each CartoonButton is also a real
    # (never shown) Tk button, so text translation, enabling/disabling and tests keep working through the normal widget API.
    hero = GlassCanvas(ui, page, width=760, height=430)
    hero.pack(anchor='w', pady=(0, 12))
    banner_anchor = hero
    hero_image = hero.create_image(0, 0, image=hero_images[0], anchor='nw')
    hero_glass = hero.create_image(0, 0, image=glass_overlay, anchor='nw', state='hidden')
    # Subtle gothic gold border around the artwork frame (matches Android showcase)
    def _round_rect(cv, x0, y0, x1, y1, r, **kw):
        pts = [x0+r, y0, x1-r, y0, x1, y0, x1, y0+r, x1, y1-r, x1, y1, x1-r, y1, x0+r, y1, x0, y1, x0, y1-r, x0, y0+r, x0, y0]
        return cv.create_polygon(pts, smooth=True, **kw)
    _round_rect(hero, 1, 1, 759, 429, 14, fill='', outline='#e7bc55', width=1.5)
    # Android-matching top-right region/title badge (obsidian + metallic gold rim)
    def badge_label():
        if config.get('profile') in ('eu100', 'jp130'):
            return 'EU  •  BLES01939' if config['profile'] == 'eu100' else 'JP  •  BLJS10206'
        return 'US  •  BLUS31313' if config.get('game_root') or config.get('iso_path') or ready else 'DX12  •  WINDOWS'
    _round_rect(hero, 548, 16, 742, 46, 10, fill='#0f1018', outline='#e7bc55', width=1.5)
    badge_text = hero.create_text(645, 31, anchor='center', fill='#f4f1f8', font=(FONT, 8, 'bold'), text=badge_label())
    hero_logo = hero.create_image(26, 26, image=logo_game, anchor='nw')
    # News card of the current slide (what a version brought), above the trophy strip.
    news_card = [None]
    news_title = hero.create_text(462, 72, anchor='nw', width=264, fill='#f2c864', font=(FONT, 11, 'bold'), text='', state='hidden')
    news_body = hero.create_text(462, 96, anchor='nw', width=264, fill='#f4f1f8', font=(FONT, 9), text='', state='hidden')
    hero.create_image(32, 198, image=pill_image, anchor='nw')
    status_dot = hero.create_oval(45, 209, 55, 219, fill='#3ddc84' if ready else '#e7bc55', outline='')
    pill_text = hero.create_text(63, 214, anchor='w', fill='#f2c864', font=(FONT, 9, 'bold'), text='')
    # Android-matching bottom trophy preview strip (reads player's own TROPHY.TRP when available)
    strip_icons = []
    strip_x0, strip_y0, strip_x1, strip_y1 = 446, 344, 742, 394
    _round_rect(hero, strip_x0, strip_y0, strip_x1, strip_y1, 10, fill='#12131c', outline='#e7bc55', width=1.5)
    strip_text = hero.create_text(strip_x1 - 14, (strip_y0 + strip_y1) // 2, anchor='e', fill='#f4f1f8', font=(FONT, 10, 'bold'), text='0/74  •  0%')
    def refresh_home_trophies():
        for item in strip_icons:
            hero.delete(item[0])
        strip_icons.clear()
        try:
            from companion import png_data
            from trophies import earned_trophies, load_info, percent
            info = load_info(home, config, translate.language)
            earned = earned_trophies(config)
            total = info.count() if info else 0
            if info and total > 0:
                pct = percent(len(earned), total)
                hero.itemconfigure(strip_text, text=f'{len(earned)}/{total}  •  {pct}%')
                sample = sorted(earned, key=lambda i: -earned[i])[:5]
                if len(sample) < 5:
                    for i in range(total):
                        if i not in sample:
                            sample.append(i)
                        if len(sample) == 5:
                            break
                for idx, tid in enumerate(sample):
                    data = info.get(tid).icon if info.get(tid) else None
                    if not data:
                        continue
                    pic = tk.PhotoImage(master=app, data=png_data(data))
                    step = max(1, round(pic.width() / 34))
                    pic = pic.subsample(step, step) if step > 1 else pic
                    if tid not in earned:
                        pic.configure(palette=24)
                    cid = hero.create_image(strip_x0 + 10 + idx * 38, strip_y0 + 8, image=pic, anchor='nw')
                    strip_icons.append((cid, pic))
        except Exception:
            pass
    refresh_home_trophies()
    hero_dots = []
    hero_state = {'index': 0}

    cartoon = wire_cartoon(hero)

    play_button = CartoonButton(hero, art, 24, 240, 'play', '▶  JOGAR DISGAEA D2', play, 13, '#3d0912', shift=24)
    # The ISO path stays in Preparação ("Selecionar ISO e preparar"); the home screen keeps only play + settings (ISO test build keeps its own button).
    if clean:
        iso_button = CartoonButton(hero, art, 24, 330, 'iso', 'Escolher ISO', play_iso, 9, '#0a0b10', shift=18)
        video_button = CartoonButton(hero, art, 200, 330, 'gear', 'Configurações', lambda: show('Vídeo'), 9, '#0a0b10', shift=18)
        extra = [iso_button, video_button]
    else:
        video_button = CartoonButton(hero, art, 24, 330, 'gear', 'Configurações', lambda: show('Vídeo'), 9, '#0a0b10', shift=18)
        extra = [video_button]
    cartoon.extend([play_button] + extra)
    buttons.extend([play_button] + extra)

    def sync_pill(*_):
        hero.itemconfigure(pill_text, text=tk.StringVar.get(build_status))
        hero.itemconfigure(status_dot, fill='#3ddc84' if ready else '#e7bc55')
    build_status.trace_add('write', sync_pill)
    sync_pill()

    # Each slide: picture, news (function returning (title, lines) in the current language, or None), and whether the
    # picture needs the dark edge behind the logo and buttons (anything but the launcher's own artwork).
    slides = []

    def hero_show(index):
        index = min(index, len(slides) - 1)
        slide = slides[index]
        hero_state['index'] = index
        hero.itemconfigure(hero_image, image=slide['picture'])
        hero.itemconfigure(hero_glass, state='normal' if slide['shade'] else 'hidden')
        for position, dot in enumerate(hero_dots):
            hero.itemconfigure(dot, fill='#e7bc55' if position == index else '#5a6073')
        if news_card[0] is not None:
            hero.delete(news_card[0]); news_card[0] = None
        news = slide['news']() if slide['news'] else None
        for item in (news_title, news_body):
            hero.itemconfigure(item, state='normal' if news else 'hidden')
        if news:
            hero.itemconfigure(news_title, text=news[0])
            hero.itemconfigure(news_body, text='\n'.join('•  ' + line for line in news[1]))
            hero.coords(news_title, 462, 0)
            top = hero.bbox(news_title)
            hero.coords(news_body, 462, top[3] + 6)
            bottom = hero.bbox(news_body)[3]
            shift = max(66, 320 - bottom)   # the card ends just above the trophy strip
            for item in (news_title, news_body):
                hero.move(item, 0, shift)
            news_card[0] = _round_rect(hero, 446, shift - 10, 742, min(bottom + shift + 10, 336), 10, fill='#0f1018', outline='#e7bc55', width=1.5)
            hero.tag_lower(news_card[0], news_title)

    def set_slides(items):
        slides[:] = items
        for dot in hero_dots:
            hero.delete(dot)
        hero_dots[:] = [hero.create_oval(0, 0, 0, 0, fill='#5a6073', outline='#141620') for _ in slides]
        for position, dot in enumerate(hero_dots):
            x0 = 740 - 14 * (len(slides) - position)
            hero.coords(dot, x0 - 4, 404, x0 + 4, 412)
            hero.tag_bind(dot, '<Button-1>', lambda event, i=position: hero_show(i))
        hero_show(hero_state['index'] if hero_state['index'] < len(slides) else 0)

    def load_slides():
        """Title art of the player's copy, then the project's game pictures with the news, then the player's captures.
        The launcher's own artwork only fills in while there is nothing else."""
        from home_slides import cached_slides, caption, notes_caption, player_captures
        from player_art import find_title_art
        from update_checker import news_sections
        own_news = lambda: notes_caption(news_sections(bundled_notes(), translate.language))
        items = []
        def add(path, news=None):
            try:
                picture = slide_picture(path)
            except tk.TclError:
                picture = None   # unreadable picture
            if picture is not None:
                items.append({'picture': picture, 'news': news, 'shade': True})
        title = None if preview else find_title_art(home, config.get('game_root'), config.get('iso_path'))
        listed = [] if preview else cached_slides(home)
        if title:
            add(title, None if any(s['version'] == version for s in listed) else own_news)
        for slide in listed:
            add(slide['path'], (lambda s=slide: caption(s, translate.language)) if slide['title'] else None)
        if not preview:
            for path in player_captures():
                add(path)
        if len(items) < 2:
            items += [{'picture': picture, 'news': own_news if not items and number == 0 else None, 'shade': False}
                      for number, picture in enumerate(hero_images)]
        set_slides(items)

    def refresh_identity():
        """After the game or image changes: edition badge, the game's logo and its title art."""
        hero.itemconfigure(badge_text, text=badge_label())
        logos = None if preview else player_logo()
        if logos:
            app._player_logo = logos
            hero.itemconfigure(hero_logo, image=logos[0])
            sidebar.itemconfigure(sidebar_logo_item, image=logos[1])
        load_slides()

    def hero_next():
        try:
            if active_page[0] == 'Início':
                hero_show((hero_state['index'] + 1) % len(slides))
            app.after(6500 if slides[hero_state['index']]['news'] else 4500, hero_next)
        except tk.TclError:
            pass  # window closed
    app.after(5200, hero_next)

    row = ButtonRow(ui, page, 760)
    row.pack(anchor='w')

    def small(text, command, while_playing=False):
        widget = GlassButton(ui, row, text=text, command=command, size=10, pad=15)
        if not while_playing: buttons.append(widget)
        return widget
    small('Meus saves', open_saves)
    small('Backups de saves', manage_saves)
    small('Como usar meu save', save_help)
    small('Guia de comandos', lambda: show('Controles'), True)
    small('Preparação', lambda: show('Preparação'))
    info = card(page)
    label(info, variable=summary, size=11).pack_configure(pady=0)

    build_controls_guide(bodies['Controles'], label, card)

    page = bodies['Vídeo']
    heading(page, 'EXIBIÇÃO', 'Do seu jeito', 'Escolha como o jogo aparece na tela. Aplique antes de jogar.')
    language_card = card(page)
    label(language_card, 'Idioma do jogo', bold=True)
    choice(language_card, game_language, tuple(LANGUAGE_LABELS.values()))
    label(language_card, 'A tradução é aplicada em arquivos separados, feitos a partir da sua cópia; a ISO ou a pasta do jogo não muda. As vozes continuam no original. O que ainda não foi traduzido aparece em inglês. Vale para as versões americana e europeia.', 10, MUTED)
    video = card(page)
    label(video, 'API gráfica', bold=True)
    api_dx12 = GlassRadio(ui, video, text='DirectX 12', variable=graphics_api, value='d3d12')
    api_dx12.pack(anchor='w', pady=(0, 8)); entries.append(api_dx12)
    if not official:
        api_vulkan = GlassRadio(ui, video, text='Vulkan (experimental)', variable=graphics_api, value='vulkan')
        api_vulkan.pack(anchor='w', pady=(0, 8)); entries.append(api_vulkan)
        label(video, 'Vulkan é experimental. Se esta versão do jogo não tiver o backend Vulkan, ou ele não iniciar, o jogo avisa e usa DirectX 12.', 10, MUTED)
    label(video, 'Modo de exibição', bold=True)
    choice(video, mode, ('Janela', 'Tela cheia sem bordas'))
    label(video, 'Resolução de exibição em janela', bold=True)
    resolution_combo = choice(video, resolution, RESOLUTIONS)
    label(video, 'Em tela cheia sem bordas, usa o tamanho do monitor. Janelas maiores que a área disponível são ajustadas para caber.', 10, MUTED)
    switch(video, 'VSync — reduzir cortes na imagem', vsync)
    label(video, 'Padrão: VSync desligado, como na build que você já utiliza. Ligar pode alterar o ritmo dos quadros.', 10, MUTED)
    switch(video, 'Tocar o vídeo de abertura', intro_movie)
    label(video, 'Usa o decodificador de vídeo do próprio Windows. START pula o vídeo. Nas edições N do Windows sem o Media Feature Pack, ele é pulado sozinho.', 10, MUTED)
    label(video, 'Taxa de atualização do monitor', bold=True)
    choice(video, refresh_rate, ('Nativo', *(rate+' Hz' for rate in REFRESH_RATES if rate!='native')))
    switch(video, 'Permitir VRR / G-SYNC / FreeSync quando suportado', vrr)
    label(video, 'Nativo mantém os Hz atuais do Windows. Uma taxa indisponível mantém o modo atual. A troca pode piscar e é restaurada ao fechar normalmente. A lógica permanece no ritmo original de 60 Hz; o modo sem limite foi suspenso após acelerar o jogo. VRR requer VSync desligado.', 10, MUTED)
    graphics = card(page)
    label(graphics, 'Qualidade gráfica', bold=True)
    choice(graphics, quality_preset, tuple(PRESET_LABELS.values()))
    label(graphics, 'Nítido desenha em 2x a resolução e reduz para a tela (bordas mais lisas). FSR 1 desenha em menos pixels e amplia: ganha desempenho em PCs fracos. Personalizado libera as opções abaixo.', 10, MUTED)
    label(graphics, 'Resolução interna de renderização', bold=True)
    choice(graphics, render_resolution, RENDER_RESOLUTIONS)
    label(graphics, 'native = 1280 × 720. Alterar a resolução interna muda a rasterização na GPU.', 10, MUTED)
    label(graphics, 'Upscaling', bold=True)
    choice(graphics, upscaler, ('Desligado', 'FSR 1 — espacial'))
    label(graphics, 'Nitidez FSR', bold=True)
    slider = GlassScale(ui, graphics, sharpness)
    slider.pack(anchor='w', pady=(0, 6)); entries.append(slider)
    switch(graphics, 'HUD após upscaling — experimental', hud_after_upscale)
    label(graphics, 'Desenha a interface na resolução de saída nas cenas reconhecidas. Cenas sem suporte usam o caminho atual. Requer reiniciar o jogo.', 10, MUTED)
    if not official:
        label(graphics, 'Capturas F8 incluem temporal-probe.json com constantes de dois frames.', 10, MUTED)
    label(page, 'As configurações são aplicadas na próxima abertura do jogo.', 10, MUTED)
    stutter = card(page)
    switch(stutter, 'Gravar tempo dos quadros (diagnóstico de engasgos)', frame_log)
    label(stutter, 'Grava um arquivo com cada engasgo e se ele veio do jogo (CPU/carregamento) ou da apresentação (VSync/GPU). Não muda o desempenho. Salve, jogue e envie o arquivo frame-times.log.', 10, MUTED)
    def clear_shader_cache():
        target = home / 'shader-cache'
        if not target.exists():
            messagebox.showinfo('Cache de shaders', 'O cache de shaders está vazio.'); return
        if messagebox.askyesno('Cache de shaders', 'Apagar o cache de shaders? O jogo vai recompilá-los (e pode engasgar) na próxima vez.'):
            shutil.rmtree(target, ignore_errors=True)
    button_row(stutter, ('Limpar cache de shaders', clear_shader_cache),
               ('Abrir pasta dos registros', lambda: (home / 'logs').mkdir(parents=True, exist_ok=True) or open_path(home / 'logs')))
    page = bodies['Troféus']
    heading(page, 'RUMO À PLATINA', 'Troféus', 'O que você já conquistou e o que falta. A lista acompanha o jogo enquanto você joga.')
    from trophy_page import TrophyPage
    trophy_page = TrophyPage(ui, app, page, translate, home, lambda: config, card, label, choice, lambda: active_page[0] == 'Troféus')
    page_hooks.append(trophy_page.opened)
    trophies = card(page)
    label(trophies, 'Recomeçar', 13, GOLD, True)
    label(trophies, 'Recomeça os troféus do zero. Os arquivos atuais são guardados em trophy-backups, não são apagados. Só funciona com o jogo fechado.', 10, MUTED)
    def reset_trophy_progress():
        from trophies import trophy_files, reset_trophies
        if not trophy_files(home):
            messagebox.showinfo('Troféus', 'Nenhum troféu salvo foi encontrado.'); return
        if not messagebox.askyesno('Troféus', 'Resetar todos os troféus? Uma cópia de segurança fica em trophy-backups.'):
            return
        count, backup = reset_trophies(home, datetime.now().strftime('%Y%m%d-%H%M%S'))
        trophy_page.refresh(True)
        messagebox.showinfo('Troféus', f'{count} arquivo(s) de troféus movido(s) para:\n{backup}')
    button(trophies, 'Resetar troféus', reset_trophy_progress)
    page = bodies['Vídeo']

    syncing = [False]
    def apply_preset(*unused):
        key = next(k for k, text in PRESET_LABELS.items() if text == quality_preset.get())
        if key == 'custom': return
        render, mode_name = preset_render(key, resolution.get())
        syncing[0] = True
        try:
            render_resolution.set(render); upscaler.set('FSR 1 — espacial' if mode_name == 'fsr1' else 'Desligado')
        finally:
            syncing[0] = False
    def manual_change(*unused):
        # Touching the render size or upscaler by hand means the user is no longer on a preset.
        if not syncing[0] and quality_preset.get() != PRESET_LABELS['custom']:
            quality_preset.set(PRESET_LABELS['custom'])
    quality_preset.trace_add('write', apply_preset)
    resolution.trace_add('write', apply_preset)
    render_resolution.trace_add('write', manual_change)
    upscaler.trace_add('write', manual_change)
    def save_video():
        try:
            persist()
        except (OSError, ValueError) as error:
            messagebox.showerror('Configurações', str(error))
    button(page, 'Salvar configurações', save_video, True)
    def reset():
        graphics_api.set(DEFAULTS['graphics_api'])
        resolution.set(DEFAULTS['resolution']); mode.set('Janela'); vsync.set(DEFAULTS['vsync']); intro_movie.set(DEFAULTS['intro_movie']); game_language.set(LANGUAGE_LABELS[DEFAULTS['game_language']]); refresh_rate.set('Nativo'); fps_unlimited.set(DEFAULTS['fps_unlimited']); vrr.set(DEFAULTS['vrr'])
        render_resolution.set('native'); upscaler.set('Desligado'); sharpness.set(DEFAULTS['fsr_sharpness'])
        hud_after_upscale.set(False); frame_log.set(False); quality_preset.set(PRESET_LABELS['custom'])
        save_video()
    button(page, 'Restaurar padrão', reset)

    page = bodies['Preparação']
    heading(page, 'PRIMEIRA VEZ E IMPORTAÇÃO', 'Arquivos da sua cópia')
    label(page, 'Escolha todos os arquivos de uma vez: jogo (ISO, PKG ou EBOOT.BIN da pasta extraída), atualização, DLCs e a chave .dkey de uma ISO criptografada. A atualização também pode ser baixada da Sony.' if standalone else 'Jogo USA extraído + atualização 1.40. Os arquivos do jogo não estão incluídos.', 10, MUTED)
    setup = card(page)
    entry = tk.Entry(setup, textvariable=folder, relief='flat', font=(FONT, 10))
    ui.track(entry, bg=PANEL, fg=TEXT, insertbackground=TEXT, disabledbackground=CARD, disabledforeground='DISABLED')
    if not standalone:
        entry.pack(fill='x', ipady=8); entries.append(entry)
    def choose_folder():
        value = filedialog.askdirectory(title='Pasta do jogo ou PS3_GAME')
        if value:
            folder.set(value)
    if not standalone: button(setup, 'Selecionar jogo extraído', choose_folder)
    else:
        button(setup, 'Instalação rápida', quick_install, True)
        def install_folder():
            value = filedialog.askdirectory(title='Pasta do jogo ou PS3_GAME')
            if value: quick_install([value])
        button_row(setup, ('Selecionar ISO e preparar', play_iso), ('Selecionar pasta do jogo', install_folder))
    def choose_firmware():
        value = filedialog.askopenfilename(title='Firmware PS3UPDAT.PUP', filetypes=[('Firmware PS3', '*.PUP *.pup')])
        if value:
            firmware.set(value); firmware_text.set('Firmware: ' + Path(value).name)
    def import_firmware():
        value = filedialog.askdirectory(title='Pasta do RPCS3 ou dev_flash')
        if value:
            firmware.set(value); firmware_text.set('Importar firmware: ' + value)
    if not standalone:
        button_row(setup, ('Selecionar firmware PUP', choose_firmware), ('Importar firmware do RPCS3', import_firmware))
        label(setup, variable=firmware_text, size=9, color=MUTED)
    def choose_packages():
        values = filedialog.askopenfilenames(title='Atualização US 1.40 e DLCs', filetypes=[('Pacotes PS3', '*.pkg')])
        if values:
            packages[:] = values
            package_text.set(str(len(values)) + ' pacote(s) selecionado(s). Serão importados na preparação.')
    button(setup, 'Selecionar atualização / DLCs (.pkg)', choose_packages)
    label(setup, variable=package_text, size=9, color=MUTED, wrap=620)
    button(page, '▶  PREPARAR E JOGAR', play, True)
    label(page, 'Na primeira execução, as ferramentas são baixadas e a build é criada automaticamente. Depois, Jogar reutiliza sua build local.', 10, MUTED)

    # Novidades: what changed in this launcher, and the newer release when the update check finds one.
    from update_checker import news_sections, seen_version, save_seen_version
    def bundled_notes():
        try:
            from launcher import ROOT as launcher_root, RELEASE_VERSION
        except ImportError:
            return ''
        for path in (launcher_root / 'payload/NOVIDADES.md', launcher_root / 'docs' / ('RELEASE-' + RELEASE_VERSION + '.md')):
            try:
                return path.read_text(encoding='utf-8')
            except OSError:
                pass
        return ''

    def news_box(parent):
        box = tk.Frame(parent)
        box.pack(fill='x', pady=(0, 4))
        return box

    def fill_news(box, sections):
        for child in box.winfo_children():
            if getattr(child, '_glass', None) != 'backdrop':
                child.destroy()
        for heading_text, lines in sections:
            if heading_text:
                label(box, heading_text, 12, bold=True).pack_configure(pady=(8, 6))
            for line in lines:
                if line.startswith('•'):
                    item = tk.Frame(box)
                    item.pack(anchor='w', fill='x')
                    label(item, '•', 11, GOLD, True).pack_configure(side='left', anchor='n', padx=(4, 10), pady=0)
                    label(item, line.lstrip('• '), 10, wrap=640).pack_configure(side='left', anchor='n', pady=(1, 7))
                else:
                    label(box, line, 10)
        ui.schedule()

    page = bodies['Novidades']
    heading(page, 'O QUE MUDOU', 'Novidades', 'O que chegou nesta versão do launcher e, quando houver, o que vem na próxima.')
    news_update = card(page, 'notice')
    update_title = TextVariable(value='')
    label(news_update, variable=update_title, size=14, color='NOTICE', bold=True)
    update_text = news_box(news_update)
    button(news_update, 'Baixar atualização no GitHub', download_update, True, while_playing=True)
    label(news_update, 'A instalação é manual: feche o jogo e o launcher antes de executar o novo instalador.', 10, MUTED)
    news_installed = card(page)
    installed_title = TextVariable(value='Nesta versão ({version})'.format(version=version))
    label(news_installed, variable=installed_title, size=14, color=GOLD, bold=True)
    installed_text = news_box(news_installed)
    news_update.pack_forget()

    numeric_version = bool(re.fullmatch(r'\d+\.\d+\.\d+', version))
    if numeric_version and seen_version(home) is None and not (home / 'build-atual.json').exists():
        try:   # a fresh install has nothing "new" to announce
            save_seen_version(home, version)
        except OSError:
            pass
    news_state = {'unseen': numeric_version and seen_version(home) != version}
    nav_news = nav_buttons['Novidades']
    badge_x, badge_y = nav_news._x + nav_news._bw - 22, nav_news._y + 9
    news_badge = sidebar.create_oval(badge_x - 7, badge_y - 7, badge_x + 7, badge_y + 7, fill='#ff4d6d', outline='#ffffff',
                                     width=2, state='hidden')

    def render_news():
        language = translate.language
        installed = news_sections(bundled_notes(), language)
        fill_news(installed_text, installed or [('', [translate('As notas desta versão estão na página do lançamento no GitHub.')])])
        if update_state.get('url'):
            newer = news_sections(update_state.get('notes', ''), language,
                                  newer_than=version if numeric_version else None)
            fill_news(update_text, newer or [('', [translate('Veja as notas completas na página do lançamento no GitHub.')])])

    def refresh_notice():
        available = bool(update_state.get('url'))
        sidebar.itemconfigure(news_badge, state='normal' if available or news_state['unseen'] else 'hidden')
        if available:
            news_update.pack(fill='x', pady=9, before=news_installed)
            update_title.set('Nova versão disponível: {version}'.format(version=update_state['version']))
            banner_text.set('Nova versão disponível: {version}'.format(version=update_state['version']))
        else:
            news_update.pack_forget()
            if news_state['unseen']:
                banner_text.set('Launcher atualizado para {version}. Veja o que mudou.'.format(version=version))
        if available or news_state['unseen']:
            banner.pack(fill='x', pady=(0, 10), before=banner_anchor)
        else:
            banner.pack_forget()
        ui.schedule()

    def news_opened(name):
        if name == 'Novidades' and news_state['unseen']:
            news_state['unseen'] = False
            try:
                save_seen_version(home, version)
            except OSError:
                pass
            refresh_notice()
    page_hooks.append(news_opened)

    page = bodies['Arquivos e suporte']
    heading(page, 'TUDO EM UM LUGAR', 'Arquivos e suporte', 'Sua build, configuração e saves ficam na pasta local do aplicativo.')
    updates = card(page)
    label(updates, 'Atualizações do launcher', 12, GOLD, True)
    label(updates, variable=update_status, size=10)
    _, download_button = button_row(updates, ('Verificar atualizações', check_updates), ('Baixar atualização no GitHub', download_update))
    download_button.configure(state='disabled')
    switch(updates, 'Verificar ao abrir o launcher', auto_updates, update_preference, 10)
    label(updates, 'A verificação não impede jogar. A instalação é manual: feche o jogo e o launcher antes de executar o novo instalador.', 10, MUTED)

    def open_path(path):
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)
    europe = card(page)
    label(europe, 'VERSÃO EUROPEIA (BLES01939)', 12, GOLD, True)
    label(europe, 'Use a pasta do jogo ou a ISO europeia. O launcher descriptografa o EBOOT.BIN da sua cópia (baixa o RPCS3 oficial só para isso). A primeira preparação compila o jogo e pode demorar bastante. Os perfis americano e europeu ficam salvos separadamente.', 10, MUTED)
    button(europe, 'Preparar versão europeia', prepare_europe)
    button_row(europe, ('Usar perfil europeu', lambda: use_profile('eu100')), ('Usar perfil americano', lambda: use_profile('us140')))
    japan = card(page)
    label(japan, 'VERSÃO JAPONESA (BLJS10206 1.30) — EXPERIMENTAL', 12, GOLD, True)
    label(japan, 'Use a pasta do disco japonês e as três atualizações (1.10, 1.20 e 1.30), tudo dos seus próprios arquivos. A primeira preparação compila o jogo e pode demorar bastante. Os perfis ficam salvos separadamente. Suporte contribuído por DesertDoggy; a campanha completa ainda não foi validada.', 10, MUTED)
    button_row(japan, ('Preparar versão japonesa', prepare_japan), ('Usar perfil japonês', lambda: use_profile('jp130')))
    button_row(page, ('Abrir pasta de saves', open_saves), ('Como usar meu save', save_help), ('Backups de saves', manage_saves))
    space = card(page)
    label(space, 'Espaço em disco', 13, GOLD, True)
    label(space, 'Cada nova preparação e cada atualização do launcher criam uma build nova; as antigas ficam ocupando espaço. Liberar espaço apaga só o que nenhum perfil usa. Saves e troféus são preservados.', 10, MUTED)
    def free_space():
        def work():
            stale = backend.storage_report()
            events.put(('storage_report', [(str(path), size) for path, size in stale]))
        task(work)
    button(space, 'Liberar espaço', free_space)
    button_row(page, ('Abrir pasta local do aplicativo', lambda: open_path(home)), ('Abrir logs do jogo', lambda: open_path(home / 'logs')))
    capture_button = None
    if not official and profile_kind(home) == GRAPHICS:
        diagnostic = card(page)
        label(diagnostic, 'CAPTURAS EXPERIMENTAIS: CENÁRIO, SPRITES E SHADERS', 12, GOLD, True)
        switch(diagnostic, 'Habilitar captura na próxima abertura do jogo', capture_enabled)
        label(diagnostic, 'Objetivo da captura', 10, MUTED)
        choice(diagnostic, capture_goal, ('Cenário — girar câmera', 'Sprites — movimentar personagem', 'Shaders — preparar Vulkan',
                                          'Desenho real — comparar Vulkan'), 40)
        label(diagnostic, 'Desenho real: pressione F8 em uma cena parada; a coleta pode pausar por alguns segundos. Shaders: coleta automática, sem F8. Para sprites, pressione F8 ao mover o personagem. Escolha antes de abrir o jogo.', 10, MUTED)

        label(diagnostic, 'Com o jogo aberto, pressione F8 ou clique em Capturar frame. Até oito capturas por sessão. Pode haver uma pausa breve durante a gravação.', 10, MUTED)
        label(diagnostic, 'Em Shaders — preparar Vulkan, a coleta é automática durante o jogo, sem F8. Visite menus, Castle Hallway e uma batalha; feche o jogo para receber o ZIP em Downloads. Esse modo não captura imagens.', 10, MUTED)
        label(diagnostic, 'Nas cenas reconhecidas, o relatório inclui cena sem HUD, HUD isolada, recomposição e comparação de pixels. A imagem normal do jogo continua sendo a referência.', 10, MUTED)
        def request_capture():
            try:
                backend.request_frame_capture()
                capture_status.set('Captura solicitada. Aguarde a gravação…')
            except Exception as error:
                messagebox.showinfo('Captura de frame', str(error))
        capture_button = button(diagnostic, 'Capturar frame', request_capture, while_playing=True)
        label(diagnostic, variable=capture_status, color=GOLD)
        label(diagnostic, 'Ao fechar o jogo, um ZIP será salvo em Downloads. Os arquivos originais também ficam na pasta de capturas.', 10, MUTED)
        button(diagnostic, 'Abrir pasta de capturas', lambda: open_path(home / 'captures'), while_playing=True)
        def open_report_folder():
            report = backend.last_capture_report
            open_path(Path(report).parent if report else Path.home() / 'Downloads')
        button(diagnostic, 'Abrir pasta do relatório', open_report_folder, while_playing=True)
    if official:
        button(page, 'Relatar um problema', lambda: webbrowser.open('https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues/new?template=bug_report.yml'))
    button(page, 'Abrir projeto no GitHub', lambda: webbrowser.open('https://github.com/LUUKASR1/disgaea-d2-recomp-windows'))
    if not standalone: button(page, 'Página oficial do firmware PS3', lambda: webbrowser.open('https://www.playstation.com/pt-br/support/hardware/ps3/system-software/'))
    label(page, 'O compilador e o Git são portáteis e preparados pelo launcher, sem instalação manual.', 10, MUTED)
    def build_android_core():
        def work():
            library = backend.prepare_android_core()
            events.put(('android_ready', str(library)))
        task(work)
    label(page, 'Android: gera o núcleo do app (libd2core.so) a partir do jogo já preparado neste PC. Baixa o NDK na primeira vez (~750 MB).', 10, MUTED)
    button(page, 'Preparar núcleo Android', build_android_core)
    label(page, 'Não apague a pasta local para atualizar o launcher. O projeto está em melhoria contínua; ajuda é bem-vinda.', 10, MUTED)
    for variable in (resolution, mode, vsync):
        variable.trace_add('write', update_summary)
    update_summary()
    app.bind_all('<MouseWheel>', lambda event: canvases[active_page[0]].yview_scroll(-int(event.delta / 120), 'units'))

    def poll():
        nonlocal busy, ready, config
        while not events.empty():
            kind, message = events.get()
            if kind == 'update_result':
                update_state['busy'] = False
                update_state['url'] = message['url'] if message['available'] else None
                update_state['version'], update_state['notes'] = message['version'], message.get('notes', '')
                render_news()
                refresh_notice()
                update_status.set('Nova versão disponível: {version}'.format(version=message['version'])
                    if message['available'] else 'Seu launcher está atualizado.')
                download_button.configure(state='normal' if update_state['url'] and not busy else 'disabled')
            elif kind == 'update_error':
                update_state['busy'] = False
                update_status.set('Não foi possível verificar agora. Você pode jogar normalmente.')
            elif kind == 'done':
                busy = False
                progress.stop()
                for widget in buttons + entries:
                    widget.configure(state='readonly' if isinstance(widget, ttk.Combobox) else 'normal')
                download_button.configure(state='normal' if update_state['url'] else 'disabled')
                update_summary()
            elif kind == 'storage_report':
                from storage import human_size
                total = sum(size for _, size in message)
                if not message:
                    messagebox.showinfo('Liberar espaço', 'Nenhuma preparação antiga encontrada.')
                elif messagebox.askyesno('Liberar espaço', 'Apagar {count} preparação(ões) antiga(s) ({size})? Saves e troféus são preservados; a build em uso não é apagada.'.format(count=len(message), size=human_size(total))):
                    def work():
                        freed, backup, failures = backend.free_disk_space()
                        events.put(('storage_freed', (freed, str(backup) if backup else '', len(failures))))
                    # The report task's own 'done' event follows in this same poll; start after it.
                    app.after(250, lambda: task(work))
            elif kind == 'storage_freed':
                from storage import human_size
                freed, backup, failures = message
                text = 'Espaço liberado: {size}.'.format(size=human_size(freed))
                if failures:
                    text += ' ' + 'Algumas pastas estavam em uso e ficaram para depois ({count}).'.format(count=failures)
                status.set(text)
                messagebox.showinfo('Liberar espaço', text)
            elif kind == 'android_ready':
                status.set('Núcleo Android pronto: {path}'.format(path=message))
                open_path(Path(message).parent)
            elif kind == 'eu_ready':
                config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
                ready = True
                active = config.get('profile')
                build_status.set('VERSÃO EUROPEIA (BLES01939)' if active == 'eu100' else
                                 'PRÉVIA JAPONESA (BLJS10206 1.30)' if active == 'jp130' else 'BUILD LOCAL DISPONÍVEL')
                refresh_identity()
                status.set('Perfil europeu ativo. Clique em Jogar.' if active == 'eu100' else
                           'Perfil japonês ativo. Clique em Jogar.' if active == 'jp130' else
                           'Perfil americano ativo. Clique em Jogar.')
            elif kind == 'packages_ready':
                packages.clear()
                package_text.set('Pacotes importados. Não precisam ser selecionados novamente.')
            elif kind == 'iso_saved':   # the image chosen by hand is now the one 'Play' opens
                config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
                folder.set(config.get('game_root', '')); ready = True
                refresh_identity()
            elif kind == 'slides':
                load_slides()
            elif kind == 'prepared':
                config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
                folder.set(config.get('game_root', ''))
                refresh_identity()
                ready = True; firmware.set(''); packages.clear()
                package_text.set('Pacotes importados. Não precisam ser selecionados novamente.')
                firmware_text.set('Firmware disponível no auxiliar local.' if firmware_present(home / 'auxiliar-rpcs3') else 'Build pronta para jogar.')
                build_status.set('BUILD LOCAL DISPONÍVEL')
                status.set('Preparação concluída. Iniciando o jogo…')
            else:
                status.set(message)
                if kind == 'error':
                    messagebox.showerror('Disgaea D2', message)
        if capture_button is not None:
            session = backend.capture_session
            capture_button.configure(state='normal' if session and session.running and not session.closed and session.capture_goal != 'shaders' else 'disabled')
            capture_status.set(backend.frame_capture_status() if session else 'Captura desativada.' if not capture_enabled.get() else 'Abra o jogo para capturar.')
        app.after(200, poll)

    def close():
        if busy:
            messagebox.showinfo('Aguarde', 'Encerre o jogo ou aguarde a preparação antes de fechar o launcher.')
        else:
            app.destroy()
    app.protocol('WM_DELETE_WINDOW', close)
    def callback_failed(kind, error, trace):
        """The windowed executable has no stderr: without this an error in a click just disappears."""
        import traceback
        try:
            home.mkdir(parents=True, exist_ok=True)
            with (home / 'preparacao.log').open('a', encoding='utf-8') as log:
                log.write('falha_interface=' + ''.join(traceback.format_exception(kind, error, trace)))
        except OSError:
            pass
        status.set(str(error))
    app.report_callback_exception = callback_failed
    bindings = widget_bindings(app, translate, excluded=(language_combo,))
    localized_variables = (firmware_text, package_text, mode, refresh_rate, upscaler,
                           capture_goal, capture_status, status, build_status, summary, update_status,
                           banner_text, update_title, installed_title)
    def apply_language():
        for binding in bindings:
            binding()
        render_news()
        hero_show(hero_state['index'])
        for variable in localized_variables:
            variable.refresh()
        app.title(translate(title_source))
        ui.schedule()

    def change_language(language):
        if busy:
            language_choice.set(LANGUAGES[translate.language]); return
        try:
            save_language(home, language)
        except (OSError, ValueError) as error:
            language_choice.set(LANGUAGES[translate.language])
            messagebox.showerror('Configurações', str(error)); return
        translate.language = language
        if companion:
            companion[0].set_language(language)
        language_choice.set(LANGUAGES[language])
        apply_language()
    language_combo.bind('<<ComboboxSelected>>', lambda event: change_language(
        next(code for code, name in LANGUAGES.items() if name == language_choice.get())))
    if preview:
        app._launcher_i18n = (translate, change_language)
        app._launcher_theme = (ui, choose_theme)
        app._launcher_get_settings = get_settings
        app._launcher_buttons = buttons
    refresh_identity()
    apply_language()
    refresh_notice()
    sync_theme()
    show('Início')
    poll()
    companion = []
    if not preview:
        try:   # cheats window (F1) and trophy pop-up over the running game; the launcher works the same without it
            from companion_gui import CompanionUI
            companion.append(CompanionUI(app, home, translate.language, config))
            companion[0].start()
        except Exception:
            companion.clear()
    if official and not preview:
        app.after(600, offer_folder_saves)
        def bring_slides():
            try:
                from home_slides import fetch_slides
                if fetch_slides(home, version=version):
                    events.put(('slides', ''))
            except Exception:
                pass   # offline: the pictures already on disk stay
        threading.Thread(target=bring_slides, daemon=True).start()
    if official and not preview and auto_updates.get():
        app.after(1200, check_updates)
    if preview:
        return app, show
    app.mainloop()
