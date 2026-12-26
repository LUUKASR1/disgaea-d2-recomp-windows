import tempfile
import unittest
from pathlib import Path

from companion import TrophyEntry, TrophyInfo
from trophies import earned_trophies, locate_trp, percent, reset_trophies, trophy_files


class TrophyResetTest(unittest.TestCase):
    def test_moves_every_build_to_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for build in ('eu-1', 'abc'):
                f = home / 'builds' / build / 'gamedata/trophies/NPWR05031.json'
                f.parent.mkdir(parents=True)
                f.write_text('{"unlocked":[1]}')
            self.assertEqual(len(trophy_files(home)), 2)
            count, backup = reset_trophies(home, '20261127-1')
            self.assertEqual(count, 2)
            self.assertEqual(trophy_files(home), [])
            self.assertEqual((backup / 'eu-1/NPWR05031.json').read_text(), '{"unlocked":[1]}')

    def test_nothing_to_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(reset_trophies(tmp, 'x')[0], 0)


class TrophyListTest(unittest.TestCase):
    def test_progress_of_the_active_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'gamedata/trophies'
            folder.mkdir(parents=True)
            (folder / 'NPWR05031_00.json').write_text('{ "trophies": [ { "id": 2, "timestamp": 1700000000 }, { "id": 5 } ] }')
            (folder / 'half-written.json').write_text('{ "trophies": [ { "id"')
            self.assertEqual(earned_trophies({'workspace': tmp}), {2: 1700000000, 5: 0})
        self.assertEqual(earned_trophies({}), {})

    def test_percent_weighs_the_grades(self):
        info = TrophyInfo('en')
        info.entries = {0: TrophyEntry('a', 'P'), 1: TrophyEntry('b', 'G'), 2: TrophyEntry('c', 'S'), 3: TrophyEntry('d', 'B')}
        info.count = lambda: 4
        self.assertEqual(percent(info, {}), 0)
        self.assertEqual(percent(info, {1: 0}), 90 * 100 // 135)
        self.assertEqual(percent(info, {1: 0, 2: 0, 3: 0}), 100)

    def test_details_and_hidden_flag(self):
        info = TrophyInfo('en')
        info._parse('<trophy id="001" hidden="yes" ttype="S"><name>N</name><detail>Do\n this</detail></trophy>')
        self.assertEqual((info.get(1).detail, info.get(1).hidden, info.get(1).grade), ('Do\nthis', True, 'S'))

    def test_trp_is_found_in_the_game_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(locate_trp(tmp, {}))
            trp = Path(tmp) / 'jogo/PS3_GAME/TROPDIR/NPWR05031_00/TROPHY.TRP'
            trp.parent.mkdir(parents=True)
            trp.write_bytes(b'x')
            self.assertEqual(locate_trp(tmp, {'game_root': str(Path(tmp) / 'jogo')}), trp)


if __name__ == '__main__':
    unittest.main()
