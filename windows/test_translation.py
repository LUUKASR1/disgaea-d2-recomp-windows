"""Translations on synthetic archives; no game data is used."""
from pathlib import Path
import json
import os
import struct
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'port/vfs/tests')]
import translation as T  # noqa: E402

LANGUAGES = [path for path in (HERE / 'translations').iterdir() if path.is_dir()]


def box(*lines):
    return b''.join(b'\x01' + line.encode() + b'\0\0' for line in lines)


def talk(*scripts):
    table, body = bytearray(struct.pack('>II', len(scripts), len(scripts))), b''
    for index, script in enumerate(scripts):
        table += struct.pack('>II', len(body), 100 + index) + bytes(48)
        body += script
    return bytes(table) + body


def archive(**files):
    data = b'NISPACK\0' + struct.pack('>II', 0x01000000, len(files))
    offset, body = 16 + 44 * len(files), b''
    for index, (name, content) in enumerate(files.items()):
        data += struct.pack('>32sIII', name.replace('__', '.').encode(), offset + len(body), len(content), index + 7)
        body += content
    return data + body


def font():
    atlas = bytearray(16) + bytearray(b'\x04\x88' * (1024 * 280))
    index = bytearray(16 + 400 * 4)
    letters = [chr(0xFF21 + i) for i in range(26)] + [chr(0xFF41 + i) for i in range(26)]
    struct.pack_into('>H', index, 0, len(letters))
    for slot, char in enumerate(letters):
        index[16 + 4 * slot:20 + 4 * slot] = char.encode().ljust(4, b'\0')
        for y in range(3 if slot < 26 else 9, 26):
            for x in range(1, 14):
                at = 16 + ((slot // 36 * 28 + y) * 1024 + slot % 36 * 28 + x) * 2
                atlas[at:at + 2] = b'\xff\xff'
    return T._pack_font(atlas), bytes(index), bytes(atlas)


class Dialogue(unittest.TestCase):
    code = b'\x07\x02\x00\x05\x0a\x00'

    def test_only_known_lines_change_and_scripts_move(self):
        one = self.code + box('Hold on．', 'Stop！') + b'\x03\xff'
        two = self.code + box('Untouched．') + b'\x03\xff'
        data = talk(one, two, two)
        used = set()
        patched = T.patch_talk(data, {T.key('Hold on．\nStop！'): 'Espera aí, não vá!'}, used)
        _, records = T.talk_records(patched)
        self.assertEqual([raw for _, raw in records],
                         [self.code + box('Espera aí， não vá！') + b'\x03\xff', two, two])
        self.assertEqual(len(used), 1)
        self.assertEqual(T.patch_talk(data, {}), data)

    def test_shared_scripts_stay_shared(self):
        data = bytearray(talk(self.code + box('Same．') + b'\xff', b'\xff'))
        struct.pack_into('>I', data, 8 + 56, 0)
        patched = T.patch_talk(bytes(data), {T.key('Same．'): 'Uma tradução bem mais comprida'})
        self.assertEqual(struct.unpack_from('>I', patched, 8), struct.unpack_from('>I', patched, 8 + 56))

    def test_lines_fit_the_window(self):
        text = 'Uma frase comprida o bastante para precisar de três linhas, com acentuação e pontuação de sobra, ' \
               'mas que ainda cabe na janela.'
        lines = T.lines_for(text)
        self.assertLessEqual(len(lines), 3)
        for line in lines:
            self.assertLessEqual(T.width(line), T.MAX_PIXELS)
            self.assertLessEqual(len(line.encode()), T.MAX_BYTES)
        with self.assertRaises(T.TranslationError):
            T.lines_for(text * 3)
        with self.assertRaises(T.TranslationError):
            T.lines_for('x' * 90)

    def test_colour_tags_keep_their_bytes(self):
        self.assertEqual(T.punctuate('Use a <c青>Espada, já</c>.'), 'Use a <c青>Espada， já</c>．')
        self.assertEqual(T.width('<c青>a</c>'), T.width('a'))


class Font(unittest.TestCase):
    def test_accents_are_added_without_touching_existing_glyphs(self):
        packed, index, atlas = font()
        self.assertEqual(bytes(T._unpack_font(packed)), atlas)
        new_packed, new_index = T.patch_font(packed, index)
        result = T._unpack_font(new_packed)
        self.assertEqual(result[:16 + 28 * 1024 * 2], atlas[:16 + 28 * 1024 * 2])
        codes = [new_index[16 + 4 * i:20 + 4 * i].rstrip(b'\0').decode() for i in range(400)]
        self.assertEqual(codes[52:52 + len(T.ACCENTED)], list(T.ACCENTED))
        self.assertEqual(struct.unpack_from('>H', new_index)[0], 52 + len(T.ACCENTED))      # the game's search limit
        slot = codes.index('ã')
        inked = {y for y in range(28) for x in range(28)
                 if result[16 + ((slot // 36 * 28 + y) * 1024 + slot % 36 * 28 + x) * 2] >> 4}
        self.assertTrue(inked & set(range(2, 7)) and 20 in inked)
        self.assertEqual(T.patch_font(new_packed, new_index)[1], new_index)      # nothing missing the second time

    def test_unknown_font_is_refused(self):
        packed, index, _ = font()
        with self.assertRaises(T.TranslationError):
            T.patch_font(b'dat\0' + packed[4:], index)


class Build(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        packed, index, _ = font()
        script = Dialogue.code + box('Hold on．') + b'\x03\xff'
        self.files = {'START.dat': archive(talk__dat=talk(script), other__dat=b'keep', font__lzs=packed, font__ffm=index),
                      'START_1.dat': archive(other__dat=b'keep')}
        self.texts = {T.key('Hold on．'): 'Espera aí.'}

    def test_overlay_has_only_changed_archives_and_is_reused(self):
        output = self.root / 'traducao'
        self.assertEqual(T.build(self.files.get, self.texts, output), output)
        self.assertEqual([path.name for path in (output / 'Data').iterdir()], ['START.dat'])
        data = (output / 'Data/START.dat').read_bytes()
        rows = {name.rstrip(b'\0'): (data[o:o + s], word) for name, o, s, word in T.members(data)}
        self.assertIn('Espera aí．'.encode(), rows[b'talk.dat'][0])
        self.assertEqual(rows[b'other.dat'], (b'keep', 8))
        os.utime(output / 'Data/START.dat', (1, 1))
        T.build(self.files.get, self.texts, output)
        self.assertEqual((output / 'Data/START.dat').stat().st_mtime, 1)
        (output / T.CACHE / 'NPUB31321').mkdir(parents=True)
        T.build(self.files.get, self.texts, output)
        self.assertTrue((output / T.CACHE).exists())
        T.build(self.files.get, dict(self.texts, **{'0' * 12: 'nova'}), output)
        self.assertFalse((output / T.CACHE).exists())          # the game would keep showing the old text
        self.assertNotEqual((output / 'Data/START.dat').stat().st_mtime, 1)

    def test_folder_and_update(self):
        for name, content in self.files.items():
            path = self.root / 'jogo/PS3_GAME/USRDIR/Data' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        update = self.root / 'game/BLUS31313'
        (update / 'USRDIR/Data').mkdir(parents=True)
        (update / 'USRDIR/Data/START_7.dat').write_bytes(b'update')
        read = T.with_update(T.folder_reader(self.root / 'jogo'), update)
        self.assertEqual(read('START.dat'), self.files['START.dat'])
        self.assertIsNone(read('START_2.dat'))
        self.assertEqual(read('START_7.dat'), b'update')
        with self.assertRaises(T.TranslationError):
            T.folder_reader(self.root / 'nada')

    def test_iso(self):
        from make_iso9660 import create
        image = self.root / 'jogo.iso'
        create(image)
        read = T.iso_reader(image)
        with image.open('rb') as stream:
            stream.seek(351 * 2048)
            self.assertEqual(read('START_1.dat'), stream.read(4))
        self.assertIsNone(read('START_7.dat'))
        (self.root / 'x.iso').write_bytes(bytes(40000))
        with self.assertRaises(T.TranslationError):
            T.iso_reader(self.root / 'x.iso')


class Catalogues(unittest.TestCase):
    def test_every_sentence_fits_and_uses_the_font(self):
        self.assertTrue(LANGUAGES)
        for language in LANGUAGES:
            for name, text in T.load(language).items():
                with self.subTest(language=language.name, key=name, text=text):
                    for line in T.lines_for(text):
                        self.assertFalse([c for c in T.TAG.sub('', line)
                                          if not (c.isascii() or c in T.ACCENTED or c in '，．！？：；＊♪☆・（）￥')])

    def test_no_original_text_is_shipped(self):
        """Keys are hashes; a value equal to its own source would mean game text in the repository."""
        for language in LANGUAGES:
            for name, text in T.load(language).items():
                self.assertNotEqual(T.key(T.punctuate(text)), name, json.dumps(text))


if __name__ == '__main__':
    unittest.main()
