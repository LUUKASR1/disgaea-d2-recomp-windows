"""Generate the launcher's theme: wallpapers and the sprite sheets of cards, buttons, switches and icons.

The shapes and colours are those of the Android app (MainActivity.java: gothicCard, chunkyLayers and paneTitle), so both
launchers look the same: obsidian cards with a brushed silver edge and gold diamonds, bevelled buttons, crimson and gold.

    python tools/make_glass_art.py

Everything is drawn from shapes (no game art, no fonts). Needs Pillow and numpy; not part of the build. The layout of the
sheets is windows/glass_sprites.py, which the launcher reads too.
"""
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows'))
from glass_sprites import (BAR_HEIGHT, BUTTON, CARD, CUP, ICON, MARGIN, NAV, NAV_ICONS, PLAY, RADIO, RULE, SEGMENT, SHEET, SPRITES,  # noqa: E402
                           SWITCH, TRACK, WALL)

OUT = ROOT / 'windows/assets'
S = 4  # supersampling

GOLD, GOLD_RIM = (217, 166, 72), (242, 200, 100)
THEMES = {
    'dark': dict(
        wall=((20, 24, 36), (11, 13, 20), (30, 19, 29)),
        card=((17, 20, 30, 222), (10, 12, 18, 222)), silver=(180, 188, 201, 255), inner=(62, 69, 84, 153),
        notice=((58, 42, 18, 236), (30, 21, 12, 236)), shadow=(0, 0, 0, 120),
        slab=(9, 10, 14, 255), stroke=(143, 151, 166, 255), gloss=38,
        ghost=((46, 52, 66), (27, 31, 41)), nav=((34, 38, 49), (21, 24, 33)), install=((79, 89, 110), (50, 57, 71)),
        switch_off=(62, 69, 84, 255), icon=(158, 166, 181), track=(10, 12, 18, 200), rule=((217, 166, 72), (108, 116, 132))),
    'light': dict(
        wall=((250, 249, 252), (236, 234, 242), (246, 236, 239)),
        card=((255, 255, 255, 232), (246, 244, 250, 232)), silver=(139, 146, 162, 255), inner=(205, 201, 214, 200),
        notice=((255, 246, 222, 240), (252, 234, 196, 240)), shadow=(60, 50, 80, 60),
        slab=(168, 163, 180, 255), stroke=(139, 146, 162, 255), gloss=150,
        ghost=((255, 255, 255), (226, 223, 233)), nav=((255, 255, 255), (230, 227, 236)), install=((120, 130, 152), (84, 93, 112)),
        switch_off=(176, 172, 188, 255), icon=(84, 78, 100), track=(216, 212, 224, 220), rule=((190, 136, 36), (139, 146, 162))),
}
PRIMARY, SELECTED = ((200, 50, 70), (124, 24, 40)), ((163, 38, 56), (95, 19, 32))


def wallpaper(theme):
    """A quiet diagonal gradient of three colours."""
    w, h = WALL
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    place = ((xx / (w - 1) + yy / (h - 1)) / 2)[..., None]
    first, middle, last = (np.array(c, np.float32) for c in theme['wall'])
    img = np.where(place < 0.5, first + (middle - first) * place * 2, middle + (last - middle) * (place * 2 - 1))
    # an ordered 4x4 pattern of less than one level hides the banding and still packs well
    pattern = np.array(((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5)), np.float32) / 16
    return Image.fromarray(np.clip(img + pattern[np.mgrid[0:h, 0:w][0] % 4, np.mgrid[0:h, 0:w][1] % 4][..., None], 0, 255).astype(np.uint8), 'RGB')


def mask(size, box, radius):
    big = Image.new('L', (size[0] * S, size[1] * S), 0)
    ImageDraw.Draw(big).rounded_rectangle([v * S for v in box[:2]] + [v * S - 1 for v in box[2:]], radius * S, fill=255)
    return big.resize(size, Image.LANCZOS)


def ramp(size, top, low, start=0, end=None):
    """A vertical alpha ramp from `top` to `low` between two rows."""
    end = size[1] if end is None else end
    column = np.clip((np.arange(size[1]) - start) / max(1, end - start), 0, 1)
    values = (top + (low - top) * column).astype(np.uint8)
    return Image.fromarray(np.repeat(values[:, None], size[0], 1), 'L')


def flat(size, color, alpha):
    img = Image.new('RGBA', size, tuple(color[:3]) + (0,))
    img.putalpha(alpha)
    return img


def scaled(alpha, factor):
    return alpha.point(lambda v: round(v * factor))


def rim(size, box, radius, width=1.0):
    x0, y0, x1, y1 = box
    return ImageChops.subtract(mask(size, box, radius), mask(size, (x0 + width, y0 + width, x1 - width, y1 - width), radius - width))


