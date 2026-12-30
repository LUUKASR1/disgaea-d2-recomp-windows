"""Verify packaged artwork formats without game files or GUI display."""
from pathlib import Path
import struct
import unittest


class BrandingTests(unittest.TestCase):
    def test_logo_keeps_alpha_and_display_proportion(self):
        data = (Path(__file__).parent / 'assets/logo-winport.png').read_bytes()
        self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
        width, height, depth, kind = struct.unpack('>IIBB', data[16:26])
        self.assertEqual((width, height), (480, 270))
        self.assertEqual(depth, 8)
        self.assertIn(kind, (4, 6))  # PNG grayscale/RGB with alpha.

    def test_titles_have_alpha_and_fit_their_places(self):
        for name, width, height in (('logo-disgaea', 336, 163), ('logo-sidebar', 200, 84)):
            data = (Path(__file__).parent / ('assets/%s.png' % name)).read_bytes()
            size = struct.unpack('>II', data[16:24])
            self.assertTrue(size[0] <= width and size[1] <= height, (name, size))
            self.assertIn(data[25], (4, 6))

    def test_own_home_pictures_have_the_expected_size(self):
        for number in range(1, 6):
            data = (Path(__file__).parent / ('assets/hero-%d.png' % number)).read_bytes()
            self.assertEqual(struct.unpack('>II', data[16:24]), (760, 430))

    def test_icon_has_valid_small_and_large_windows_entries(self):
        data = (Path(__file__).parent / 'assets/launcher.ico').read_bytes()
        reserved, kind, count = struct.unpack('<HHH', data[:6])
        self.assertEqual((reserved, kind), (0, 1))
        sizes = set()
        for index in range(count):
            w, h, colors, unused, planes, bits, length, offset = struct.unpack('<BBBBHHII', data[6 + index * 16:22 + index * 16])
            self.assertGreater(length, 0)
            self.assertGreaterEqual(offset, 6 + count * 16)
            self.assertLessEqual(offset + length, len(data))
            self.assertEqual(w, h)
            sizes.add(w or 256)
            # Tk draws a blank title-bar icon when the small sizes are PNG.
            self.assertEqual(data[offset:offset + 4], b'\x89PNG' if (w or 256) > 64 else b'(\x00\x00\x00')
        self.assertTrue({16, 32, 48, 64, 128, 256}.issubset(sizes))


if __name__ == '__main__':
    unittest.main()
