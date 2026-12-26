"""The launcher's trophy page: the whole list with the game's own icons, in the groups of the game and its add-ons, and the
progress towards the platinum. Everything comes from the player's TROPHY.TRP and from the file the game writes, so the page
can stay open while playing."""
from datetime import datetime
import tkinter as tk

from companion import png_data
from glass_ui import FONT, GlassCanvas
from trophies import earned_trophies, load_info, percent, progress_files

GOLD, MUTED, TEXT = 'GOLD', 'MUTED', 'TEXT'   # colour names of the theme
WIDTH, ICON = 690, 60
GRADES = (('P', 'Platina'), ('G', 'Ouro'), ('S', 'Prata'), ('B', 'Bronze'))
SHOW = ('Todos', 'Faltando', 'Conquistados')
ORDER = ('Ordem do jogo', 'Grau', 'Data da conquista')


class TrophyPage:
    def __init__(self, ui, app, page, translate, home, config, card, label, choice, visible):
        self.ui, self.app, self.t, self.home, self.config, self.visible = ui, app, translate, home, config, visible
        self.info, self.source, self.earned, self.stamp, self.language = None, None, {}, None, None
        self.icons, self.cover = {}, None
        top = card(page)
        self.summary = GlassCanvas(ui, top, width=WIDTH, height=150)
        self.summary.pack(anchor='w')
        self.combos = []
        for names, x in ((SHOW, 0), (ORDER, 190)):
            value = tk.StringVar(value=translate(names[0]))
            combo = choice(self.summary, value, [translate(name) for name in names], 18)
            combo.pack_forget()
            self.summary.create_window(x, 116, window=combo, anchor='nw')
            combo.bind('<<ComboboxSelected>>', lambda event: self.draw())
            self.combos.append((names, value, combo))
        self.note = label(top, '', 10, MUTED)
        listing = card(page)
        self.list = GlassCanvas(ui, listing, width=WIDTH, height=80)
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
        source = (config.get('profile'), config.get('game_root'), config.get('iso_path'), self.t.language)
        if self.info is None or source != self.source or not self.info.path:
            self.info, self.source = load_info(self.home, config, self.t.language), source
            self.icons.clear()
            self.cover = self.scaled(self.info.member('ICON0.PNG'), 160)
        stamp = []
        for path in progress_files(config):
            try:
                stamp.append((path.name, path.stat().st_mtime_ns))
            except OSError:
                pass
        if always or stamp != self.stamp:
            self.stamp, self.earned = stamp, earned_trophies(config)
            self.draw()

    def scaled(self, data, width, grey=False):
        if not data:
            return None
        try:
            image = tk.PhotoImage(master=self.app, data=png_data(data))
            step = max(1, round(image.width() / width))
            image = image.subsample(step, step) if step > 1 else image
            if grey:
                image.configure(palette=24)   # shades of grey
            return image
        except tk.TclError:
            return None

    def picture(self, ident, earned):
        key = (ident, earned)
        if key not in self.icons:
            self.icons[key] = self.scaled(self.info.get(ident).icon, ICON, not earned)
        return self.icons[key]

    # ---- drawing ---------------------------------------------------------------------------------------------------
    def chosen(self, which):
        names, _, combo = self.combos[which]
        return names[max(combo.current(), 0)]

    def draw(self):
        if self.info is None:
            return
        t = self.t
        if self.language != t.language:   # the choices follow the language of the launcher
            self.language = t.language
            for names, value, combo in self.combos:
                at = max(combo.current(), 0)
                combo.configure(values=[t(name) for name in names])
                value.set(t(names[at]))
        everything = list(range(self.info.count()))
        self.draw_summary(everything)
        self.note.configure(text='' if self.info.path else t('Prepare o jogo ou escolha a sua ISO para ver os nomes e os ícones dos troféus.'))
        show, order = self.chosen(0), self.chosen(1)
        canvas = self.list
        canvas.delete('row')
        y = 0
        for group in sorted({self.info.get(ident).group for ident in everything}):
            members = [ident for ident in everything if self.info.get(ident).group == group]
            rows = [ident for ident in members if show == 'Todos' or (ident in self.earned) == (show == 'Conquistados')]
            if order == 'Grau':
                rows.sort(key=lambda ident: 'PGSB'.find(self.info.get(ident).grade or 'B'))
            elif order == 'Data da conquista':
                rows.sort(key=lambda ident: -self.earned.get(ident, -1))
            if not rows:
                continue
            y = self.draw_group(canvas, y, group, members)
            for ident in rows:
                y = self.draw_row(canvas, y, ident)
            y += 14
        if not y:
            canvas.create_text(8, 30, anchor='w', tags='row', font=(FONT, 11), fill=self.ui.color(MUTED), text=t('Nenhum troféu aqui.'))
            y = 60
        canvas.configure(height=y)
        self.ui.schedule()

    def write(self, canvas, x, y, text, size, color, bold=False, anchor='nw', width=0):
        return canvas.create_text(x, y, anchor=anchor, tags='row', font=(FONT, size, 'bold') if bold else (FONT, size),
                                  fill=self.ui.color(color), text=text, width=width)

    def bar(self, canvas, x, y, width, value, thick):
        canvas.create_line(x, y, x + width, y, tags='row', width=thick, capstyle='round', fill=self.ui.color('EDGE'))
        if value:
            canvas.create_line(x, y, x + width * value / 100, y, tags='row', width=thick, capstyle='round', fill=self.ui.color(GOLD))

    def count_text(self, idents):
        return '%d/%d' % (sum(1 for ident in idents if ident in self.earned), len(idents))

    def draw_summary(self, everything):
        t, canvas = self.t, self.summary
        canvas.delete('row')
        x = 0
        if self.cover:
            canvas.create_image(0, 0, anchor='nw', image=self.cover, tags='row')
            x = self.cover.width() + 18
        self.write(canvas, x, -2, self.info.title or 'Disgaea D2', 17, TEXT, True)
        needed = [ident for ident in everything if self.info.get(ident).platinum == 0] or [ident for ident in everything if ident]
        done = percent(self.info, self.earned, needed)
        self.write(canvas, x, 34, t('Rumo à platina: {count}').replace('{count}', self.count_text(needed)), 11, MUTED)
        self.write(canvas, WIDTH, 30, '%d%%' % done, 14, GOLD, True, 'ne')
        self.bar(canvas, x + 5, 64, WIDTH - x - 10, done, 9)
        for grade, _ in GRADES:
            total = [ident for ident in everything if (self.info.get(ident).grade or 'B') == grade]
            if total:
                canvas.create_image(x, 76, anchor='nw', image=self.ui.sprite('cup-' + grade), tags='row')
                item = self.write(canvas, x + 34, 82, '%d/%d' % (sum(1 for ident in total if ident in self.earned), len(total)), 11, TEXT, True)
                x = canvas.bbox(item)[2] + 20
        self.write(canvas, WIDTH, 82, t('Total: {count}').replace('{count}', self.count_text(everything)), 11, MUTED, anchor='ne')

    def draw_group(self, canvas, y, group, members):
        t = self.t
        name = t('Jogo principal') if group == 0 else self.info.groups.get(group) or t('Conteúdo adicional {number}').replace('{number}', str(group))
        self.write(canvas, 6, y + 8, name, 13, GOLD, True)
        done = percent(self.info, self.earned, members)
        self.write(canvas, WIDTH - 6, y + 11, '%s  •  %d%%' % (self.count_text(members), done), 10, MUTED, anchor='ne')
        self.bar(canvas, 8, y + 40, WIDTH - 16, done, 4)
        return y + 50

    def draw_row(self, canvas, y, ident):
        t, ui, entry = self.t, self.ui, self.info.get(ident)
        earned = ident in self.earned
        title = self.write(canvas, 86, y + 9, entry.name or t('Troféu {number}').replace('{number}', str(ident)), 12, GOLD if earned else TEXT, True, width=410)
        bottom = canvas.bbox(title)[3]
        if entry.detail:
            bottom = canvas.bbox(self.write(canvas, 86, bottom + 1, entry.detail, 10, MUTED, width=420))[3]
        height = max(ICON + 16, bottom - y + 9)
        middle = y + height // 2
        image = self.picture(ident, earned)
        if image:
            canvas.create_image(12 + ICON // 2, middle, image=image, tags='row')
        else:
            canvas.create_rectangle(12, middle - ICON // 2, 12 + ICON, middle + ICON // 2, tags='row', fill=ui.color('PANEL'), outline=ui.color('EDGE'))
            self.write(canvas, 12 + ICON // 2, middle, '?', 20, MUTED, True, 'center')
        canvas.create_image(WIDTH - 26, middle, image=ui.sprite('cup-' + (entry.grade or 'B')), tags='row')
        if earned:
            canvas.create_rectangle(0, y + 4, 4, y + height - 4, tags='row', fill=ui.color(GOLD), outline='')
            when = self.earned[ident]
            date = datetime.fromtimestamp(when) if when else None
            self.write(canvas, WIDTH - 56, middle, date.strftime('%d/%m/%Y') + '\n' + date.strftime('%H:%M:%S') if date else t('Conquistado'), 10, TEXT, anchor='e')
        canvas.create_line(6, y + height, WIDTH - 6, y + height, tags='row', fill=ui.color('EDGE'))
        return y + height + 1
