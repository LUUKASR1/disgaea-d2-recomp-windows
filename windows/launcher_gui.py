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

from display_settings import DEFAULTS, RESOLUTIONS, RENDER_RESOLUTIONS, REFRESH_RATES, load_settings, save_settings
from launcher_i18n import LANGUAGES, Localizer, Dialogs, load_language, save_language, text_variable_class, widget_bindings
from controls_guide import build_controls_guide
from profile_home import GRAPHICS, is_standalone, profile_kind
from glass_ui import (FONT, ButtonRow, GlassButton, GlassRadio, GlassScale, GlassSwitch, GlassUI, NavButton, PlayButton, ScrollThumb, StatusBar, Surface,
                      dark_title_bar, load_theme, save_theme)
from glass_sprites import MARGIN

# Names of the theme's colours (glass_ui.THEMES), not colour values: widgets follow the light/dark choice.
BG, PANEL, CARD = 'BG', 'PANEL', 'CARD'
TEXT, MUTED, RED, GOLD, EDGE = 'TEXT', 'MUTED', 'RED', 'GOLD', 'EDGE'
SIDEBAR = 232


def wire_buttons(canvas):
    """Hover/press/click handling for the buttons drawn on one canvas; returns the list to append them to."""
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
    backend.progress = lambda done, total=0, unit='': events.put(('progress', (done, total, unit)))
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
    MODE_LABELS = {'borderless': 'Tela cheia (resolução do Windows)', 'windowed': 'Janela'}
    mode = TextVariable(choice=True, value=MODE_LABELS[settings['mode']])
    HD_LABELS = {'off': 'Desligadas (originais do jogo)', 'letters': 'Só as letras', 'all': 'Letras, menus e cenários'}
    hd_textures = TextVariable(choice=True, value=HD_LABELS[settings['hd_textures']])
    vsync = tk.BooleanVar(value=settings['vsync'])
    intro_movie = tk.BooleanVar(value=settings['intro_movie'])
    LANGUAGE_LABELS = {'original': 'Original (inglês)', 'pt-BR': 'Português do Brasil (prévia)'}
    game_language = TextVariable(choice=True, value=LANGUAGE_LABELS[settings['game_language']])
    refresh_rate = TextVariable(choice=True, value='Nativo' if settings['refresh_rate']=='native' else settings['refresh_rate']+' Hz')
    fps_unlimited = tk.BooleanVar(value=settings['fps_unlimited'])
    vrr = tk.BooleanVar(value=settings['vrr'])
    PRESET_LABELS = {'auto': 'Automático — acompanha a sua tela (recomendado)', 'custom': 'Personalizado', 'native': 'Nativo — sem upscaling', 'ssaa2': 'Nítido — supersampling 2x',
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
    status = TextVariable(value=initial_error or ('Sua build está pronta. Clique em Jogar.' if ready else 'Clique em Instalar jogo e selecione os arquivos da sua cópia.'))
    build_status = TextVariable(value='Pronto para jogar' if ready else 'Faltam os dados')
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

    def heading(parent, title, subtitle=''):
        """The page's title over a gold line, like the Android app's pages."""
        label(parent, title, 18, bold=True).pack_configure(pady=(0, 5))
        line = tk.Frame(parent, width=420, height=2)
        ui.track(line, bg=BG)
        line._card = 'rule'
        line.pack(anchor='w', pady=(0, 10))
        if subtitle:
            label(parent, subtitle, 10, MUTED)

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

    def fade(column, width):
        """The Android app's soft shadow over the left side of the artwork: (red, green, blue, share of 256)."""
        stops = (0xD9, 0x55, 0, 0, 0x18)
        place = column / max(1, width - 1) * (len(stops) - 1)
        index = min(int(place), len(stops) - 2)
        return 10, 12, 18, round(stops[index] + (stops[index + 1] - stops[index]) * (place - index))

    def home_picture(path, title, width, height):
        """The home page's picture, scaled smoothly to cover the whole page."""
        from art_scale import cover_box, resize
        source = tk.PhotoImage(master=app, file=str(path))
        size = source.width(), source.height()
        data = source.tk.call(source, 'data', '-format', 'ppm')
        pixels = memoryview(data if isinstance(data, bytes) else data.encode('latin-1'))[-3 * size[0] * size[1]:]
        # The title art has its characters on the right and an empty left side.
        if title:
            box = cover_box(*size, width, height, 0.30, 0.72)
        else:   # the launcher's own pictures have a frame drawn on their edge
            trim = 6
            x, y, w, h = cover_box(size[0] - 2 * trim, size[1] - 2 * trim, width, height)
            box = x + trim, y + trim, w, h
        scaled = resize(pixels, *size, width, height, box, lambda column: fade(column, width))
        return tk.PhotoImage(master=app, data=b'P6 %d %d 255\n' % (width, height) + scaled)

    def player_logo():
        """The game's own logo (PS3_GAME/ICON0.PNG of the player's copy), or None. Never shipped."""
        try:
            import base64
            from art_scale import shrink_png
            from player_art import find_game_icon
            path = find_game_icon(home, config.get('game_root'), config.get('iso_path'))
            if not path:
                return None
            data = path.read_bytes()
            load = lambda width: tk.PhotoImage(master=app, data=base64.b64encode(shrink_png(data, width)))
            return load(150)
        except Exception:
            return None

    sidebar_logo = tk.PhotoImage(file=str(assets / 'logo-sidebar.png'))
    app._sidebar_logo = sidebar_logo

    # Sidebar, as in the Android app: logo, state, the big button and the pages; below them the light/dark choice and the language.
    sidebar = tk.Canvas(app, width=SIDEBAR, highlightthickness=0, bd=0)
    ui.track(sidebar, bg=BG)
    sidebar.pack(side='left', fill='y')
    sidebar_back = sidebar.create_image(0, 0, anchor='nw')
    sidebar_logo_item = sidebar.create_image(115, 54, image=sidebar_logo)
    side_status = sidebar.create_text(18, 118, anchor='w', font=(FONT, 10, 'bold'))
    side_buttons = wire_buttons(sidebar)
    language_choice = tk.StringVar(value=LANGUAGES[translate.language])
    language_combo = ttk.Combobox(sidebar, textvariable=language_choice, font=(FONT, 10),
        values=tuple(LANGUAGES.values()), state='readonly', style='D2.TCombobox', width=20)
    language_window = sidebar.create_window(16, 540, window=language_combo, anchor='nw', width=198); entries.append(language_combo)
    language_text = sidebar.create_text(18, 520, text='Idioma / Language', anchor='nw', font=(FONT, 9))
    theme_track = sidebar.create_image(15, 470, anchor='nw')
    footer_text = sidebar.create_text(115, 600, anchor='n', justify='center', font=(FONT, 9),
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
    # (page, its name in the menu): the Android app's names and order
    for name, title in (('Início', 'Início'), ('Troféus', 'Troféus'), ('Vídeo', 'Configurações'), ('Controles', 'Controles'), ('Saves', 'Saves'),
                        ('Preparação', 'Dados do jogo'), ('Novidades', 'Novidades'), ('Arquivos e suporte', 'Arquivos e suporte')):
        page = tk.Frame(content)
        pages[name] = page
        canvas = tk.Canvas(page, highlightthickness=0, bd=0)
        ui.track(canvas, bg=BG)
        canvas.pack(fill='both', expand=True)
        body = tk.Frame(canvas) if name == 'Início' else tk.Frame(canvas, padx=24, pady=20)   # the artwork reaches the edges
        ui.track(body, bg=BG)
        item = canvas.create_window((0, 0), window=body, anchor='nw')
        ScrollThumb(ui, canvas)
        canvas.bind('<Configure>', lambda event: ui.schedule(30))
        body.bind('<Configure>', lambda event: ui.schedule(30))
        bodies[name], canvases[name] = body, canvas
        surfaces[name] = Surface(ui, canvas, body, item, SIDEBAR, full=name == 'Início')
        nav = NavButton(ui, sidebar, 15, 182 + 33 * len(nav_buttons), title, lambda n=name: show(n))
        side_buttons.append(nav)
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

    theme_buttons = {theme: NavButton(ui, sidebar, x, 474, text, lambda t=theme: choose_theme(t), icon, ('segment', None, None), 9)
                     for theme, x, icon, text in (('light', 18, 'sun', 'Claro'), ('dark', 115, 'moon', 'Escuro'))}
    side_buttons.extend(theme_buttons.values())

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
        sidebar.coords(footer_text, 115, bottom - 44)
        sidebar.coords(language_window, 16, bottom - 90)
        sidebar.coords(language_text, 18, bottom - 110)
        sidebar.coords(theme_track, 15, bottom - 156)
        for widget in theme_buttons.values():
            widget.move(bottom - 153)
        if sidebar_state.get('key') != (ui.theme, height):
            sidebar_state['key'] = (ui.theme, height)
            picture = sidebar_state['picture'] = ui.sidebar(SIDEBAR, height, 100)
            sidebar.itemconfigure(sidebar_back, image=picture)

    sidebar.bind('<Configure>', paint_sidebar, add='+')

    def get_settings():
        return {'graphics_api': graphics_api.get(), 'resolution': resolution.get(), 'mode': 'windowed' if mode.get() == 'Janela' else 'borderless', 'vsync': vsync.get(), 'refresh_rate': 'native' if refresh_rate.get()=='Nativo' else refresh_rate.get().split()[0], 'fps_unlimited': fps_unlimited.get(), 'vrr': vrr.get(), 'render_resolution': render_resolution.get(),
                'upscaler': 'fsr1' if upscaler.get().startswith('FSR 1') else 'native',
                'fsr_sharpness': sharpness.get(), 'frame_generation': False,
                'hud_after_upscale': hud_after_upscale.get(), 'frame_log': frame_log.get(), 'intro_movie': intro_movie.get(),
                'hd_textures': next(key for key, text in HD_LABELS.items() if text == hd_textures.get()),
                'game_language': next(key for key, text in LANGUAGE_LABELS.items() if text == game_language.get()),
                'quality_preset': next(key for key, text in PRESET_LABELS.items() if text == quality_preset.get())}

    def update_summary(*unused):
        display = resolution.get().replace('x', ' × ') if mode.get() == 'Janela' else 'Resolução do Windows'
        summary.set(display + '  •  ' + mode.get() + '  •  VSync ' + ('ligado' if vsync.get() else 'desligado'))
        resolution_combo.configure(state='disabled' if busy or mode.get() != 'Janela' else 'readonly')

    def persist():
        save_settings(home, get_settings())
        status.set('Configurações salvas. Serão aplicadas na próxima abertura do jogo.')

    waiting = True   # False while the game is open: the task goes on, but there is nothing to wait for
    def task(operation):
        nonlocal busy, waiting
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
        waiting = True
        progress.start()
        refresh_state()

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
    # Home, as in the Android app: the artwork covers the page; over it the edition, the news and the trophies.
    hero = tk.Canvas(page, width=640, height=430, highlightthickness=0, bd=0)
    ui.track(hero, bg=BG)
    hero.pack(fill='both', expand=True)
    banner_anchor = hero
    hero_image = hero.create_image(0, 0, anchor='nw')

    class HomeCard:
        """An obsidian card on the artwork, behind the items it holds."""
        def __init__(self):
            self.item, self.look = hero.create_image(0, 0, anchor='nw'), None

        def place(self, x, y, w, h):
            if self.look != (ui.theme, w, h):
                self.look, self.picture = (ui.theme, w, h), ui.card_picture(w, h)
                hero.itemconfigure(self.item, image=self.picture)
            hero.coords(self.item, x - MARGIN, y - MARGIN)
            hero.itemconfigure(self.item, state='normal')

        def hide(self):
            hero.itemconfigure(self.item, state='hidden')

    def badge_label():
        if config.get('profile') in ('eu100', 'jp130'):
            return 'EU  •  BLES01939' if config['profile'] == 'eu100' else 'JP  •  BLJS10206'
        return 'US  •  BLUS31313' if config.get('game_root') or config.get('iso_path') or ready else 'DX12  •  WINDOWS'
    badge_card, news_card, strip_card = HomeCard(), HomeCard(), HomeCard()
    badge_text = hero.create_text(0, 0, anchor='e', font=(FONT, 9, 'bold'), text=badge_label())
    NEWS_WIDTH = 372
    news_title = hero.create_text(0, 0, anchor='nw', width=NEWS_WIDTH - 32, font=(FONT, 13, 'bold'), state='hidden')
    news_more = hero.create_text(0, 0, anchor='sw', font=(FONT, 9, 'bold'), state='hidden')
    news_rail = hero.create_line(0, 0, 0, 0, width=4, capstyle='round', state='hidden')
    news_items, news_state_home = [], {'first': 0, 'last': 0, 'title': ''}   # items: (gold mark, subject, details)
    # Trophy strip: icons from the player's own TROPHY.TRP; hidden while there is none. A click opens the list.
    strip_icons = []
    strip_text = hero.create_text(0, 0, anchor='w', font=(FONT, 10, 'bold'), state='hidden')
    def refresh_home_trophies():
        for item, _ in strip_icons:
            hero.delete(item)
        strip_icons.clear()
        try:
            from companion import png_data
            from trophies import earned_trophies, load_info, percent
            info = load_info(home, config, translate.language)
            earned = earned_trophies(config)
            total = info.count() if info else 0
            if total:
                hero.itemconfigure(strip_text, text=f'{len(earned)}/{total}  •  {percent(info, earned)}%')
                first = sorted(earned, key=lambda i: -earned[i])
                for trophy in (first + [i for i in range(total) if i not in earned])[:5]:
                    data = info.get(trophy).icon if info.get(trophy) else None
                    if not data:
                        continue
                    picture = tk.PhotoImage(master=app, data=png_data(data))
                    step = max(1, round(picture.width() / 34))
                    picture = picture.subsample(step, step) if step > 1 else picture
                    if trophy not in earned:
                        picture.configure(palette=24)
                    strip_icons.append((hero.create_image(0, 0, image=picture, anchor='w', tags='trophies'), picture))
        except Exception:
            pass
        place_home()
    for item in (strip_card.item, strip_text):
        hero.itemconfigure(item, tags='trophies')
    hero.tag_bind('trophies', '<Button-1>', lambda event: show('Troféus'))
    hero.tag_bind('trophies', '<Enter>', lambda event: hero.configure(cursor='hand2'))
    hero.tag_bind('trophies', '<Leave>', lambda event: hero.configure(cursor=''))

    home_art = {'path': None, 'title': False, 'pending': None, 'size': None}

    def place_home():
        """Put every item in its place for the size of the page."""
        w, h, edge = hero.winfo_width(), hero.winfo_height(), 18
        if w < 100 or h < 100:
            return   # not laid out yet
        for item, color in ((badge_text, TEXT), (news_title, 'NOTICE'), (news_more, GOLD), (strip_text, 'NOTICE')):
            hero.itemconfigure(item, fill=ui.color(color))
        hero.coords(badge_text, w - edge - 16, edge + 15)
        left, _, right, _ = hero.bbox(badge_text)
        badge_card.place(left - 16, edge, right - left + 32, 30)
        bottom = h - edge
        if strip_icons:
            top, x = bottom - 52, edge + 12
            for item, _ in strip_icons:
                hero.coords(item, x, top + 26)
                x += 40
            hero.coords(strip_text, x + 6, top + 26)
            hero.itemconfigure(strip_text, state='normal')
            strip_card.place(edge, top, hero.bbox(strip_text)[2] + 16 - edge, 52)
            bottom = top - 12
        else:
            strip_card.hide(); hero.itemconfigure(strip_text, state='hidden')
        place_news(edge, edge, bottom)

    def place_news(left, top, bottom):
        """The news of this version, whole items only: the wheel moves through those that do not fit."""
        for item in [news_title, news_more, news_rail] + [part for entry in news_items for part in entry]:
            hero.itemconfigure(item, state='hidden')
        if not news_items:
            news_card.hide()
            return
        x, y = left + 16, top + 14
        hero.coords(news_title, x, y)
        hero.itemconfigure(news_title, state='normal')
        y = hero.bbox(news_title)[3] + 10
        heights = []
        for mark, subject, details in news_items:
            height = 0
            for part in (subject, details):
                if hero.itemcget(part, 'text'):
                    hero.itemconfigure(part, state='normal')   # Tk does not measure hidden text
                    box = hero.bbox(part)
                    height += box[3] - box[1]
                    hero.itemconfigure(part, state='hidden')
            heights.append(height + 10)
        room = bottom - 34 - y
        total, first = len(news_items), 0
        if sum(heights) > room:   # the last position is the one that still fills the card
            used, last_first = 0, total
            while last_first and used + heights[last_first - 1] <= room:
                last_first -= 1
                used += heights[last_first]
            first = news_state_home['first'] = min(news_state_home['first'], min(last_first, total - 1))
        start, index = y, first
        while index < total and (index == first or y + heights[index] <= bottom - 34):
            mark, subject, details = news_items[index]
            hero.coords(mark, x, y)
            hero.itemconfigure(mark, state='normal', fill=ui.color(GOLD))
            down = y
            for part, color in ((subject, 'NOTICE'), (details, TEXT)):
                if hero.itemcget(part, 'text'):
                    hero.coords(part, x + 16, down)
                    hero.itemconfigure(part, state='normal', fill=ui.color(color))
                    down = hero.bbox(part)[3]
            y += heights[index]
            index += 1
        news_state_home['last'] = index
        end = min(bottom, y + 30)
        hero.coords(news_more, x, end - 10)
        hero.itemconfigure(news_more, state='normal', text=translate('Ver tudo em Novidades') + ('' if index - first == total else '  •  %d–%d / %d  ▲▼' % (first + 1, index, total)))
        if index - first < total:
            rail = end - 34 - start
            hero.coords(news_rail, left + NEWS_WIDTH - 10, start + rail * first / total + 2, left + NEWS_WIDTH - 10, start + rail * index / total - 2)
            hero.itemconfigure(news_rail, state='normal', fill=ui.color(GOLD))
        news_card.place(left, top, NEWS_WIDTH, end - top)

    def scroll_news(step):
        first = news_state_home['first'] + step
        if 0 <= first and not (step > 0 and news_state_home['last'] >= len(news_items)):
            news_state_home['first'] = first
            place_home()

    def render_home_news():
        """What changed in this launcher, from its own release note, in the language in use."""
        from update_checker import news_items as read_news
        for entry in news_items:
            hero.delete(*entry)
        news_items.clear()
        news_state_home['first'] = 0
        news = read_news(bundled_notes(), translate.language)
        if news:
            hero.itemconfigure(news_title, text=news[0])
            for subject, details in news[1]:
                texts = [hero.create_text(0, 0, anchor='nw', width=NEWS_WIDTH - 58, font=font, text=text, state='hidden')
                         for font, text in (((FONT, 10, 'bold'), subject), ((FONT, 9), details))]
                news_items.append((hero.create_text(0, 0, anchor='nw', font=(FONT, 9), text='◆', state='hidden'), *texts))
        place_home()
    hero.tag_bind(news_more, '<Button-1>', lambda event: show('Novidades'))
    hero.tag_bind(news_more, '<Enter>', lambda event: hero.configure(cursor='hand2'))
    hero.tag_bind(news_more, '<Leave>', lambda event: hero.configure(cursor=''))

    def paint_home():
        """The one picture of the page, at its size."""
        home_art['pending'] = None
        w, h = hero.winfo_width(), hero.winfo_height()
        if not home_art['path'] or w < 100 or h < 100 or home_art['size'] == (w, h):
            return
        try:
            picture = home_picture(home_art['path'], home_art['title'], w, h)
        except (tk.TclError, ValueError, OSError):   # unreadable title art: the launcher's own
            if not home_art['title']:
                return
            home_art.update(path=assets / 'hero-1.png', title=False)
            return paint_home()
        home_art.update(size=(w, h), picture=picture)
        hero.itemconfigure(hero_image, image=picture)

    def home_resized(event=None):
        place_home()
        if home_art['pending'] is not None:
            app.after_cancel(home_art['pending'])
        home_art['pending'] = app.after(60, paint_home)
    hero.bind('<Configure>', home_resized)
    ui.listeners.append(place_home)
    app.bind('<Destroy>', lambda event: event.widget is app and home_art['pending'] is not None and app.after_cancel(home_art['pending']), add='+')

    play_button = PlayButton(ui, sidebar, 15, 132, 'JOGAR', play)
    side_buttons.append(play_button)
    buttons.insert(0, play_button)

    def sync_state(*_):
        """The line and the button above the menu, with the Android app's words and colours."""
        color = 'NOTICE' if busy else 'GOOD' if ready else 'BAD'
        sidebar.itemconfigure(side_status, text='●  ' + tk.StringVar.get(build_status), fill=ui.color(color))
        play_button.kind('ready' if ready else 'install')
    def refresh_state():
        build_status.set('Preparando…' if busy else 'Pronto para jogar' if ready else 'Faltam os dados')
        play_button.configure(text=translate('JOGAR' if ready else 'INSTALAR JOGO'))
    build_status.trace_add('write', sync_state)
    ui.listeners.append(sync_state)

    def load_art():
        """The title art of the player's own copy; the launcher's picture while there is none."""
        from player_art import find_title_art, png_size
        title = None if preview else find_title_art(home, config.get('game_root'), config.get('iso_path'))
        size = title and png_size(title)
        if not size or size[0] < 640 or size[1] < 360:
            title = None
        path = title or assets / 'hero-1.png'
        if path != home_art['path']:
            home_art.update(path=path, title=bool(title), size=None)
            paint_home()

    def refresh_identity():
        """After the game or image changes: edition badge, the game's logo and its title art."""
        hero.itemconfigure(badge_text, text=badge_label())
        logo = None if preview else player_logo()
        if logo:
            app._player_logo = logo
            sidebar.itemconfigure(sidebar_logo_item, image=logo)
        refresh_state()
        refresh_home_trophies()
        load_art()

    page = bodies['Saves']
    heading(page, 'Saves', 'Os saves ficam no seu PC e não são apagados ao atualizar o launcher.')
    saves = card(page)
    button_row(saves, ('Meus saves', open_saves), ('Backups de saves', manage_saves), ('Como usar meu save', save_help))
    label(saves, 'Backups de saves guarda cópias e volta para uma delas quando você quiser. O launcher também faz uma cópia antes de abrir o jogo.', 10, MUTED)

    build_controls_guide(bodies['Controles'], label, card)

    page = bodies['Vídeo']
    heading(page, 'Configurações', 'Escolha como o jogo aparece na tela. Aplique antes de jogar.')
    label(card(page), variable=summary, size=11).pack_configure(pady=0)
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
    choice(video, mode, tuple(MODE_LABELS.values()))
    label(video, 'Resolução de exibição em janela', bold=True)
    resolution_combo = choice(video, resolution, RESOLUTIONS)
    label(video, 'Em tela cheia, o jogo abre no tamanho da área de trabalho do Windows; F11 ou Alt+Enter troca durante o jogo. Janelas maiores que a área disponível são ajustadas para caber.', 10, MUTED)
    switch(video, 'VSync — reduzir cortes na imagem', vsync)
    label(video, 'Padrão: VSync desligado, como na build que você já utiliza. Ligar pode alterar o ritmo dos quadros.', 10, MUTED)
    switch(video, 'Tocar o vídeo de abertura', intro_movie)
    label(video, 'Desligado por padrão, porque em alguns computadores o vídeo não aparece direito. Usa o decodificador de vídeo do próprio Windows. START pula o vídeo. Nas edições N do Windows sem o Media Feature Pack, ele é pulado sozinho.', 10, MUTED)
    label(video, 'Taxa de atualização do monitor', bold=True)
    choice(video, refresh_rate, ('Nativo', *(rate+' Hz' for rate in REFRESH_RATES if rate!='native')))
    switch(video, 'Permitir VRR / G-SYNC / FreeSync quando suportado', vrr)
    label(video, 'Nativo mantém os Hz atuais do Windows. Uma taxa indisponível mantém o modo atual. A troca pode piscar e é restaurada ao fechar normalmente. A lógica permanece no ritmo original de 60 Hz; o modo sem limite foi suspenso após acelerar o jogo. VRR requer VSync desligado.', 10, MUTED)
    graphics = card(page)
    label(graphics, 'Qualidade gráfica', bold=True)
    choice(graphics, quality_preset, tuple(PRESET_LABELS.values()))
    label(graphics, 'Automático escolhe a resolução interna e amplia com o FSR 1 até o tamanho da tela: mais nítido que esticar a imagem e leve para a placa de vídeo. Nítido desenha em 2x a resolução e reduz (bordas mais lisas, mais pesado). As opções FSR 1 seguintes desenham menos pixels, para PCs fracos. Personalizado usa as opções abaixo.', 10, MUTED)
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
    textures = card(page)
    label(textures, 'Texturas em HD (opcional)', bold=True)
    choice(textures, hd_textures, tuple(HD_LABELS.values()))
    label(textures, 'São feitas neste PC, a partir da sua cópia do jogo. As letras ficam prontas antes de o jogo abrir. Com menus e cenários, o jogo guarda as texturas que aparecem enquanto você joga; ao fechar, o launcher amplia cada uma com o Real-ESRGAN (baixado uma vez, 43 MB) e elas aparecem na próxima abertura. Os personagens continuam com a arte original. Usa mais memória de vídeo; se notar engasgos, escolha Só as letras.', 10, MUTED)
    def clear_textures():
        import hd_textures as pack
        from storage import human_size
        used = pack.size(home)
        if not used:
            messagebox.showinfo('Texturas em HD', 'Nenhuma textura em HD guardada.'); return
        if messagebox.askyesno('Texturas em HD', 'Apagar as texturas em HD guardadas ({size})? Elas são feitas de novo se a opção continuar ligada.'.format(size=human_size(used))):
            pack.clear(home)
    button_row(textures, ('Apagar texturas em HD', clear_textures))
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
    heading(page, 'Troféus', 'O que você já conquistou e o que falta. A lista acompanha o jogo enquanto você joga.')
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
        syncing[0] = True
        try:   # the presets work these out for the screen when the game opens
            render_resolution.set('native'); upscaler.set('Desligado')
        finally:
            syncing[0] = False
    def manual_change(*unused):
        # Touching the render size or upscaler by hand means the user is no longer on a preset.
        # A change of language writes the same values again: not a choice.
        if (not syncing[0] and quality_preset.get() != PRESET_LABELS['custom'] and
                (render_resolution.get() != 'native' or upscaler.get() != 'Desligado')):
            quality_preset.set(PRESET_LABELS['custom'])
    quality_preset.trace_add('write', apply_preset)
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
        resolution.set(DEFAULTS['resolution']); mode.set(MODE_LABELS[DEFAULTS['mode']]); hd_textures.set(HD_LABELS[DEFAULTS['hd_textures']]); vsync.set(DEFAULTS['vsync']); intro_movie.set(DEFAULTS['intro_movie']); game_language.set(LANGUAGE_LABELS[DEFAULTS['game_language']]); refresh_rate.set('Nativo'); fps_unlimited.set(DEFAULTS['fps_unlimited']); vrr.set(DEFAULTS['vrr'])
        render_resolution.set('native'); upscaler.set('Desligado'); sharpness.set(DEFAULTS['fsr_sharpness'])
        hud_after_upscale.set(False); frame_log.set(False); quality_preset.set(PRESET_LABELS[DEFAULTS['quality_preset']])
        save_video()
    button(page, 'Restaurar padrão', reset)

    page = bodies['Preparação']
    heading(page, 'Dados do jogo')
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
    heading(page, 'Novidades', 'O que chegou nesta versão do launcher e, quando houver, o que vem na próxima.')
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
    badge_x, badge_y = nav_news._x + nav_news._bw - 18, nav_news._y + 13
    news_badge = sidebar.create_oval(badge_x - 5, badge_y - 5, badge_x + 5, badge_y + 5, fill='#f2c864', outline='#0a0b0e',
                                     width=1, state='hidden')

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
            banner.pack(fill='x', padx=MARGIN, pady=MARGIN, before=banner_anchor)   # room for its shadow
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
    heading(page, 'Arquivos e suporte', 'Sua build, configuração e saves ficam na pasta local do aplicativo.')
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
    def wheel(event):
        if active_page[0] == 'Início':
            scroll_news(-1 if event.delta > 0 else 1)
        else:
            canvases[active_page[0]].yview_scroll(-int(event.delta / 120), 'units')
    app.bind_all('<MouseWheel>', wheel)

    def poll():
        nonlocal busy, ready, config, waiting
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
                refresh_state(); refresh_home_trophies()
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
            elif kind == 'progress':
                done, total, unit = message
                waiting = done is not None
                if busy and waiting:
                    progress.show(done, total, unit)
                elif busy:   # the game is open: nothing to wait for
                    progress.stop()
            elif kind == 'prepared':
                config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
                folder.set(config.get('game_root', ''))
                ready = True; refresh_identity(); firmware.set(''); packages.clear()
                package_text.set('Pacotes importados. Não precisam ser selecionados novamente.')
                firmware_text.set('Firmware disponível no auxiliar local.' if firmware_present(home / 'auxiliar-rpcs3') else 'Build pronta para jogar.')
                status.set('Preparação concluída. Iniciando o jogo…')
            else:
                status.set(message)
                if busy and waiting and kind == 'status':   # a new step: its size is not known yet
                    progress.show(0, 0)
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
    localized_variables = (firmware_text, package_text, mode, hd_textures, quality_preset, refresh_rate, upscaler,
                           capture_goal, capture_status, status, build_status, summary, update_status,
                           banner_text, update_title, installed_title)
    def apply_language():
        for binding in bindings:
            binding()
        render_news()
        refresh_state()
        render_home_news()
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
        app._launcher_home = (hero, refresh_home_trophies)
        app._launcher_news = (scroll_news, news_state_home, news_items)
        app._launcher_progress = (progress, events, status)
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
    if official and not preview and auto_updates.get():
        app.after(1200, check_updates)
    if preview:
        return app, show
    app.mainloop()
