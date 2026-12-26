"""Generate the launcher's glass theme: soft wallpapers and the sprite sheets of cards, buttons, switches and icons.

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
from glass_sprites import BAR_HEIGHT, BUTTON, CARD, CUP, ICON, MARGIN, NAV, NAV_ICONS, RADIO, SEGMENT, SHEET, SPRITES, SWITCH, WALL  # noqa: E402

OUT = ROOT / 'windows/assets'
S = 4  # supersampling

THEMES = {
    'dark': dict(
        wall=((30, 20, 58), (13, 9, 27)),
        glows=(((0.86, 0.06), 0.52, (196, 44, 104), 0.50), ((0.08, 0.78), 0.55, (92, 58, 214), 0.52),
               ((0.60, 0.92), 0.46, (34, 96, 190), 0.34), ((0.36, 0.10), 0.34, (128, 74, 214), 0.30)),
        fill=(255, 255, 255, 20), sheen=26, rim=(255, 255, 255), rim_top=96, rim_low=26, hair=None,
        shadow=(4, 2, 14, 120), notice=(255, 184, 72, 34), notice_rim=(255, 196, 96),
        ghost=((255, 255, 255, 30), (255, 255, 255, 52), (255, 255, 255, 18), (255, 255, 255, 12)), ghost_rim=(70, 110, 50, 24),
        switch_off=(255, 255, 255, 46), knob=(255, 255, 255), icon=(205, 197, 232), track=(0, 0, 0, 70)),
    'light': dict(
        wall=((244, 240, 254), (226, 234, 251)),
        glows=(((0.86, 0.06), 0.52, (255, 176, 200), 0.62), ((0.08, 0.78), 0.55, (190, 176, 255), 0.62),
               ((0.60, 0.92), 0.46, (160, 208, 255), 0.55), ((0.36, 0.10), 0.34, (224, 206, 255), 0.55)),
        fill=(255, 255, 255, 150), sheen=60, rim=(255, 255, 255), rim_top=255, rim_low=190, hair=(96, 78, 160, 46),
        shadow=(70, 52, 140, 62), notice=(255, 236, 190, 190), notice_rim=(240, 160, 30),
        ghost=((255, 255, 255, 170), (255, 255, 255, 235), (232, 226, 250, 220), (255, 255, 255, 80)), ghost_rim=(255, 255, 255, 160),
        switch_off=(92, 84, 140, 90), knob=(255, 255, 255), icon=(84, 78, 128), track=(92, 78, 160, 34)),
}
RED_TOP, RED_LOW = (255, 92, 122), (208, 34, 82)


def wallpaper(theme):
    w, h = WALL
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    top, low = (np.array(c, np.float32) for c in theme['wall'])
    img = top + (low - top) * (yy / (h - 1))[..., None]
    for (cx, cy), radius, color, strength in theme['glows']:
        distance = np.hypot(xx - cx * w, yy - cy * h) / (radius * w)
        weight = np.clip(1 - distance, 0, 1)
        weight = weight * weight * (3 - 2 * weight) * strength
        img += (np.array(color, np.float32) - img) * weight[..., None]
    # one level of ordered noise hides the banding of the soft gradients
    noise = (np.random.default_rng(2).random((h, w, 1), np.float32) - 0.5) * 1.0
    return Image.fromarray(np.clip(img + noise + 0.5, 0, 255).astype(np.uint8), 'RGB')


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


def glass(size, box, radius, theme, fill, rim_color, rim_top, rim_low, shadow=True):
    body = mask(size, box, radius)
    img = Image.new('RGBA', size, (0, 0, 0, 0))
    if shadow:
        blur = mask(size, (box[0] + 2, box[1] + 5, box[2] - 2, box[3] + 5), radius).filter(ImageFilter.GaussianBlur(7))
        img.alpha_composite(flat(size, theme['shadow'], scaled(ImageChops.multiply(blur, ImageChops.invert(body)), theme['shadow'][3] / 255)))
    # frosted body, brighter in a short band at the top
    img.alpha_composite(flat(size, fill, scaled(body, fill[3] / 255)))
    sheen = ramp(size, theme['sheen'], 0, box[1], box[1] + 30)
    img.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(body, sheen)))
    if theme['hair']:
        outer = ImageChops.subtract(mask(size, (box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1), radius + 1), body)
        img.alpha_composite(flat(size, theme['hair'], scaled(outer, theme['hair'][3] / 255)))
    edge = ramp(size, rim_top, rim_low, box[1], box[1] + 34)
    img.alpha_composite(flat(size, rim_color, ImageChops.multiply(rim(size, box, radius, 1.2), edge)))
    return img


def button(kind, state, theme):
    size, box, radius = BUTTON, (1, 1, BUTTON[0] - 1, BUTTON[1] - 1), 12
    if kind == 'ghost':
        index = 'nhpd'.index(state)
        fill = theme['ghost'][index]
        img = flat(size, fill, scaled(mask(size, box, radius), fill[3] / 255))
        if theme['hair'] and state != 'd':
            img.alpha_composite(flat(size, theme['hair'], scaled(rim(size, (0, 0, size[0], size[1]), radius + 1), 0.35)))
        img.alpha_composite(flat(size, (255, 255, 255), scaled(rim(size, box, radius, 1.2), theme['ghost_rim'][min(index, len(theme['ghost_rim']) - 1)] / 255)))
        return img
    column = np.linspace(0, 1, size[1])[:, None, None]
    colors = np.array(RED_TOP) + (np.array(RED_LOW) - np.array(RED_TOP)) * column
    factor = {'n': 1.0, 'h': 1.10, 'p': 0.86, 'd': 1.0}[state]
    if state == 'd':
        gray = colors.mean(2, keepdims=True)
        colors = gray + (colors - gray) * 0.18
    body = Image.fromarray(np.clip(np.repeat(colors, size[0], 1) * factor, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
    body.putalpha(scaled(mask(size, box, radius), 0.42 if state == 'd' else 1))
    if state != 'd':
        body.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(mask(size, (3, 3, size[0] - 3, 20), 9), ramp(size, 64, 10, 3, 20))))
        body.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(rim(size, box, radius, 1.2), ramp(size, 150, 30))))
    return body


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
        body = RED_LOW + (255,) if on else theme['switch_off']
        d.rounded_rectangle([S, S, (w - 1) * S, (h - 1) * S], h * S // 2, fill=body, outline=(255, 255, 255, 70), width=S)
        cx, r = (w - h / 2 if on else h / 2) * S, (h / 2 - 4) * S
        d.ellipse([cx - r, h * S / 2 - r, cx + r, h * S / 2 + r], fill=theme['knob'] + (255,))
    return fade(draw_big(SWITCH, paint), 0.45 if disabled else 1)


def radio(on, theme, disabled):
    w, h = RADIO

    def paint(d):
        d.ellipse([2 * S, 2 * S, (w - 2) * S, (h - 2) * S], fill=theme['switch_off'], outline=(RED_LOW if on else theme['icon']) + (255,), width=2 * S)
        if on:
            d.ellipse([7 * S, 7 * S, (w - 7) * S, (h - 7) * S], fill=RED_LOW + (255,))
    return fade(draw_big(RADIO, paint), 0.45 if disabled else 1)


def icon(name, color):
    c, line = color + (255,), round(1.9 * S)

    def paint(d):
        def p(*values):
            return [v * S for v in values]
        if name == 'home':
            d.line(p(3, 11, 11, 4, 19, 11), fill=c, width=line, joint='curve')
            d.line(p(5.5, 10, 5.5, 18.5, 16.5, 18.5, 16.5, 10), fill=c, width=line, joint='curve')
            d.rectangle(p(9.5, 13.5, 12.5, 18.5), fill=c)
        elif name == 'news':
            for cx, cy, r in ((9.5, 12, 8), (17, 5, 4)):
                points = []
                for k in range(8):
                    angle, reach = k * math.pi / 4, r if k % 2 == 0 else r * 0.32
                    points.append(((cx + math.sin(angle) * reach) * S, (cy - math.cos(angle) * reach) * S))
                d.polygon(points, fill=c)
        elif name == 'video':
            d.rounded_rectangle(p(2.5, 4, 19.5, 15), 2 * S, outline=c, width=line)
            d.line(p(7, 18.5, 15, 18.5), fill=c, width=line)
            d.line(p(11, 15, 11, 18.5), fill=c, width=line)
        elif name == 'pad':
            d.rounded_rectangle(p(2, 6, 20, 16.5), 5.2 * S, outline=c, width=line)
            d.line(p(7, 9, 7, 13.4), fill=c, width=line)
            d.line(p(4.8, 11.2, 9.2, 11.2), fill=c, width=line)
            d.ellipse(p(13, 11.4, 15.2, 13.6), fill=c)
            d.ellipse(p(15.4, 8.8, 17.6, 11), fill=c)
        elif name == 'tools':
            d.line(p(11, 3, 11, 13), fill=c, width=line)
            d.line(p(6.8, 9, 11, 13.2, 15.2, 9), fill=c, width=line, joint='curve')
            d.line(p(3.5, 13.5, 3.5, 18.5, 18.5, 18.5, 18.5, 13.5), fill=c, width=line, joint='curve')
        elif name == 'folder':
            d.line(p(2.8, 17.5, 2.8, 4.8, 8.6, 4.8, 10.8, 7.4, 19.2, 7.4, 19.2, 17.5, 2.8, 17.5, 2.8, 16), fill=c, width=line, joint='curve')
        elif name == 'cup':
            d.line(p(6.6, 3.4, 15.4, 3.4), fill=c, width=line)
            d.line(p(6.8, 3.4, 6.8, 7.2, 8.0, 10.2, 11, 11.8, 14.0, 10.2, 15.2, 7.2, 15.2, 3.4), fill=c, width=line, joint='curve')
            d.line(p(6.8, 5, 3.6, 5, 4.0, 7.6, 7.2, 9), fill=c, width=line, joint='curve')
            d.line(p(15.2, 5, 18.4, 5, 18.0, 7.6, 14.8, 9), fill=c, width=line, joint='curve')
            d.line(p(11, 11.8, 11, 16.6), fill=c, width=line)
            d.line(p(7.2, 18.2, 14.8, 18.2), fill=c, width=line)
        elif name == 'sun':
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


def pill(size, fill, radius, rim_alpha=0):
    box = (0, 0) + tuple(size)
    img = flat(size, fill, scaled(mask(size, box, radius), fill[3] / 255))
    if rim_alpha:
        img.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(rim(size, box, radius, 1.2), ramp(size, rim_alpha, rim_alpha // 4))))
    return img


def red_pill(size, radius):
    column = np.linspace(0, 1, size[1])[:, None, None]
    colors = np.repeat(np.array(RED_TOP) + (np.array(RED_LOW) - np.array(RED_TOP)) * column, size[0], 1)
    img = Image.fromarray(colors.astype(np.uint8), 'RGB').convert('RGBA')
    box = (0, 0) + tuple(size)
    img.putalpha(mask(size, box, radius))
    img.alpha_composite(flat(size, (255, 255, 255), ImageChops.multiply(rim(size, box, radius, 1.2), ramp(size, 150, 30))))
    return img


def sheet(theme):
    img = Image.new('RGBA', SHEET, (0, 0, 0, 0))

    def put(name, picture):
        x, y, w, h = SPRITES[name]
        assert picture.size == (w, h), (name, picture.size, (w, h))
        img.paste(picture, (x, y))

    box = (MARGIN, MARGIN, CARD - MARGIN, CARD - MARGIN)
    put('card', glass((CARD, CARD), box, 18, theme, theme['fill'], theme['rim'], theme['rim_top'], theme['rim_low']))
    put('notice', glass((CARD, CARD), box, 18, theme, theme['notice'], theme['notice_rim'], 255, 190))
    put('bar', glass((CARD, BAR_HEIGHT + 2 * MARGIN), (MARGIN, MARGIN, CARD - MARGIN, MARGIN + BAR_HEIGHT), 16, theme, theme['fill'],
                     theme['rim'], theme['rim_top'], theme['rim_low']))
    for kind in ('primary', 'ghost'):
        for state in 'nhpd':
            put('%s-%s' % (kind, state), button(kind, state, theme))
    put('ring', flat(BUTTON, (255, 200, 107), rim(BUTTON, (0, 0) + BUTTON, 13, 2)))
    for on in (False, True):
        for disabled in (False, True):
            suffix = ('on' if on else 'off') + ('-d' if disabled else '')
            put('switch-' + suffix, switch(on, theme, disabled))
            put('radio-' + suffix, radio(on, theme, disabled))
    hover = theme['ghost'][0]
    put('nav-on', red_pill(NAV, 12))
    put('nav-hover', pill(NAV, hover, 12, 40))
    put('track', pill(NAV, theme['track'], 12))
    put('segment', pill(SEGMENT, theme['ghost'][1], 10, 110))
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
