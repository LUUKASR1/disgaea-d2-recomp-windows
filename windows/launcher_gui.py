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
import tkinter.font as tkfont
from tkinter import ttk, filedialog as raw_filedialog, messagebox as raw_messagebox
import shutil
import webbrowser

from display_settings import DEFAULTS, RESOLUTIONS, RENDER_RESOLUTIONS, REFRESH_RATES, QUALITY_PRESETS, preset_render, load_settings, save_settings
from launcher_i18n import LANGUAGES, Localizer, Dialogs, load_language, save_language, text_variable_class, widget_bindings
from controls_guide import build_controls_guide

BG, PANEL, CARD = '#f4f7fd', '#e4eafa', '#ffffff'
TEXT, MUTED, RED, GOLD = '#1d2547', '#667396', '#e0314f', '#c26a00'
EDGE = '#cdd7ee'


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
    standalone = home.name in ('DisgaeaD2Recomp-Standalone', 'DisgaeaD2Recomp-Graphics-Preview')
    clean = standalone or home.name == 'DisgaeaD2Recomp-ISO-Clean'
    title_source = 'Disgaea D2 • ' + ('Windows • Stable • ' + version if official else ('Standalone • ' if standalone else 'Teste ISO limpo • ' if clean else 'Windows Launcher • ') + version)
    if Path(home).parent.name == 'dados-teste':   # test channel: a separate profile next to the executable
        title_source += ' • TESTE'
    app.title(translate(title_source))
    app.geometry('1040x680')
    app.minsize(920, 640)
    app.configure(bg=BG)
    assets = (Path(sys._MEIPASS) / 'windows/assets' if getattr(sys, 'frozen', False)
              else Path(__file__).resolve().parent / 'assets')
    logo_image = tk.PhotoImage(file=str(assets / 'logo-winport.png'))
    icon_image = tk.PhotoImage(file=str(assets / 'launcher-icon.png'))
    sidebar_image = icon_image.subsample(2, 2)
    app._branding_images = (logo_image, icon_image, sidebar_image)
    app.iconphoto(True, icon_image)
    if os.name == 'nt':
        app.iconbitmap(default=str(assets / 'launcher.ico'))
    style = ttk.Style(app)
    style.theme_use('clam')
    style.configure('D2.TCombobox', fieldbackground=CARD, background=CARD, foreground=TEXT,
                    arrowcolor=GOLD, padding=8)
    style.map('D2.TCombobox', fieldbackground=[('readonly', CARD)], foreground=[('readonly', TEXT)])
    style.configure('D2.Vertical.TScrollbar', background=CARD, troughcolor=BG, arrowcolor=GOLD, bordercolor=BG, lightcolor=CARD, darkcolor=PANEL)
    style.configure('D2.Horizontal.TProgressbar', background=RED, troughcolor=CARD, bordercolor=CARD)
    app.option_add('*TCombobox*Listbox.background', CARD)
    app.option_add('*TCombobox*Listbox.foreground', TEXT)
    events, buttons, entries = queue.Queue(), [], []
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


    def label(parent, text='', size=11, color=TEXT, bold=False, variable=None, wrap=640):
        widget = tk.Label(parent, text=text, textvariable=variable, bg=parent['bg'], fg=color,
                          font=('Segoe UI', size, 'bold' if bold else 'normal'), anchor='w', justify='left', wraplength=wrap)
        widget.pack(anchor='w', pady=(0, 8))
        return widget

    def button(parent, text, command, primary=False, while_playing=False):
        widget = tk.Button(parent, text=text, command=command, bg=RED if primary else CARD,
                           fg='#ffffff' if primary else TEXT, activebackground='#ec4a66' if primary else '#e6ecfb',
                           activeforeground='#ffffff' if primary else TEXT, highlightthickness=1,
                           highlightbackground=RED if primary else EDGE, disabledforeground='#a0a8bf', bd=0, relief='flat', cursor='hand2',
                           font=('Segoe UI', 12, 'bold' if primary else 'normal'), padx=20, pady=9)
        widget.pack(anchor='w', pady=4)
        if not while_playing: buttons.append(widget)
        return widget

    def card(parent):
        widget = tk.Frame(parent, bg=CARD, padx=20, pady=14, highlightthickness=1, highlightbackground=EDGE)
        widget.pack(fill='x', pady=9)
        return widget

    art = {}
    for name in ('play', 'iso', 'gear', 'small', 'nav', 'navs'):
        for state in 'nhpd':
            art[name + state] = tk.PhotoImage(file=str(assets / ('btn-%s-%s.png' % (name, state))))
    hero_images = [tk.PhotoImage(file=str(assets / ('hero-%d.png' % number))) for number in range(1, 6)]
    # The player's own title picture (PS3_GAME/PIC1.PNG from their folder or ISO) becomes the first slide when available.
    player_slide = None
    try:
        from player_art import find_title_art
        picture = find_title_art(home, config.get('game_root'), config.get('iso_path'))
        if picture:
            source = tk.PhotoImage(file=str(picture))
            factor = max(1, source.width() // 760)
            player_slide = tk.PhotoImage(width=760, height=430)
            x0 = max(0, (source.width() // factor - 760) // 2) * factor
            y0 = max(0, (source.height() // factor - 430) // 2) * factor
            player_slide.tk.call(player_slide, 'copy', source, '-from', x0, y0, x0 + 760 * factor, y0 + 430 * factor,
                                 '-subsample', factor, factor)
            hero_images.insert(0, player_slide)
    except Exception:
        player_slide = None
    glass_overlay = tk.PhotoImage(file=str(assets / 'glass-panel.png'))
    logo_game, pill_image = tk.PhotoImage(file=str(assets / 'logo-disgaea.png')), tk.PhotoImage(file=str(assets / 'pill.png'))
    sidebar_glass = tk.PhotoImage(file=str(assets / 'sidebar-glass.png'))
    sidebar_logo = tk.PhotoImage(file=str(assets / 'logo-sidebar.png'))
    app._home_art = (art, hero_images, logo_game, pill_image, sidebar_glass, sidebar_logo, glass_overlay)

    sidebar = tk.Canvas(app, width=220, bg=PANEL, highlightthickness=0)
    sidebar.pack(side='left', fill='y')
    sidebar.create_image(0, 0, image=sidebar_glass, anchor='nw')

    def tint(y):
        red, green, blue = sidebar_glass.get(110, max(0, min(int(y), sidebar_glass.height() - 1)))
        return '#%02x%02x%02x' % (red, green, blue)

    def side_label(text, y, size=11, color=TEXT, bold=False, wrap=176, anchor='nw', x=22):
        widget = tk.Label(sidebar, text=text, bg=tint(y + 12), fg=color, font=('Segoe UI', size, 'bold' if bold else 'normal'),
                          anchor='w', justify='left', wraplength=wrap)
        window = sidebar.create_window(x, y, window=widget, anchor=anchor)
        return widget, window

    sidebar.create_image(110, 10, image=sidebar_logo, anchor='n')
    side_label('DISGAEA D2', 148, 17, TEXT, True)
    side_label('WIN PORT', 182, 12, GOLD, True)
    side_label('Idioma / Language', 212, 9, MUTED)
    language_choice = tk.StringVar(value=LANGUAGES[translate.language])
    language_combo = ttk.Combobox(sidebar, textvariable=language_choice,
        values=tuple(LANGUAGES.values()), state='readonly', style='D2.TCombobox', width=19)
    sidebar.create_window(22, 234, window=language_combo, anchor='nw'); entries.append(language_combo)
    sidebar.create_rectangle(22, 280, 198, 283, fill=RED, outline='')
    side_cartoon = wire_cartoon(sidebar)
    main = tk.Frame(app, bg=BG, padx=28, pady=24)
    main.pack(side='right', fill='both', expand=True)
    footer = tk.Frame(main, bg=PANEL, padx=16, pady=12)
    footer.pack(side='bottom', fill='x', pady=(16, 0))
    label(footer, variable=status, size=10, color=MUTED, wrap=670)
    progress = ttk.Progressbar(footer, mode='indeterminate', style='D2.Horizontal.TProgressbar')
    progress.pack(fill='x')
    content = tk.Frame(main, bg=BG)
    content.pack(fill='both', expand=True)
    pages, bodies, canvases, nav_buttons = {}, {}, {}, {}
    active_page = ['Início']
    page_hooks = []   # called with the page name each time a page is shown

    def show(name):
        for page in pages.values():
            page.pack_forget()
        pages[name].pack(fill='both', expand=True)
        active_page[0] = name
        canvases[name].yview_moveto(0)
        for key, widget in nav_buttons.items():
            widget.select(key == name)
        for hook in page_hooks:
            hook(name)

    for name in ('Início', 'Novidades', 'Vídeo', 'Controles', 'Preparação', 'Arquivos e suporte'):
        page = tk.Frame(content, bg=BG)
        pages[name] = page
        canvas = tk.Canvas(page, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(page, command=canvas.yview, orient='vertical', style='D2.Vertical.TScrollbar')
        scrollbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        body = tk.Frame(canvas, bg=BG)
        item = canvas.create_window((0, 0), window=body, anchor='nw')
        body.bind('<Configure>', lambda event, c=canvas: c.configure(scrollregion=c.bbox('all')))
        canvas.bind('<Configure>', lambda event, c=canvas, i=item: c.itemconfigure(i, width=event.width))
        bodies[name], canvases[name] = body, canvas
        nav = CartoonButton(sidebar, art, 22, 294 + 47 * len(nav_buttons), 'nav', name, lambda n=name: show(n), 10, '#704006',
                            shift=0, alt=('navs', '#56102a'))
        side_cartoon.append(nav)
        nav_buttons[name] = nav
    footer_label, footer_window = side_label('WINDOWS x64\n' + version + '\nLUUKASR1 • ' + ('Stable / DX12' if official else 'Experimental'), 600, 9, MUTED, anchor='sw', x=22)

    def place_footer(event):
        sidebar.coords(footer_window, 22, max(event.height, 640) - 14)
        footer_label.configure(bg=tint(max(event.height, 640) - 40))
    sidebar.bind('<Configure>', place_footer, add='+')

    def get_settings():
        return {'graphics_api': graphics_api.get(), 'resolution': resolution.get(), 'mode': 'windowed' if mode.get() == 'Janela' else 'borderless', 'vsync': vsync.get(), 'refresh_rate': 'native' if refresh_rate.get()=='Nativo' else refresh_rate.get().split()[0], 'fps_unlimited': fps_unlimited.get(), 'vrr': vrr.get(), 'render_resolution': render_resolution.get(),
                'upscaler': 'fsr1' if upscaler.get().startswith('FSR 1') else 'native',
                'fsr_sharpness': sharpness.get(), 'frame_generation': False,
                'hud_after_upscale': hud_after_upscale.get(), 'frame_log': frame_log.get(),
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
        for widget in buttons + entries:
            widget.configure(state='disabled')
        progress.start(12)
        def execute():
            try:
                operation()
            except Exception as error:
                events.put(('error', str(error)))
            finally:
                events.put(('done', ''))
        threading.Thread(target=execute, daemon=False).start()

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
        if clean and not ready:
            play_iso(); return
        try:
            save_settings(home, get_settings())
        except (OSError, ValueError) as error:
            messagebox.showerror('Configurações', str(error))
            return
        if not folder.get():
            choose_folder()
            if not folder.get():
                return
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
        if not source: return
        elf = filedialog.askopenfilename(title='EBOOT.elf descriptografado (Europa)',
            filetypes=[('EBOOT.elf', '*.elf *.ELF'), ('Todos os arquivos', '*.*')])
        if not elf: return
        auto_backup_saves()
        def work():
            backend.prepare_eu(source, elf)
            events.put(('eu_ready', ''))
        task(work)

    def prepare_japan():
        messagebox.showinfo('Versão japonesa',
            'Você vai escolher: 1) a pasta do disco japonês (BLJS10206, com PS3_GAME) e 2) as TRÊS atualizações do disco '
            '(1.10, 1.20 e 1.30), todas obrigatórias. O launcher instala as atualizações e compila o jogo no seu PC.')
        source = filedialog.askdirectory(title='Pasta do jogo japonês (BLJS10206) ou PS3_GAME')
        if not source: return
        pkgs = filedialog.askopenfilenames(title='As três atualizações japonesas (1.10, 1.20 e 1.30)',
            filetypes=[('Pacote PKG', '*.pkg *.PKG'), ('Todos os arquivos', '*.*')])
        if not pkgs: return
        auto_backup_saves()
        def work():
            backend.prepare_jp(source, list(pkgs))
            events.put(('eu_ready', ''))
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
        # An active European/Japanese build is not a US build: the ISO must still be prepared.
        if not ready or config.get('profile') in ('eu100', 'jp130'):
            if not packages and not (home / ('hdd0/game/BLUS31313/USRDIR/Data/START_7.dat' if standalone else 'auxiliar-rpcs3/dev_hdd0/game/BLUS31313/USRDIR/Data/START_7.dat')).is_file():
                choose_packages()
                if not packages:
                    status.set('Selecione a atualização USA 1.40; DLCs são opcionais.'); return
            task(lambda: backend.prepare_iso_and_play(selected, list(packages), firmware.get(),
                 lambda: events.put(('prepared', ''))))
        else:
            task(lambda: backend.play_iso(selected))

    def open_saves():
        try:
            from save_access import open_save_directory
            open_save_directory(home)
        except OSError as error:
            messagebox.showerror('Meus saves', str(error))

    def manage_saves():
        import save_slots
        win = tk.Toplevel(app)
        win.title(translate('Backups de saves'))
        win.configure(bg=BG)
        win.geometry('640x430')
        win.transient(app)
        tk.Label(win, text=translate('Backups de saves'), bg=BG, fg=GOLD, font=('Segoe UI', 14, 'bold')).pack(anchor='w', padx=16, pady=(14, 2))
        tk.Label(win, text=translate('Uma cópia automática é feita ao abrir o jogo (as 5 últimas ficam guardadas). Restaurar guarda antes os saves atuais.'),
                 bg=BG, fg=MUTED, wraplength=600, justify='left').pack(anchor='w', padx=16)
        frame = tk.Frame(win, bg=BG); frame.pack(fill='both', expand=True, padx=16, pady=10)
        listbox = tk.Listbox(frame, bg=CARD, fg=TEXT, selectbackground=RED, activestyle='none', borderwidth=0, highlightthickness=0, font=('Consolas', 10))
        listbox.pack(side='left', fill='both', expand=True)
        bar = tk.Scrollbar(frame, command=listbox.yview); bar.pack(side='right', fill='y')
        listbox.configure(yscrollcommand=bar.set)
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

        row = tk.Frame(win, bg=BG); row.pack(fill='x', padx=16, pady=(0, 14))
        for text, command in (('Criar backup agora', do_create), ('Restaurar selecionado', do_restore), ('Apagar selecionado', do_delete),
                              ('Abrir pasta', lambda: open_path(save_slots.backups_directory(home)))):
            tk.Button(row, text=translate(text), command=command, bg=PANEL, fg=TEXT, activebackground=RED, activeforeground=TEXT,
                      relief='flat', padx=10, pady=6).pack(side='left', padx=(0, 8))
        refresh()

    def save_help():
        from save_access import save_directory, SAVE_HELP
        messagebox.showinfo('Como usar meu save', translate(SAVE_HELP).format(path=save_directory(home)))

    page = bodies['Início']
    # Notice banner: a newer launcher is out, or this one was just updated. Hidden otherwise.
    banner = tk.Frame(page, bg='#3a1030', padx=14, pady=9, highlightthickness=2, highlightbackground='#ffb000')
    banner_text = TextVariable(value='')
    tk.Label(banner, textvariable=banner_text, bg='#3a1030', fg='#ffd36b', font=('Segoe UI', 11, 'bold'),
             anchor='w', justify='left', wraplength=520).pack(side='left', fill='x', expand=True)
    banner_button = tk.Button(banner, text='Ver novidades', command=lambda: show('Novidades'), relief='flat', bd=0,
                              bg='#ffb000', fg='#3a1030', activebackground='#ffd36b', cursor='hand2',
                              font=('Segoe UI', 10, 'bold'), padx=14, pady=5)
    banner_button.pack(side='right')
    # Home: in-game screenshot banner with the Disgaea logo and cartoon buttons drawn on the canvas. Each CartoonButton is also a real
    # (never shown) Tk button, so text translation, enabling/disabling and tests keep working through the normal widget API.
    hero = tk.Canvas(page, width=760, height=430, bg=BG, highlightthickness=0)
    hero.pack(anchor='w', pady=(0, 10))
    banner_anchor = hero
    hero_image = hero.create_image(0, 0, image=hero_images[0], anchor='nw')
    hero_glass = hero.create_image(8, 10, image=glass_overlay, anchor='nw', state='hidden')
    hero.create_image(22, 26, image=logo_game, anchor='nw')
    hero.create_image(20, 196, image=pill_image, anchor='nw')
    pill_text = hero.create_text(36, 213, anchor='w', fill=GOLD, font=('Segoe UI', 9, 'bold'), text='')
    hero_dots = [hero.create_oval(0, 0, 0, 0, fill='#ffffff', outline='#3a3a4a') for _ in hero_images]
    for position, dot in enumerate(hero_dots):
        x0 = 740 - 14 * (len(hero_images) - position)
        hero.coords(dot, x0 - 5, 402, x0 + 5, 412)
        hero.tag_bind(dot, '<Button-1>', lambda event, i=position: hero_show(i))
    hero_state = {'index': 0}

    cartoon = wire_cartoon(hero)

    play_button = CartoonButton(hero, art, 20, 238, 'play', '▶  JOGAR DISGAEA D2', play, 17, '#56102a', shift=26)
    # The ISO path stays in Preparação ("Selecionar ISO e preparar"); the home screen keeps only play + settings (ISO test build keeps its own button).
    if clean:
        iso_button = CartoonButton(hero, art, 20, 326, 'iso', 'Escolher ISO', play_iso, 11, '#101a62', shift=14)
        video_button = CartoonButton(hero, art, 196, 326, 'gear', 'Configurações', lambda: show('Vídeo'), 11, '#101a62', shift=14)
        extra = [iso_button, video_button]
    else:
        video_button = CartoonButton(hero, art, 20, 326, 'gear', 'Configurações', lambda: show('Vídeo'), 11, '#101a62', shift=14)
        extra = [video_button]
    cartoon.extend([play_button] + extra)
    buttons.extend([play_button] + extra)

    def sync_pill(*_):
        hero.itemconfigure(pill_text, text=tk.StringVar.get(build_status))
    build_status.trace_add('write', sync_pill)
    sync_pill()

    def hero_show(index):
        hero_state['index'] = index
        hero.itemconfigure(hero_image, image=hero_images[index])
        hero.itemconfigure(hero_glass, state='normal' if player_slide is not None and hero_images[index] is player_slide else 'hidden')
        for position, dot in enumerate(hero_dots):
            hero.itemconfigure(dot, fill='#ffb000' if position == index else '#ffffff')

    def hero_next():
        try:
            if active_page[0] == 'Início':
                hero_show((hero_state['index'] + 1) % len(hero_images))
            app.after(5200, hero_next)
        except tk.TclError:
            pass  # window closed
    hero_show(0)
    app.after(5200, hero_next)

    row = tk.Frame(page, bg=BG)
    row.pack(anchor='w')

    def small(text, command, column, while_playing=False):
        widget = tk.Button(row, text=text, command=command, image=art['smalln'], compound='center', bg=BG, activebackground=BG,
                           fg='#ffffff', activeforeground='#ffffff', disabledforeground='#9b94a6', bd=0, highlightthickness=0,
                           relief='flat', cursor='hand2', font=('Segoe UI Black', 10), padx=0, pady=0)
        widget.grid(row=0, column=column, padx=(0, 8), pady=2)
        widget.bind('<Enter>', lambda e: str(widget['state']) != 'disabled' and widget.configure(image=art['smallh']))
        widget.bind('<Leave>', lambda e: widget.configure(image=art['smalln']))
        widget.bind('<ButtonPress-1>', lambda e: str(widget['state']) != 'disabled' and widget.configure(image=art['smallp']))
        widget.bind('<ButtonRelease-1>', lambda e: widget.configure(image=art['smallh']))
        if not while_playing: buttons.append(widget)
        return widget
    small('Meus saves', open_saves, 0)
    small('Backups de saves', manage_saves, 1)
    small('Guia de comandos', lambda: show('Controles'), 2, True)
    small('Preparação', lambda: show('Preparação'), 3)
    button(page, 'Como usar meu save', save_help)
    info = card(page)
    label(info, variable=summary, size=11)

    refresh_controls = build_controls_guide(bodies['Controles'], translate, (BG, CARD, TEXT, MUTED, GOLD, '#ffffff'))

    page = bodies['Vídeo']
    label(page, 'EXIBIÇÃO', 10, GOLD, True)
    label(page, 'Do seu jeito', 28, bold=True)
    label(page, 'Escolha como o jogo aparece na tela. Aplique antes de jogar.', color=MUTED)
    video = card(page)
    label(video, 'API gráfica', bold=True)
    api_dx12 = tk.Radiobutton(video, text='DirectX 12', variable=graphics_api, value='d3d12',
        bg=CARD, fg=TEXT, selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT)
    api_dx12.pack(anchor='w'); entries.append(api_dx12)
    if not official:
        api_vulkan = tk.Radiobutton(video, text='Vulkan (experimental)', variable=graphics_api, value='vulkan',
            bg=CARD, fg=TEXT, selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT)
        api_vulkan.pack(anchor='w', pady=(0, 8)); entries.append(api_vulkan)
        label(video, 'Vulkan é experimental. Se esta versão do jogo não tiver o backend Vulkan, ou ele não iniciar, o jogo avisa e usa DirectX 12.', 10, MUTED)
    label(video, 'Modo de exibição', bold=True)
    mode_combo = ttk.Combobox(video, textvariable=mode, values=('Janela', 'Tela cheia sem bordas'), state='readonly', style='D2.TCombobox', width=32)
    mode_combo.pack(anchor='w', pady=(0, 18)); entries.append(mode_combo)
    label(video, 'Resolução de exibição em janela', bold=True)
    resolution_combo = ttk.Combobox(video, textvariable=resolution, values=RESOLUTIONS, state='readonly', style='D2.TCombobox', width=32)
    resolution_combo.pack(anchor='w', pady=(0, 10)); entries.append(resolution_combo)
    label(video, 'Em tela cheia sem bordas, usa o tamanho do monitor. Janelas maiores que a área disponível são ajustadas para caber.', 10, MUTED)
    check = tk.Checkbutton(video, text='VSync — reduzir cortes na imagem', variable=vsync, bg=CARD, fg=TEXT,
                           selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT, font=('Segoe UI', 11), anchor='w')
    check.pack(anchor='w', pady=8); entries.append(check)
    label(video, 'Padrão: VSync desligado, como na build que você já utiliza. Ligar pode alterar o ritmo dos quadros.', 10, MUTED)
    label(video, 'Taxa de atualização do monitor', bold=True)
    refresh_combo = ttk.Combobox(video, textvariable=refresh_rate, values=('Nativo', *(rate+' Hz' for rate in REFRESH_RATES if rate!='native')),
        state='readonly', style='D2.TCombobox', width=32)
    refresh_combo.pack(anchor='w', pady=(0,10)); entries.append(refresh_combo)
    for text, variable in (

        ('Permitir VRR / G-SYNC / FreeSync quando suportado', vrr),):
        toggle = tk.Checkbutton(video, text=text, variable=variable, bg=CARD, fg=TEXT,
            selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT, font=('Segoe UI', 11), anchor='w')
        toggle.pack(anchor='w', pady=8); entries.append(toggle)
    label(video, 'Nativo mantém os Hz atuais do Windows. Uma taxa indisponível mantém o modo atual. A troca pode piscar e é restaurada ao fechar normalmente. A lógica permanece no ritmo original de 60 Hz; o modo sem limite foi suspenso após acelerar o jogo. VRR requer VSync desligado.', 10, MUTED)
    graphics = card(page)
    label(graphics, 'Qualidade gráfica', bold=True)
    preset_combo = ttk.Combobox(graphics, textvariable=quality_preset, values=tuple(PRESET_LABELS.values()),
                                state='readonly', style='D2.TCombobox', width=32)
    preset_combo.pack(anchor='w', pady=(0, 6)); entries.append(preset_combo)
    label(graphics, 'Nítido desenha em 2x a resolução e reduz para a tela (bordas mais lisas). FSR 1 desenha em menos pixels e amplia: ganha desempenho em PCs fracos. Personalizado libera as opções abaixo.', 10, MUTED)
    label(graphics, 'Resolução interna de renderização', bold=True)
    render_combo = ttk.Combobox(graphics, textvariable=render_resolution, values=RENDER_RESOLUTIONS,
                                state='readonly', style='D2.TCombobox', width=32)
    render_combo.pack(anchor='w', pady=(0, 10)); entries.append(render_combo)
    label(graphics, 'native = 1280 × 720. Alterar a resolução interna muda a rasterização na GPU.', 10, MUTED)
    label(graphics, 'Upscaling', bold=True)
    upscale_combo = ttk.Combobox(graphics, textvariable=upscaler, values=('Desligado', 'FSR 1 — espacial'),
                               state='readonly', style='D2.TCombobox', width=32)
    upscale_combo.pack(anchor='w', pady=(0, 10)); entries.append(upscale_combo)
    label(graphics, 'Nitidez FSR', bold=True)
    slider = tk.Scale(graphics, variable=sharpness, from_=0, to=1, resolution=0.05, orient='horizontal',
                      bg=CARD, fg=TEXT, troughcolor=PANEL, highlightthickness=0, length=280)
    slider.pack(anchor='w'); entries.append(slider)
    hud_toggle = tk.Checkbutton(graphics, text='HUD após upscaling — experimental', variable=hud_after_upscale,
        bg=CARD, fg=TEXT, selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT, font=('Segoe UI',11))
    hud_toggle.pack(anchor='w',pady=8);entries.append(hud_toggle)
    label(graphics, 'Desenha a interface na resolução de saída nas cenas reconhecidas. Cenas sem suporte usam o caminho atual. Requer reiniciar o jogo.', 10, MUTED)
    if not official:
        label(graphics, 'Capturas F8 incluem temporal-probe.json com constantes de dois frames.', 10, MUTED)
    label(page, 'As configurações são aplicadas na próxima abertura do jogo.', 10, MUTED)
    stutter = card(page)
    log_toggle = tk.Checkbutton(stutter, text='Gravar tempo dos quadros (diagnóstico de engasgos)', variable=frame_log,
        bg=CARD, fg=TEXT, selectcolor=PANEL, activebackground=CARD, activeforeground=TEXT, font=('Segoe UI',11))
    log_toggle.pack(anchor='w', pady=8); entries.append(log_toggle)
    label(stutter, 'Grava um arquivo com cada engasgo e se ele veio do jogo (CPU/carregamento) ou da apresentação (VSync/GPU). Não muda o desempenho. Salve, jogue e envie o arquivo frame-times.log.', 10, MUTED)
    def clear_shader_cache():
        target = home / 'shader-cache'
        if not target.exists():
            messagebox.showinfo('Cache de shaders', 'O cache de shaders está vazio.'); return
        if messagebox.askyesno('Cache de shaders', 'Apagar o cache de shaders? O jogo vai recompilá-los (e pode engasgar) na próxima vez.'):
            shutil.rmtree(target, ignore_errors=True)
    button(stutter, 'Limpar cache de shaders', clear_shader_cache)
    button(stutter, 'Abrir pasta dos registros', lambda: (home / 'logs').mkdir(parents=True, exist_ok=True) or open_path(home / 'logs'))
    trophies = card(page)
    label(trophies, 'Troféus', 13, TEXT)
    label(trophies, 'Recomeça os troféus do zero. Os arquivos atuais são guardados em trophy-backups, não são apagados. Só funciona com o jogo fechado.', 10, MUTED)
    def reset_trophy_progress():
        from trophies import trophy_files, reset_trophies
        if not trophy_files(home):
            messagebox.showinfo('Troféus', 'Nenhum troféu salvo foi encontrado.'); return
        if not messagebox.askyesno('Troféus', 'Resetar todos os troféus? Uma cópia de segurança fica em trophy-backups.'):
            return
        count, backup = reset_trophies(home, datetime.now().strftime('%Y%m%d-%H%M%S'))
        messagebox.showinfo('Troféus', f'{count} arquivo(s) de troféus movido(s) para:\n{backup}')
    button(trophies, 'Resetar troféus', reset_trophy_progress)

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
        resolution.set(DEFAULTS['resolution']); mode.set('Janela'); vsync.set(DEFAULTS['vsync']); refresh_rate.set('Nativo'); fps_unlimited.set(DEFAULTS['fps_unlimited']); vrr.set(DEFAULTS['vrr'])
        render_resolution.set('native'); upscaler.set('Desligado'); sharpness.set(DEFAULTS['fsr_sharpness'])
        hud_after_upscale.set(False); frame_log.set(False); quality_preset.set(PRESET_LABELS['custom'])
        save_video()
    button(page, 'Restaurar padrão', reset)

    page = bodies['Preparação']
    label(page, 'PRIMEIRA VEZ E IMPORTAÇÃO', 10, GOLD, True)
    label(page, 'Arquivos da sua cópia', 28, bold=True)
    label(page, 'ISO USA + atualização 1.40 em PKG; DLCs opcionais. Sem firmware.' if standalone else 'Jogo USA extraído + atualização 1.40. Os arquivos do jogo não estão incluídos.', 10, MUTED)
    setup = card(page)
    entry = tk.Entry(setup, textvariable=folder, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief='flat', font=('Segoe UI', 10))
    if not standalone:
        entry.pack(fill='x', ipady=8); entries.append(entry)
    def choose_folder():
        value = filedialog.askdirectory(title='Pasta do jogo ou PS3_GAME')
        if value:
            folder.set(value)
    if not standalone: button(setup, 'Selecionar jogo extraído', choose_folder)
    else: button(setup, 'Selecionar ISO e preparar', play_iso)
    row = tk.Frame(setup, bg=CARD); row.pack(fill='x')
    def choose_firmware():
        value = filedialog.askopenfilename(title='Firmware PS3UPDAT.PUP', filetypes=[('Firmware PS3', '*.PUP *.pup')])
        if value:
            firmware.set(value); firmware_text.set('Firmware: ' + Path(value).name)
    def import_firmware():
        value = filedialog.askdirectory(title='Pasta do RPCS3 ou dev_flash')
        if value:
            firmware.set(value); firmware_text.set('Importar firmware: ' + value)
    if not standalone:
        button(row, 'Selecionar firmware PUP', choose_firmware)
        button(row, 'Importar firmware do RPCS3', import_firmware)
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

    def news_text(parent):
        widget = tk.Text(parent, wrap='word', bg=CARD, fg=TEXT, relief='flat', bd=0, highlightthickness=0,
                         font=('Segoe UI', 10), height=3, cursor='arrow', padx=0, pady=2, takefocus=0)
        widget.tag_configure('h', font=('Segoe UI', 12, 'bold'), foreground=GOLD, spacing1=10, spacing3=4)
        widget.tag_configure('p', spacing3=5, lmargin1=4, lmargin2=22)
        widget.configure(state='disabled')
        widget.pack(fill='x', pady=(0, 6))
        widget.bind('<Configure>', lambda event, w=widget: fit_text(w))
        return widget

    def fit_text(widget):
        # Height is set in lines of the body font; headings and paragraph spacing are taller, so measure pixels.
        try:
            pixels = widget.count('1.0', 'end-1c', 'update', 'ypixels')
            pixels = pixels[0] if isinstance(pixels, tuple) else pixels or 0
            line = tkfont.Font(font=widget.cget('font')).metrics('linespace')
            widget.configure(height=max(1, -(-pixels // line)))
        except tk.TclError:
            pass

    def fill_text(widget, sections):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        for heading, lines in sections:
            if heading:
                widget.insert('end', heading + '\n', 'h')
            for line in lines:
                widget.insert('end', line + '\n', 'p')
        widget.configure(state='disabled')
        fit_text(widget)

    page = bodies['Novidades']
    label(page, 'O QUE MUDOU', 10, GOLD, True)
    label(page, 'Novidades', 28, bold=True)
    label(page, 'O que chegou nesta versão do launcher e, quando houver, o que vem na próxima.', color=MUTED)
    news_update = card(page)
    news_update.configure(highlightbackground='#ffb000', highlightthickness=2)
    update_title = TextVariable(value='')
    label(news_update, variable=update_title, size=14, color=GOLD, bold=True)
    update_text = news_text(news_update)
    button(news_update, 'Baixar atualização no GitHub', download_update, True, while_playing=True)
    label(news_update, 'A instalação é manual: feche o jogo e o launcher antes de executar o novo instalador.', 10, MUTED)
    news_installed = card(page)
    installed_title = TextVariable(value='Nesta versão ({version})'.format(version=version))
    label(news_installed, variable=installed_title, size=14, color=GOLD, bold=True)
    installed_text = news_text(news_installed)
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
    news_badge = sidebar.create_oval(badge_x - 7, badge_y - 7, badge_x + 7, badge_y + 7, fill=RED, outline='#ffffff',
                                     width=2, state='hidden')

    def render_news():
        language = translate.language
        installed = news_sections(bundled_notes(), language)
        fill_text(installed_text, installed or [('', [translate('As notas desta versão estão na página do lançamento no GitHub.')])])
        if update_state.get('url'):
            newer = news_sections(update_state.get('notes', ''), language,
                                  newer_than=version if numeric_version else None)
            fill_text(update_text, newer or [('', [translate('Veja as notas completas na página do lançamento no GitHub.')])])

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
    label(page, 'TUDO EM UM LUGAR', 10, GOLD, True)
    label(page, 'Arquivos e suporte', 28, bold=True)
    label(page, 'Sua build, configuração e saves ficam na pasta local do aplicativo.', color=MUTED)
    updates = card(page)
    label(updates, 'Atualizações do launcher', 12, GOLD, True)
    label(updates, variable=update_status, size=10)
    button(updates, 'Verificar atualizações', check_updates)
    download_button = button(updates, 'Baixar atualização no GitHub', download_update)
    download_button.configure(state='disabled')
    auto_toggle = tk.Checkbutton(updates, text='Verificar ao abrir o launcher', variable=auto_updates,
        command=update_preference, bg=CARD, fg=TEXT, selectcolor=PANEL,
        activebackground=CARD, activeforeground=TEXT, font=('Segoe UI', 10))
    auto_toggle.pack(anchor='w', pady=4)
    entries.append(auto_toggle)
    label(updates, 'A verificação não impede jogar. A instalação é manual: feche o jogo e o launcher antes de executar o novo instalador.', 10, MUTED)

    def open_path(path):
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)
    europe = card(page)
    label(europe, 'VERSÃO EUROPEIA (BLES01939)', 12, GOLD, True)
    label(europe, 'Use a pasta do jogo ou a ISO europeia e o EBOOT.elf descriptografado do seu disco. A primeira preparação compila o jogo e pode demorar bastante. Os perfis americano e europeu ficam salvos separadamente.', 10, MUTED)
    button(europe, 'Preparar versão europeia', prepare_europe)
    button(europe, 'Usar perfil europeu', lambda: use_profile('eu100'))
    button(europe, 'Usar perfil americano', lambda: use_profile('us140'))
    japan = card(page)
    label(japan, 'VERSÃO JAPONESA (BLJS10206 1.30) — EXPERIMENTAL', 12, GOLD, True)
    label(japan, 'Use a pasta do disco japonês e as três atualizações (1.10, 1.20 e 1.30), tudo dos seus próprios arquivos. A primeira preparação compila o jogo e pode demorar bastante. Os perfis ficam salvos separadamente. Suporte contribuído por DesertDoggy; a campanha completa ainda não foi validada.', 10, MUTED)
    button(japan, 'Preparar versão japonesa', prepare_japan)
    button(japan, 'Usar perfil japonês', lambda: use_profile('jp130'))
    button(page, 'Abrir pasta de saves', open_saves)
    button(page, 'Como usar meu save', save_help)
    button(page, 'Backups de saves', manage_saves)
    space = card(page)
    label(space, 'Espaço em disco', 13, TEXT)
    label(space, 'Cada nova preparação e cada atualização do launcher criam uma build nova; as antigas ficam ocupando espaço. Liberar espaço apaga só o que nenhum perfil usa. Saves e troféus são preservados.', 10, MUTED)
    def free_space():
        def work():
            stale = backend.storage_report()
            events.put(('storage_report', [(str(path), size) for path, size in stale]))
        task(work)
    button(space, 'Liberar espaço', free_space)
    button(page, 'Abrir pasta local do aplicativo', lambda: open_path(home))
    button(page, 'Abrir logs do jogo', lambda: open_path(home / 'logs'))
    capture_button = None
    if not official and home.name == 'DisgaeaD2Recomp-Graphics-Preview':
        diagnostic = card(page)
        label(diagnostic, 'CAPTURAS EXPERIMENTAIS: CENÁRIO, SPRITES E SHADERS', 12, GOLD, True)
        toggle = tk.Checkbutton(diagnostic, text='Habilitar captura na próxima abertura do jogo',
            variable=capture_enabled, bg=CARD, fg=TEXT, selectcolor=PANEL,
            activebackground=CARD, activeforeground=TEXT, font=('Segoe UI', 11))
        toggle.pack(anchor='w', pady=4); entries.append(toggle)
        label(diagnostic, 'Objetivo da captura', 10, MUTED)
        goal_combo = ttk.Combobox(diagnostic, textvariable=capture_goal,
            values=('Cenário — girar câmera', 'Sprites — movimentar personagem', 'Shaders — preparar Vulkan', 'Desenho real — comparar Vulkan'),
            state='readonly', style='D2.TCombobox', width=40)
        goal_combo.pack(anchor='w', pady=4); entries.append(goal_combo)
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
                status.set('Perfil europeu ativo. Clique em Jogar.' if active == 'eu100' else
                           'Perfil japonês ativo. Clique em Jogar.' if active == 'jp130' else
                           'Perfil americano ativo. Clique em Jogar.')
            elif kind == 'prepared':
                config = json.loads((home / 'build-atual.json').read_text(encoding='utf-8'))
                folder.set(config.get('game_root', ''))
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
    bindings = widget_bindings(app, translate, excluded=(language_combo,))
    localized_variables = (firmware_text, package_text, mode, refresh_rate, upscaler,
                           capture_goal, capture_status, status, build_status, summary, update_status,
                           banner_text, update_title, installed_title)
    def apply_language():
        for binding in bindings:
            binding()
        render_news()
        refresh_controls()
        for variable in localized_variables:
            variable.refresh()
        app.title(translate(title_source))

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
        app._launcher_get_settings = get_settings
    apply_language()
    refresh_notice()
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
    if official and not preview and auto_updates.get():
        app.after(1200, check_updates)
    if preview:
        return app, show
    app.mainloop()
