"""The game side without the game: the native tests that need no lifted code, and the finder of the menu functions."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = shutil.which('c++') or shutil.which('g++') or shutil.which('clang++')


@unittest.skipUnless(COMPILER, 'needs a C++ compiler')
class NativeUnitTest(unittest.TestCase):
    def build_and_run(self, *sources):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / 'unit.exe'
            subprocess.run([COMPILER, '-std=c++20', *[str(ROOT / 'port' / s) for s in sources], '-o', str(program)], check=True)
            done = subprocess.run([str(program)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_mouse(self): self.build_and_run('tests/BA.mouse-test.cpp')
    def test_map(self): self.build_and_run('tests/BB.tile-test.cpp')
    def test_platinum(self): self.build_and_run('tests/BC.trophy-test.cpp', 'src/d2_trophy_list.cpp')


def finder():
    spec = importlib.util.spec_from_file_location('d2_ui_find', ROOT / 'port/src/d2_ui_find.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FinderTest(unittest.TestCase):
    """A made-up program, and the same one with everything moved."""
    TOC = 0x90000

    def program(self, first, gap, toc_shift, touch=None):
        find = finder()
        words, functions, at = {}, {}, first
        #        lwz r9,d(r2)        li r3,5     bl next     blr;   the last two are twins
        bodies = {'A': [0x81220000 | 0x8010 + toc_shift, 0x38600005, 'B', 0x4E800020], 'B': [0x38600007, 'T', 0x4E800020],
                  'S': [0x38600009, 0x4E800020], 'T': [0x38600009, 0x4E800020]}
        places = {}
        for name, body in bodies.items():
            places[name] = at
            at += 4 * len(body) + gap
        for name, body in bodies.items():
            functions[places[name]] = len(body)
            for i, word in enumerate(body):
                pc = places[name] + 4 * i
                words[pc] = word if isinstance(word, int) else 0x48000001 | (places[word] - pc) & 0x3FFFFFC
        if touch:
            words[places[touch] + 4 * (len(bodies[touch]) - 2)] ^= 1
        words[self.TOC + find.signed(0x8010 + toc_shift, 16)] = 0x500000 + toc_shift

        class Elf:
            toc = self.TOC

            def word(self, address):
                if address not in words:
                    raise ValueError('outside')
                return words[address]
        return find, Elf(), functions, places

    def learned(self):
        find, elf, functions, places = self.program(0x10000, 0, 0)
        find.FUNCTIONS = ['%08X' % a for a in places.values()]
        return find.learn(elf, functions), places

    def test_moved_program_is_found(self):
        table, before = self.learned()
        find, elf, functions, after = self.program(0x24000, 24, 8)
        self.assertEqual(find.find(elf, functions, table), {'%08X' % before[n]: after[n] for n in before})

    def test_a_different_function_stops_everything(self):
        table, _ = self.learned()
        for name in 'ABST':
            find, elf, functions, _ = self.program(0x24000, 24, 8, touch=name)
            with self.assertRaises(ValueError, msg=name):
                find.find(elf, functions, table)

    def test_table_holds_lengths_and_hashes_only(self):
        table = json.loads((ROOT / 'port/src/d2_ui_140.json').read_text())
        self.assertEqual(sorted(table), sorted(finder().FUNCTIONS))
        for entry in table.values():
            self.assertEqual(sorted(entry), ['calls', 'length', 'place', 'shape'])
            self.assertRegex(entry['shape'], '^[0-9a-f]{64}$')

    def test_every_replaced_function_is_in_the_european_map(self):
        cmake = (ROOT / 'port/CMakeLists.txt').read_text(encoding='utf-8')
        names = cmake[cmake.index('set(D2_UI_NAMES') + len('set(D2_UI_NAMES'):]
        names = names[:names.index(')')].split()
        header = (ROOT / 'port/src/d2_ui_map.h').read_text(encoding='utf-8')
        code = (ROOT / 'port/src/d2_native_options.cpp').read_text(encoding='utf-8')
        self.assertEqual(sorted(names), sorted(finder().FUNCTIONS and [n for n in finder().FUNCTIONS if 'd2_original_%s(ppu_context*);' % n in code]))
        for name in names:
            self.assertRegex(header, '#define func_%s func_[0-9A-F]{8}\n' % name)
            self.assertRegex(header, '#define d2_original_%s d2_original_[0-9A-F]{8}\n' % name)


if __name__ == '__main__': unittest.main()