def gradient(size, top, low, start=0, end=None):
    """A picture going from `top` to `low` (RGB or RGBA) between two rows."""
    end = size[1] if end is None else end
    column = np.clip((np.arange(size[1]) - start) / max(1, end - start - 1), 0, 1)[:, None]
    top, low = (np.array(tuple(c) + (255,) * (4 - len(c)), np.float32) for c in (top, low))
    rows = (top + (low - top) * column + 0.5).astype(np.uint8)
    return Image.fromarray(np.repeat(rows[:, None, :], size[0], 1), 'RGBA')


def cut(img, shape):
    """Keep only the part of a picture inside a mask."""
    img.putalpha(ImageChops.multiply(img.getchannel('A'), shape))
    return img


def gothic(size, box, radius, theme, fill, corners=True):
    """Android's gothicCard: gradient body, silver edge, a thin inner line and a gold diamond on each corner."""
    x0, y0, x1, y1 = box
    body = mask(size, box, radius)
    img = Image.new('RGBA', size, (0, 0, 0, 0))
    blur = mask(size, (x0 + 1, y0 + 4, x1 - 1, y1 + 4), radius).filter(ImageFilter.GaussianBlur(5))
    img.alpha_composite(flat(size, theme['shadow'], scaled(ImageChops.multiply(blur, ImageChops.invert(body)), theme['shadow'][3] / 255)))
    # the middle of the sprite repeats: the gradient has to end inside the top corner
    img.alpha_composite(cut(gradient(size, fill[0], fill[1], y0, min(y1, y0 + 38)), body))
    img.alpha_composite(flat(size, theme['inner'], scaled(rim(size, (x0 + 3, y0 + 3, x1 - 3, y1 - 3), radius - 3, 1), theme['inner'][3] / 255)))
    img.alpha_composite(flat(size, theme['silver'], rim(size, box, radius, 1.5)))
    if corners:
        def paint(d):
            for cx in (x0 + 5, x1 - 5):
                for cy in (y0 + 5, y1 - 5):
                    d.polygon([v * S for v in (cx, cy - 4, cx + 4, cy, cx, cy + 4, cx - 4, cy)], fill=GOLD + (255,))
        img.alpha_composite(draw_big(size, paint))
    return img


def bevel(size, colors, theme, state='n', gold=False):
    """Android's chunkyLayers: a dark slab under a gradient face with a silver edge; gold while chosen."""
    w, h = size
    top, low = colors
    if state == 'h':
        top, low = (tuple(min(255, round(v * 1.14 + 6)) for v in c) for c in colors)
    drop, lift = (2, 1) if state == 'p' else (0, 3)
    face = (0, drop, w, h - lift)
    img = flat(size, theme['slab'], mask(size, (0, 3, w, h), 8))
    img.alpha_composite(cut(gradient(size, top, low, face[1], face[3]), mask(size, face, 8)))
    img.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(mask(size, (3, drop + 2, w - 3, drop + 16), 6),
                                                                      ramp(size, theme['gloss'], 0, drop + 2, drop + 16))))
    edge = GOLD_RIM + (255,) if gold else theme['stroke']
    img.alpha_composite(flat(size, edge, rim(size, face, 8, 2 if gold else 1)))
    return fade(img, 0.45) if state == 'd' else img


def rule(theme):
    first, second = theme['rule']
    img = Image.new('RGBA', RULE)
    for x in range(RULE[0]):
        place = x / (RULE[0] - 1)
        color = (tuple(round(a + (b - a) * place * 2) for a, b in zip(first, second)) + (255,) if place < 0.5 else
                 second + (round(255 * (2 - place * 2)),))
        for y in range(RULE[1]):
            img.putpixel((x, y), color)
    return img


def draw_big(size, painter):
    big = Image.new('RGBA', (size[0] * S, size[1] * S), (0, 0, 0, 0))
    painter(ImageDraw.Draw(big))
    return big.resize(size, Image.LANCZOS)


def fade(img, factor):
    img.putalpha(scaled(img.getchannel('A'), factor))
    return img


