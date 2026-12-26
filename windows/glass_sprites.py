"""Where each picture sits in windows/assets/glass-<theme>.png. Shared by the launcher and tools/make_glass_art.py."""

MARGIN = 20          # room for the shadow around the card pictures
CARD = 200           # card picture: shadow margin + glass body + shadow margin
BUTTON = (64, 40)
SWITCH = (44, 24)
RADIO = (24, 24)
NAV = (188, 38)
ICON = 22
CUP = 30             # trophy cups of the trophy page
SEGMENT = (92, 30)
BAR_HEIGHT = 46
NAV_ICONS = ('home', 'news', 'video', 'pad', 'tools', 'folder', 'cup', 'sun', 'moon')


def _layout():
    boxes, x, y, row = {}, 0, 0, 0
    width = 640

    def put(name, w, h):
        nonlocal x, y, row
        if x + w > width:
            x, y, row = 0, y + row + 2, 0
        boxes[name] = (x, y, w, h)
        x, row = x + w + 2, max(row, h)

    for name in ('card', 'notice'):
        put(name, CARD, CARD)
    put('bar', CARD, BAR_HEIGHT + 2 * MARGIN)
    for kind in ('primary', 'ghost'):
        for state in 'nhpd':
            put('%s-%s' % (kind, state), *BUTTON)
    put('ring', *BUTTON)
    for state in ('off', 'on', 'off-d', 'on-d'):
        put('switch-' + state, *SWITCH)
    for state in ('off', 'on', 'off-d', 'on-d'):
        put('radio-' + state, *RADIO)
    put('nav-on', *NAV)
    put('nav-hover', *NAV)
    put('track', *NAV)
    put('segment', *SEGMENT)
    for name in NAV_ICONS:
        put('icon-' + name, ICON, ICON)
    for name in NAV_ICONS:
        put('icon-%s-on' % name, ICON, ICON)
    for grade in 'PGSB':
        put('cup-' + grade, CUP, CUP)
    return boxes, (width, y + row)


SPRITES, SHEET = _layout()
WALL = (1280, 860)
