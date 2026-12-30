"""Regenerate the launcher artwork (home banner, logo). Needs Pillow; not part of the build.

    python tools/make_launcher_art.py <folder with in-game screenshots> <disgaea-logo.png with transparency> [winport-logo.png with transparency]

Writes into windows/assets: hero-1.png (home picture), logo-disgaea.png.
"""
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'windows/assets'
BG = (244, 247, 253)  # light launcher background (matches BG in launcher_gui.py)
S = 3  # supersampling


def gradient(w, h, top, bottom):
    img = Image.new('RGB', (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def rounded_mask(size, box, radius):
    mask = Image.new('L', size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius, fill=255)
    return mask


def make_logo(path):
    logo = Image.open(path).convert('RGBA')
    box = logo.getchannel('A').getbbox()
    logo = logo.crop(box)
    logo.thumbnail((336, 190), Image.LANCZOS)
    logo.save(OUT / 'logo-disgaea.png', optimize=True)
    print('logo', logo.size)


SLIDES = [2, 4, 5, 6, 1]  # indexes into the sorted screenshot folder: city, battle target, attack, miss, room
W, H = 760, 430
PANEL_BOX = (14, 14, 366, 416)  # frosted glass panel baked into each slide


def make_slides(folder):
    files = sorted(Path(folder).glob('*.png'))
    for number, index in enumerate(SLIDES[:1], 1):
        shot = Image.open(files[index]).convert('RGB')
        crop_h = round(shot.width * H / W)
        y0 = max(0, (shot.height - crop_h) // 2)
        art = shot.crop((0, y0, shot.width, y0 + crop_h)).resize((W, H), Image.LANCZOS)
        art = ImageEnhance.Color(art).enhance(1.08)
        # frosted glass: blur + whiten the area behind the panel
        glass = art.filter(ImageFilter.GaussianBlur(14))
        glass = Image.blend(glass, Image.new('RGB', (W, H), (255, 255, 255)), 0.66)
        mask = rounded_mask((W * S, H * S), tuple(v * S for v in PANEL_BOX), 26 * S).resize((W, H), Image.LANCZOS)
        art = Image.composite(glass, art, mask)
        ring = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
        ImageDraw.Draw(ring).rounded_rectangle(tuple(v * S for v in PANEL_BOX), 26 * S, outline=(255, 255, 255, 235), width=2 * S)
        art = Image.alpha_composite(art.convert('RGBA'), ring.resize((W, H), Image.LANCZOS)).convert('RGB')
        # rounded outer corners in the launcher colour
        corners = rounded_mask((W * S, H * S), (0, 0, W * S - 1, H * S - 1), 22 * S).resize((W, H), Image.LANCZOS)
        art = Image.composite(art, Image.new('RGB', (W, H), BG), corners)
        art.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(OUT / ('hero-%d.png' % number), optimize=True)
        print('hero', number, (OUT / ('hero-%d.png' % number)).stat().st_size // 1024, 'KB')


def make_sidebar_logo(path):
    """Logo with the characters and 'WIN PORT' shown above the side menu."""
    logo = Image.open(path).convert('RGBA')
    logo = logo.crop(logo.getchannel('A').getbbox())
    logo.thumbnail((200, 134), Image.LANCZOS)
    logo.save(OUT / 'logo-sidebar.png', optimize=True)
    print('sidebar logo', logo.size)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    make_logo(sys.argv[2])
    make_slides(sys.argv[1])
    if len(sys.argv) > 3:
        make_sidebar_logo(sys.argv[3])
