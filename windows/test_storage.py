import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import storage


def workspace(home, name, trophies=None):
    path = Path(home) / 'builds' / name
    (path / 'port').mkdir(parents=True)
    (path / 'port/big.obj').write_bytes(b'x' * 1000)
    for file, text in (trophies or {}).items():
        (path / 'gamedata/trophies').mkdir(parents=True, exist_ok=True)
        (path / 'gamedata/trophies' / file).write_text(text, encoding='utf-8')
    return path


def record(home, name, path, **extra):
    (Path(home) / name).write_text(json.dumps(dict(workspace=str(path), **extra)), encoding='utf-8')


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_referenced_workspaces_cover_every_profile_and_pending_build(self):
        us, eu, pending = (workspace(self.home, name) for name in ('us', 'eu-1', 'pending'))
        record(self.home, 'build-atual.json', eu)
        record(self.home, 'build-atual-us140.json', us)
        record(self.home, 'build-atual-eu100.json', eu)
        record(self.home, 'build-pendente.json', pending)
        (self.home / 'build-atual-jp130.json').write_text('not json', encoding='utf-8')
        found = {p.resolve() for p in storage.referenced_workspaces(self.home)}
        self.assertEqual(found, {us.resolve(), eu.resolve(), pending.resolve()})

    def test_stale_items_lists_only_unused_builds_and_runtimes(self):
        active, old = workspace(self.home, 'active'), workspace(self.home, 'old')
        record(self.home, 'build-atual.json', active)
        current = self.home / 'graphics-builds/current'; current.mkdir(parents=True)
        previous = self.home / 'graphics-builds/previous'; previous.mkdir(parents=True)
        (previous / 'game.exe').write_bytes(b'y' * 500)
        stale = dict(storage.stale_items(self.home, keep_runtimes=[current]))
        self.assertEqual(set(stale), {old, previous})
        self.assertEqual(stale[old], 1000)
        self.assertEqual(stale[previous], 500)

    def test_runtime_of_the_last_played_shortcut_is_kept(self):
        record(self.home, 'build-atual.json', workspace(self.home, 'active'))
        older, newer = (self.home / 'graphics-builds' / name / 'build' for name in ('older', 'newer'))
        for folder, age in ((older, 200), (newer, 100)):
            folder.mkdir(parents=True)
            (folder / 'DisgaeaD2.ini').write_text('eboot=x\n')
            os.utime(folder / 'DisgaeaD2.ini', (time.time() - age,) * 2)
        stale = [path for path, _ in storage.stale_items(self.home)]
        self.assertEqual(stale, [older.parent])

    def test_free_space_merges_trophies_forward_and_backs_up_the_rest(self):
        active = workspace(self.home, 'active', {'NPWR1.json': 'active'})
        old = workspace(self.home, 'old', {'NPWR1.json': 'older', 'NPWR2.json': 'only-old'})
        record(self.home, 'build-atual.json', active)
        freed, backup, failures = storage.free_space(self.home, stamp='T')
        self.assertEqual(failures, [])
        self.assertFalse(old.exists())
        self.assertEqual(freed, 1000 + len('older') + len('only-old'))
        trophies = active / 'gamedata/trophies'
        self.assertEqual((trophies / 'NPWR1.json').read_text(), 'active')   # never overwritten
        self.assertEqual((trophies / 'NPWR2.json').read_text(), 'only-old')  # merged forward
        self.assertEqual(backup, self.home / 'trophy-backups/limpeza-T')
        self.assertEqual(sorted(p.name for p in (backup / 'old').iterdir()), ['NPWR1.json', 'NPWR2.json'])

    def test_free_space_removes_read_only_files(self):
        active, old = workspace(self.home, 'active'), workspace(self.home, 'old')
        record(self.home, 'build-atual.json', active)
        locked = old / 'ps3recomp/.git/objects/ab/cdef'
        locked.parent.mkdir(parents=True)
        locked.write_bytes(b'z')
        os.chmod(locked, stat.S_IREAD)
        os.chmod(locked.parent, stat.S_IREAD | stat.S_IEXEC | stat.S_IWRITE)
        freed, backup, failures = storage.free_space(self.home)
        self.assertEqual(failures, [])
        self.assertFalse(old.exists())
        self.assertTrue(active.exists())
        self.assertIsNone(backup)

    def test_carry_trophies_takes_the_newest_copy_and_keeps_existing_files(self):
        first = workspace(self.home, 'first', {'A.json': 'old-a', 'B.json': 'old-b'})
        second = workspace(self.home, 'second', {'A.json': 'new-a'})
        os.utime(first / 'gamedata/trophies/A.json', (time.time() - 100,) * 2)
        target = workspace(self.home, 'target', {'B.json': 'mine'})
        self.assertEqual(storage.carry_trophies(self.home, target), 1)
        self.assertEqual((target / 'gamedata/trophies/A.json').read_text(), 'new-a')
        self.assertEqual((target / 'gamedata/trophies/B.json').read_text(), 'mine')
        self.assertEqual(storage.carry_trophies(self.home, target), 0)

    def test_human_size(self):
        self.assertEqual(storage.human_size(512), '512 B')
        self.assertEqual(storage.human_size(3 * 1024 ** 3 // 2), '1,5 GB')


class PreparationPerformanceTests(unittest.TestCase):
    def test_build_jobs_follow_memory_and_cpu(self):
        import launcher
        original_cpu, original_memory = os.cpu_count, launcher.total_memory
        try:
            os.cpu_count = lambda: 16
            launcher.total_memory = lambda: 8 * 1024 ** 3
            self.assertEqual(launcher.build_jobs(), 3)
            launcher.total_memory = lambda: 64 * 1024 ** 3
            self.assertEqual(launcher.build_jobs(), 16)
            launcher.total_memory = lambda: 0
            self.assertEqual(launcher.build_jobs(), 4)
            os.environ['D2_BUILD_JOBS'] = '2'
            self.assertEqual(launcher.build_jobs(), 2)
        finally:
            os.cpu_count, launcher.total_memory = original_cpu, original_memory
            os.environ.pop('D2_BUILD_JOBS', None)

    def test_lift_jobs_are_capped_by_cpu_count(self):
        import launcher
        original = os.cpu_count
        try:
            os.cpu_count = lambda: 2
            self.assertEqual(launcher.lift_jobs(4), 2)
            os.cpu_count = lambda: 8
            self.assertEqual(launcher.lift_jobs(4), 4)
        finally:
            os.cpu_count = original

    def test_lifter_pool_runs_in_spawned_workers_through_the_launcher(self):
        # Windows starts pool workers with spawn: they must import the lifter's functions by module name.
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / 'ppu_lifter.py'
            script.write_text(textwrap.dedent('''
                import argparse, multiprocessing, os
                def square(value):
                    return value * value, os.getpid()
                def main():
                    import sys
                    # Like the frozen Windows executable: workers are not told where the main script is.
                    main_module = sys.modules['__main__']
                    main_module.__dict__.pop('__file__', None)
                    main_module.__spec__ = None
                    parser = argparse.ArgumentParser()
                    parser.add_argument('--jobs', type=int)
                    jobs = parser.parse_args().jobs
                    with multiprocessing.get_context('spawn').Pool(jobs) as pool:
                        results = pool.map(square, range(8))
                    print('jobs=%d sum=%d workers=%d' % (jobs, sum(r for r, _ in results), len({p for _, p in results})))
                if __name__ == '__main__':
                    main()
            '''), encoding='utf-8')
            launcher = Path(__file__).resolve().parent / 'launcher.py'
            env = dict(os.environ, D2_LIFT_JOBS='2')
            result = subprocess.run([sys.executable, str(launcher), str(script), '--jobs', '4'],
                                    capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('jobs=2 sum=140', result.stdout)
            self.assertNotIn('repeating it on one core', result.stdout)


if __name__ == '__main__':
    unittest.main()
