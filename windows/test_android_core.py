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


class StaticInitializers(unittest.TestCase):
    COMPARE = '{ int64_t a = (int32_t)ctx->gpr[%d]; int64_t b = %s; }\n'

    def test_found_by_shape_and_size(self):
        first, second = self.COMPARE % (3, '(int64_t)1'), self.COMPARE % (4, '(int32_t)ctx->gpr[0]')
        limit = 'ctx->gpr[0] = ctx->gpr[0] | 0xFFFF;\n'
        def function(address, *body, size=core.LARGE_FUNCTION):
            return 'void func_%s(ppu_context* ctx) {\n%s%s\n}\n\n' % (address, ''.join(body), 'x' * size)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'ppu_recomp_000.cpp').write_text(
                function('0009F8A8', first, limit, second) + function('00010000', first, second)
                + function('00010100', first) + function('00010200', second, limit, first)
                + function('00010300', first, limit, second, size=100), encoding='utf-8')
            self.assertEqual(core.static_initializers(folder), ['0009F8A8'])
            # as the lifter writes it on Windows: an em dash in a comment is one byte there
            lifted = next(Path(folder).glob('*.cpp'))
            lifted.write_bytes(b'/* lifted \x97 do not edit */\r\n' + lifted.read_bytes())
            self.assertEqual(core.static_initializers(folder), ['0009F8A8'])


if __name__ == '__main__':
    unittest.main()
