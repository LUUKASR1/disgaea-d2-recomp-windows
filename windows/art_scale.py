"""Scale a picture smoothly with the standard library only.

Tk can only repeat or drop whole pixels, which leaves jagged edges. Here every row (and then every column) is handled as
one big integer with 16 bits for each byte, so Python averages a whole line at a time and a full window takes a moment."""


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
