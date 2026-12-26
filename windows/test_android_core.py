import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_android_core as core


class Ndk(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(core.long_path(self.tmp), ignore_errors=True))
        # Long enough that the deep header crosses 260 characters, as it does under a normal user name.
        self.work = self.tmp / ('u' * 70)
        self.folder = self.work / 'ndk'
        self.folder.mkdir(parents=True)
        self.archive = self.folder / 'ndk.zip'
        self.deep = 'toolchains/include/' + 'n' * 80 + '/' + 'm' * 80 + '.h'

    def package(self):
        with zipfile.ZipFile(self.archive, 'w') as package:
            for name in core.NDK_REQUIRED + (self.deep, 'sources/third_party/shaderc/unused.json', 'sources/android/used.c'):
                package.writestr(core.NDK_FOLDER + '/' + name, name)

    def ensure(self):
        sha1 = hashlib.sha1(self.archive.read_bytes()).hexdigest() if self.archive.is_file() else ''
        with patch.object(core, 'NDK_WINDOWS', ('https://example.test/ndk', sha1)), patch.object(core.sys, 'platform', 'win32'), \
                patch.object(core.urllib.request, 'urlopen', side_effect=AssertionError('unnecessary download')):
            return core.ensure_ndk(self.work, None)

    def test_deep_paths_extract_and_unused_sources_are_left_out(self):
        self.package()
        ndk = self.ensure()
        self.assertEqual(Path(core.long_path(ndk / self.deep)).read_text(), self.deep)
        self.assertTrue((ndk / 'sources/android/used.c').is_file())
        self.assertFalse((ndk / 'sources/third_party/shaderc').exists())
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.ensure(), ndk)   # complete: reused without the archive

    def test_folder_left_by_a_failed_extraction_is_completed(self):
        partial = self.folder / core.NDK_FOLDER / core.NDK_REQUIRED[0]
        partial.parent.mkdir(parents=True)
        partial.write_text('partial')
        self.package()
        ndk = self.ensure()
        for name in core.NDK_REQUIRED:
            self.assertEqual((ndk / name).read_text(), name)

    def test_folder_without_the_compiler_is_not_accepted(self):
        partial = self.folder / core.NDK_FOLDER / core.NDK_REQUIRED[0]
        partial.parent.mkdir(parents=True)
        partial.write_text('partial')
        with self.assertRaisesRegex(AssertionError, 'unnecessary download'):
            self.ensure()

    def test_unsafe_entry_is_refused(self):
        with zipfile.ZipFile(self.archive, 'w') as package:
            package.writestr('../outside.txt', 'x')
        with self.assertRaises(SystemExit):
            self.ensure()


if __name__ == '__main__':
    unittest.main()
