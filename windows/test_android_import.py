"""The Android app's game import (ISO or folder) and the launcher's one-file package, run on the PC with the app's own Java."""
import io
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import launcher

JAVA = Path(__file__).resolve().parents[1] / 'android/app/src/main/java/org/disgaead2/port'
MAIN = '''package org.disgaead2.port;
import java.io.*; import java.util.*;
class Main {
    static class Folder implements GameImport.Source {
        final File top; Folder(File f) { top = f; }
        public String top() { return top.getPath(); }
        public List<GameImport.Node> list(String id) {
            List<GameImport.Node> out = new ArrayList<>();
            for (File f : new File(id).listFiles()) out.add(new GameImport.Node(f.getPath(), f.getName(), f.isDirectory(), f.length()));
            return out;
        }
        public InputStream open(GameImport.Node n) throws IOException { return new FileInputStream(n.id); }
    }
    public static void main(String[] a) throws Exception {
        if (a[0].equals("core")) {
            try (InputStream in = new FileInputStream(a[1])) {
                GameImport.core(in, new File(a[2], "libd2core.so"), new File(a[2], "EBOOT.elf"), new File(a[2], "files"));
                System.out.println("OK");
            } catch (IOException e) { System.out.println("ERROR " + e.getMessage()); }
            return;
        }
        try (FileInputStream in = a[0].equals("iso") ? new FileInputStream(a[1]) : null) {
            GameImport job = new GameImport(in != null ? new IsoSource(in.getChannel()) : new Folder(new File(a[1])));
            System.out.println(job.run(new File(a[2], "game-app.part"), new File(a[2], "game-app"), (d, t) -> { }) + " " + job.error);
        } catch (IOException e) { System.out.println("ERROR " + e.getMessage()); }
    }
}'''
SFO = b'\0PSF' + b'x' * 60
GAME = {'PS3_GAME/PARAM.SFO': SFO, 'PS3_GAME/TROPDIR/NPWR0/TROPHY.TRP': b'trp', 'PS3_GAME/USRDIR/EBOOT.BIN': b'bin',
        'PS3_GAME/USRDIR/Data/START.dat': os.urandom(3_000_001), 'PS3_GAME/USRDIR/Data/ANM_HI_1.dat': b'a' * 2048,
        'PS3_GAME/USRDIR/Data/empty.dat': b'', 'PS3_GAME/USRDIR/Data/SOUND/SndPakBgm/SndPakBgm_0.pak': b'pak',
        'PS3_UPDATE/PS3UPDAT.PUP': b'firmware'}


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in Path(root).rglob('*') if p.is_file()}


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'needs a JDK')
class AndroidImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.TemporaryDirectory()
        cls.classes = Path(cls.base.name) / 'classes'
        main = Path(cls.base.name) / 'Main.java'
        main.write_text(MAIN, encoding='utf-8')
        subprocess.run(['javac', '-encoding', 'UTF-8', '-d', cls.classes, main, JAVA / 'GameImport.java', JAVA / 'IsoSource.java'], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.base.cleanup()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=self.base.name))
        self.out = self.tmp / 'device'
        self.out.mkdir()

    def run_java(self, *args):
        return subprocess.run(['java', '-cp', self.classes, 'org.disgaead2.port.Main', *map(str, args)], check=True,
                              capture_output=True, text=True).stdout.strip()

    def folder(self, files):
        root = self.tmp / 'pc/Disgaea D2'
        for name, data in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(data)
        return root

    def expected(self, **more):
        return {**{k: v for k, v in GAME.items() if k.startswith('PS3_GAME/')}, **more}

    def test_folder(self):
        root = self.folder({**GAME, 'EBOOT.ELF': b'elf', 'update.pkg': b'pkg'})
        wanted = self.expected(**{'PS3_GAME/USRDIR/EBOOT.elf': b'elf'})
        self.assertEqual(self.run_java('dir', root.parent, self.out), 'OK')   # the folder above also works
        self.assertEqual(tree(self.out / 'game-app'), wanted)
        self.assertFalse((self.out / 'game-app.part').exists())
        (root / 'PS3_GAME/USRDIR/Data/START.dat').unlink()                     # a bad copy never replaces a good one
        self.assertEqual(self.run_java('dir', root, self.out), 'UNREADABLE')
        self.assertEqual(tree(self.out / 'game-app'), wanted)
        self.assertEqual(self.run_java('dir', root / 'PS3_GAME/USRDIR/Data', self.out), 'NO_GAME')

    @unittest.skipIf(os.name == 'nt' or not hasattr(os, 'geteuid'), 'needs Unix permissions')
    def test_old_copy_that_cannot_be_erased(self):
        """A game folder copied over USB belongs to another user: it cannot be erased, but the new copy must still win."""
        root = self.folder(GAME)
        stuck = self.out / 'game-app/PS3_GAME/USRDIR'
        stuck.mkdir(parents=True)
        (stuck / 'old.dat').write_bytes(b'old')
        def lock(mode):
            for where in (self.out / 'game-app', self.out / 'game-app.old'):
                if where.exists(): (where / 'PS3_GAME/USRDIR').chmod(mode)
        command = ['java', '-cp', str(self.classes), 'org.disgaead2.port.Main', 'dir', str(root), str(self.out)]
        if os.geteuid() == 0:   # root ignores permissions: run the import as an ordinary user, as Android does
            if not shutil.which('setpriv'): self.skipTest('needs setpriv')
            for path in [Path(self.base.name), self.tmp, self.out]: path.chmod(0o755)
            os.chown(self.out, 65534, 65534)
            command = ['setpriv', '--reuid=65534', '--regid=65534', '--clear-groups', *command]
        lock(0o555)
        try:
            result = subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
        finally:
            lock(0o755)
        self.assertEqual(result, 'OK')
        self.assertEqual(tree(self.out / 'game-app'), self.expected())
        self.assertEqual(tree(self.out / 'game-app.old'), {'PS3_GAME/USRDIR/old.dat': b'old'})

    def iso(self, files, joliet):
        import pycdlib
        disc = pycdlib.PyCdlib()
        disc.new(interchange_level=4, joliet=3 if joliet else None)
        made = set()
        for name, data in files.items():
            parts = name.split('/')
            for i in range(1, len(parts)):
                folder = '/' + '/'.join(parts[:i])
                if folder not in made:
                    made.add(folder)
                    disc.add_directory(folder.upper() if joliet else folder, **({'joliet_path': folder} if joliet else {}))
            path = '/' + name
            disc.add_fp(io.BytesIO(data), len(data), path.upper() if joliet else path, **({'joliet_path': path} if joliet else {}))
        target = self.tmp / 'game.iso'
        disc.write(str(target))
        disc.close()
        return target

    def test_iso(self):
        try:
            import pycdlib  # noqa: F401
        except ImportError:
            self.skipTest('needs pycdlib')
        for joliet in (True, False):
            with self.subTest(joliet=joliet):
                self.assertEqual(self.run_java('iso', self.iso(GAME, joliet), self.out), 'OK')
                self.assertEqual(tree(self.out / 'game-app'), self.expected())
        noise = self.iso({k: os.urandom(len(v)) for k, v in GAME.items()}, True)   # encrypted: real names, unreadable contents
        self.assertEqual(self.run_java('iso', noise, self.out), 'UNREADABLE')
        self.assertEqual(tree(self.out / 'game-app'), self.expected())
        short = self.tmp / 'short.iso'
        short.write_bytes(self.iso(GAME, True).read_bytes()[:900_000])
        self.assertTrue(self.run_java('iso', short, self.out).startswith('FAILED'))
        short.write_bytes(b'not a disc' * 9000)
        self.assertTrue(self.run_java('iso', short, self.out).startswith('ERROR'))

    def test_package(self):
        core, hdd0 = self.tmp / 'android-core', self.tmp / 'hdd0'
        elf = b'\x7fELF game'
        for path, data in {core / 'libd2core.so': b'\x7fELF core' * 90000, self.tmp / 'EBOOT.elf': elf,
                           hdd0 / 'game/BLUS31313/USRDIR/Data/START_7.dat': b'seven', hdd0 / 'game/BLES01939/PARAM.SFO': b'eu',
                           hdd0 / 'home/00000001/savedata/X/SAVEDATA.DAT': b'save'}.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        package = launcher.android_package(core, self.tmp / 'EBOOT.elf', hdd0, 'us140')
        self.assertEqual(self.run_java('core', package, self.out), 'OK')
        wanted = {'libd2core.so': b'\x7fELF core' * 90000, 'EBOOT.elf': elf, 'files/dev_hdd0/game/BLUS31313/USRDIR/Data/START_7.dat': b'seven'}
        self.assertEqual(tree(self.out), wanted)
        for name in ('dev_hdd0/game/../home/x', '../x', 'dev_hdd0/home/x'):   # nothing lands outside dev_hdd0/game
            bad = self.tmp / 'bad.zip'
            with zipfile.ZipFile(bad, 'w') as z:
                z.writestr(name, b'x')
            self.assertTrue(self.run_java('core', bad, self.out).startswith('ERROR'))
            self.assertEqual(tree(self.out), wanted)
        self.assertEqual(self.run_java('core', core / 'libd2core.so', self.out), 'OK')   # the plain library still works
        self.assertFalse((self.out / 'EBOOT.elf').exists())


if __name__ == '__main__':
    unittest.main()
