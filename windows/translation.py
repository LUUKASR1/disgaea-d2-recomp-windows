"""Game text translations, applied to a local copy of the player's own files.

The repository ships only the translated sentences, keyed by a hash of the
original one; no game text, font or archive is distributed. build() reads the
START*.dat archives of the player's copy and writes translated ones to a
separate directory, which the port overlays on the disc (PS3_DISC_OVERLAY).
The game folder or ISO is never written to. Standard library only.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile

ARCHIVES = ('START.dat', 'START_1.dat', 'START_2.dat', 'START_3.dat', 'START_4.dat', 'START_5.dat', 'START_6.dat',
            'START_7.dat')
CACHE = 'cache'                 # the game's own disc cache (/dev_hdd1) while this translation is in use
FORMAT = 3                      # bump when build() output changes for the same translation
MAX_PIXELS = 640                # longest original dialogue line: 684
MAX_BYTES = 80                  # the game keeps each dialogue line in 84 bytes
MAX_LINES = 3
CELL, COLUMNS, SLOTS = 28, 36, 360
ACCENTED = 'áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ'
BASE = dict(zip(ACCENTED, 'aaaaeeiooouucAAAAEEIOOOUUC'))
CHARACTER = rb'(?:[\x20-\x7e]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2})'
LINE = re.compile(rb'\x01(' + CHARACTER + rb'+)\x00\x00')
BOX = re.compile(rb'(?:\x01' + CHARACTER + rb'+\x00\x00)+')
TAG = re.compile(r'<[^<>]*>')
# Pixel advance of each glyph at the dialogue size, used only to break lines.
_UPPER = (21, 20, 20, 22, 18, 17, 21, 19, 6, 12, 18, 16, 26, 20, 21, 21, 21, 21, 17, 19, 19, 22, 27, 19, 19, 18)
_LOWER = (17, 17, 16, 19, 17, 11, 17, 16, 6, 8, 16, 6, 23, 16, 18, 17, 18, 10, 15, 10, 17, 18, 24, 16, 17, 15)
_OTHER = {' ': 8, "'": 7, '"': 13, '-': 17, '&': 15, '(': 12, ')': 12, '=': 14, '．': 9, '，': 7, '！': 9, '？': 15,
          '：': 8, '；': 8, '・': 9}


class TranslationError(ValueError):
    pass


# --- archives -------------------------------------------------------------------------------------------------
def members(data):
    """[(name bytes, offset, size, unknown word)] of a NISPACK archive."""
    if len(data) < 16 or data[:8] != b'NISPACK\0':
        raise TranslationError('Arquivo START.dat não reconhecido.')
    count = struct.unpack_from('>I', data, 12)[0]
    if count > 100000 or 16 + count * 44 > len(data):
        raise TranslationError('Tabela do START.dat inválida.')
    rows = []
    for index in range(count):
        name, offset, size, word = struct.unpack_from('>32sIII', data, 16 + index * 44)
        if offset + size > len(data):
            raise TranslationError('Tabela do START.dat inválida.')
        rows.append((name, offset, size, word))
    return rows


def repack(data, replacements):
    """The same archive with some members replaced; order and unknown words are kept."""
    rows = members(data)
    header, body = bytearray(data[:16]), []
    cursor = 16 + len(rows) * 44
    for name, offset, size, word in rows:
        content = replacements.get(name.split(b'\0')[0].decode('ascii', 'replace'))
        if content is None:
            content = data[offset:offset + size]
        padding = -cursor % 2048
        cursor += padding
        header += struct.pack('>32sIII', name, cursor, len(content), word)
        body += (b'\0' * padding, content)
        cursor += len(content)
    return bytes(header) + b''.join(body)


# --- dialogue -------------------------------------------------------------------------------------------------
def key(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]


def width(text):
    total = 0
    for char in TAG.sub('', text):
        char = BASE.get(char, char)
        if 'A' <= char <= 'Z':
            total += _UPPER[ord(char) - 65]
        elif 'a' <= char <= 'z':
            total += _LOWER[ord(char) - 97]
        elif '0' <= char <= '9':
            total += 20
        else:
            total += _OTHER.get(char, 16 if char < '\x7f' else CELL)
    return total


def punctuate(text):
    """The game's own lines use full-width punctuation, drawn at the right width by its font."""
    table = str.maketrans({',': '，', '.': '．', '!': '！', '?': '？', ':': '：', ';': '；', '*': '＊',
                           '…': '．．．', '—': '-', '–': '-', '“': '"', '”': '"', '‘': "'", '’': "'"})
    parts = re.split(r'(<[^<>]*>)', text)
    return ''.join(part if part.startswith('<') else part.translate(table) for part in parts)


