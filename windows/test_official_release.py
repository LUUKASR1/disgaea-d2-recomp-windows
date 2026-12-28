"""Release channel isolation: stable must keep the validated saves profile."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


RELEASE = (Path(__file__).resolve().parents[1] / 'VERSION').read_text(encoding='utf-8').strip()


class OfficialReleaseTests(unittest.TestCase):
    def load_channel(self, root, official):
        vendor = root / 'vendor'
        vendor.mkdir(exist_ok=True)
        for name in ('standalone.json', 'graphics.json'):
            (vendor / name).write_text('{}')
        marker = vendor / 'official-release.json'
        (root / 'payload').mkdir(exist_ok=True)
        (root / 'payload/VERSION').write_text(RELEASE + '\n')
        if official:
            marker.write_text(json.dumps({'version': RELEASE, 'graphics_api': 'd3d12'}))
        else:
            marker.unlink(missing_ok=True)
        spec = importlib.util.spec_from_file_location('channel_under_test', Path(__file__).with_name('launcher.py'))
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, '_MEIPASS', str(root), create=True), patch.dict(os.environ, {'LOCALAPPDATA': str(root / 'local')}):
            spec.loader.exec_module(module)
        return module

    def test_official_upgrade_preserves_preview_profile_and_existing_save(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            preview = self.load_channel(root, False)
            save = preview.HOME / 'hdd0/home/00000001/savedata/fixture/save.bin'
            save.parent.mkdir(parents=True)
            save.write_bytes(b'user-owned test save')
            stable = self.load_channel(root, True)
            self.assertTrue(stable.OFFICIAL_RELEASE)
            self.assertEqual(stable.VERSION, RELEASE)
            self.assertTrue(stable._standalone)
            self.assertEqual(stable.HOME, preview.HOME)
            self.assertEqual(save.read_bytes(), b'user-owned test save')

    def test_development_package_remains_separate_channel(self):
        with tempfile.TemporaryDirectory() as temporary:
            development = self.load_channel(Path(temporary), False)
            self.assertFalse(development.OFFICIAL_RELEASE)
            self.assertIn('preview', development.VERSION)


    def test_recomplauncher_folder_is_the_official_profile(self):
        import profile_home, save_access
        with tempfile.TemporaryDirectory() as temporary:
            root, data = Path(temporary) / 'package', Path(temporary) / 'any-name'
            (root / 'vendor').mkdir(parents=True); data.mkdir()
            with patch.object(profile_home, 'ROOT', root), patch.dict(os.environ, {'RECOMPLAUNCHER_DATA': str(data)}):
                self.assertFalse(profile_home.is_standalone(data))   # package without the graphics runtime
                (root / 'vendor/graphics.json').write_text('{}')
                self.assertEqual(profile_home.profile_kind(data), profile_home.GRAPHICS)
                # The folder recomplauncher.json declares for saves.
                self.assertEqual(save_access.save_directory(data), data / 'hdd0/home/00000001/savedata')
                self.assertFalse(profile_home.is_standalone(Path(temporary) / 'other'))


if __name__ == '__main__':
    unittest.main()
