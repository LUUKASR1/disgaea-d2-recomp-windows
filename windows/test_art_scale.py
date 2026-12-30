"""The smooth picture scaler of the home page."""
import struct
import unittest
import zlib

from art_scale import PNG, _decode, cover_box, resize, shrink_png


def png(width, height, pixel, mode=0):
    chunk = lambda kind, body: struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    rows = b''.join(bytes([0]) + bytes(pixel) * width for _ in range(height))
    return (PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


class ScaleTests(unittest.TestCase):
    def test_flat_colour_stays_exact_at_any_size(self):
        for size in ((3, 2), (8, 5), (31, 17), (200, 90)):
            self.assertEqual(resize(bytes((10, 200, 255)) * 40 * 20, 40, 20, *size), bytes((10, 200, 255)) * size[0] * size[1])

    def test_same_size_is_the_same_picture_and_channels_do_not_mix(self):
        picture = bytes((x * 7 + y * 31 + c * 90) % 256 for y in range(6) for x in range(9) for c in range(3))
        self.assertEqual(resize(picture, 9, 6, 9, 6), picture)

    def test_shrinking_averages_and_growing_blends(self):
        self.assertEqual(resize(bytes((0, 0, 0, 100, 100, 100)) * 2, 2, 2, 1, 1), bytes((50, 50, 50)))
        row = resize(bytes((0, 0, 0, 200, 200, 200)), 2, 1, 4, 1)[::3]
        self.assertEqual(sorted(row), list(row)); self.assertLess(0, row[1]); self.assertLess(row[2], 200)

    def test_shade_covers_only_its_columns(self):
        out = resize(bytes((200, 200, 200)) * 4, 4, 1, 4, 1, shade=lambda x: (10, 20, 30, 256 if x == 0 else 0))
        self.assertEqual(out, bytes((10, 20, 30)) + bytes((200, 200, 200)) * 3)

    def test_box_fills_without_stretching_and_stays_inside(self):
        for size in ((760, 430), (1920, 1080), (640, 1000)):
            for out in ((808, 570), (1688, 1010), (400, 900)):
                for left, align in ((0, .5), (.3, .72)):
                    x, y, w, h = cover_box(*size, *out, left, align)
                    self.assertAlmostEqual(w / h, out[0] / out[1])
                    self.assertTrue(x >= size[0] * left - 1e-6 and y >= -1e-6 and x + w <= size[0] + 1e-6 and y + h <= size[1] + 1e-6)

    def test_shrink_averages_and_ignores_the_colour_of_transparent_pixels(self):
        small = shrink_png(png(8, 4, (200, 100, 50, 255)), 4)
        width, height, step, rows = _decode(small)
        self.assertEqual((width, height, step), (4, 2, 4))
        self.assertEqual(tuple(rows[0][:4]), (200, 100, 50, 255))
        clear = _decode(shrink_png(png(8, 4, (200, 100, 50, 0)), 4))[3]
        self.assertEqual(clear[0][3], 0)


if __name__ == '__main__':
    unittest.main()
