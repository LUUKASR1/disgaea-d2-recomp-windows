"""The launcher's glass look: light and dark themes, translucent cards, buttons and switches. Tk only, no extra packages.

Tk widgets cannot be see-through. Each page therefore owns one picture: the wallpaper with every card and shadow blended
over it. Labels, buttons and frames show the piece of that picture they cover, so the whole page reads as frosted glass
over one continuous background. `Surface.paint()` rebuilds the picture when the size, the theme or a text changes.

The widgets stay ordinary Tk widgets (text, state, invoke), so translation, tests and enabling/disabling work as before.
"""
import json
import os
from pathlib import Path
import tkinter as tk
import tkinter.font as tkfont
import uuid

from glass_sprites import BAR_HEIGHT, BUTTON, MARGIN, RADIO, SPRITES, SWITCH, WALL

# The colours of the Android app (MainActivity.java), so both launchers have one identity.
THEMES = {
    'dark': {'BG': '#0a0c12', 'PANEL': '#141824', 'CARD': '#11141e', 'TEXT': '#f2f4f8', 'MUTED': '#9ea6b5', 'RED': '#c83246',
             'GOLD': '#d9a648', 'EDGE': '#3e4554', 'DISABLED': '#6c7484', 'THUMB': '#d9a648', 'ONRED': '#f4f6fa', 'NOTICE': '#f0c35e',
             'GOOD': '#6ce59a', 'BAD': '#e06c75', 'INKSHADOW': '#0a0b0e'},
    'light': {'BG': '#ecebf2', 'PANEL': '#ffffff', 'CARD': '#f8f6fb', 'TEXT': '#16141f', 'MUTED': '#524d66', 'RED': '#9f1c32',
              'GOLD': '#8a5a08', 'EDGE': '#c5c0d0', 'DISABLED': '#8a8596', 'THUMB': '#b98a30', 'ONRED': '#ffffff', 'NOTICE': '#7a4800',
              'GOOD': '#17713a', 'BAD': '#a3222f', 'INKSHADOW': '#ffffff'},
}
# The sidebar: its background from top to bottom, and the line that separates it from the page.
SIDE = {'dark': ('#151822', '#0c0e14', '#18121b'), 'light': ('#faf9fc', '#efedf4', '#f5ecef')}
SIDE_LINE = {'dark': ('#3e4554', '#d9a648', '#a8b0bc', '#c83246', '#3e4554'), 'light': ('#c5c0d0', '#c9962f', '#a8b0bc', '#c83246', '#c5c0d0')}
FONT = 'Segoe UI'
CORNERS = {'card': (44, 60, 44, 44), 'notice': (44, 60, 44, 44), 'bar': (44, 0, 44, 0)}


# ---- the saved choice ------------------------------------------------------------------------------------------------

def system_theme():
    """The Windows 'app mode' setting; dark where it cannot be read."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return 'light' if winreg.QueryValueEx(key, 'AppsUseLightTheme')[0] else 'dark'
    except (ImportError, OSError):
        return 'dark'


def load_theme(home):
    """The player's choice, or the one Windows uses until they make one."""
    try:
        value = json.loads((Path(home) / 'launcher-theme.json').read_text(encoding='utf-8'))
        theme = value.get('theme') if isinstance(value, dict) else None
        if isinstance(theme, str) and theme in THEMES:
            return theme
    except (OSError, ValueError):
        pass
    return system_theme()


def save_theme(home, theme):
    if theme not in THEMES:
        raise ValueError('Unsupported launcher theme.')
    home = Path(home); home.mkdir(parents=True, exist_ok=True)
    temporary = home / ('launcher-theme-' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps({'schema': 1, 'theme': theme}) + '\n', encoding='utf-8')
        os.replace(temporary, home / 'launcher-theme.json')
    finally:
        temporary.unlink(missing_ok=True)


def mix(colors, place):
    """The colour at `place` (0 to 1) of a gradient through `colors`."""
    at = max(0.0, min(1.0, place)) * (len(colors) - 1)
    index = min(int(at), len(colors) - 2)
    first, second = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in colors[index:index + 2])
    return '#%02x%02x%02x' % tuple(round(a + (b - a) * (at - index)) for a, b in zip(first, second))


# ---- pictures --------------------------------------------------------------------------------------------------------

def _copy(target, source, box, x, y, w=None, h=None, blend=True):
    """Copy a box of `source`; a larger (w, h) repeats it."""
    x0, y0, x1, y1 = box
    target.tk.call(target, 'copy', source, '-from', x0, y0, x1, y1, '-to', x, y, x + (w or x1 - x0), y + (h or y1 - y0),
                   '-compositingrule', 'overlay' if blend else 'set')


