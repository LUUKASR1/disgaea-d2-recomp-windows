"""Slides of the launcher's home page: pictures of the game and what each version brought.

Nothing from the game is packed with the launcher. The pictures come from the player's own copy (title art, F12
captures) and from the screenshots this project already publishes on GitHub, listed in docs/launcher/slides.json,
fetched at run time, checked by hash and kept in <home>/launcher-slides for offline use."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import urllib.error
import urllib.request
import zlib

BASE_URL = 'https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/eu-preview/docs/launcher/'
# A version still being tested has its slides only in its own branch.
VERSION_URL = 'https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/versao/{}/docs/launcher/'
WIDTH, HEIGHT = 760, 430
MAX_SLIDES, MAX_MANIFEST, MAX_IMAGE = 12, 65536, 2 * 1024 * 1024
PNG = b'\x89PNG\r\n\x1a\n'


def _texts(value, kind):
    """{language: text or lines} with only well-formed entries."""
    if not isinstance(value, dict):
        return {}
    if kind is str:
        return {k: v[:80] for k, v in value.items() if isinstance(k, str) and isinstance(v, str)}
    return {k: [line[:160] for line in v[:4] if isinstance(line, str)] for k, v in value.items()
            if isinstance(k, str) and isinstance(v, list)}


def parse_manifest(text):
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('slides'), list):
        raise ValueError('Invalid slides list')
    slides = []
    for item in data['slides'][:MAX_SLIDES]:
        if not isinstance(item, dict):
            continue
        image, digest = item.get('image'), item.get('sha256')
        if (not isinstance(image, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,60}\.png', image) or
                not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)):
            continue
        slides.append({'image': image, 'sha256': digest, 'version': str(item.get('version') or ''),
                       'title': _texts(item.get('title'), str), 'lines': _texts(item.get('lines'), list)})
    return slides


def folder(home):
    return Path(home) / 'launcher-slides'


def _good(path, digest):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def cached_slides(home):
    """Slides whose picture is already on disk, with 'path' set."""
    try:
        slides = parse_manifest((folder(home) / 'slides.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [dict(s, path=folder(home) / s['image']) for s in slides if _good(folder(home) / s['image'], s['sha256'])]


def _get(url, limit, opener):
    request = urllib.request.Request(url, headers={'User-Agent': 'DisgaeaD2Launcher'})
    with opener(request, timeout=10) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response too large')
    return data


def _write(path, data):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def fetch_slides(home, opener=urllib.request.urlopen, version=''):
    """Bring the list and the missing pictures from the project's page. Returns True if anything changed."""
    base = BASE_URL
    try:
        raw = _get(base + 'slides.json', MAX_MANIFEST, opener)
    except urllib.error.HTTPError as error:
        if error.code != 404 or not re.fullmatch(r'\d+\.\d+\.\d+', version):
            raise
        base = VERSION_URL.format(version)
        raw = _get(base + 'slides.json', MAX_MANIFEST, opener)
    slides = parse_manifest(raw.decode('utf-8'))
    target = folder(home)
    target.mkdir(parents=True, exist_ok=True)
    listing = target / 'slides.json'
    changed = not listing.is_file() or listing.read_bytes() != raw
    for slide in slides:
        path = target / slide['image']
        if _good(path, slide['sha256']):
            continue
        data = _get(base + slide['image'], MAX_IMAGE, opener)
        if data[:8] == PNG and hashlib.sha256(data).hexdigest() == slide['sha256']:
            _write(path, data)
            changed = True
    if changed:
        _write(listing, raw)
    return changed


def caption(slide, language):
    """(title, lines) in the player's language, English otherwise; None for a picture without news."""
    title = slide['title'].get(language) or slide['title'].get('en')
    lines = slide['lines'].get(language) or slide['lines'].get('en') or []
    return (title, lines) if title else None


