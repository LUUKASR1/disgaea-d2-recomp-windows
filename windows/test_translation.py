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


def elf(code, data):
    """A minimal 64-bit big-endian executable with a code and a data segment."""
    header = b'\x7fELF\x02\x02' + bytes(26) + struct.pack('>Q', 64) + bytes(14) + struct.pack('>HH', 56, 2) + bytes(6)
    first = 64 + 2 * 56
    rows = [struct.pack('>IIQQQQQQ', 1, 5, first, 0x10000, 0, len(code), len(code), 0),
            struct.pack('>IIQQQQQQ', 1, 6, first + len(code), 0x20000, 0, len(data), len(data), 0)]
    return header + b''.join(rows) + code + data


def apply_menu(image, patch):
    """What port/src/d2_menu.cpp does, over the two segments of elf()."""
    memory, size = bytearray(0x30000), (len(image) - 176) // 2
    memory[0x10000:0x10000 + size], memory[0x20000:0x20000 + size] = image[176:176 + size], image[176 + size:]
    at = 8
    for _ in range(struct.unpack_from('>I', patch, 4)[0]):
        address, count, old = struct.unpack_from('>III', patch, at)
        assert T._fnv(memory[address:address + count]) == old
        memory[address:address + count] = patch[at + 12:at + 12 + count]
        at += 12 + count
    assert at == len(patch)
    return memory


class Colours(unittest.TestCase):
    def test_a_colour_is_reopened_on_the_next_line(self):
        self.assertEqual(T.lines_for('Use <c青>um dois\ntres</c> agora'),
                         ['Use <c青>um dois</c>', '<c青>tres</c> agora'])
        self.assertEqual(T.lines_for('Use <c青>um</c>\nagora'), ['Use <c青>um</c>', 'agora'])


class Menus(unittest.TestCase):
    TEXTS = {T.key('Help'): 'Ajuda', T.key('End Turn'): 'Encerrar turno', T.key('Turn %2d'): 'Rodada %2d'}

    def setUp(self):
        self.code = b'\0Help\0\0\0End Turn\0\0\0\0Turn %2d\0\0\0\0'.ljust(64, b'\0')
        self.data = struct.pack('>4I', 0x10001, 0x10008, 0x10008, 0x10014).ljust(64, b'\0')

    def text(self, memory, pointer):
        start = struct.unpack_from('>I', memory, pointer)[0]
        return start, memory[start:memory.index(0, start)].decode('utf-8')

    def test_short_text_stays_and_long_one_moves_with_every_pointer(self):
        image = elf(self.code, self.data)
        memory = apply_menu(image, T.patch_menu(image, self.TEXTS))
        self.assertEqual(self.text(memory, 0x20000), (0x10001, 'Ajuda'))
        moved, text = self.text(memory, 0x20004)
        self.assertEqual(text, 'Encerrar turno')
        self.assertTrue(0x10040 <= moved < 0x20000)
        self.assertEqual(self.text(memory, 0x20008), (moved, text))
        self.assertEqual(self.text(memory, 0x2000C)[1], 'Rodada %2d')

    def test_an_empty_string_in_the_padding_survives(self):
        self.data = struct.pack('>2I', 0x10001, 0x10006).ljust(64, b'\0')     # 0x10006: "" after "Help"
        image = elf(self.code, self.data)
        memory = apply_menu(image, T.patch_menu(image, self.TEXTS))
        self.assertEqual(self.text(memory, 0x20000)[1], 'Ajuda')
        self.assertEqual(self.text(memory, 0x20004), (0x10006, ''))

    def test_printf_fields_must_match(self):
        with self.assertRaises(T.TranslationError):
            T.menu_text('Turn %2d', 'Rodada %s')
        self.assertEqual(T.menu_text('%d％, %.1f', '%d％, %.1f').decode(), '%d％， %.1f')

    def test_unknown_executable_and_no_match(self):
        with self.assertRaises(T.TranslationError):
            T.patch_menu(b'x' * 100, self.TEXTS)
        self.assertIsNone(T.patch_menu(elf(self.code, self.data), {T.key('Other'): 'Outro'}))


def in_font(char):
    """Letters, the full-width signs and the button drawings of the game's own font."""
    return (char.isascii() or char in T.ACCENTED or char in '，．！？：；＊♪☆・（）￥％℃　＋－＆［］○×△□→←＝™®'
            or char in 'ъэыюбяψφχταβγδЖЗИ／＜＞ДжКЙЛωξ〃ΑΒΓ＄＃＠～')


class Tables(unittest.TestCase):
    def record(self, *lines):
        size, groups = T.TABLES['charhelp.dat']
        record = bytearray(size)
        record[0:2] = b'\x01\x02'
        for offset, line in zip(groups[0][0], lines):
            record[offset:offset + len(line.encode())] = line.encode()
        return bytes(record)

    def lines(self, record):
        return [record[offset:].split(b'\0')[0].decode() for offset in (2, 94, 186)]

    def test_lines_are_wrapped_and_leftovers_cleared(self):
        data = b'\2\0\0\0' + self.record('A flower.', 'It can', 'calm.') + self.record('Other.')
        used = set()
        out = T.patch_table('charhelp.dat', data, {T.key('A flower.\nIt can\ncalm.'): 'Uma flor.'}, used)
        self.assertEqual(len(out), len(data))
        self.assertEqual(self.lines(out[4:282]), ['Uma flor\uff0e', '', ''])
        self.assertEqual(out[4:6], b'\1\2')
        self.assertEqual(out[282:], data[282:])
        self.assertEqual(len(used), 1)

    def test_developer_notes_keep_their_line(self):
        note = '\u30b8\u30aa\u52b9\u679c'
        data = bytes(4) + self.record(note, 'Unable to lift.')
        out = T.patch_table('charhelp.dat', data, {T.key(note + '\nUnable to lift.'): 'Pesado.'})
        self.assertEqual(self.lines(out[4:]), [note, 'Pesado\uff0e', ''])

    def test_text_that_does_not_fit_is_refused(self):
        group = T.TABLES['charhelp.dat'][1][0]
        for text in ('palavra ' * 60, 'a' * 95):
            with self.assertRaises(T.TranslationError):
                T.table_lines(group, 'Short.', text)
        with self.assertRaises(T.TranslationError):
            T.table_lines(group, 'Up by %d.', 'Sobe.')


class Catalogues(unittest.TestCase):
    def test_every_sentence_fits_and_uses_the_font(self):
        self.assertTrue(LANGUAGES)
        for language in LANGUAGES:
            for name, text in T.load(language).items():
                with self.subTest(language=language.name, key=name, text=text):
                    for line in T.lines_for(text):
                        self.assertFalse([c for c in T.TAG.sub('', line)
                                          if not in_font(c)])

    def test_menu_and_table_texts_use_the_font(self):
        for language in LANGUAGES:
            for name, text in {**T.load(language, 'menu-*.json'), **T.load(language, 'table-*.json')}.items():
                with self.subTest(language=language.name, key=name, text=text):
                    self.assertFalse([c for c in T.TAG.sub('', text) if c != '\n' and not in_font(c)])

    def test_no_original_text_is_shipped(self):
        """Keys are hashes; a value equal to its own source would mean game text in the repository."""
        for language in LANGUAGES:
            for name, text in {**T.load(language), **T.load(language, 'table-*.json')}.items():
                self.assertNotEqual(T.key(T.punctuate(text)), name, json.dumps(text))


if __name__ == '__main__':
    unittest.main()