class GlassUI:
    def __init__(self, app, assets, theme):
        self.app, self.assets, self.theme = app, Path(assets), theme
        self._sheets, self._walls, self._sprites, self._fonts = {}, {}, {}, {}
        self._tracked, self.surfaces, self._pending, self.listeners = [], [], None, []
        app.bind('<Map>', lambda event: event.widget is app and self.schedule(), add='+')
        app.bind('<Destroy>', lambda event: event.widget is app and self._pending is not None and app.after_cancel(self._pending), add='+')

    # -- colours: widgets name a colour of the theme ('TEXT', 'CARD'...) and follow it when the theme changes
    def color(self, value):
        return THEMES[self.theme].get(value, value)

    def track(self, widget, **options):
        self._tracked.append((widget, options))
        tk.Misc.configure(widget, **{key: self.color(value) for key, value in options.items()})
        return widget

    def set_theme(self, theme):
        self.theme = theme
        alive = []
        for widget, options in self._tracked:
            try:
                tk.Misc.configure(widget, **{key: self.color(value) for key, value in options.items()})
                alive.append((widget, options))
            except tk.TclError:
                pass   # destroyed since
        self._tracked = alive
        for listener in self.listeners:
            listener()
        for surface in self.surfaces:
            surface.release()
        self.paint()

    # -- pictures of the theme
    def sheet(self):
        if self.theme not in self._sheets:
            self._sheets[self.theme] = tk.PhotoImage(master=self.app, file=str(self.assets / ('glass-%s.png' % self.theme)))
        return self._sheets[self.theme]

    def sprite(self, name):
        """One sprite as a picture with alpha, for canvas items."""
        key = (self.theme, name)
        if key not in self._sprites:
            x, y, w, h = SPRITES[name]
            picture = tk.PhotoImage(master=self.app, width=w, height=h)
            _copy(picture, self.sheet(), (x, y, x + w, y + h), 0, 0, blend=False)
            self._sprites[key] = picture
        return self._sprites[key]

    def _wall(self, flip_x, flip_y):
        key = (self.theme, flip_x, flip_y)
        if key not in self._walls:
            if not (flip_x or flip_y):
                self._walls[key] = tk.PhotoImage(master=self.app, file=str(self.assets / ('wall-%s.png' % self.theme)))
            else:   # mirrored copies continue the wallpaper without a seam on large windows and long pages
                picture = tk.PhotoImage(master=self.app)
                picture.tk.call(picture, 'copy', self._wall(False, False), '-subsample', -1 if flip_x else 1, -1 if flip_y else 1)
                self._walls[key] = picture
        return self._walls[key]

    def wallpaper(self, x, y, w, h):
        """The region (x, y, w, h) of the endless wallpaper."""
        picture = tk.PhotoImage(master=self.app, width=w, height=h)
        wall_w, wall_h = WALL
        row = y // wall_h
        while row * wall_h < y + h:
            column = x // wall_w
            while column * wall_w < x + w:
                left, top = column * wall_w, row * wall_h
                x0, y0 = max(x, left), max(y, top)
                x1, y1 = min(x + w, left + wall_w), min(y + h, top + wall_h)
                _copy(picture, self._wall(bool(column % 2), bool(row % 2)), (x0 - left, y0 - top, x1 - left, y1 - top),
                      x0 - x, y0 - y, blend=False)
                column += 1
            row += 1
        return picture

    def nine(self, target, name, x, y, w, h, corners):
        """Draw a sprite stretched to (w, h): the corners keep their size, the edges and the middle repeat."""
        sx, sy, sw, sh = SPRITES[name]
        left, top, right, bottom = corners
        left, right = min(left, w // 2), min(right, w - w // 2)
        if top + bottom > h:
            bottom = min(bottom, h // 2); top = min(top, h - bottom)
        columns = ((0, left, x, left), (left, sw - right, x + left, w - left - right), (sw - right, sw, x + w - right, right))
        rows = ((0, top, y, top), (top, sh - bottom, y + top, h - top - bottom), (sh - bottom, sh, y + h - bottom, bottom))
        for a, b, to_y, height in rows:
            for c, d, to_x, width in columns:
                if height > 0 and width > 0 and b > a and d > c:
                    b_used, d_used = min(b, a + height), min(d, c + width)
                    _copy(target, self.sheet(), (sx + c, sy + a, sx + d_used, sy + b_used), to_x, to_y, width, height)

    def card(self, target, name, x, y, w, h):
        """A card whose glass covers (x, y, w, h); its shadow falls outside."""
        if name == 'rule':   # the line under a page's title
            sx, sy, sw, sh = SPRITES[name]
            _copy(target, self.sheet(), (sx, sy, sx + min(sw, w), sy + sh), x, y)
            return
        self.nine(target, name, x - MARGIN, y - MARGIN, w + 2 * MARGIN, h + 2 * MARGIN, CORNERS[name])

    def card_picture(self, w, h, name='card'):
        """A card with see-through glass, for canvas items; place it MARGIN pixels up and to the left."""
        picture = tk.PhotoImage(master=self.app, width=w + 2 * MARGIN, height=h + 2 * MARGIN)
        self.card(picture, name, MARGIN, MARGIN, w, h)
        return picture

    def sidebar(self, w, h, rule):
        """The sidebar's background: dark gradient, the line on its right edge and the gold one at height `rule`."""
        picture = tk.PhotoImage(master=self.app, width=w, height=h)
        for y in range(h):
            place = y / max(1, h - 1)
            picture.put(mix(SIDE[self.theme], place), to=(0, y, w - 2, y + 1))
            picture.put(mix(SIDE_LINE[self.theme], place), to=(w - 2, y, w, y + 1))
        under = mix(SIDE[self.theme], rule / max(1, h - 1))
        colors = (under, self.color('GOLD'), self.color('RED'), under)
        for x in range(12, w - 14):
            picture.put(mix(colors, (x - 12) / (w - 27)), to=(x, rule, x + 1, rule + 2))
        return picture

    def font(self, spec):
        if spec not in self._fonts:
            self._fonts[spec] = tkfont.Font(self.app, font=spec)
        return self._fonts[spec]

    # -- painting
    def schedule(self, delay=1):
        """Repaint once, soon. Many changes in a row cost one repaint."""
        if self._pending is not None:
            self.app.after_cancel(self._pending)
        self._pending = self.app.after(delay, self._run)

    def _run(self):
        self._pending = None
        self.paint()

    def paint(self):
        self.surfaces = [surface for surface in self.surfaces if surface.alive()]
        for surface in self.surfaces:
            surface.paint()


class Surface:
    """One scrolling page: `canvas` is the viewport, `body` the frame inside it that holds the widgets. On wide windows the
    body stays a readable column in the middle and the wallpaper fills the sides."""
    COLUMN = 1040

    def __init__(self, ui, canvas, body, window, origin, full=False):
        self.full = full   # the body covers the whole page, whatever its width
        self.ui, self.canvas, self.body, self.window, self.origin = ui, canvas, body, window, origin
        self.signature, self.picture, self.left = None, None, 0
        self.behind = canvas.create_image(0, 0, anchor='nw')
        canvas.tag_lower(self.behind)
        self.backdrop = tk.Label(body, bd=0, highlightthickness=0)
        self.backdrop.place(x=0, y=0, bordermode='outside')
        self.backdrop._glass = 'backdrop'
        ui.track(self.backdrop, bg='BG')
        ui.surfaces.append(self)

    def alive(self):
        try:
            return bool(self.canvas.winfo_exists())
        except tk.TclError:
            return False   # the window is closing

    def release(self):
        """Forget the pictures (page hidden or theme changed); the next paint builds them again."""
        self.signature = self.picture = None

    def _walk(self, widget, found):
        for child in widget.winfo_children():
            if getattr(child, '_glass', None) == 'backdrop':
                continue
            if child.winfo_manager() or isinstance(widget, ButtonRow):   # a row places its buttons in measure()
                found.append(child)
                self._walk(child, found)
        return found

    def _place(self, widget):
        return (widget.winfo_rootx() - self.body.winfo_rootx() + self.left, widget.winfo_rooty() - self.body.winfo_rooty(),
                widget.winfo_width(), widget.winfo_height())

    def slice(self, x, y, w, h):
        """A copy of the page's picture under a widget."""
        piece = tk.PhotoImage(master=self.ui.app, width=max(1, w), height=max(1, h))
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.picture.width(), x + w), min(self.picture.height(), y + h)
        if x1 > x0 and y1 > y0:
            _copy(piece, self.picture, (x0, y0, x1, y1), x0 - x, y0 - y, blend=False)
        return piece

    def paint(self):
        if not self.canvas.winfo_viewable():
            return   # another page is open, or the window is minimised (repainted when it comes back)
        ui, body = self.ui, self.body
        widgets = self._walk(body, [])
        for widget in widgets:
            if hasattr(widget, 'measure'):
                widget.measure()
            elif isinstance(widget, tk.Label):
                text = (str(widget.cget('text')), str(widget.cget('font')), str(widget.cget('wraplength')))
                if getattr(widget, '_text', None) != text:
                    widget.configure(image='', compound='center', bd=0, padx=0, pady=0, highlightthickness=0)
                    widget._text, widget._slice = text, None
        view_w, view_h = self.canvas.winfo_width(), self.canvas.winfo_height()
        column = view_w if self.full else min(view_w, self.COLUMN)
        self.left = (view_w - column) // 2
        self.canvas.coords(self.window, self.left, 0)
        self.canvas.itemconfigure(self.window, width=column)
        body.update_idletasks()
        height = max(body.winfo_reqheight(), view_h)
        self.canvas.itemconfigure(self.window, height=height)
        self.canvas.configure(scrollregion=(0, 0, view_w, height))
        body.update_idletasks()
        cards = [(widget._card,) + self._place(widget) for widget in widgets if getattr(widget, '_card', None)]
        signature = (ui.theme, view_w, height, tuple(cards))
        fresh = signature != self.signature
        if fresh:
            self.picture = ui.wallpaper(self.origin, 0, view_w, height)
            for name, x, y, w, h in cards:
                ui.card(self.picture, name, x, y, w, h)
            self.signature = signature
            self.canvas.itemconfigure(self.behind, image=self.picture)
            self.under = self.slice(self.left, 0, column, height) if self.left else self.picture
            self.backdrop.configure(image=self.under)
            self.backdrop.lower()
        for widget in widgets:
            place = self._place(widget)
            if not fresh and getattr(widget, '_slice', None) == place:
                continue
            if hasattr(widget, 'paint_glass'):
                widget.paint_glass(self, place)
            elif isinstance(widget, tk.Frame):
                if not hasattr(widget, '_backdrop'):
                    widget._backdrop = tk.Label(widget, bd=0, highlightthickness=0)
                    widget._backdrop._glass = 'backdrop'
                    widget._backdrop.place(x=0, y=0, bordermode='outside')
                widget._picture = self.slice(*place)
                widget._backdrop.configure(image=widget._picture)
                widget._backdrop.lower()
            elif isinstance(widget, tk.Label):
                widget._picture = self.slice(*place)
                widget.configure(image=widget._picture)
            else:
                continue
            widget._slice = place


# ---- widgets ---------------------------------------------------------------------------------------------------------

class _Stateful:
    """Enabled/disabled kept in Python: Tk draws its own hatch over the picture of a disabled button."""
    _off = False

    def _setup_state(self):
        self._inside = self._down = self._focused = False
        for sequence in ('<ButtonPress-1>', '<ButtonRelease-1>', '<Key-space>', '<Key-Return>'):
            self.bind(sequence, self._guard)
        self.bind('<Enter>', lambda e: self._set(inside=True), add='+')
        self.bind('<Leave>', lambda e: self._set(inside=False), add='+')
        self.bind('<ButtonPress-1>', lambda e: self._set(down=True), add='+')
        self.bind('<ButtonRelease-1>', lambda e: self._set(down=False), add='+')
        self.bind('<FocusIn>', lambda e: self._set(focused=True), add='+')
        self.bind('<FocusOut>', lambda e: self._set(focused=False), add='+')

    def _guard(self, event):
        return 'break' if self._off else None

    def _set(self, **values):
        for key, value in values.items():
            setattr(self, '_' + key, value)
        self.refresh()

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        if not options:
            return super().configure()
        changed = 'state' in options
        if changed:
            self._off = str(options.pop('state')) == 'disabled'
        result = super().configure(**options) if options else None
        if 'text' in options:
            self._slice = None
            self.ui.schedule()
        if changed:
            super().configure(cursor='arrow' if self._off else 'hand2')
            self.refresh()
        return result
    config = configure

    def cget(self, key):
        return ('disabled' if self._off else 'normal') if key == 'state' else super().cget(key)
    __getitem__ = cget

    def _blank(self, size):
        """Give the widget its final size before the page is laid out."""
        if getattr(self, '_size', None) != size:
            self._size, self._slice = size, None
            self._empty = tk.PhotoImage(master=self.ui.app, width=size[0], height=size[1])
            # The size is asked for explicitly: Tk adds a few pixels of its own, and the picture covers those too.
            options = {'selectimage': self._empty} if isinstance(self, _Choice) else {}
            tk.Misc.configure(self, image=self._empty, width=size[0], height=size[1], **options)
            self._pictures = {}   # only now: Tk refuses any change to a widget whose picture was already freed

    def _inner(self):
        """Where the control itself sits inside the widget."""
        _, _, w, h = self._where
        width, height = min(w, self._size[0]), min(h, self._size[1])
        return (w - width) // 2, (h - height) // 2, width, height

    def paint_glass(self, surface, place):
        shown = self._pictures   # kept alive until the new ones are in place
        self._surface, self._where, self._pictures = surface, place, {}
        self.refresh()
        del shown


class GlassButton(_Stateful, tk.Button):
    HEIGHT = BUTTON[1]

    def __init__(self, ui, parent, text='', command=None, primary=False, size=11, pad=20):
        self.ui, self._primary, self._pad, self._command = ui, primary, pad, command
        super().__init__(parent, text=text, command=self._run, compound='center', bd=0, padx=0, pady=0, relief='flat',
                         overrelief='flat', highlightthickness=0, cursor='hand2', font=(FONT, size, 'bold' if primary else 'normal'))
        ink = 'ONRED' if primary else 'TEXT'
        ui.track(self, fg=ink, activeforeground=ink, bg='CARD', activebackground='CARD')
        self._pictures, self._surface = {}, None
        self._setup_state()

    def _run(self):
        if not self._off and self._command:
            self._command()

    def measure(self):
        text = str(self.cget('text'))
        self._blank((self.ui.font(str(self.cget('font'))).measure(text) + 2 * self._pad, self.HEIGHT))

    def refresh(self):
        if self._surface is None or self._surface.picture is None:
            return
        state = 'd' if self._off else 'p' if self._down and self._inside else 'h' if self._inside else 'n'
        key = (state, self._focused and not self._off)
        if key not in self._pictures:
            x, y, w, h = self._where
            picture = self._surface.slice(x, y, w, h)
            glass = '#%02x%02x%02x' % tuple(picture.get(0, 0)[:3])
            tk.Misc.configure(self, bg=glass, activebackground=glass)   # seen for a pixel when Tk nudges a pressed button
            inner = self._inner()
            self.ui.nine(picture, ('primary-' if self._primary else 'ghost-') + state, *inner, (16, 0, 16, 0))
            if key[1]:
                self.ui.nine(picture, 'ring', *inner, (16, 0, 16, 0))
            self._pictures[key] = picture
        ink = self.ui.color('DISABLED' if self._off else 'ONRED' if self._primary else 'TEXT')
        tk.Misc.configure(self, image=self._pictures[key], fg=ink, activeforeground=ink)


class ButtonRow(tk.Frame):
    """Buttons side by side that continue on the next line when a translation needs more room."""
    GAP = 10

    def __init__(self, ui, parent, width=690):
        super().__init__(parent)
        self._limit = width
        ui.track(self, bg='CARD')

    def measure(self):
        x = y = widest = tallest = 0
        for child in self.winfo_children():
            if not hasattr(child, 'measure'):
                continue
            child.measure()
            w, h = child.winfo_reqwidth(), child.winfo_reqheight()
            if x and x + w > self._limit:
                x, y = 0, y + h + 6
            child.place(x=x, y=y)
            x, widest, tallest = x + w + self.GAP, max(widest, x + w), y + h
        self.configure(width=widest, height=tallest)


class _Choice(_Stateful):
    """A switch or radio button: the picture carries the control, the text sits beside it."""
    SPRITE, BOX, TEXT_WIDTH = 'switch', SWITCH, 540

    def _build(self, ui, size):
        self.ui = ui
        ui.track(self, fg='TEXT', activeforeground='TEXT', bg='CARD', activebackground='CARD', selectcolor='CARD')
        self._pictures, self._surface = {}, None
        self._setup_state()

    OPTIONS = dict(indicatoron=False, compound='center', justify='left', wraplength=TEXT_WIDTH + 4, bd=0, padx=0, pady=0, relief='flat', offrelief='flat', overrelief='flat',
                   highlightthickness=0, cursor='hand2')

    def measure(self):
        # the text is centred over the picture: equal room on both sides keeps it right after the control
        font, lines = self.ui.font(str(self.cget('font'))), ['']
        for word in str(self.cget('text')).split():
            longer = (lines[-1] + ' ' + word).strip()
            if lines[-1] and font.measure(longer) > self.TEXT_WIDTH:
                lines.append(word)
            else:
                lines[-1] = longer
        self._blank((max(font.measure(line) for line in lines) + 2 * (self.BOX[0] + 12), max(self.BOX[1] + 8, font.metrics('linespace') * len(lines) + 8)))

    def refresh(self):
        if self._surface is None or self._surface.picture is None:
            return
        key = (self._off, self._focused and not self._off)
        if key not in self._pictures:
            x, y, w, h = self._where
            pair = []
            for state in ('off', 'on'):
                picture = self._surface.slice(x, y, w, h)
                sx, sy, sw, sh = SPRITES['%s-%s%s' % (self.SPRITE, state, '-d' if self._off else '')]
                _copy(picture, self.ui.sheet(), (sx, sy, sx + sw, sy + sh), self._inner()[0], (h - sh) // 2)
                if key[1]:   # a short underline marks the keyboard focus
                    picture.put(self.ui.color('GOLD'), to=(self.BOX[0] + 12, h - 3, w - self.BOX[0] - 12, h - 1))
                pair.append(picture)
            self._pictures[key] = pair
        off, on = self._pictures[key]
        ink = self.ui.color('DISABLED' if self._off else 'TEXT')
        # Windows draws a selected button's picture a pixel down and to the right. The strip it uncovers gets the colour
        # the glass has there, so it cannot be seen.
        glass = '#%02x%02x%02x' % tuple(off.get(off.width() // 2, 1)[:3])
        tk.Misc.configure(self, image=off, selectimage=on, fg=ink, activeforeground=ink, bg=glass, activebackground=glass, selectcolor=glass)


class GlassSwitch(_Choice, tk.Checkbutton):
    def __init__(self, ui, parent, text='', variable=None, command=None, size=11):
        super().__init__(parent, text=text, variable=variable, command=command or '', font=(FONT, size), **self.OPTIONS)
        self._build(ui, size)


class GlassRadio(_Choice, tk.Radiobutton):
    SPRITE, BOX = 'radio', RADIO

    def __init__(self, ui, parent, text='', variable=None, value=None, size=11):
        super().__init__(parent, text=text, variable=variable, value=value, font=(FONT, size), **self.OPTIONS)
        self._build(ui, size)


class GlassCanvas(tk.Canvas):
    """A canvas that shows the page behind its items."""

    def __init__(self, ui, parent, **options):
        super().__init__(parent, highlightthickness=0, bd=0, **options)
        ui.track(self, bg='CARD')
        self._behind = self.create_image(0, 0, anchor='nw')

    def paint_glass(self, surface, place):
        self._picture = surface.slice(*place)
        self.itemconfigure(self._behind, image=self._picture)


class GlassScale(GlassCanvas):
    """A slider for a DoubleVar between 0 and 1, with its value beside it."""
    WIDTH, LEFT, RIGHT, MIDDLE = 340, 10, 280, 16

    def __init__(self, ui, parent, variable, step=0.05):
        super().__init__(ui, parent, width=self.WIDTH, height=2 * self.MIDDLE, takefocus=1, cursor='hand2')
        self.ui, self.variable, self.step, self._off = ui, variable, step, False
        y = self.MIDDLE
        self._rail = self.create_line(self.LEFT, y, self.RIGHT, y, width=6, capstyle='round')
        self._done = self.create_line(self.LEFT, y, self.LEFT, y, width=6, capstyle='round')
        self._knob = self.create_oval(0, 0, 0, 0, width=2)
        self._text = self.create_text(self.RIGHT + 18, y, anchor='w', font=(FONT, 11, 'bold'))
        for sequence in ('<Button-1>', '<B1-Motion>'):
            self.bind(sequence, self._drag)
        for sequence, amount in (('<Left>', -1), ('<Right>', 1), ('<Down>', -1), ('<Up>', 1)):
            self.bind(sequence, lambda event, a=amount: self._move(variable.get() + a * step))
        self.bind('<FocusIn>', lambda e: self.draw()); self.bind('<FocusOut>', lambda e: self.draw())
        variable.trace_add('write', lambda *_: self.draw())
        ui.listeners.append(self.draw)
        self.draw()

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        if 'state' in options:
            self._off = options.pop('state') == 'disabled'
            self.draw()
        return super().configure(**options) if options or cnf is None else None
    config = configure

    def cget(self, key):
        return ('disabled' if self._off else 'normal') if key == 'state' else super().cget(key)
    __getitem__ = cget

    def _drag(self, event):
        self.focus_set()
        self._move((event.x - self.LEFT) / (self.RIGHT - self.LEFT))

    def _move(self, value):
        if not self._off:
            self.variable.set(round(round(max(0.0, min(1.0, value)) / self.step) * self.step, 4))

    def draw(self):
        try:
            value, color, y = max(0.0, min(1.0, self.variable.get())), self.ui.color, self.MIDDLE
            x = self.LEFT + (self.RIGHT - self.LEFT) * value
            self.itemconfigure(self._rail, fill=color('EDGE'))
            self.coords(self._done, self.LEFT, y, x, y)
            self.itemconfigure(self._done, fill=color('DISABLED' if self._off else 'RED'))
            self.coords(self._knob, x - 9, y - 9, x + 9, y + 9)
            focused = self.focus_get() is self
            self.itemconfigure(self._knob, fill='#ffffff', outline=color('GOLD' if focused else 'DISABLED' if self._off else 'RED'))
            self.itemconfigure(self._text, text='%.2f' % value, fill=color('DISABLED' if self._off else 'TEXT'))
        except (tk.TclError, KeyError):
            pass   # closing


class NavButton(tk.Button):
    """A sidebar entry. The Tk button is the (never shown) model; the pictures live on the sidebar's canvas.
    `sprites` = the pictures used while chosen, under the mouse and at rest (None: nothing)."""

    def __init__(self, ui, canvas, x, y, text, command, icon=None, sprites=('nav-on', 'nav-h', 'nav-n'), size=10, anchor='w'):
        super().__init__(canvas, text=text, command=command)
        self.ui, self._cv, self._x, self._y, self._icon_name, self._sprites = ui, canvas, x, y, icon, sprites
        self._bw, self._bh = SPRITES[sprites[0]][2:]
        self._selected, self._look = False, 'n'
        self._pill = canvas.create_image(x, y, anchor='nw')
        middle = y + (self._bh - 3) // 2
        self._icon = canvas.create_image(x + 7, middle, anchor='w')
        left = x + (self._bw // 2 if anchor == 'center' else 32 if icon else 13)
        self._shadow, self._label = (canvas.create_text(left, middle + drop, anchor=anchor, text=text, font=(FONT, size, 'bold')) for drop in (1, 0))
        ui.listeners.append(self.draw)
        self.draw()

    def move(self, y):
        for item in (self._pill, self._icon, self._shadow, self._label):
            self._cv.move(item, 0, y - self._y)
        self._y = y

    def contains(self, px, py):
        return self._x <= px < self._x + self._bw and self._y <= py < self._y + self._bh

    def enabled(self):
        return str(self['state']) != 'disabled'

    def look(self, which):
        self._look = which
        self.draw()

    def select(self, selected):
        self._selected = selected
        self.draw()

    def _picture(self):
        """(sprite, ink) for the present state."""
        chosen, over, rest = self._sprites
        if self._selected:
            return chosen, 'ONRED' if chosen == 'nav-on' else 'TEXT'
        return over if self._look in 'hp' else rest, 'TEXT'

    def draw(self):
        sprite, ink = self._picture()
        self._cv.itemconfigure(self._pill, image=self.ui.sprite(sprite) if sprite else '')
        if self._icon_name:
            self._cv.itemconfigure(self._icon, image=self.ui.sprite('icon-' + self._icon_name))
        self._cv.itemconfigure(self._label, fill=self.ui.color(ink))
        self._cv.itemconfigure(self._shadow, fill=self.ui.color('INKSHADOW') if ink != 'ONRED' else '#3d0912')

    def configure(self, cnf=None, **options):
        result = super().configure(cnf, **options) if (cnf or options) else super().configure()
        if hasattr(self, '_label'):
            if 'text' in options:
                for item in (self._shadow, self._label):
                    self._cv.itemconfigure(item, text=options['text'])
            if 'state' in options:
                self.look('n')
        return result
    config = configure


class PlayButton(NavButton):
    """The big button of the sidebar: crimson when the game can start, slate while it still has to be installed."""

    def __init__(self, ui, canvas, x, y, text, command):
        self._kind = 'install'
        super().__init__(ui, canvas, x, y, text, command, sprites=('play-install-n',) * 3, size=12, anchor='center')

    def kind(self, kind):
        self._kind = kind
        self.draw()

    def _picture(self):
        return 'play-%s-%s' % (self._kind, 'd' if not self.enabled() else self._look), 'ONRED'


class ScrollThumb(tk.Frame):
    """A slim thumb floating over the page's right edge; hidden while everything fits."""

    def __init__(self, ui, canvas):
        super().__init__(canvas, width=6, cursor='arrow')
        self.canvas, self._first, self._span = canvas, 0.0, 1.0
        ui.track(self, bg='THUMB')
        canvas.configure(yscrollcommand=self.set)
        self.bind('<ButtonPress-1>', lambda event: setattr(self, '_grab', (event.y_root, self._first)))
        self.bind('<B1-Motion>', self._drag)

    def set(self, first, last):
        self._first, self._span = float(first), float(last) - float(first)
        if self._span >= 0.999:
            self.place_forget()
        else:
            self.place(relx=1.0, x=-10, rely=self._first, relheight=max(0.06, self._span), anchor='nw', width=6)
            self.lift()

    def _drag(self, event):
        start, first = self._grab
        self.canvas.yview_moveto(first + (event.y_root - start) / max(1, self.canvas.winfo_height()))


class ProgressTrack:
    """The Android app's progress bar, drawn on a canvas: filled up to a share, or a moving piece while the size is unknown."""
    STOPS = ((0xC8, 0x32, 0x46), (0xD9, 0xA6, 0x48), (0xF5, 0xD4, 0x7A))
    TRACK, EDGE, HEIGHT = '#0a0c12', '#3e4554', 8

    def __init__(self, canvas):
        self.canvas, self.share, self.width, self.step, self._timer, self.shown = canvas, None, 0, 0, None, False
        line = dict(capstyle='round', state='hidden')
        self.edge = canvas.create_line(0, 0, 0, 0, width=self.HEIGHT + 2, fill=self.EDGE, **line)
        self.fill = canvas.create_image(0, 0, anchor='w', state='hidden')
        self.covers = [canvas.create_line(0, 0, 0, 0, width=self.HEIGHT, fill=self.TRACK, capstyle=end, state='hidden') for end in ('butt', 'butt')]
        self.end = canvas.create_oval(0, 0, 0, 0, fill=self.TRACK, outline='', state='hidden')
        self.items = (self.edge, self.fill, *self.covers, self.end)
        canvas.bind('<Destroy>', lambda event: self._stop_timer(), add='+')

    def place(self, left, right, y):
        self.left, self.y = left, y
        if right - left != self.width and right - left > 20:
            self.width = right - left
            row = []
            for x in range(self.width):
                at = x / (self.width - 1) * 2
                first, last = self.STOPS[int(min(at, 1))], self.STOPS[int(min(at, 1)) + 1]
                row.append('#%02x%02x%02x' % tuple(round(a + (b - a) * (at - int(min(at, 1)))) for a, b in zip(first, last)))
            self.picture = tk.PhotoImage(master=self.canvas, width=self.width, height=self.HEIGHT)
            for y_row, cut in enumerate((3, 1, 1, 0, 0, 1, 1, 3)):   # rounded ends
                self.picture.put('{' + ' '.join(row[cut:self.width - cut]) + '}', to=(cut, y_row))
            self.canvas.itemconfigure(self.fill, image=self.picture)
        self.draw()

    def draw(self):
        if self.width < 20:
            return
        left, right, y = self.left, self.left + self.width, self.y
        if self.share is None:
            piece = self.width // 4
            start = self.step % (self.width + piece) - piece
            shown = max(0, start), min(self.width, start + piece)
        else:
            shown = 0, round(self.width * self.share)
        self.canvas.coords(self.edge, left + 3, y, right - 3, y)
        self.canvas.coords(self.fill, left, y)
        half = self.HEIGHT // 2
        for cover, (a, b) in zip(self.covers, ((left + 1, left + shown[0]), (left + shown[1], right - half))):
            self.canvas.coords(cover, a, y, max(a, b), y)
            self.canvas.itemconfigure(cover, state='normal' if self.shown and b > a else 'hidden')
        self.canvas.coords(self.end, right - self.HEIGHT, y - half, right, y + half)
        self.canvas.itemconfigure(self.end, state='normal' if self.shown and shown[1] < self.width - half else 'hidden')

    def colors(self, track, edge):
        self.canvas.itemconfigure(self.edge, fill=edge)
        for item in (*self.covers, self.end):
            self.canvas.itemconfigure(item, fill=track)

    def show(self, share=None):
        """share 0..1, or None = working, nobody knows how much is left."""
        self.share = None if share is None else min(1.0, max(0.0, share))
        if not self.shown:
            self.shown = True
            for item in (self.edge, self.fill):
                self.canvas.itemconfigure(item, state='normal')
        self.draw()
        if self.share is None and self._timer is None:
            self._tick()

    def hide(self):
        self.shown = False
        self._stop_timer()
        for item in self.items:
            self.canvas.itemconfigure(item, state='hidden')

    def _stop_timer(self):
        if self._timer is not None:
            self.canvas.after_cancel(self._timer)
            self._timer = None

    def _tick(self):
        self._timer = None
        try:
            if self.shown and self.share is None and self.canvas.winfo_exists():
                self.step += 7
                self.draw()
                self._timer = self.canvas.after(30, self._tick)
        except tk.TclError:
            pass   # window closed


class StatusBar(tk.Canvas):
    """The floating bar at the bottom: a line of text and, while something runs, how far it is."""
    HEIGHT = BAR_HEIGHT + 24

    def __init__(self, ui, parent, variable, origin):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, bd=0)
        self.ui, self.variable, self.origin, self._size, self._amount = ui, variable, origin, None, ''
        ui.track(self, bg='BG')
        self._behind = self.create_image(0, 0, anchor='nw')
        self._text = self.create_text(44, 6 + BAR_HEIGHT // 2, anchor='w', font=(FONT, 10))
        self._share = self.create_text(0, 0, anchor='e', font=(FONT, 10, 'bold'))
        self.track = ProgressTrack(self)
        variable.trace_add('write', lambda *_: self.draw())
        ui.listeners.append(self.draw)
        self.bind('<Configure>', lambda event: self.draw())

    def draw(self):
        try:
            w, top = self.winfo_width(), self.winfo_y()
            if w < 80:
                return
            size = (self.ui.theme, w, top)
            if size != self._size:
                self._size = size
                self._picture = self.ui.wallpaper(self.origin, top, w, self.HEIGHT)
                self._bar(w)
                self.itemconfigure(self._behind, image=self._picture)
            middle = 6 + BAR_HEIGHT // 2
            text = tk.StringVar.get(self.variable)
            if not self.track.shown:
                self.coords(self._text, 44, middle)
                self.itemconfigure(self._share, state='hidden')
                self.itemconfigure(self._text, text=text, fill=self.ui.color('MUTED'), width=w - 100)
                return
            self.coords(self._text, 44, middle - 8)
            self.coords(self._share, w - 44, middle - 8)
            self.itemconfigure(self._share, text=self._amount, fill=self.ui.color('GOLD'), state='normal')
            room = w - 100 - (self.bbox(self._share)[2] - self.bbox(self._share)[0] if self._amount else 0)
            self.itemconfigure(self._text, text=text, fill=self.ui.color('TEXT'), width=0)
            while len(text) > 8 and self.bbox(self._text)[2] - 44 > room:   # one line: the bar is right below
                text = text[:-6].rstrip() + '…'
                self.itemconfigure(self._text, text=text)
            self.track.colors(*(('#0a0c12', '#3e4554') if self.ui.theme == 'dark' else ('#d6d8e2', '#9aa1b0')))
            self.track.place(44, w - 44, middle + 12)
        except tk.TclError:
            pass

    def _bar(self, w):
        # the sprite is taller than the canvas: its shadow margins are cut at the canvas edges
        layer = tk.PhotoImage(master=self.ui.app, width=w - 48 + 2 * MARGIN, height=BAR_HEIGHT + 2 * MARGIN)
        self.ui.nine(layer, 'bar', 0, 0, layer.width(), layer.height(), CORNERS['bar'])
        cut = MARGIN - 6
        _copy(self._picture, layer, (0, cut, layer.width(), min(layer.height(), cut + self.HEIGHT)), 24 - MARGIN, 0)

    def start(self):
        self.show(0, 0)

    def show(self, done, total, unit=''):
        """How far the work is; total 0 = working, nobody knows how much is left."""
        from stage_progress import amount
        share = min(1.0, done / total) if total else None
        text = amount(done, total, unit)
        self._amount = '%d%%  •  %s' % (share * 100, text) if total else text
        self.track.show(share)
        self.draw()

    def stop(self):
        self.track.hide()
        self._amount = ''
        self.draw()


def dark_title_bar(window, dark):
    """Match the Windows title bar to the theme; ignored where Windows does not support it."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(value), ctypes.sizeof(value))
    except (OSError, AttributeError, tk.TclError):
        pass
