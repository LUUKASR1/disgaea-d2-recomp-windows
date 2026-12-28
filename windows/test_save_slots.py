import os
import tempfile
import unittest
from pathlib import Path

import save_slots
from save_access import save_directory


def make_home(tmp):
    home = Path(tmp) / 'DisgaeaD2Recomp-Standalone'
    home.mkdir()
    return home


def write_save(home, slot, text):
    d = save_directory(home) / slot
    d.mkdir(parents=True, exist_ok=True)
    (d / 'DATA.BIN').write_text(text)


class SaveSlotsTests(unittest.TestCase):
    def test_nothing_to_back_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = make_home(tmp)
            self.assertIsNone(save_slots.create_backup(home))
            self.assertEqual(save_slots.list_backups(home), [])

    def test_backup_and_restore_keeps_current_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = make_home(tmp)
            write_save(home, 'SLOT1', 'antigo')
            backup = save_slots.create_backup(home, 'meu save')
            self.assertTrue((backup / 'SLOT1/DATA.BIN').is_file())
            write_save(home, 'SLOT1', 'novo')
            write_save(home, 'SLOT2', 'extra')
            safety = save_slots.restore_backup(home, backup)
            self.assertEqual((save_directory(home) / 'SLOT1/DATA.BIN').read_text(), 'antigo')
            self.assertFalse((save_directory(home) / 'SLOT2').exists())
            self.assertEqual((safety / 'SLOT1/DATA.BIN').read_text(), 'novo')
            self.assertTrue((safety / 'SLOT2/DATA.BIN').is_file())
            self.assertEqual(len(save_slots.list_backups(home)), 2)

    def test_auto_backups_are_pruned_and_manual_ones_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = make_home(tmp)
            write_save(home, 'SLOT1', 'x')
            save_slots.create_backup(home, 'manual')
            root = save_slots.backups_directory(home)
            for i in range(8):
                (root / f'2020-01-0{i + 1}_00-00-00-auto').mkdir()
            save_slots.prune_auto_backups(home)
            names = [n for _, n, _ in save_slots.list_backups(home)]
            self.assertEqual(sum('-auto' in n for n in names), save_slots.KEEP_AUTO)
            self.assertTrue(any('manual' in n for n in names))

    def test_paths_outside_backup_folder_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = make_home(tmp)
            write_save(home, 'SLOT1', 'x')
            with self.assertRaises(ValueError):
                save_slots.restore_backup(home, Path(tmp))
            with self.assertRaises(ValueError):
                save_slots.delete_backup(home, save_directory(home))


class FolderPreviewSavesTests(unittest.TestCase):
    """Saves of 1.0.64 to 1.0.68 (test package, other data folder) are offered once and never lost."""
    def homes(self, tmp):
        official, folder = Path(tmp) / 'DisgaeaD2Recomp-Graphics-Preview', Path(tmp) / 'DisgaeaD2Recomp'
        official.mkdir(); folder.mkdir()
        return official, folder

    def age(self, home, slot, stamp):
        os.utime(save_directory(home) / slot / 'DATA.BIN', (stamp, stamp))

    def test_missing_and_newer_saves_come_older_ones_stay(self):
        with tempfile.TemporaryDirectory() as tmp:
            official, folder = self.homes(tmp)
            for home, slot, text, stamp in ((official, 'A', 'antigo', 100), (folder, 'A', 'novo', 200),
                                            (official, 'B', 'atual', 300), (folder, 'B', 'velho', 200), (folder, 'C', 'so-la', 200)):
                write_save(home, slot, text); self.age(home, slot, stamp)
            self.assertEqual(save_slots.folder_preview_saves(official), 2)
            self.assertEqual(save_slots.bring_folder_preview_saves(official), 2)
            read = lambda home, slot: (save_directory(home) / slot / 'DATA.BIN').read_text()
            self.assertEqual([read(official, s) for s in 'ABC'], ['novo', 'atual', 'so-la'])
            self.assertEqual([read(folder, s) for s in 'ABC'], ['novo', 'velho', 'so-la'])
            backup = save_slots.list_backups(official)[0][0]
            self.assertEqual((backup / 'A/DATA.BIN').read_text(), 'antigo')
            self.assertEqual(sorted(p.name for p in save_directory(official).parent.iterdir()), ['savedata'])
            self.assertEqual(save_slots.folder_preview_saves(official), 0)

    def test_asked_once_and_only_in_the_official_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            official, folder = self.homes(tmp)
            self.assertEqual(save_slots.folder_preview_saves(official), 0)
            write_save(folder, 'A', 'x')
            self.assertEqual(save_slots.folder_preview_saves(official), 1)
            self.assertEqual(save_slots.folder_preview_saves(folder), 0)
            save_slots.folder_preview_answered(official)
            self.assertEqual(save_slots.folder_preview_saves(official), 0)
            self.assertFalse(save_directory(official).exists())


if __name__ == '__main__':
    unittest.main()
