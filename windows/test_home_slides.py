import base64
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import home_slides as slides

ROOT = Path(__file__).resolve().parents[1]


def png(width, height, pixel, mode=0):
    chunk = lambda kind, body: struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    rows = b''.join(bytes([0]) + bytes(pixel) * width for _ in range(height))
    return (slides.PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


class HomeSlidesTests(unittest.TestCase):
    def server(self, files):
        def opener(request, timeout):
            name = request.full_url.removeprefix(slides.BASE_URL)
            if name not in files:
                raise OSError(name)
            return io.BytesIO(files[name])
        return opener

    def listing(self, picture, **extra):
        return json.dumps({'schema': 1, 'slides': [dict({'image': 'a.png', 'sha256': hashlib.sha256(picture).hexdigest()}, **extra)]}).encode()

    def test_published_list_is_valid_and_matches_its_pictures(self):
        folder = ROOT / 'docs/launcher'
        items = slides.parse_manifest((folder / 'slides.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(items), 4)
        for item in items:
            data = (folder / item['image']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), item['sha256'], item['image'])
            self.assertEqual(struct.unpack('>II', data[16:24]), (slides.WIDTH, slides.HEIGHT))
            self.assertLess(len(data), slides.MAX_IMAGE)
            if item['title']:
                self.assertEqual({'pt-BR', 'en', 'es'}, set(item['title']) & set(item['lines']))

    def test_fetch_keeps_only_pictures_with_the_listed_hash_and_works_offline_later(self):
        good = png(4, 4, (1, 2, 3, 255))
        with tempfile.TemporaryDirectory() as tmp:
            listing = self.listing(good, title={'en': 'News'}, lines={'en': ['One']})
            self.assertTrue(slides.fetch_slides(tmp, self.server({'slides.json': listing, 'a.png': good})))
            self.assertFalse(slides.fetch_slides(tmp, self.server({'slides.json': listing})))
            item, = slides.cached_slides(tmp)
            self.assertEqual(slides.caption(item, 'pt-BR'), ('News', ['One']))
            (Path(tmp) / 'launcher-slides/a.png').write_bytes(b'changed')
            self.assertEqual(slides.cached_slides(tmp), [])
            slides.fetch_slides(tmp, self.server({'slides.json': listing, 'a.png': b'other'}))
            self.assertEqual(slides.cached_slides(tmp), [])

    def test_list_cannot_name_files_elsewhere(self):
        for name in ('../a.png', 'C:/a.png', 'a.exe', 'x/a.png', ''):
            text = json.dumps({'schema': 1, 'slides': [{'image': name, 'sha256': '0' * 64}]})
            self.assertEqual(slides.parse_manifest(text), [])
        with self.assertRaises(ValueError):
            slides.parse_manifest('[]')

    def test_shrink_averages_and_ignores_the_colour_of_transparent_pixels(self):
        small = slides.shrink_png(png(8, 4, (200, 100, 50, 255)), 4)
        width, height, step, rows = slides._decode(small)
        self.assertEqual((width, height, step), (4, 2, 4))
        self.assertEqual(tuple(rows[0][:4]), (200, 100, 50, 255))
        clear = slides._decode(slides.shrink_png(png(8, 4, (200, 100, 50, 0)), 4))[3]
        self.assertEqual(clear[0][3], 0)

    def test_scale_covers_the_slide(self):
        self.assertEqual([slides.cover_scale(*size) for size in ((760, 430), (1280, 720), (1920, 1080), (3840, 2160), (640, 480))], [1, 1, 2, 5, 0])

    def test_player_captures_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'D2_SCREENSHOT_DIR': tmp}):
            for number in range(5):
                path = Path(tmp) / f'DisgaeaD2_{number}.png'
                path.write_bytes(b'x'); os.utime(path, (number, number))
            (Path(tmp) / 'other.png').write_bytes(b'x')
            self.assertEqual([p.name for p in slides.player_captures(2)], ['DisgaeaD2_4.png', 'DisgaeaD2_3.png'])

    def test_notes_caption(self):
        self.assertEqual(slides.notes_caption([('Novidades da 1', ['Texto', '•  Um', '•  Dois'])]), ('Novidades da 1', ['Um', 'Dois']))
        self.assertIsNone(slides.notes_caption([]))


if __name__ == '__main__':
    unittest.main()
