"""The image chosen by hand is the one the next 'Play' opens, in the edition it belongs to."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import launcher


class IsoChoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / 'DisgaeaD2Recomp-Graphics-Preview'
        self.home.mkdir()
        self.backend = launcher.Backend(lambda text: None, home=self.home)
        self.image = Path(self.tmp.name) / 'new.iso'
        self.image.write_bytes(b'x')

    def build(self, name, compiled=True, **extra):
        workspace = Path(self.tmp.name) / name
        if compiled:
            exe = launcher.profile_files({'profile': name}, workspace)[0]
            exe.parent.mkdir(parents=True); exe.write_bytes(b'x')
        self.backend.save(dict(workspace=str(workspace), game_root='old', hdd0_root='hdd', iso_path='old.iso',
                               native_iso=True, standalone=True, profile=name, **extra))

    def open(self, profile):
        metadata, order = Path(self.tmp.name) / 'metadata', []
        with patch.object(self.backend, 'prepare_iso_source', return_value=metadata), \
             patch.object(self.backend, 'play', side_effect=lambda: order.append(self.saved()['iso_path'])):
            self.backend.play_iso(self.image, profile, lambda: order.append('saved'))
        self.assertEqual(order, ['saved', str(self.image.resolve())])
        return self.saved()

    def saved(self):
        return json.loads((self.home / 'build-atual.json').read_text(encoding='utf-8'))

    def test_choice_is_saved_before_the_game_opens(self):
        self.build('us140')
        config = self.open('us140')
        self.assertEqual((config['iso_path'], config['game_root']), (str(self.image.resolve()), str(Path(self.tmp.name) / 'metadata')))

    def test_european_image_opens_the_european_build_and_back(self):
        self.build('us140'); self.build('eu100')
        self.assertEqual(self.open('us140')['profile'], 'us140')
        self.assertEqual(self.open('eu100')['profile'], 'eu100')

    def test_european_build_made_from_a_folder_accepts_an_image(self):
        self.build('eu100')
        self.backend.save(dict(self.saved(), iso_path=None, native_iso=False))
        self.assertEqual(self.open('eu100')['iso_path'], str(self.image.resolve()))

    def test_edition_without_a_compiled_game_must_be_prepared(self):
        self.build('us140', compiled=False)
        self.assertIsNone(self.backend.saved_build('us140'))
        self.assertIsNone(self.backend.saved_build('eu100'))


if __name__ == '__main__':
    unittest.main()