def notes_caption(sections, limit=3):
    """The same from this version's release notes, for a launcher newer than the list on GitHub."""
    if not sections:
        return None
    title, body = sections[0]
    lines = [re.sub(r'^•\s*', '', line) for line in body if line.startswith('•')]
    lines = [line if len(line) <= 110 else line[:107].rsplit(' ', 1)[0] + '…' for line in lines[:limit]]
    return (title, lines) if lines else None


def player_captures(limit=3):
    """The player's newest F12 captures."""
    base = os.environ.get('D2_SCREENSHOT_DIR') or (
        os.path.join(os.environ['USERPROFILE'], 'Pictures', 'Disgaea D2') if os.environ.get('USERPROFILE') else '')
    if not base:
        return []
    try:
        shots = [(p.stat().st_mtime, p) for p in Path(base).glob('DisgaeaD2_*.png') if p.is_file()]
    except OSError:
        return []
    return [p for _, p in sorted(shots, reverse=True)[:limit]]


def cover_scale(width, height):
    """Largest whole-number reduction that still covers the slide (Tk drops pixels: uneven steps look jagged);
    0 if the picture is too small."""
    return min(width // WIDTH, height // HEIGHT)


# ---- small PNG scaler: Tk only drops pixels when shrinking, which breaks the logo's outline -------------------------

def _decode(data):
    if data[:8] != PNG:
        raise ValueError('Not a PNG')
    at, packed, head = 8, b'', None
    while at + 8 <= len(data):
        size, kind = struct.unpack('>I4s', data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        if kind == b'IHDR':
            head = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT':
            packed += body
        at += 12 + size
    width, height, depth, color, _, _, interlace = head
    if depth != 8 or color not in (2, 6) or interlace or width * height > 1024 * 1024:
        raise ValueError('Unsupported PNG')
    step = 4 if color == 6 else 3
    raw, rows, previous = zlib.decompress(packed), [], bytearray(width * step)
    stride = width * step
    for y in range(height):
        mode, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            left = line[i - step] if i >= step else 0
            up = previous[i]
            if mode == 1:
                line[i] = (line[i] + left) & 255
            elif mode == 2:
                line[i] = (line[i] + up) & 255
            elif mode == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif mode == 4:
                corner = previous[i - step] if i >= step else 0
                guess = left + up - corner
                a, b, c = abs(guess - left), abs(guess - up), abs(guess - corner)
                line[i] = (line[i] + (left if a <= b and a <= c else up if b <= c else corner)) & 255
        rows.append(line)
        previous = line
    return width, height, step, rows


def shrink_png(data, width):
    """A PNG scaled down to `width`, averaging the pixels (alpha weighted)."""
    w, h, step, rows = _decode(data)
    if width >= w:
        return data
    height = max(1, round(h * width / w))
    spans = lambda size, count: [(i * size / count, (i + 1) * size / count) for i in range(count)]
    def weights(a, b):
        return [(k, min(b, k + 1) - max(a, k)) for k in range(int(a), min(int(b) + 1, 10 ** 6)) if min(b, k + 1) > max(a, k)]
    columns = [weights(a, b) for a, b in spans(w, width)]
    out = bytearray()
    for a, b in spans(h, height):
        lines = [(rows[k], share) for k, share in weights(a, b) if k < h]
        out.append(0)
        for column in columns:
            red = green = blue = alpha = total = 0.0
            for line, share in lines:
                for k, part in column:
                    if k >= w:
                        continue
                    i, amount = k * step, share * part
                    opacity = line[i + 3] * amount if step == 4 else 255 * amount
                    red += line[i] * opacity; green += line[i + 1] * opacity; blue += line[i + 2] * opacity
                    alpha += opacity; total += amount
            out += bytes((round(red / alpha), round(green / alpha), round(blue / alpha), round(alpha / total))) if alpha else b'\0\0\0\0'
    chunk = lambda kind, body: struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    return (PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(bytes(out), 6)) + chunk(b'IEND', b''))
