"""Sharper letters and textures made on the player's PC from the player's own copy; nothing of the game is distributed.

The game replaces a texture by the picture whose name starts with the hash of the original (port/graphics/texture_pack.h).
The letters come straight from the font in START*.dat. The other textures are saved by the game while it is played, enlarged
by Real-ESRGAN after it closes and used from the next start on."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
import zlib

MODES = ('off', 'letters', 'all')
FOLDER = 'texturas-hd'
FONT_WIDTH, FONT_CELL = 1024, 28
FONT_VERSION = 1            # bump when the pictures of the letters change
CONTRAST = 1.7              # edge of the enlarged letters: closest to letters drawn at the final size
FONT_FORMATS = (0xA3, 0x83, 0xE3, 0xC3)   # A4R4G4B4, linear or not, with either coordinate type
NAME = re.compile(r'([0-9a-f]{16})_(\d+)x(\d+)_f([0-9A-F]{2})\.png')
COLOUR_FORMATS = {0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x97, 0x9D, 0x9E}   # not palette indexes nor two channels
BATCH, SMALLEST, LARGEST = 24, 16, 2048 * 2048
MAX_SECONDS = 300           # what is left waits for the next time the game closes


def folder(home):
    return Path(home) / FOLDER


def fnv(data, value=1469598103934665603):
    for byte in data:
        value = ((value ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return value


def png(width, height, rows):
    """An RGBA PNG from its rows of bytes."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(b''.join(b'\0' + row for row in rows), 6)) + chunk(b'IEND', b''))


def _write(path, data):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_bytes(data)
    os.replace(temporary, path)


# --- letters --------------------------------------------------------------------------------------------------
_NEAR, _FAR = (-9 / 128, 111 / 128, 29 / 128, -3 / 128), (-3 / 128, 29 / 128, 111 / 128, -9 / 128)   # Catmull-Rom at 1/4 and 3/4


def _double(line):
    """Twice the samples of a line, by cubic interpolation; the ends repeat."""
    padded = [line[0], line[0], *line, line[-1], line[-1]]
    out = []
    for i in range(len(line)):
        a, b, c, d, e = padded[i:i + 5]
        out.append(_FAR[0] * a + _FAR[1] * b + _FAR[2] * c + _FAR[3] * d)
        out.append(_NEAR[0] * b + _NEAR[1] * c + _NEAR[2] * d + _NEAR[3] * e)
    return out


def enlarge_font(pixels, progress=None):
    """(width, height, rows) of the A4R4G4B4 atlas at twice its size. Each letter's cell is enlarged by itself, so that
    neighbours do not leak into each other, and its edge is made as steep as that of a letter drawn at the new size."""
    height = len(pixels) // (FONT_WIDTH * 2)
    words = struct.unpack('>%dH' % (FONT_WIDTH * height), pixels)
    rows = [bytearray(FONT_WIDTH * 8) for _ in range(height * 2)]
    for y in range(height):          # colours are flat inside a letter: repeated
        line = bytearray()
        for word in words[y * FONT_WIDTH:(y + 1) * FONT_WIDTH]:
            line += bytes(((word >> 8 & 15) * 17, (word >> 4 & 15) * 17, (word & 15) * 17, 0)) * 2
        rows[y * 2][:] = line
        rows[y * 2 + 1][:] = line
    for top in range(0, height, FONT_CELL):
        size = min(FONT_CELL, height - top)
        if progress:
            progress(top, height)
        for left in range(0, FONT_WIDTH, FONT_CELL):
            span = min(FONT_CELL, FONT_WIDTH - left)
            alpha = [[words[(top + y) * FONT_WIDTH + left + x] >> 12 for x in range(span)] for y in range(size)]
            if not any(map(any, alpha)):
                continue
            columns = [_double([row[x] for row in wide]) for wide in [[_double(row) for row in alpha]] for x in range(span * 2)]
            for x, column in enumerate(columns):
                at = (left * 2 + x) * 4 + 3
                for y, value in enumerate(column):
                    share = (value / 15 - 0.5) * CONTRAST + 0.5
                    rows[top * 2 + y][at] = 0 if share <= 0 else 255 if share >= 1 else int(share * 255 + 0.5)
    return FONT_WIDTH * 2, height * 2, rows


def fonts(read):
    """The different fonts (pixels only) inside the START*.dat archives."""
    from translation import ARCHIVES, TranslationError, _unpack_font, members
    found = []
    for name in ARCHIVES:
        data = read(name)
        if data is None:
            continue
        for member, offset, size, _ in members(data):
            if member.split(b'\0')[0] == b'font.lzs':
                try:
                    pixels = bytes(_unpack_font(data[offset:offset + size])[16:])
                except (TranslationError, IndexError):
                    continue
                if pixels not in found:
                    found.append(pixels)
    return found


