import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import hashlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sdk_upgrade
from build_windows import PROFILES, generation_snapshot

PROFILE = 'eu100'


def git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE).stdout.decode().strip()


class SdkUpgradeTests(unittest.TestCase):
    def make(self, root, new_file, new_text):
        """Upstream repo with one commit, a workspace prepared with patch A, a launcher source with patch B."""
        upstream = root / 'upstream'
        (upstream / 'runtime').mkdir(parents=True)
        (upstream / 'tools').mkdir()
        (upstream / 'runtime/loader.cpp').write_bytes(b'base\n')
        (upstream / 'tools/lifter.py').write_bytes(b'lift\n')
        git(root, 'init', '-q', str(upstream))
        git(upstream, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '-A')
        git(upstream, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-q', '-m', 'base')
        base = git(upstream, 'rev-parse', 'HEAD')

        def patch_and_tree(path, text):
            (upstream / path).write_bytes(text.encode())  # LF, as the SDK is checked out
            git(upstream, 'add', '-A')
            diff = subprocess.run(['git', '-C', str(upstream), 'diff', '--cached', '--binary'], check=True,
                                  stdout=subprocess.PIPE).stdout
            tree = git(upstream, 'write-tree')
            git(upstream, 'reset', '-q', '--hard', base)
            return diff, tree

        patch_a, tree_a = patch_and_tree('runtime/loader.cpp', 'slow\n')
        patch_b, tree_b = patch_and_tree(new_file, new_text)
        workspace, source = root / 'workspace', root / 'source'
        subprocess.run(['git', 'clone', '-q', '-c', 'core.autocrlf=false', str(upstream), str(workspace / 'ps3recomp')], check=True)  # like bootstrap_windows
        sdk = workspace / 'ps3recomp'
        (root / 'a.diff').write_bytes(patch_a)
        git(sdk, 'apply', '--index', str(root / 'a.diff'))
        for folder, diff, tree in ((workspace, patch_a, tree_a), (source, patch_b, tree_b)):
            (folder / 'patches').mkdir(parents=True, exist_ok=True)
            (folder / 'patches/sdk.diff').write_bytes(diff)
            lock = dict(repository=str(upstream), base=base, tree=tree, patch='sdk.diff',
                        patch_sha256=hashlib.sha256(diff).hexdigest())
            (folder / 'patches/SDK-WINDOWS.lock').write_text(json.dumps(lock))
        generated = workspace / PROFILES[PROFILE]['generated']
        (generated / 'src').mkdir(parents=True)
        (generated / 'src/game.cpp').write_text('generated\n')
        receipt = dict(elf_sha256=PROFILES[PROFILE]['sha'], sdk_tree=tree_a, files=generation_snapshot(generated))
        (generated / 'windows-generation.json').write_text(json.dumps(receipt))
        return source, workspace, tree_b

    def test_runtime_only_change_is_applied_in_place(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, workspace, tree_b = self.make(Path(temporary), 'runtime/loader.cpp', 'fast\n')
            self.assertEqual(sdk_upgrade.upgrade(source, workspace, PROFILE), 'upgraded')
            self.assertEqual((workspace / 'ps3recomp/runtime/loader.cpp').read_text(), 'fast\n')
            receipt = json.loads((workspace / PROFILES[PROFILE]['generated'] / 'windows-generation.json').read_text())
            self.assertEqual(receipt['sdk_tree'], tree_b)
            self.assertEqual((workspace / 'patches/SDK-WINDOWS.lock').read_bytes(),
                             (source / 'patches/SDK-WINDOWS.lock').read_bytes())
            self.assertEqual(sdk_upgrade.upgrade(source, workspace, PROFILE), 'current')

    def test_sdk_test_change_is_applied_in_place(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, workspace, _ = self.make(Path(temporary), 'tools/test_loader.py', 'new test\n')
            self.assertEqual(sdk_upgrade.upgrade(source, workspace, PROFILE), 'upgraded')
            self.assertEqual((workspace / 'ps3recomp/tools/test_loader.py').read_text(), 'new test\n')

    def test_change_outside_runtime_is_refused_and_nothing_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, workspace, _ = self.make(Path(temporary), 'tools/lifter.py', 'new lift\n')
            before = (workspace / 'patches/SDK-WINDOWS.lock').read_bytes()
            with self.assertRaises(RuntimeError):
                sdk_upgrade.upgrade(source, workspace, PROFILE)
            self.assertEqual((workspace / 'patches/SDK-WINDOWS.lock').read_bytes(), before)
            self.assertEqual((workspace / 'ps3recomp/runtime/loader.cpp').read_text(), 'slow\n')

    def test_hand_edited_sdk_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, workspace, _ = self.make(Path(temporary), 'runtime/loader.cpp', 'fast\n')
            (workspace / 'ps3recomp/runtime/loader.cpp').write_text('my edit\n')
            with self.assertRaises(RuntimeError):
                sdk_upgrade.upgrade(source, workspace, PROFILE)
            self.assertEqual((workspace / 'ps3recomp/runtime/loader.cpp').read_text(), 'my edit\n')


if __name__ == '__main__':
    unittest.main()
