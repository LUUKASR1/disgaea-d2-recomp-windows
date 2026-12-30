"""Letters and textures in HD: names the game looks for, sharper pixels, and nothing breaks without them."""
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import display_settings
import hd_textures as hd
from launcher import Backend

WHITE = 0x0FFF


def decode(data):
    """(width, height, RGBA bytes) of the pictures this module writes (no row filters)."""
    from art_scale import _decode
    width, height, step, rows = _decode(data)
    assert step == 4
    return width, height, rows


def atlas(height=56):
    """Two rows of cells; the first cell holds a 10 pixel wide bar and its neighbour is full."""
    words = [WHITE] * (hd.FONT_WIDTH * height)
    for y in range(4, 24):
        for x in range(9, 19):
            words[y * hd.FONT_WIDTH + x] |= 0xF000
        for x in range(28, 56):
            words[y * hd.FONT_WIDTH + x] |= 0xF000
    return struct.pack('>%dH' % len(words), *words)


class FontTests(unittest.TestCase):
    def test_enlarged_letters_keep_colour_and_cells_and_have_sharp_edges(self):
        width, height, rows = hd.enlarge_font(atlas())
        self.assertEqual((width, height), (2048, 112))
        alpha = [rows[28][x * 4 + 3] for x in range(56)]
        self.assertEqual((alpha[10], alpha[28], alpha[50]), (0, 255, 0))
        self.assertLessEqual(sum(0 < value < 255 for value in alpha), 4)      # the edge is one or two pixels wide
        self.assertAlmostEqual(sum(alpha) / 255, 20, delta=0.5)                # same width as before, doubled
        self.assertEqual(alpha[55], 0)                                         # the full neighbour does not leak in
        self.assertTrue(all(bytes(rows[y][0:4]) == b'\xff\xff\xff\0' for y in (0, 111)))

    def test_names_are_the_hash_the_game_makes(self):
        """FNV-1a of the bytes, then width, height and format as little-endian words (hash_bytes in texture_pack.h)."""
        self.assertEqual(hd.fnv(b''), 1469598103934665603)
        source = (Path(__file__).resolve().parents[1] / 'port/graphics/texture_pack.h').read_text(encoding='utf-8')
        body = source[source.index('hash_bytes('):][:900]
        self.assertIn('1469598103934665603', body)
        self.assertIn('1099511628211', body)

    def test_prepared_once_and_again_when_the_files_change(self):
        pixels = atlas()
        with tempfile.TemporaryDirectory() as home, patch.object(hd, 'fonts', side_effect=lambda read: read()):
            calls = []
            read = lambda: calls.append(1) or [pixels]
            self.assertEqual(hd.prepare_letters(home, [read, read], ['iso', 1]), 4)
            expected = {'%016x_1024x56_f%02X.png' % (hd.fnv(pixels + struct.pack('<III', 1024, 56, kind)), kind) for kind in hd.FONT_FORMATS}
            self.assertEqual({path.name for path in hd.folder(home).glob('*.png')}, expected)
            self.assertEqual(decode(next(hd.folder(home).glob('*.png')).read_bytes())[:2], (2048, 112))
            hd.prepare_letters(home, [read], ['iso', 1])
            self.assertEqual(len(calls), 2)
            hd.prepare_letters(home, [read], ['iso', 2])
            self.assertEqual(len(calls), 3)

    def test_font_is_found_in_the_archives(self):
        from translation import _pack_font
        import translation
        raw = bytes(16) + atlas(280)
        packed = _pack_font(raw)
        with patch.object(translation, 'members', return_value=[(b'font.lzs\0\0', 0, len(packed), 0)]):
            self.assertEqual(hd.fonts(lambda name: packed if name == 'START.dat' else None), [raw[16:]])


class EnhanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.dump = hd.folder(self.home) / 'dump'
        self.dump.mkdir(parents=True)

    def saved(self, number, width=64, height=64, kind=0xA5):
        path = self.dump / ('%016x_%dx%d_f%02X.png' % (number, width, height, kind))
        path.write_bytes(hd.png(2, 2, [b'\1\2\3\4' * 2] * 2))
        return path

    def tool(self, command, **options):
        source, target = Path(command[command.index('-i') + 1]), Path(command[command.index('-o') + 1])
        self.batches.append(len(list(source.iterdir())))
        for path in source.iterdir():
            (target / path.name).write_bytes(b'bigger ' + path.read_bytes())
        return SimpleNamespace(returncode=0, stderr=b'')

    def test_only_colour_textures_and_never_twice(self):
        good = [self.saved(number) for number in range(30)]
        for path in (self.saved(90, kind=0x81), self.saved(91, kind=0x8B), self.saved(92, 8, 8), self.saved(93, 4096, 4096)):
            self.assertNotIn(path, hd.waiting(self.home))
            self.assertEqual(path.stat().st_size, 0)   # the game finds the file and does not save it again
        self.batches, measured = [], []
        self.assertEqual(hd.enhance(self.home, 'x/tool.exe', lambda *v: measured.append(v), run=self.tool), (30, 0))
        self.assertEqual((self.batches, measured), ([24, 6], [(0, 30), (24, 30)]))
        for path in good:
            self.assertTrue((hd.folder(self.home) / path.name).read_bytes().startswith(b'bigger'))
            self.assertEqual(path.stat().st_size, 0)
        self.assertEqual(hd.waiting(self.home), [])
        self.assertEqual([p for p in hd.folder(self.home).iterdir() if p.is_dir()], [self.dump])

    def test_time_limit_leaves_the_rest_for_later_and_a_broken_tool_changes_nothing(self):
        for number in range(30): self.saved(number)
        self.batches = []
        with self.assertRaisesRegex(OSError, 'no vulkan'):
            hd.enhance(self.home, 'tool', run=lambda *a, **k: SimpleNamespace(returncode=1, stderr=b'no vulkan'))
        self.assertEqual(len(hd.waiting(self.home)), 30)
        clock = iter((0, 0, hd.MAX_SECONDS + 1))
        self.assertEqual(hd.enhance(self.home, 'tool', run=self.tool, clock=lambda: next(clock)), (24, 6))
        self.assertEqual(len(hd.waiting(self.home)), 6)

    def test_environment_and_player_pictures(self):
        inherited = {'D2_TEXTURE_DUMP': '1', 'OTHER': 'x'}
        self.assertEqual(hd.environment(inherited, self.home, 'off'), {'OTHER': 'x'})
        self.assertNotIn('D2_TEXTURE_DUMP', hd.environment(inherited, self.home, 'letters'))
        self.assertEqual(hd.environment({}, self.home, 'all'), {'D2_TEXTURE_PACK_DIR': str(hd.folder(self.home)), 'D2_TEXTURE_DUMP': '1'})
        own = self.home / 'settings/texture-pack'
        own.mkdir(parents=True)
        (own / 'mine.png').write_bytes(b'picture')
        hd.own_pictures(self.home, self.home / 'settings'); hd.own_pictures(self.home, None)
        self.assertEqual((hd.folder(self.home) / 'mine.png').read_bytes(), b'picture')

    def test_launcher_goes_on_when_nothing_can_be_prepared(self):
        said = []
        backend = Backend(said.append, home=self.home)
        env = backend.sharper_textures({'A': 'b'}, 'all', {'game_root': str(self.home / 'missing')}, None, None)
        self.assertEqual((env['A'], env['D2_TEXTURE_DUMP']), ('b', '1'))
        self.assertIn('Letras em HD não preparadas', said[-1])
        self.assertEqual(backend.sharper_textures({'A': 'b'}, 'off', {}, None, None), {'A': 'b'})
        self.saved(1)
        with patch('portable_tools.ensure_tool', side_effect=RuntimeError('offline')):
            backend.enhance_textures()
        self.assertIn('Texturas em HD não preparadas', said[-1])
        self.assertEqual(len(hd.waiting(self.home)), 1)

    def test_option_is_off_by_default_and_draws_at_the_size_of_the_screen(self):
        base = display_settings.DEFAULTS
        self.assertEqual(base['hd_textures'], 'off')
        with self.assertRaises(ValueError): display_settings.validate_settings(dict(base, hd_textures='4k'))
        for screen, expected in (((1920, 1080), '1920x1080'), ((2560, 1440), '2560x1440'), ((3840, 2160), '2560x1440')):
            self.assertEqual(display_settings.picture(dict(base, hd_textures='letters'), screen)[1:], (expected, 'fsr1'))


if __name__ == '__main__':
    unittest.main()
