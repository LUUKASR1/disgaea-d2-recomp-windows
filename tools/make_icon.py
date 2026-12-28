#!/usr/bin/env python3
"""Draw the project's icon (launcher, shortcut, installer, game executable and window). No game art.

make_icon.py [1|2|3]: moon and castle, horned letters (in use), horned ring. Needs cairosvg, fonttools and Pillow.
The letters are New Rocker (SIL Open Font License, tools/icon/OFL.txt)."""
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
import cairosvg
import io
import struct
import sys
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FONT = TTFont(ROOT / 'tools/icon/NewRocker-Regular.ttf')


def text(s, cx, cy, h, fill, out=0, color='#12060d', sx=1.0):
    gs, cm = FONT.getGlyphSet(), FONT.getBestCmap()
    x, parts, box = 0, [], [1e9, 1e9, -1e9, -1e9]
    for ch in s:
        g = cm[ord(ch)]; p = SVGPathPen(gs); gs[g].draw(p); b = BoundsPen(gs); gs[g].draw(b)
        x0, y0, x1, y1 = b.bounds
        parts.append((p.getCommands(), x))
        box = [min(box[0], x + x0), min(box[1], y0), max(box[2], x + x1), max(box[3], y1)]
        x += gs[g].width
    k = h / (box[3] - box[1])
    tx, ty = cx - k * sx * (box[0] + box[2]) / 2, cy + k * (box[1] + box[3]) / 2
    # one path in final coordinates, so the gradient covers the whole word
    body = ''.join(f'<path transform="translate({dx},0)" d="{d}"/>' for d, dx in parts)
    frame = f'transform="translate({tx:.2f},{ty:.2f}) scale({k * sx:.5f},{-k:.5f})"'
    o = f'<g {frame} fill="{color}" stroke="{color}" stroke-width="{out / k:.1f}" stroke-linejoin="round">{body}</g>' if out else ''
    return o + f'<g {frame} fill="{fill}">{body}</g>'


DEF = '''<defs>
<linearGradient id="gold" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#fff3c4"/><stop offset=".38" stop-color="#f2c864"/><stop offset=".56" stop-color="#b97c22"/><stop offset=".72" stop-color="#e7bc55"/><stop offset="1" stop-color="#96601a"/></linearGradient>
<linearGradient id="goldn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3c4"/><stop offset=".45" stop-color="#e7bc55"/><stop offset="1" stop-color="#8a5414"/></linearGradient>
<linearGradient id="rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffeeb0"/><stop offset=".45" stop-color="#b9842f"/><stop offset="1" stop-color="#6d430f"/></linearGradient>
<radialGradient id="sky" cx=".5" cy=".34" r=".8"><stop offset="0" stop-color="#d4203f"/><stop offset=".45" stop-color="#6d0f28"/><stop offset="1" stop-color="#12070f"/></radialGradient>
<radialGradient id="night" cx=".5" cy=".3" r=".85"><stop offset="0" stop-color="#6a33a4"/><stop offset=".5" stop-color="#2b1549"/><stop offset="1" stop-color="#0a0713"/></radialGradient>
<linearGradient id="moon" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff6d8"/><stop offset="1" stop-color="#f0b843"/></linearGradient>
<linearGradient id="red" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#ff6a7c"/><stop offset=".5" stop-color="#d3233f"/><stop offset="1" stop-color="#7a0f26"/></linearGradient>
<linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".2"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="tile"><rect x="12" y="12" width="232" height="232" rx="48"/></clipPath></defs>'''


def tile(bg, body, small=False):
    rw = 11 if small else 7
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">{DEF}<rect x="4" y="4" width="248" height="248" rx="56" fill="#08060c"/>'
            f'<g clip-path="url(#tile)"><rect width="256" height="256" fill="url(#{bg})"/>{body}<path d="M12 12H244V92Q128 122 12 92Z" fill="url(#gloss)"/></g>'
            f'<rect x="{6 + rw / 2}" y="{6 + rw / 2}" width="{244 - rw}" height="{244 - rw}" rx="52" fill="none" stroke="url(#rim)" stroke-width="{rw}"/></svg>')


STARS = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffe9b0"/>' for x, y, r in
                [(44, 60, 2.4), (62, 38, 1.8), (204, 48, 2.2), (218, 88, 1.8), (40, 104, 1.6)])
