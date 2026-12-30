"""docs/launcher: launchers up to 1.0.72 still download these pictures and check them by hash."""
import hashlib
import json
from pathlib import Path
import struct
import unittest

FOLDER = Path(__file__).resolve().parents[1] / 'docs/launcher'


class PublishedSlidesTests(unittest.TestCase):
    def test_list_matches_its_pictures(self):
        data = json.loads((FOLDER / 'slides.json').read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], 1)
        self.assertGreaterEqual(len(data['slides']), 4)
        for item in data['slides']:
            self.assertRegex(item['image'], r'^[a-z0-9][a-z0-9-]{0,60}\.png$')
            picture = (FOLDER / item['image']).read_bytes()
            self.assertEqual(hashlib.sha256(picture).hexdigest(), item['sha256'], item['image'])
            self.assertEqual(struct.unpack('>II', picture[16:24]), (760, 430))
            self.assertLess(len(picture), 2 * 1024 * 1024)


if __name__ == '__main__':
    unittest.main()