def switch(on, theme, disabled):
    w, h = SWITCH

    def paint(d):
        body = PRIMARY[0] + (255,) if on else theme['switch_off']
        d.rounded_rectangle([S, S, (w - 1) * S, (h - 1) * S], h * S // 2, fill=body, outline=theme['stroke'], width=S)
        cx, r = (w - h / 2 if on else h / 2) * S, (h / 2 - 4) * S
        d.ellipse([cx - r, h * S / 2 - r, cx + r, h * S / 2 + r], fill=(255, 255, 255, 255))
    return fade(draw_big(SWITCH, paint), 0.45 if disabled else 1)


def radio(on, theme, disabled):
    w, h = RADIO

    def paint(d):
        d.ellipse([2 * S, 2 * S, (w - 2) * S, (h - 2) * S], fill=theme['switch_off'], outline=(PRIMARY[0] if on else theme['icon']) + (255,), width=2 * S)
        if on:
            d.ellipse([7 * S, 7 * S, (w - 7) * S, (h - 7) * S], fill=PRIMARY[0] + (255,))
    return fade(draw_big(RADIO, paint), 0.45 if disabled else 1)


def icon(name, color):
    c, line = color + (255,), round(1.9 * S)

    def paint(d):
        def p(*values):
            return [v * S for v in values]
        if name == 'sun':
            d.ellipse(p(7, 7, 15, 15), fill=c)
            for k in range(8):
                x, y = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
                d.line(p(11 + x * 6, 11 + y * 6, 11 + x * 8.6, 11 + y * 8.6), fill=c, width=line)
        elif name == 'moon':
            d.ellipse(p(4, 3.5, 18, 17.5), fill=c)
            d.ellipse(p(8.5, 1, 21, 13.5), fill=(0, 0, 0, 0))
    return draw_big((ICON, ICON), paint)


CUPS = {'P': ((214, 236, 255), (108, 158, 214)), 'G': ((255, 224, 120), (206, 142, 22)), 'S': ((238, 242, 247), (138, 150, 166)),
        'B': ((236, 168, 112), (150, 86, 44))}


def cup(grade):
    """A trophy cup in the metal of its grade."""
    light, dark = CUPS[grade]

    def shape(d):
        def p(*xy):
            return [v * S for v in xy]
        full = (255, 255, 255, 255)
        d.polygon(p(8, 3, 22, 3, 21.6, 10, 19.4, 14.6, 16.4, 17.2, 13.6, 17.2, 10.6, 14.6, 8.4, 10), fill=full)
        d.arc(p(3.2, 3.8, 11.6, 13.4), 80, 280, fill=full, width=int(2 * S))
        d.arc(p(18.4, 3.8, 26.8, 13.4), 260, 100, fill=full, width=int(2 * S))
        d.rectangle(p(13.9, 16.6, 16.1, 21.6), fill=full)
        d.polygon(p(11.2, 21.4, 18.8, 21.4, 20.4, 24, 9.6, 24), fill=full)
        d.rounded_rectangle(p(8, 24, 22, 27), 1.2 * S, fill=full)
    alpha = draw_big((CUP, CUP), shape).getchannel('A')
    column = np.linspace(0, 1, CUP)[None, :, None]
    colors = np.repeat(np.array(light) + (np.array(dark) - np.array(light)) * column, CUP, 0)
    img = Image.fromarray(colors.astype(np.uint8), 'RGB').convert('RGBA')
    img.putalpha(alpha)
    return img


def sheet(theme):
    img = Image.new('RGBA', SHEET, (0, 0, 0, 0))

    def put(name, picture):
        x, y, w, h = SPRITES[name]
        assert picture.size == (w, h), (name, picture.size, (w, h))
        img.paste(picture, (x, y))

    box = (MARGIN, MARGIN, CARD - MARGIN, CARD - MARGIN)
    put('card', gothic((CARD, CARD), box, 10, theme, theme['card']))
    put('notice', gothic((CARD, CARD), box, 10, theme, theme['notice']))
    put('bar', gothic((CARD, BAR_HEIGHT + 2 * MARGIN), (MARGIN, MARGIN, CARD - MARGIN, MARGIN + BAR_HEIGHT), 10, theme, theme['card']))
    for state in 'nhpd':
        put('primary-' + state, bevel(BUTTON, PRIMARY, theme, state))
        put('ghost-' + state, bevel(BUTTON, theme['ghost'], theme, state))
        put('play-ready-' + state, bevel(PLAY, PRIMARY, theme, state, gold=True))
        put('play-install-' + state, bevel(PLAY, theme['install'], theme, state, gold=True))
    put('ring', flat(BUTTON, GOLD_RIM, rim(BUTTON, (0, 0, BUTTON[0], BUTTON[1] - 3), 8, 2)))
    for on in (False, True):
        for disabled in (False, True):
            suffix = ('on' if on else 'off') + ('-d' if disabled else '')
            put('switch-' + suffix, switch(on, theme, disabled))
            put('radio-' + suffix, radio(on, theme, disabled))
    put('nav-on', bevel(NAV, SELECTED, theme))
    put('nav-n', bevel(NAV, theme['nav'], theme))
    put('nav-h', bevel(NAV, theme['nav'], theme, 'h', gold=True))
    put('track', flat(TRACK, theme['track'], scaled(mask(TRACK, (0, 0) + TRACK, 8), theme['track'][3] / 255)))
    put('segment', bevel(SEGMENT, theme['ghost'], theme, gold=True))
    put('rule', rule(theme))
    for name in NAV_ICONS:
        put('icon-' + name, icon(name, theme['icon']))
        put('icon-%s-on' % name, icon(name, (255, 255, 255)))
    for grade in CUPS:
        put('cup-' + grade, cup(grade))
    return img


def main():
    for name, theme in THEMES.items():
        wallpaper(theme).save(OUT / ('wall-%s.png' % name), optimize=True)
        sheet(theme).save(OUT / ('glass-%s.png' % name), optimize=True)
    print('glass theme written')


if __name__ == '__main__':
    main()
