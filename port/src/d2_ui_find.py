#!/usr/bin/env python3
"""Finds, in the player's own executable, the menu functions and variables that d2_native_options.cpp uses.

d2_ui_140.json holds, for each function of the 1.40 executable, its length and a hash of its instructions without the
addresses in them: nothing of the game can be read back from it. An executable built from the same sources with the same
compiler (Japan 1.30) has the same functions elsewhere. All must be found, as many times as there, and agree with the
calls between them, or no map is written and the game is built without these menus.

  d2_ui_find.py --elf EBOOT.elf --functions EBOOT.functions.json --out d2_ui_map_130.h     (CMake)
  d2_ui_find.py --elf EBOOT-140.elf --functions ... --learn                                (writes d2_ui_140.json)"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

TABLE = Path(__file__).with_name('d2_ui_140.json')

# Functions replaced or called, named after their place in 1.40.
FUNCTIONS = ('0001666C 00049A70 0004ABC8 0005A39C 0005E798 000601E4 0006A678 0006AF8C 0006C1A8 000720C8 00077F68 00081E2C '
             '000F0DCC 000F0DEC 000F0E1C 000F1240 000F1B34 0017CBF4 0017D84C 0018EEDC 0018FCF0 0018FD64 00192C60 00192D54 '
             '00193C78 00194148 00194390 001947C0 00198A78 00198F88 0019971C 0019AE90 0019BB3C 0019BF58 0019C044 0019CBC4 '
             '0019CF7C 0019D904 0019DC84 0019DF10 0019E474 0023F1C8 0024CFDC').split()
# Variables: the instruction that loads their address from the table of contents.
DATA = {'SCREEN': 0x49A84, 'BUSY': 0x49A8C, 'CONFIRM': 0x49B60, 'CAMERA': 0xF0E1C, 'MAP_CURSOR': 0x24D478, 'COLOURS': 0x19C0B4,
        'LAYERS': 0x4ABFC, 'TINT': 0x4D110, 'WHITE': 0x24D078, 'CANCEL': 0x24D7B0, 'UNITS': 0x24D054, 'ACTING': 0x24D048,
        'BATTLE': 0x24D034, 'NEAR_IDS': 0x24D134, 'NEAR_COUNT': 0x24D094, 'FAR_IDS': 0x23F318, 'FAR_COUNT': 0x23F2CC}
MAP_CALL = 0x603E4   # the call of the cursor's update whose registers hold the limits of the map


class Elf:
    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:6] != b'\x7fELF\x02\x02':
            raise ValueError('not a PS3 ELF')
        self.parts = []
        table, = struct.unpack_from('>Q', data, 32)
        size, count = struct.unpack_from('>HH', data, 54)
        for i in range(count):
            kind, _, offset, address, _, length = struct.unpack_from('>IIQQQQ', data, table + i * size)
            if kind == 1 and length:
                self.parts.append((address, data[offset:offset + length]))
        self.toc = self.word(struct.unpack_from('>Q', data, 24)[0] + 4)

    def word(self, address):
        for start, data in self.parts:
            if start <= address <= start + len(data) - 4:
                return struct.unpack_from('>I', data, address - start)[0]
        raise ValueError('address outside the executable: %#x' % address)


def signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) else value


def target(pc, word):
    """Where a direct jump goes, or None."""
    return (pc + signed(word & 0x3FFFFFC, 26)) & 0xFFFFFFFF if word >> 26 == 18 else None


def shape(elf, start, count):
    """The instructions with every address taken out: jumps to other functions, the table of contents and lis pairs."""
    out, high = [], set()
    for i in range(count):
        pc, word = start + 4 * i, elf.word(start + 4 * i)
        op, rt, ra = word >> 26, word >> 21 & 31, word >> 16 & 31
        to = target(pc, word)
        if to is not None:
            out.append('b%d %s' % (word & 3, to - start if start <= to < start + 4 * count else '-'))
            if word & 1:
                high = {r for r in high if r >= 14}
            continue
        if op == 15 and ra == 0:
            out.append('lis r%d' % rt)
            high.add(rt)
            continue
        if op in (14, 24) or 32 <= op <= 55 or op in (58, 62):
            base = rt if op == 24 else ra
            if base == 2 or base in high:
                out.append('%d r%d r%d @%d' % (op, rt, ra, word & 3 if op in (58, 62) else 0))
                if op in (14, 32, 34, 40, 42, 58) and rt != ra:
                    high.discard(rt)
                continue
            if op in (14, 32, 34, 40, 42, 58):
                high.discard(rt)
        out.append('%08x' % word)
    return hashlib.sha256('\n'.join(out).encode()).hexdigest()


def load_functions(path):
    return {int(f['start'], 16): (int(f['end'], 16) - int(f['start'], 16)) // 4 for f in json.loads(Path(path).read_text())}


def same(elf, functions, length, wanted):
    return [a for a in sorted(functions) if functions[a] == length and shape(elf, a, length) == wanted]


def learn(elf, functions):
    table = {}
    for name in FUNCTIONS:
        start = int(name, 16)
        count = functions[start]
        calls = [[i, '%08X' % to] for i in range(count)
                 if (to := target(start + 4 * i, elf.word(start + 4 * i))) is not None and '%08X' % to in FUNCTIONS and to != start]
        this = shape(elf, start, count)
        twins = same(elf, functions, count, this)   # the same body more than once: which one it is, in order
        table[name] = dict(length=count, shape=this, place=[twins.index(start), len(twins)], calls=calls)
    return table


def find(elf, functions, table):
    """{name in 1.40: address here}, or ValueError."""
    places = {}
    for name, entry in table.items():
        found, (which, twins) = same(elf, functions, entry['length'], entry['shape']), entry['place']
        if len(found) != twins:
            raise ValueError('%s: %d found, not %d' % (name, len(found), twins))
        places[name] = found[which]
    for name, entry in table.items():
        for index, called in entry['calls']:
            pc = places[name] + 4 * index
            if target(pc, elf.word(pc)) != places[called]:
                raise ValueError('%s calls something else than %s' % (name, called))
    return places


def variables(elf, places, table):
    def here(address):
        name = max(n for n in table if int(n, 16) <= address)
        if address >= int(name, 16) + 4 * table[name]['length']:
            raise ValueError('no function at %#x' % address)
        return places[name] + address - int(name, 16)
    out = {}
    for name, address in DATA.items():
        word = elf.word(here(address))
        if word >> 26 != 32 or word >> 16 & 31 != 2:
            raise ValueError('%s is not loaded where expected' % name)
        out[name] = elf.word(elf.toc + signed(word & 0xFFFF, 16))
    out['TOC'] = elf.toc
    out['MAP_RETURN'] = here(MAP_CALL) + 4
    out['LAYERS_FROM'] = places['001947C0']
    out['LAYERS_TO'] = places['00198F88'] + 4 * table['00198F88']['length']
    return out


def header(places, values):
    lines = ['/* Written by d2_ui_find.py from the player\'s executable. */', '#pragma once']
    for name, address in places.items():
        lines += ['#define func_%s func_%08X' % (name, address), '#define d2_original_%s d2_original_%08X' % (name, address)]
    lines.append('enum : uint32_t { ' + ', '.join('%s = 0x%X' % item for item in values.items()) + ' };')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--elf', required=True)
    parser.add_argument('--functions', required=True)
    parser.add_argument('--out')
    parser.add_argument('--learn', action='store_true')
    args = parser.parse_args()
    elf, functions = Elf(args.elf), load_functions(args.functions)
    if args.learn:
        TABLE.write_text(json.dumps(learn(elf, functions), indent=0).replace('\n', '') .replace('}, "', '},\n"') + '\n')
        return 0
    try:
        table = json.loads(TABLE.read_text())
        places = find(elf, functions, table)
        text = header(places, variables(elf, places, table))
    except (ValueError, KeyError, OSError) as error:
        print('menus not mapped: %s' % error, file=sys.stderr)
        return 1
    Path(args.out).write_text(text)
    print(' '.join('%s=%08X' % item for item in places.items()))   # CMake reads which functions to replace
    return 0


if __name__ == '__main__':
    sys.exit(main())
