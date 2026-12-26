"""The launcher's trophy page: progress towards the platinum and the whole list with the game's own icons, read from the
player's TROPHY.TRP. It follows the file the game writes, so it can stay open while playing."""
from datetime import datetime
import tkinter as tk

from companion import png_data
from glass_ui import FONT, GlassCanvas
from trophies import earned_trophies, load_info, percent, progress_files

GOLD, MUTED, TEXT = 'GOLD', 'MUTED', 'TEXT'   # colour names of the theme
WIDTH, ROW, ICON = 690, 72, 60
GRADES = (('P', 'Platina'), ('G', 'Ouro'), ('S', 'Prata'), ('B', 'Bronze'))
METAL = {'P': '#7fa9d8', 'G': '#d79a1e', 'S': '#93a0ad', 'B': '#b06a3a'}
SHOW = ('Todos', 'Faltando', 'Conquistados')


class TrophyPage:
    def __init__(self, ui, app, page, translate, home, config, card, label, choice, switch, visible):
        self.ui, self.app, self.t, self.home, self.config, self.visible = ui, app, translate, home, config, visible
        self.info, self.source, self.earned, self.stamp, self.language = None, None, {}, None, None
        self.icons = {}
        top = card(page)
        self.summary = GlassCanvas(ui, top, width=WIDTH, height=104)
        self.summary.pack(anchor='w')
        self.filter = tk.StringVar(value=translate(SHOW[0]))
        self.combo = choice(top, self.filter, [translate(name) for name in SHOW], 20)
        self.combo.pack_configure(pady=(8, 2))
        self.filter.trace_add('write', lambda *_: self.draw())
        self.spoilers = tk.BooleanVar(value=False)
        switch(top, 'Mostrar os troféus ocultos', self.spoilers, self.draw, 10)
        self.note = label(top, '', 10, MUTED)
        listing = card(page)
        self.list = GlassCanvas(ui, listing, width=WIDTH, height=ROW)
        self.list.pack(anchor='w')
        ui.listeners.append(self.draw)

    # ---- data ------------------------------------------------------------------------------------------------------
    def opened(self, name):
        if name == 'Troféus':
            self.refresh(True)
            self.app.after(3000, self.follow)

    def follow(self):
        """While the page is open: draw again when the game records a trophy."""
        if not self.visible():
            return
        self.refresh()
        self.app.after(3000, self.follow)

    def refresh(self, always=False):
        config = self.config() or {}
        language = self.t.language
        source = (config.get('profile'), config.get('game_root'), config.get('iso_path'), language)
        if self.info is None or source != self.source:
            self.info, self.source = load_info(self.home, config, language), source
            self.icons.clear()
            always = True
        stamp = []
        for path in progress_files(config):
            try:
                stamp.append((path.name, path.stat().st_mtime_ns))
            except OSError:
                pass
        if always or stamp != self.stamp:
            self.stamp, self.earned = stamp, earned_trophies(config)
            self.draw()

    def picture(self, ident, earned):
        key = (ident, earned)
        if key not in self.icons:
            data = self.info.get(ident).icon
            image = None
            if data:
                try:
                    full = tk.PhotoImage(master=self.app, data=png_data(data), **({} if earned else {'palette': 24}))
                    step = max(1, round(full.width() / ICON))
                    image = full.subsample(step, step) if step > 1 else full
                    if not earned:
                        image.configure(palette=24)   # shades of grey until it is earned
                except tk.TclError:
                    image = None
            self.icons[key] = image
        return self.icons[key]

    # ---- drawing ---------------------------------------------------------------------------------------------------
    def draw(self):
        if self.info is None:
            return
        t, ui = self.t, self.ui
        if self.language != t.language:   # the choices follow the language of the launcher
            self.language = t.language
            names = [t(name) for name in SHOW]
            at = self.combo.current()
            self.combo.configure(values=names)
            self.filter.set(names[max(at, 0)])
            return   # set() draws
        show = SHOW[max(self.combo.current(), 0)]
        everything = list(range(self.info.count()))
        done = percent(self.info, self.earned)
        self.draw_summary(everything, done)
        self.note.configure(text='' if self.info.path else
                            t('Prepare o jogo ou escolha a sua ISO para ver os nomes e os ícones dos troféus.'))
        rows = [ident for ident in everything if show == 'Todos' or (ident in self.earned) == (show == 'Conquistados')]
        canvas = self.list
        canvas.delete('row')
        canvas.configure(height=max(1, len(rows)) * ROW)
        if not rows:
            canvas.create_text(8, ROW // 2, anchor='w', tags='row', font=(FONT, 11), fill=ui.color(MUTED), text=t('Nenhum troféu aqui.'))
        for number, ident in enumerate(rows):
            self.draw_row(canvas, number * ROW, ident)
        ui.schedule()

    def draw_summary(self, everything, done):
        t, ui, canvas = self.t, self.ui, self.summary
        canvas.delete('row')
        have = sum(1 for ident in everything if ident in self.earned)
        canvas.create_text(0, 2, anchor='nw', tags='row', font=(FONT, 24, 'bold'), fill=ui.color(TEXT), text='%d%%' % done)
        canvas.create_text(WIDTH, 14, anchor='ne', tags='row', font=(FONT, 12), fill=ui.color(MUTED),
                           text=t('{have} de {total} troféus').replace('{have}', str(have)).replace('{total}', str(len(everything))))
        y = 52
        canvas.create_line(6, y, WIDTH - 6, y, tags='row', width=10, capstyle='round', fill=ui.color('EDGE'))
        if done:
            canvas.create_line(6, y, 6 + (WIDTH - 12) * done / 100, y, tags='row', width=10, capstyle='round', fill=ui.color(GOLD))
        x = 6
        for grade, name in GRADES:
            total = [ident for ident in everything if (self.info.get(ident).grade or 'B') == grade]
            if not total:
                continue
            canvas.create_oval(x, 76, x + 14, 90, tags='row', fill=METAL[grade], outline='')
            item = canvas.create_text(x + 21, 83, anchor='w', tags='row', font=(FONT, 11), fill=ui.color(TEXT),
                                      text='%s  %d/%d' % (t(name), sum(1 for ident in total if ident in self.earned), len(total)))
            x = canvas.bbox(item)[2] + 28

    def draw_row(self, canvas, y, ident):
        t, ui, entry = self.t, self.ui, self.info.get(ident)
        earned = ident in self.earned
        secret = entry.hidden and not earned and not self.spoilers.get()
        if y:
            canvas.create_line(0, y, WIDTH, y, tags='row', fill=ui.color('EDGE'))
        image = None if secret else self.picture(ident, earned)
        if image:
            canvas.create_image(6 + ICON // 2, y + ROW // 2, image=image, tags='row')
        else:
            canvas.create_rectangle(6, y + 6, 6 + ICON, y + 6 + ICON, tags='row', fill=ui.color('PANEL'), outline=ui.color('EDGE'))
            canvas.create_text(6 + ICON // 2, y + ROW // 2, tags='row', font=(FONT, 20, 'bold'), fill=ui.color(MUTED), text='?')
        name = t('Troféu oculto') if secret else entry.name or t('Troféu {number}').replace('{number}', str(ident))
        detail = t('Continue jogando para descobrir.') if secret else entry.detail
        canvas.create_text(82, y + 13, anchor='nw', tags='row', font=(FONT, 12, 'bold'), fill=ui.color(TEXT if earned else MUTED), text=name, width=430)
        canvas.create_text(82, y + 37, anchor='nw', tags='row', font=(FONT, 10), fill=ui.color(MUTED), text=detail, width=440)
        grade = entry.grade or 'B'
        canvas.create_text(WIDTH - 6, y + 14, anchor='ne', tags='row', font=(FONT, 11, 'bold'), fill=METAL[grade], text=t(dict(GRADES)[grade]))
        when = self.earned.get(ident)
        if earned:
            text = datetime.fromtimestamp(when).strftime('%d/%m/%Y') if when else t('Conquistado')
            canvas.create_text(WIDTH - 6, y + 38, anchor='ne', tags='row', font=(FONT, 10), fill=ui.color(GOLD), text='✓ ' + text)
