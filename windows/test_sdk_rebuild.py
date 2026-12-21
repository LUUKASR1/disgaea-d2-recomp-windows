import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import launcher


def lock(base):
    return json.dumps(dict(repository='https://example/sdk.git', base=base, tree='t', patch='p.diff', patch_sha256='x'))


class SdkRebuildTests(unittest.TestCase):
    """A launcher whose SDK has another upstream base regenerates the game from the active preparation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home, self.payload, self.old = root / 'home', root / 'root/payload', root / 'home/builds/eu-old'
        (self.payload / 'patches').mkdir(parents=True)
        (self.payload / 'tools').mkdir()
        (self.payload / 'patches/SDK-WINDOWS.lock').write_text(lock('new'))
        (self.old / 'patches').mkdir(parents=True)
        (self.old / 'patches/SDK-WINDOWS.lock').write_text(lock('old'))
        (self.old / 'gamedata/trophies').mkdir(parents=True)
        (self.old / 'gamedata/trophies/NPWR.json').write_text('{"1": true}')
        self.elf = self.old / 'work/eu/EBOOT.elf'
        self.elf.parent.mkdir(parents=True)
        self.elf.write_bytes(b'elf')
        self.config = dict(workspace=str(self.old), profile='eu100', native_iso=True, iso_path='eu.iso')
        self.patches = [mock.patch.object(launcher, 'ROOT', root / 'root'),
                        mock.patch.object(launcher, 'EU_ELF_SHA', launcher.digest(self.elf))]
        for patch in self.patches: patch.start()

    def tearDown(self):
        for patch in self.patches: patch.stop()
        self.tmp.cleanup()

    def backend(self):
        backend = launcher.Backend(lambda message: None, home=self.home)
        backend.compiler_environment = lambda: {}
        backend.commands = []
        backend.run = lambda command, env=None, **kwargs: backend.commands.append([str(c) for c in command])
        return backend

    def test_same_base_is_not_rebuilt(self):
        (self.payload / 'patches/SDK-WINDOWS.lock').write_text(lock('old'))
        self.assertFalse(self.backend().sdk_base_changed(self.config))

    def test_new_base_regenerates_from_the_preparation_and_keeps_trophies(self):
        backend = self.backend()
        self.assertTrue(backend.sdk_base_changed(self.config))
        updated = backend.rebuild_workspace(self.config)
        new = Path(updated['workspace'])
        self.assertNotEqual(new, self.old)
        self.assertTrue(new.name.startswith('eu-'))
        self.assertTrue(self.old.is_dir(), 'the old preparation is kept')
        bootstrap, build = backend.commands
        self.assertTrue(bootstrap[-1].endswith('bootstrap_windows.py'))
        self.assertIn('--profile', build); self.assertEqual(build[build.index('--profile') + 1], 'eu100')
        self.assertEqual(Path(build[build.index('--elf') + 1]), self.elf)
        self.assertIn('--iso-vfs', build)
        self.assertEqual((new / 'gamedata/trophies/NPWR.json').read_text(), '{"1": true}')
        saved = json.loads((self.home / 'build-atual.json').read_text(encoding='utf-8'))
        self.assertEqual((saved['workspace'], saved['iso_path'], saved['profile']), (str(new), 'eu.iso', 'eu100'))

    def test_missing_executable_asks_for_a_new_preparation(self):
        self.elf.unlink()
        with self.assertRaises(RuntimeError):
            self.backend().rebuild_workspace(self.config)


if __name__ == '__main__':
    unittest.main()