def _fits(line, pixels=MAX_PIXELS):
    return width(line) <= pixels and len(line.encode('utf-8')) <= MAX_BYTES


def _colours(lines):
    """A colour that goes on in the next line is closed and opened again, as the game's own texts do."""
    result, carried = [], ''
    for line in lines:
        line = carried + line
        opened = re.findall(r'<c[^<>]*>|</c>', line)
        carried = opened[-1] if opened and opened[-1] != '</c>' else ''
        result.append(line + '</c>' if carried else line)
    return result


def wrap(text, pixels=MAX_PIXELS):
    """Break a translation into display lines; an explicit newline is kept."""
    lines = []
    for paragraph in punctuate(text).split('\n'):
        current = ''
        for word in paragraph.split(' '):
            candidate = current + ' ' + word if current else word
            if current and not _fits(candidate, pixels):
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return _colours(lines)


def lines_for(text, limit=MAX_LINES):
    """Balanced lines: the narrowest width that still needs the fewest lines."""
    best = wrap(text)
    if any(not _fits(line) for line in best):
        raise TranslationError('Linha longa demais: ' + text)
    if len(best) > limit:
        raise TranslationError('Mais de %d linhas: %s' % (limit, text))
    if '\n' not in text and len(best) > 1:
        for pixels in range(MAX_PIXELS // 2, MAX_PIXELS, 20):
            trial = wrap(text, pixels)
            if len(trial) == len(best) and all(_fits(line) for line in trial):
                return trial
    return best


def talk_records(data):
    """[(offset, raw)] of each distinct script in talk.dat, plus the base of the scripts."""
    count, again = struct.unpack_from('>II', data)
    base = 8 + count * 56
    if count != again or base > len(data):
        raise TranslationError('talk.dat não reconhecido.')
    offsets = sorted({struct.unpack_from('>I', data, 8 + i * 56)[0] for i in range(count)})
    if offsets and base + offsets[-1] > len(data):
        raise TranslationError('talk.dat não reconhecido.')
    ends = offsets[1:] + [len(data) - base]
    return base, [(start, data[base + start:base + end]) for start, end in zip(offsets, ends)]


def box_text(raw):
    return '\n'.join(match.group(1).decode('utf-8') for match in LINE.finditer(raw))


def patch_talk(data, texts, used=None):
    base, records = talk_records(data)

    def replace(match):
        original = key(box_text(match.group()))
        if original not in texts:
            return match.group()
        if used is not None:
            used.add(original)
        return b''.join(b'\x01' + line.encode('utf-8') + b'\0\0' for line in lines_for(texts[original]))

    moved, body, cursor = {}, [], 0
    for start, raw in records:
        raw = BOX.sub(replace, raw)
        moved[start] = cursor
        body.append(raw)
        cursor += len(raw)
    table = bytearray(data[:base])
    for index in range(struct.unpack_from('>I', data)[0]):
        position = 8 + index * 56
        struct.pack_into('>I', table, position, moved[struct.unpack_from('>I', table, position)[0]])
    return bytes(table) + b''.join(body)


# --- font -----------------------------------------------------------------------------------------------------
def _unpack_font(data):
    if data[:4] != b'txf\0':
        raise TranslationError('Fonte do jogo não reconhecida.')
    expected, packed, marker = struct.unpack_from('<III', data, 4)
    if packed != len(data) - 4 or expected != 16 + 1024 * CELL * (SLOTS // COLUMNS) * 2:
        raise TranslationError('Fonte do jogo não reconhecida.')
    out, i = bytearray(), 16
    while i < len(data):
        value = data[i]
        i += 1
        if value != marker:
            out.append(value)
            continue
        distance = data[i]
        i += 1
        if distance == marker:
            out.append(marker)
            continue
        distance -= distance > marker
        count = data[i]
        i += 1
        pattern = bytes(out[-distance:])
        out += (pattern * (count // distance + 1))[:count]
    if len(out) != expected:
        raise TranslationError('Fonte do jogo não reconhecida.')
    return out


def _pack_font(data):
    """The game's escape LZ. References never overlap their output (its copy may run in wide chunks)."""
    counts = Counter(data)
    marker = min(range(256), key=lambda value: (counts[value], value))
    out, last, i, size = bytearray(), {}, 0, len(data)
    while i < size:
        length = distance = 0
        chunk = bytes(data[i:i + 4])
        if len(chunk) == 4:
            for previous in (last.get(chunk), i - 4, i - 64, i - 128, i - 254):
                if previous is None or previous < 0 or not 4 <= i - previous <= 254:
                    continue
                limit, count = min(255, size - i, i - previous), 0
                while count < limit and data[previous + count] == data[i + count]:
                    count += 1
                if count > length:
                    length, distance = count, i - previous
            last[chunk] = i
        if length >= 4:
            out += bytes((marker, distance + (distance >= marker), length))
            i += length
        else:
            value = data[i]
            out.append(value)
            if value == marker:
                out.append(marker)
            i += 1
    return b'txf\0' + struct.pack('<III', size, len(out) + 12, marker) + bytes(out)


def _stroke(points, thickness):
    segments = list(zip(points, points[1:])) or [(points[0], points[0])]

    def alpha(x, y):
        best = 99.0
        for (ax, ay), (bx, by) in segments:
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0.0
            best = min(best, ((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2) ** 0.5)
        return max(0.0, min(1.0, thickness + 0.5 - best))
    return alpha


def _accent(char, center):
    """Accent strokes around x = center, drawn in rows 1 to 7 of the cell."""
    c = center
    if char in 'áéíóúÁÉÍÓÚ':
        return [_stroke([(c - 1.4, 6.0), (c + 2.0, 2.4)], 1.35)]
    if char in 'àÀ':
        return [_stroke([(c + 1.4, 6.0), (c - 2.0, 2.4)], 1.35)]
    if char in 'âêôÂÊÔ':
        return [_stroke([(c - 4.0, 6.0), (c, 2.6), (c + 4.0, 6.0)], 1.1)]
    if char in 'ãõÃÕ':
        return [_stroke([(c - 4.6, 5.2), (c - 3.4, 3.9), (c - 1.8, 3.6), (c, 4.4),
                         (c + 1.8, 5.2), (c + 3.4, 4.9), (c + 4.6, 3.6)], 1.05)]
    if char in 'üÜ':
        return [_stroke([(c - 3.3, 4.4)], 1.7), _stroke([(c + 3.3, 4.4)], 1.7)]
    return [_stroke([(c + 0.2, 23.8), (c + 1.7, 25.0), (c + 0.9, 26.6), (c - 1.6, 26.5)], 0.85)]


def _resample(rows, top, bottom, new_top, new_bottom):
    """Squash rows top..bottom into new_top..new_bottom (area average)."""
    result = [[0.0] * CELL for _ in range(CELL)]
    scale = (bottom - top + 1) / (new_bottom - new_top + 1)
    for row in range(new_top, new_bottom + 1):
        start = top + (row - new_top) * scale
        end, y = start + scale, int(start)
        while y < end - 1e-9 and y < CELL:
            part = min(end, y + 1) - max(start, y)
            for x in range(CELL):
                result[row][x] += rows[y][x] * part / scale
            y += 1
    return result


def patch_font(packed, index):
    """Draw the accented letters into the free cells of the player's font, from its own letters."""
    atlas = _unpack_font(packed)
    index = bytearray(index)
    used = struct.unpack_from('>H', index)[0]       # the game searches exactly this many entries
    if not 0 < used <= SLOTS or 16 + 4 * SLOTS > len(index):
        raise TranslationError('Fonte do jogo não reconhecida.')
    codes = [bytes(index[16 + 4 * i:20 + 4 * i]).rstrip(b'\0') for i in range(used)]
    missing = [char for char in ACCENTED if char.encode('utf-8') not in codes]
    if used + len(missing) > SLOTS:
        raise TranslationError('Sem espaço livre na fonte do jogo.')

    def address(slot, x, y):
        return 16 + ((slot // COLUMNS * CELL + y) * 1024 + slot % COLUMNS * CELL + x) * 2

    for slot, char in enumerate(missing, used):
        # Plain letters are displayed with the full-width set (U+FF21...), so accents build on it.
        source = codes.index(chr(ord(BASE[char]) + 0xFEE0).encode('utf-8'))
        words = [[struct.unpack_from('>H', atlas, address(source, x, y))[0] for x in range(CELL)] for y in range(CELL)]
        colour = Counter(word & 0xFFF for row in words for word in row if word >> 12 == 15).most_common(1)[0][0]
        alpha = [[(word >> 12) / 15 for word in row] for row in words]
        if char == 'í':
            alpha = [[0.0] * CELL if y < 8 else row for y, row in enumerate(alpha)]
        inked = [y for y in range(CELL) if any(alpha[y])]
        columns = [x for x in range(CELL) if any(row[x] > 0.5 for row in alpha)]
        if char in 'çÇ':
            alpha = _resample(alpha, inked[0], inked[-1], inked[0], 23)
        elif char.isupper():
            alpha = _resample(alpha, inked[0], inked[-1], 8, inked[-1])
        for stroke in _accent(char, (columns[0] + columns[-1] + 1) / 2):
            for y in range(CELL):
                for x in range(CELL):
                    alpha[y][x] = max(alpha[y][x], stroke(x + 0.5, y + 0.5))
        for y in range(CELL):
            for x in range(CELL):
                value = min(15, int(alpha[y][x] * 15 + 0.5))
                old = struct.unpack_from('>H', atlas, address(slot, x, y))[0]
                struct.pack_into('>H', atlas, address(slot, x, y), value << 12 | (colour if value else old & 0xFFF))
        index[16 + 4 * slot:20 + 4 * slot] = char.encode('utf-8').ljust(4, b'\0')
    struct.pack_into('>H', index, 0, used + len(missing))
    return _pack_font(atlas), bytes(index)


# --- tables ---------------------------------------------------------------------------------------------------
# Fixed-size records after a 4-byte header. Per table: record size and its texts, each one a group of
# lines (offsets), the bytes each line may use and the widest line in pixels. Names of items, skills,
# spells and classes are other fields of the same records and are never touched.
TABLES = {
    'mitem.dat': (240, [((82,), 140, 1060)]),
    'magic.dat': (296, [((10,), 147, 1100)]),
    'mskill.dat': (232, [((95,), 131, 1160)]),
    'charhelp.dat': (278, [((2, 94, 186), 91, 640)]),
    'zukan.dat': (1340, [((40, 140, 240, 340, 440, 540, 640, 740), 99, 700)]),
    'WISH.dat': (272, [((40,), 87, 560), ((128,), 135, 900)]),
    'GE.dat': (164, [((46,), 116, 820)]),
    'HABIT.dat': (416, [((72, 136, 200, 264), 63, 304)]),
    'CheatShopInformation.dat': (782, [((46, 114, 182, 250, 318, 386, 454, 522), 67, 470)]),
    'charPersonal.dat': (74, [((5,), 68, 290)]),
    'LikabilityTalk.dat': (92, [((3,), 88, 600)]),
    'TrainingContent.dat': (250, [((48,), 43, 290)]),
    'ship.dat': (392, [((59, 167, 275), 107, 570)]),
    'Feature.dat': (92, [((3,), 88, 632)]),
    'EventViewer.dat': (128, [((4,), 123, 583)]),
    'dungeon.dat': (90, [((38,), 51, 321)]),
}


JAPANESE = re.compile('[\u3040-\u30ff\u4e00-\u9fff]')


def table_groups(name, data):
    """Yield (record start, group, text) of every translatable text; lines are joined by a newline."""
    size, groups = TABLES[name]
    for start in range(4, len(data) - size + 1, size):
        for group in groups:
            lines = []
            for offset in group[0]:
                field = data[start + offset:start + offset + group[1] + 1]
                try:
                    lines.append(field.split(b'\0')[0].decode('utf-8'))
                except UnicodeDecodeError:
                    lines = []
                    break
            text = '\n'.join(lines).rstrip('\n')
            if text:
                yield start, group, text


def table_lines(group, source, text):
    """The lines of a translated table text, checked against the room of its fields."""
    offsets, room, pixels = group
    if FORMAT_SPEC.findall(source) != FORMAT_SPEC.findall(text):
        raise TranslationError('Campos diferentes no texto: ' + text)
    if len(offsets) == 1:
        lines = [menu_text(source, text).decode('utf-8')]
    else:
        lines = []
        for paragraph in punctuate(text).split('\n'):
            current = ''
            for word in paragraph.split(' '):
                candidate = current + ' ' + word if current else word
                if current and width(candidate) > pixels:
                    lines.append(current)
                    current = word
                else:
                    current = candidate
            lines.append(current)
        # Notes left in Japanese by the developers are not part of the text; they stay in their lines.
        for index, line in enumerate(source.split('\n')):
            if JAPANESE.search(line):
                lines.insert(index, line)
    if len(lines) > len(offsets):
        raise TranslationError('Linhas demais: ' + text)
    if any(width(line) > pixels or len(line.encode('utf-8')) > room for line in lines):
        raise TranslationError('Linha longa demais: ' + text)
    return lines


def patch_table(name, data, texts, used=None):
    out = bytearray(data)
    for start, group, source in table_groups(name, data):
        text = texts.get(key(source))
        if text is None:
            continue
        lines = table_lines(group, source, text)
        for index, offset in enumerate(group[0]):
            line = lines[index].encode('utf-8') if index < len(lines) else b''
            old = data[start + offset:].split(b'\0', 1)[0]
            out[start + offset:start + offset + max(len(old), len(line))] = line.ljust(len(old), b'\0')
        if used is not None:
            used.add(key(source))
    return bytes(out)


# --- menus ----------------------------------------------------------------------------------------------------
FORMAT_SPEC = re.compile(r'%[-+ #0]*\d*(?:\.\d+)?[a-zA-Z]')
MENU_STRING = re.compile(rb'(?<=\0)(?:' + CHARACTER + rb'|[\x01-\x1f])+(?=\0)')


def menu_text(source, text):
    """The bytes the game gets for a menu text: its punctuation, and the same printf fields in the same order."""
    if FORMAT_SPEC.findall(source) != FORMAT_SPEC.findall(text):
        raise TranslationError('Campos diferentes no texto de menu: ' + text)
    pieces, last = [], 0
    for match in FORMAT_SPEC.finditer(text):
        pieces += (punctuate(text[last:match.start()]), match.group())
        last = match.end()
    return ''.join(pieces + [punctuate(text[last:])]).encode('utf-8')


def _fnv(data):
    value = 2166136261
    for byte in data:
        value = (value ^ byte) * 16777619 & 0xFFFFFFFF
    return value


def patch_menu(elf, texts, used=None):
    """Writes that translate the menus in the loaded executable (port/src/d2_menu.cpp), or None.

    A text that fits goes over the original one. A longer one goes to the unused addresses between
    the code and data segments, and every pointer to the original is redirected to it."""
    if len(elf) < 64 or elf[:6] != b'\x7fELF\x02\x02':
        raise TranslationError('Executável do jogo não reconhecido.')
    table, size, count = struct.unpack_from('>Q', elf, 32)[0], *struct.unpack_from('>HH', elf, 54)
    segments = []
    for index in range(count):
        kind, _, offset, address, _, length, memory, _ = struct.unpack_from('>IIQQQQQQ', elf, table + index * size)
        if kind == 1 and memory:
            segments.append((address, offset, length, memory))
    if len(segments) != 2:
        raise TranslationError('Executável do jogo não reconhecido.')
    segments.sort()
    free, limit = (segments[0][0] + segments[0][3] + 15) & ~15, segments[1][0]
    found, pointers = {}, {}
    for address, offset, length, _ in segments:
        image = elf[offset:offset + length]
        for match in MENU_STRING.finditer(image):
            try:
                source = match.group().decode('utf-8')
            except UnicodeDecodeError:
                continue
            if key(source) in texts:
                end = match.end()
                while end < length and not image[end]:
                    end += 1
                found[address + match.start()] = (source, match.group(), end - match.start() - 1)
    wanted = {start for start in found}
    inside = set()                      # empty strings kept in the padding after a text
    for address, offset, length, _ in segments:
        for position, (value,) in enumerate(struct.iter_unpack('>I', elf[offset:offset + length // 4 * 4])):
            if value in wanted:
                pointers.setdefault(value, []).append(address + position * 4)
            elif segments[0][0] <= value < segments[1][0] + segments[1][2]:
                inside.add(value)
    writes, placed = [], {}
    for start, (source, original, room) in sorted(found.items()):
        text = menu_text(source, texts[key(source)])
        room = min([room] + [value - start - 1 for value in range(start + 1, start + room + 1) if value in inside])
        if len(text) <= room:
            old = original.ljust(max(len(original), len(text)) + 1, b'\0')
            writes.append((start, old, text.ljust(len(old), b'\0')))
        elif start in pointers:
            if text not in placed:
                if free + len(text) + 1 > limit:
                    raise TranslationError('Sem espaço para os textos dos menus.')
                placed[text] = free
                writes.append((free, bytes(len(text) + 1), text + b'\0'))
                free += len(text) + 1
            for pointer in pointers[start]:
                writes.append((pointer, struct.pack('>I', start), struct.pack('>I', placed[text])))
        else:
            continue
        if used is not None:
            used.add(key(source))
    if not writes:
        return None
    return b'D2M1' + struct.pack('>I', len(writes)) + b''.join(
        struct.pack('>III', address, len(new), _fnv(old)) + new for address, old, new in writes)


# --- the player's copy ----------------------------------------------------------------------------------------
def folder_reader(root):
    """read(name) over an extracted game folder (the one holding PS3_GAME, or PS3_GAME itself)."""
    root = Path(root)
    data = next((path for path in (root / 'PS3_GAME/USRDIR/Data', root / 'USRDIR/Data', root / 'Data') if path.is_dir()), None)
    if data is None:
        raise TranslationError('Pasta do jogo não encontrada: ' + str(root))
    return lambda name: (data / name).read_bytes() if (data / name).is_file() else None


def iso_reader(image):
    """read(name) over the ISO 9660 directory of a decrypted PS3 image."""
    image = Path(image)
    block = 2048

    def entries(stream, extent, size):
        stream.seek(extent * block)
        data, position = stream.read(size), 0
        while position < len(data):
            length = data[position]
            if not length:                                      # records never cross a block
                position = (position // block + 1) * block
                continue
            record = data[position:position + length]
            position += length
            if len(record) < 34:
                raise TranslationError('Diretório da ISO inválido.')
            name = record[33:33 + record[32]]
            yield (name.split(b';')[0].decode('ascii', 'replace').upper(), struct.unpack_from('<I', record, 2)[0],
                   struct.unpack_from('<I', record, 10)[0], record[25])

    with image.open('rb') as stream:
        stream.seek(16 * block)
        volume = stream.read(block)
        if len(volume) != block or volume[:6] != b'\x01CD001':
            raise TranslationError('A tradução não consegue ler esta ISO; use a pasta do jogo.')
        extent, size = struct.unpack_from('<I', volume, 158)[0], struct.unpack_from('<I', volume, 166)[0]
        for part in ('PS3_GAME', 'USRDIR', 'DATA'):
            found = [row for row in entries(stream, extent, size) if row[0] == part and row[3] & 2]
            if not found:
                raise TranslationError('Pasta ' + part + ' não encontrada na ISO.')
            extent, size = found[0][1:3]
        files = {name: (start, length) for name, start, length, flags in entries(stream, extent, size) if not flags & 0x82}

    def read(name):
        row = files.get(name.upper())
        if row is None:
            return None
        with image.open('rb') as stream:
            stream.seek(row[0] * block)
            data = stream.read(row[1])
        if len(data) != row[1]:
            raise TranslationError('ISO incompleta.')
        return data
    return read


def with_update(read, update):
    """The disc's archives plus START_7.dat of the installed 1.40 update."""
    path = Path(update) / 'USRDIR/Data/START_7.dat'
    return lambda name: (path.read_bytes() if path.is_file() else None) if name == 'START_7.dat' else read(name)


# --- build ---------------------------------------------------------------------------------------------------
def load(directory, pattern='talk-*.json'):
    """Every translated sentence of a language: {key: text} merged from its JSON files."""
    texts = {}
    for path in sorted(Path(directory).glob(pattern)):
        for name, text in json.loads(path.read_text(encoding='utf-8')).items():
            if not re.fullmatch('[0-9a-f]{12}', name) or not isinstance(text, str) or not text:
                raise TranslationError('Entrada inválida em ' + path.name + ': ' + name)
            if texts.setdefault(name, text) != text:
                raise TranslationError('Tradução repetida em ' + path.name + ': ' + name)
    if not texts:
        raise TranslationError('Tradução não encontrada.')
    return texts


def patch_archive(data, texts, used=None, tables=None):
    """The translated archive, or None when nothing in it changes."""
    contents = {name.split(b'\0')[0].decode('ascii', 'replace'): data[offset:offset + size]
                for name, offset, size, _ in members(data)}
    changed = {}
    if 'talk.dat' in contents:
        changed['talk.dat'] = patch_talk(contents['talk.dat'], texts, used)
    if 'font.lzs' in contents and 'font.ffm' in contents:
        changed['font.lzs'], changed['font.ffm'] = patch_font(contents['font.lzs'], contents['font.ffm'])
    for name in TABLES if tables else ():
        if name in contents:
            changed[name] = patch_table(name, contents[name], tables, used)
    changed = {name: value for name, value in changed.items() if value != contents[name]}
    return repack(data, changed) if changed else None


def fingerprint(read, texts, tables=None):
    digest = hashlib.sha256(json.dumps([FORMAT, sorted(texts.items()), sorted((tables or {}).items())]).encode('utf-8'))
    for name in ARCHIVES:
        data = read(name)
        digest.update(name.encode() + b'\0' + (hashlib.sha256(data).digest() if data is not None else b'-'))
    return digest.hexdigest()


def build_menu(executable, texts, output):
    """Prepare the menu texts for the player's decrypted EBOOT. Returns the file, or None."""
    path = Path(output) / 'menu.bin'
    data = patch_menu(Path(executable).read_bytes(), texts) if texts else None
    if data is None:
        path.unlink(missing_ok=True)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return path


def build(read, texts, output, progress=None, tables=None):
    """Write the translated archives. read(name) returns the bytes of a START*.dat of the
    player's copy, or None. Returns the overlay directory; unchanged input is not rebuilt."""
    output = Path(output)
    stamp, wanted = output / 'traducao.json', fingerprint(read, texts, tables)
    try:
        if json.loads(stamp.read_text(encoding='utf-8'))['fingerprint'] == wanted:
            return output
    except (OSError, ValueError, KeyError, TypeError):
        pass
    target = output / 'Data'
    target.mkdir(parents=True, exist_ok=True)
    stamp.unlink(missing_ok=True)           # an interrupted build is never taken as complete
    # The game keeps what it read in a cache on /dev_hdd1, by file name: after a change it would show the old text.
    if (output / CACHE).exists():
        shutil.rmtree(output / CACHE)
    used = set()
    for position, name in enumerate(ARCHIVES):
        if progress:
            progress(position, len(ARCHIVES))
        data = read(name)
        patched = patch_archive(data, texts, used, tables) if data is not None else None
        path = target / name
        if patched is None:
            path.unlink(missing_ok=True)
            continue
        handle, temporary = tempfile.mkstemp(dir=target, prefix=name)
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(patched)
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    stamp.write_text(json.dumps({'fingerprint': wanted, 'sentences': len(used)}), encoding='utf-8')
    return output
