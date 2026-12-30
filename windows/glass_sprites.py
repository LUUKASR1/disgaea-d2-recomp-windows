"""Where each picture sits in windows/assets/glass-<theme>.png. Shared by the launcher and tools/make_glass_art.py."""

MARGIN = 20          # room for the shadow around the card pictures
CARD = 200           # card picture: shadow margin + glass body + shadow margin
BUTTON = (64, 40)
SWITCH = (44, 24)
RADIO = (24, 24)
NAV = (200, 30)      # sidebar pages
PLAY = (200, 42)     # the big button above them
ICON = 22
CUP = 30             # trophy cups of the trophy page
TRACK = (200, 34)
SEGMENT = (97, 28)
RULE = (420, 2)      # the line under a page's title
BAR_HEIGHT = 46
NAV_ICONS = ('sun', 'moon')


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
    for state in ('on', 'n', 'h'):
        put('nav-' + state, *NAV)
    for kind in ('ready', 'install'):
        for state in 'nhpd':
            put('play-%s-%s' % (kind, state), *PLAY)
    put('track', *TRACK)
    put('segment', *SEGMENT)
    put('rule', *RULE)
    for name in NAV_ICONS:
        put('icon-' + name, ICON, ICON)
    for name in NAV_ICONS:
        put('icon-%s-on' % name, ICON, ICON)
    for grade in 'PGSB':
        put('cup-' + grade, CUP, CUP)
    return boxes, (width, y + row)


SPRITES, SHEET = _layout()
WALL = (1280, 860)
