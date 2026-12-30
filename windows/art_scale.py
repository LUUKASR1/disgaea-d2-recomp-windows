"""Scale a picture smoothly with the standard library only.

Tk can only repeat or drop whole pixels, which leaves jagged edges. Here every row (and then every column) is handled as
one big integer with 16 bits for each byte, so Python averages a whole line at a time and a full window takes a moment."""
import struct
import zlib

PNG = b'\x89PNG\r\n\x1a\n'


def _weights(size, count, start, length):
    """For each output line: [(input line, share of 256)]. Neighbours are blended when growing, averaged when shrinking."""
    step = length / count
    reach = max(1.0, step)
    table = []
    for index in range(count):
        center = start + (index + 0.5) * step - 0.5
        shares = {}
        for line in range(int(center - reach) - 1, int(center + reach) + 2):
            share = 1 - abs(line - center) / reach
            if share > 0:
                line_used = min(size - 1, max(0, line))
                shares[line_used] = shares.get(line_used, 0) + share
        total = sum(shares.values())
        whole = {line: int(share * 256 / total) for line, share in shares.items()}
        whole[max(shares, key=shares.get)] += 256 - sum(whole.values())
        table.append([(line, share) for line, share in whole.items() if share])
    return table


def _blend(lines, table, width, shade=None):
    """Weighted sums of `lines` (each `width` bytes). `shade(index)` = (red, green, blue, share of 256) laid over a line."""
    mask = int.from_bytes(b'\xff\x00' * width, 'little')
    half = int.from_bytes(b'\x80\x00' * width, 'little')
    wide, result = {}, []
    for index, shares in enumerate(table):
        for line, _ in shares:
            if line not in wide:
                lanes = bytearray(2 * width)
                lanes[::2] = lines(line)
                wide[line] = int.from_bytes(lanes, 'little')
        first = min(line for line, _ in shares)
        for line in [line for line in wide if line < first]:
            del wide[line]
        value = sum(wide[line] * share for line, share in shares)
        cover = shade(index) if shade else None
        value = ((value + half) >> 8) & mask
        if cover and cover[3]:
            red, green, blue, share = cover
            tint = int.from_bytes(bytes((red, 0, green, 0, blue, 0)) * (width // 3), 'little')
            value = ((value * (256 - share) + tint * share + half) >> 8) & mask
        result.append(value.to_bytes(2 * width, 'little')[::2])
    return result


def cover_box(width, height, out_width, out_height, left=0.0, align=0.5):
    """The part (x, y, w, h) of a picture that fills the output without stretching. `left` skips that share of its left
    side and `align` says where the rest is cut: 0 keeps the left edge, 1 the right one."""
    x = width * left
    room = width - x
    scale = max(out_width / room, out_height / height)
    w, h = out_width / scale, out_height / scale
    return x + (room - w) * align, (height - h) / 2, w, h


def resize(pixels, width, height, out_width, out_height, box=None, shade=None):
    """RGB bytes scaled to (out_width, out_height). `shade(x)` = (red, green, blue, share of 256) darkens a column."""
    x, y, w, h = box or (0, 0, width, height)
    view, stride = memoryview(pixels), width * 3
    rows = _blend(lambda line: view[line * stride:(line + 1) * stride], _weights(height, out_height, y, h), stride)
    middle = b''.join(rows)

    def column(index):
        data = bytearray(3 * out_height)
        for channel in range(3):
            data[channel::3] = middle[index * 3 + channel::stride]
        return data
    columns = _blend(column, _weights(width, out_width, x, w), 3 * out_height, shade)
    result, out_stride = bytearray(3 * out_width * out_height), 3 * out_width
    for index, data in enumerate(columns):
        for channel in range(3):
            result[index * 3 + channel::out_stride] = data[channel::3]
    return bytes(result)


# ---- small transparent PNGs (the game's logo) ----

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