CASTLE = ('<path fill="#1b0a16" d="M12 256V190L26 182V150L36 122L46 150V170L58 164V118L72 84L86 118V160L104 154V104L128 46L152 104V154L170 160V118L184 84L198 118V164L210 170V150L220 122L230 150V182L244 190V256Z"/>'
          '<g fill="#ffcf62"><path d="M122 92q6-12 12 0v14h-12zM67 128q5-10 10 0v12h-10zM179 128q5-10 10 0v12h-10z"/></g>')


def horns(c, y=0):
    return (f'<g transform="translate(0,{y})" fill="{c}" stroke="#12060d" stroke-width="5" stroke-linejoin="round">'
            '<path d="M96 88C58 86 36 60 42 18C54 46 78 52 112 58Z"/><path d="M160 88C198 86 220 60 214 18C202 46 178 52 144 58Z"/></g>')


def A(small=False):
    if small:
        return tile('sky', text('D2', 128, 130, 132, 'url(#gold)', 22, sx=.98), True)
    moon = '<path d="M188 40A64 64 0 1 0 214 130A52 52 0 1 1 188 40Z" fill="url(#moon)" transform="translate(-22,-6)"/>'
    return tile('sky', STARS + moon + CASTLE + text('D2', 128, 172, 112, 'url(#gold)', 18))


def B(small=False):
    if small:
        return tile('night', text('D2', 128, 130, 132, 'url(#red)', 24, color='#fff4d6', sx=.98), True)
    glow = '<ellipse cx="128" cy="160" rx="108" ry="76" fill="#d3233f" opacity=".32"/>'
    tail = '<path d="M196 214C226 214 232 190 220 176L236 172L228 158L212 168L214 184C218 198 208 204 192 202Z" fill="url(#goldn)" stroke="#12060d" stroke-width="4" stroke-linejoin="round"/>'
    return tile('night', STARS + glow + tail + horns('url(#goldn)', 14) + text('D2', 122, 150, 116, 'url(#red)', 30, color='#12060d') +
                text('D2', 122, 150, 116, 'url(#red)', 16, color='#fff4d6'))


def C(small=False):
    if small:
        return tile('sky', text('D2', 128, 130, 132, '#fff4d6', 22, sx=.98), True)
    ring = '<circle cx="128" cy="138" r="84" fill="#0f0b14" stroke="#12060d" stroke-width="22"/><circle cx="128" cy="138" r="84" fill="#0f0b14" stroke="url(#goldn)" stroke-width="13"/>'
    gem = '<g transform="translate(128,54)" stroke="#12060d" stroke-width="5" stroke-linejoin="round"><path d="M0-34L22-6L0 34L-22-6Z" fill="url(#red)"/><path d="M0-34L7-6L0 34L-7-6Z" fill="#ff9aa6" stroke="none"/></g>'
    return tile('sky', horns('url(#goldn)', 12) + ring + text('D2', 128, 148, 84, 'url(#gold)', 6) + gem)


def png(svg, n):
    w = n * 4 if n < 64 else n
    i = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode(), output_width=w, output_height=w))).convert('RGBA')
    return i.resize((n, n), Image.LANCZOS)


def ico(pictures):
    """The small sizes go in as bitmaps: Tk (the launcher's title bar) shows a blank icon when they are PNG."""
    entries = []
    for picture in pictures:
        out = io.BytesIO()
        picture.save(out, 'ICO', sizes=[picture.size], bitmap_format='bmp' if picture.width <= 64 else 'png')
        entries.append((out.getvalue()[6:18], out.getvalue()[22:]))   # directory entry without the offset, image
    head, body, offset = struct.pack('<HHH', 0, 1, len(entries)), b'', 6 + 16 * len(entries)
    for entry, data in entries:
        head += entry + struct.pack('<I', offset + len(body))
        body += data
    return head + body


def main(choice='2'):
    draw = {'1': A, '2': B, '3': C}[choice]
    sizes = [16, 24, 32, 48, 64, 128, 256]
    pictures = [png(draw(size <= 32), size) for size in sizes]   # the small ones hold only the letters
    for target in (ROOT / 'windows/assets/launcher.ico', ROOT / 'port/app.ico'):
        target.write_bytes(ico(pictures))
    pictures[-1].save(ROOT / 'windows/assets/launcher-icon.png', optimize=True)


if __name__ == '__main__':
    main(*sys.argv[1:2])
