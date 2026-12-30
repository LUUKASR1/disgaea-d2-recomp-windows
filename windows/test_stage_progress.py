import tempfile
import time
import unittest
from pathlib import Path

from stage_progress import LogReader, amount, followed


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.said, self.measured = [], []
        self.reader = LogReader(self.said.append, lambda *values: self.measured.append(values))

    def test_amounts(self):
        self.assertEqual(amount(12, 340), '12 / 340')
        self.assertEqual(amount(118 << 20, 750 << 20, 'MB'), '118 / 750 MB')
        self.assertEqual(amount(3 << 19, 5 << 20, 'MB'), '1.5 / 5.0 MB')
        self.assertEqual((amount(0, 0), amount(0, 0, 'MB'), amount(40 << 20, 0, 'MB')), ('', '', '40 MB'))

    def test_ninja_git_and_own_tools(self):
        self.reader.feed(b'[1/340] Building CXX object a.obj\r\n[2/3')   # cut in the middle of a line
        self.reader.feed(b'40] Linking\r\n')
        self.assertEqual((self.measured, len(self.said)), ([(1, 340, ''), (2, 340, '')], 1))
        self.reader.feed(b'remote: Counting objects\nReceiving objects:  45% (450/1000), 3 MiB\rReceiving objects:  46% (460/1000)\r')
        self.assertEqual(self.measured[-1], (460, 1000, ''))
        self.reader.feed(b'progresso=1048576/4194304 MB\n')
        self.assertEqual(self.measured[-1], (1048576, 4194304, 'MB'))
        self.reader.feed(b'progresso=1048576/4194304 MB\nwarning: [x] text 3/4\n')
        self.assertEqual(len(self.measured), 4)   # nothing new

    def test_a_new_conversion_step_starts_without_a_size(self):
        self.reader.feed(b'+ python x/ppu_lifter.py a\n+ python x\\build_spu_workloads.py b\n')
        self.assertEqual(self.said, ['Convertendo o código do jogo: etapa 1 de 4.', 'Convertendo o código do jogo: etapa 2 de 4.'])
        self.assertEqual(self.measured, [])

    def test_follows_only_what_is_written_after_the_start(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'log'
            log.write_bytes(b'[9/9] old\n')
            stop = followed(log, log.stat().st_size, self.said.append, lambda *values: self.measured.append(values))
            with log.open('ab') as stream:
                stream.write(b'[1/2] new\n')
            stop()   # reads the rest before ending
            self.assertEqual(self.measured, [(1, 2, '')])
        followed(Path('does/not/exist'), 0, self.said.append, None)()


if __name__ == '__main__':
    unittest.main()