def prepare_letters(home, reads, identity, progress=None):
    """Write the letters' pictures for every font the reads give. `identity` describes the files: unchanged, nothing is read."""
    pack = folder(home)
    stamp = pack / 'letras.json'
    wanted = {'version': FONT_VERSION, 'files': identity}
    try:
        saved = json.loads(stamp.read_text(encoding='utf-8'))
        if saved['source'] == wanted and all((pack / name).is_file() for name in saved['pictures']):
            return len(saved['pictures'])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    pack.mkdir(parents=True, exist_ok=True)
    pictures = []
    for pixels in {pixels: None for read in reads for pixels in fonts(read)}:
        height, base = len(pixels) // (FONT_WIDTH * 2), fnv(pixels)
        picture = None
        for kind in FONT_FORMATS:
            name = '%016x_%dx%d_f%02X.png' % (fnv(struct.pack('<III', FONT_WIDTH, height, kind), base), FONT_WIDTH, height, kind)
            picture = picture or png(*enlarge_font(pixels, progress))
            _write(pack / name, picture)
            pictures.append(name)
    _write(stamp, json.dumps({'source': wanted, 'pictures': pictures}).encode('utf-8'))
    return len(pictures)


# --- the other textures -----------------------------------------------------------------------------------------
def waiting(home):
    """Textures the game saved that have no enlarged version yet."""
    pack = folder(home)
    found = []
    for path in sorted((pack / 'dump').glob('*.png')):
        name = NAME.fullmatch(path.name)
        if not name or not path.stat().st_size:
            continue
        width, height, kind = int(name[2]), int(name[3]), int(name[4], 16)
        if (kind & 0x9F in COLOUR_FORMATS and min(width, height) >= SMALLEST and width * height <= LARGEST and
                not (pack / path.name).exists()):
            found.append(path)
        else:
            done(path)
    return found


def done(path):
    """Leave an empty file: it tells the game not to save this texture again, and takes no space."""
    path.write_bytes(b'')


def enhance(home, tool, progress=None, run=subprocess.run, clock=time.monotonic):
    """Enlarge what waiting() lists. Returns (made, left); raises OSError when the tool does not work on this PC."""
    pack, files, made, start = folder(home), waiting(home), 0, clock()
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    for first in range(0, len(files), BATCH):
        if clock() - start > MAX_SECONDS:
            return made, len(files) - first
        if progress:
            progress(first, len(files))
        batch = files[first:first + BATCH]
        with tempfile.TemporaryDirectory(dir=pack) as directory:
            source, target = Path(directory) / 'in', Path(directory) / 'out'
            source.mkdir()
            target.mkdir()
            for path in batch:
                shutil.copyfile(path, source / path.name)
            result = run([str(tool), '-i', str(source), '-o', str(target), '-n', 'realesr-animevideov3', '-s', '2', '-f', 'png'],
                         cwd=str(Path(tool).parent), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600, **flags)
            ready = [path for path in batch if (target / path.name).is_file() and (target / path.name).stat().st_size]
            if not ready:
                raise OSError('Real-ESRGAN: ' + ((result.stderr or b'').decode('utf-8', 'replace').strip()[-200:] or str(result.returncode)))
            for path in ready:
                os.replace(target / path.name, pack / path.name)
        for path in batch:
            done(path)
        made += len(ready)
    return made, 0


def own_pictures(home, settings_dir):
    """Pictures the player put in the game's own texture folder keep working, and win over the generated ones."""
    source = Path(settings_dir) / 'texture-pack' if settings_dir else None
    if source and source.is_dir():
        for path in source.glob('*.png'):
            target = folder(home) / path.name
            if not target.is_file() or target.stat().st_size != path.stat().st_size:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)


def environment(env, home, mode):
    env = dict(env)
    for name in ('D2_TEXTURE_PACK_DIR', 'D2_TEXTURE_PACK', 'D2_TEXTURE_DUMP'):
        env.pop(name, None)
    if mode != 'off':
        env['D2_TEXTURE_PACK_DIR'] = str(folder(home))
        if mode == 'all':
            env['D2_TEXTURE_DUMP'] = '1'
    return env


def size(home):
    return sum(path.stat().st_size for path in folder(home).rglob('*') if path.is_file())


def clear(home):
    shutil.rmtree(folder(home), ignore_errors=True)
