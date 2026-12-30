#!/usr/bin/env python3
"""Make docs/launcher (pictures and slides.json) for the home page of older launchers from docs/launcher/slides.source.json.

Launchers up to 1.0.72 download these from the eu-preview branch at run time; later ones show their own release note instead.
Needs Pillow. Sources are this project's own published screenshots."""
import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/launcher'


def main():
    slides = []
    for item in json.loads((OUT / 'slides.source.json').read_text(encoding='utf-8')):
        picture = Image.open(ROOT / item['source']).convert('RGB')
        x0, y0, x1, y1 = item.get('crop') or (0, 0, *picture.size)
        height = (x1 - x0) * 430 / 760
        picture = picture.crop((x0, y0, x1, round(y0 + height))).resize((760, 430), Image.LANCZOS)
        target = OUT / item['image']
        picture.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(target, optimize=True)
        slides.append(dict({k: v for k, v in item.items() if k not in ('source', 'crop')},
                           sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
    (OUT / 'slides.json').write_text(json.dumps({'schema': 1, 'slides': slides}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
