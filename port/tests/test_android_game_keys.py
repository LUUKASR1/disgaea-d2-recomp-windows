"""An app update must keep accepting the game the player already built (tools/android_tools_from_release.py)."""
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import android_tools_from_release as tool


def apk(own, *older):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('assets/dados.txt', own + '\n')
        if older: z.writestr('assets/jogo.txt', '\n'.join(older) + '\n')
    return out.getvalue()


class GameKeys(unittest.TestCase):
    def test_update_that_drops_a_published_key_is_refused(self):
        with self.assertRaises(SystemExit) as stop:
            tool.check_update(apk('new', 'base'), apk('published', 'base'))
        self.assertIn('published', str(stop.exception))

    def test_update_that_keeps_every_published_key_passes(self):
        self.assertEqual(tool.check_update(apk('new', 'base', 'published'), apk('published', 'base')),
                         {'new', 'base', 'published'})
        tool.check_update(apk('same'), apk('same'))

    def test_pinned_keys_are_complete_hashes(self):
        pin = json.loads((ROOT / 'android/release-apk.json').read_text(encoding='utf-8'))
        for key in pin['toolkit']['game_keys']: self.assertRegex(key, r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
