"""Quick install: recognition, encrypted images, digital game PKG and the official update. Synthetic data only."""
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'port/vfs/tests')]
from Crypto.Cipher import AES
import game_files
import import_owned_pkg as pkg
import launcher
from make_iso9660 import both, record
from test_launcher import game_fixture
from test_native_preparation import package, sfo

SECTOR = 2048
KEY = bytes(range(1, 17))
PLAIN = [(0, 39), (60, 79)]   # sectors 40 to 59 are encrypted


def disc(path, title='BLUS31313', key=None, executable=b'SCE\0' + bytes(range(200)) * 30):
    """A tiny PS3-like image: the executable sits in the encrypted region when a key is given."""
    data = bytearray(80 * SECTOR)
    struct.pack_into('>II4I', data, 0, 2, 0, *PLAIN[0], *PLAIN[1])
    def write(sector, content): data[sector * SECTOR:sector * SECTOR + len(content)] = content
    volume = bytearray(SECTOR); volume[:7] = b'\x01CD001\x01'; volume[80:88] = both(80, 4)
    root = record(b'\0', 20, SECTOR, 2); volume[156:156 + len(root)] = root
    write(16, volume)
    write(20, record('PS3_GAME', 21, SECTOR, 2))
    param = b'\0PSF' + title.encode()
    write(21, record('PARAM.SFO;1', 30, len(param)) + record('USRDIR', 22, SECTOR, 2))
    write(22, record('EBOOT.BIN;1', 45, len(executable)))
    write(30, param); write(45, executable); write(70, b'plain again')
    if key:
        for sector in range(40, 60):
            cipher = AES.new(key, AES.MODE_CBC, iv=bytes(12) + struct.pack('>I', sector))
            data[sector * SECTOR:(sector + 1) * SECTOR] = cipher.encrypt(bytes(data[sector * SECTOR:(sector + 1) * SECTOR]))
    Path(path).write_bytes(data)
    return bytes(data)


def game_package(start=b'game data'):
    names = ['EBOOT.BIN'] + ['Data/' + stem + (f'_{i}' if i else '') + '.dat' for stem in ('START', 'ANM_HI') for i in range(7)]
    names += ['Data/NisAnmShadow.txf', 'Data/SOUND/SndPakBgm/SndPakBgm_0.pak']
    return package([('PARAM.SFO', sfo(), 3), ('USRDIR', b'', 4)] +
                   [('USRDIR/' + name, start if name == 'Data/START.dat' else b'x' * 40, 1 if name == 'EBOOT.BIN' else 3) for name in names])


class Temporary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / 'DisgaeaD2Recomp-Graphics-Preview'
        self.messages = []
        self.backend = launcher.Backend(self.messages.append, home=self.home)

    def file(self, name, data):
        path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        return path


class FolderTests(Temporary):
    def test_every_folder_a_player_may_pick_leads_to_the_game(self):
        game = self.root / 'games/Disgaea D2'
        game_fixture(game)
        for chosen in (game, game / 'PS3_GAME', game / 'PS3_GAME/USRDIR', game.parent):
            self.assertEqual(launcher.game_root(chosen), game, chosen)

    def test_two_games_inside_are_not_guessed(self):
        for name in ('a', 'b'): game_fixture(self.root / 'games' / name)
        with self.assertRaises(ValueError): launcher.game_root(self.root / 'games')

    def test_folder_with_only_the_image_says_so_and_the_choice_is_logged(self):
        folder = self.file('dump/D2.iso', b'x').parent
        with self.assertRaisesRegex(ValueError, r'ISO \(D2\.iso\)'): self.backend.check_game_files(folder)
        log = (self.home / 'preparacao.log').read_text(encoding='utf-8')
        self.assertIn('pasta_escolhida=' + str(folder), log)
        self.assertIn('falha_arquivos=', log)


class EncryptedImageTests(Temporary):
    def test_decrypted_copy_is_identical_and_the_original_untouched(self):
        plain = disc(self.root / 'plain.iso')
        locked = disc(self.root / 'locked.iso', key=KEY)
        self.assertNotEqual(plain, locked)
        self.assertFalse(game_files.image_is_encrypted(self.root / 'plain.iso'))
        self.assertTrue(game_files.image_is_encrypted(self.root / 'locked.iso'))
        self.file('locked.dkey', KEY.hex().upper().encode() + b'\r\n')
        copy = self.backend.readable_image(self.root / 'locked.iso')
        self.assertEqual(copy.read_bytes(), plain)
        self.assertEqual((self.root / 'locked.iso').read_bytes(), locked)
        stamp = copy.stat().st_mtime_ns
        self.assertEqual(self.backend.readable_image(self.root / 'locked.iso'), copy)   # reused, not made again
        self.assertEqual(copy.stat().st_mtime_ns, stamp)
        self.assertNotIn(KEY.hex(), (self.home / 'preparacao.log').read_text(encoding='utf-8').lower())
        self.assertIn('Descriptografando a sua ISO: 100%', self.messages)

    def test_wrong_or_missing_key_writes_nothing(self):
        disc(self.root / 'locked.iso', key=KEY)
        with self.assertRaisesRegex(ValueError, 'dkey'): self.backend.readable_image(self.root / 'locked.iso')
        with self.assertRaisesRegex(ValueError, 'não abre'): self.backend.readable_image(self.root / 'locked.iso', bytes(16))
        self.assertEqual(list(self.home.rglob('*.iso*')), [])

    def test_regions_out_of_the_image_are_refused(self):
        data = bytearray(disc(self.root / 'a.iso', key=KEY)); struct.pack_into('>I', data, 16, 5000)
        with self.assertRaisesRegex(ValueError, 'regiões'):
            game_files.decrypt_image(self.file('b.iso', bytes(data)), KEY, self.root / 'out.iso')
        self.assertEqual(list(self.root.glob('out*')), [])

    def test_plain_image_is_used_directly(self):
        disc(self.root / 'plain.iso')
        self.assertEqual(self.backend.readable_image(self.root / 'plain.iso'), self.root / 'plain.iso')

    def test_unused_copies_are_listed_for_cleaning_and_the_one_in_use_is_not(self):
        from storage import free_space
        used, old = self.home / 'iso-descriptografada/used.iso', self.home / 'iso-descriptografada/old.iso'
        for path in (used, old): path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'x' * 10)
        (self.home / 'build-atual.json').write_text(json.dumps({'iso_path': str(used), 'game_root': 'meta'}))
        freed, _, failures = free_space(self.home)
        self.assertEqual((freed, failures, used.exists(), old.exists()), (10, [], True, False))


class PlanTests(Temporary):
    def reasons(self, plan): return {path.name: reason for path, reason in plan.problems}

    def test_everything_at_once(self):
        disc(self.root / 'd2.iso', key=KEY)
        files = [self.file('dlc.pkg', package()), self.root / 'd2.iso', self.file('disc.dkey', KEY.hex().encode()),
                 self.file('notes.txt', b'hello'), self.file('EBOOT.BIN', b'SCE\0' + bytes(100))]
        plan = game_files.make_plan(files)
        self.assertEqual((plan.game.kind, plan.edition, plan.key), ('iso', 'us140', KEY))
        self.assertEqual([source.path.name for source in plan.dlc], ['dlc.pkg'])
        self.assertEqual(plan.missing_updates, ['01.40'])
        self.assertEqual(set(self.reasons(plan)), {'notes.txt', 'EBOOT.BIN'})

    def test_encrypted_image_without_its_key_is_refused(self):
        disc(self.root / 'd2.iso', key=KEY)
        plan = game_files.make_plan([self.root / 'd2.iso'])
        self.assertIsNone(plan.game); self.assertIn('.dkey', self.reasons(plan)['d2.iso'])
        plan = game_files.make_plan([self.root / 'd2.iso', self.file('x.dkey', bytes(16).hex().encode())])
        self.assertIsNone(plan.game); self.assertIn('não abre', self.reasons(plan)['d2.iso'])

    def test_european_game_takes_the_executable_and_refuses_us_packages(self):
        disc(self.root / 'eu.iso', 'BLES01939')
        plan = game_files.make_plan([self.root / 'eu.iso', self.file('EBOOT.elf', b'\x7fELF' + bytes(60)), self.file('dlc.pkg', package())])
        self.assertEqual((plan.edition, plan.eboot.name, plan.missing_updates), ('eu100', 'EBOOT.elf', []))
        self.assertIn('outra região', self.reasons(plan)['dlc.pkg'])

    def test_unsupported_and_japanese_images(self):
        disc(self.root / 'other.iso', 'BLUS00000'); disc(self.root / 'jp.iso', 'BLJS10206')
        for name in ('other.iso', 'jp.iso'):
            plan = game_files.make_plan([self.root / name])
            self.assertIsNone(plan.game); self.assertIn(name, self.reasons(plan))

    def test_picking_the_executable_of_the_extracted_game_picks_the_game(self):
        game_fixture(self.root / 'game')
        (self.root / 'game/PS3_GAME/PARAM.SFO').write_bytes(b'\0PSF BLJS10206')
        (self.root / 'game/PS3_GAME/USRDIR/EBOOT.BIN').write_bytes(b'SCE\0' + bytes(50))
        plan = game_files.make_plan([self.root / 'game/PS3_GAME/USRDIR/EBOOT.BIN'])
        self.assertEqual((plan.game.kind, plan.game.path, plan.edition), ('folder', self.root / 'game', 'jp130'))
        self.assertEqual(plan.missing_updates, ['01.10', '01.20', '01.30'])


class DigitalGameTests(Temporary):
    def test_full_game_is_laid_out_like_the_disc_and_reused(self):
        source = self.file('game.pkg', game_package())
        plan = game_files.make_plan([source])
        self.assertEqual((plan.game.kind, plan.edition), ('game_pkg', 'us140'))
        folder = pkg.extract_game(source, self.root / 'out')
        self.assertEqual(launcher.game_root(folder), folder)
        self.assertEqual((folder / 'PS3_GAME/USRDIR/Data/START.dat').read_bytes(), b'game data')
        self.assertEqual(pkg.extract_game(source, self.root / 'out'), folder)
        self.assertEqual(len(list((self.root / 'out').iterdir())), 1)
        with self.assertRaisesRegex(ValueError, 'jogo completo'): pkg.install(source, self.root / 'hdd0')

    def test_licensed_data_is_refused(self):
        plan = game_files.make_plan([self.file('game.pkg', game_package(b'NPD\0' + bytes(40)))])
        self.assertIsNone(plan.game); self.assertIn('licença', plan.problems[0][1])

    def test_dlc_is_not_a_game(self):
        with self.assertRaises(ValueError): pkg.extract_game(self.file('dlc.pkg', package()), self.root / 'out')

    def test_backend_extracts_through_the_tool(self):
        source = self.file('game.pkg', game_package())
        with patch.object(self.backend, 'tool', side_effect=lambda name: ROOT / 'tools' / name):
            folder = self.backend.extract_game_package(source)
        self.assertEqual(launcher.game_root(folder), folder)
        self.assertEqual(list(self.home.glob('jogo-pkg-*')), [])


class UpdateTests(Temporary):
    def server(self, body, title='BLUS31313', version='01.40', sha1=None, host='b0.ww.np.dl.playstation.net'):
        index = ('<titlepatch titleid="{0}"><tag><package version="{1}" size="{2}" sha1sum="{3}" url="http://{4}/x.pkg"/></tag></titlepatch>'
                 .format(title, version, len(body), sha1 or hashlib.sha1(body[:-32]).hexdigest(), host)).encode()
        self.opened = []
        def opener(url):
            self.opened.append(url)
            return io.BytesIO(index if url.endswith('-ver.xml') else body)
        return opener

    def fetch(self, opener): return game_files.download_updates('us140', ['01.40'], self.root / 'downloads', self.messages.append, opener)

    def test_download_is_checked_and_reused(self):
        body = bytes(range(256)) * 40
        paths = self.fetch(self.server(body))
        self.assertEqual(paths[0].read_bytes(), body)
        self.assertIn('Baixando a atualização 01.40 da Sony: 100%', self.messages)
        self.fetch(self.server(body)); self.assertEqual(len(self.opened), 1)

    def test_bad_answers_leave_nothing_behind(self):
        body = bytes(1000)
        for case in (dict(sha1='0' * 40), dict(title='BLES01939'), dict(version='01.10'), dict(host='example.com')):
            with self.subTest(case), self.assertRaises(ValueError): self.fetch(self.server(body, **case))
            self.assertEqual(list((self.root / 'downloads').iterdir()), [])

    def test_offline_message(self):
        def opener(url): raise urllib.error.URLError('offline')
        with self.assertRaisesRegex(RuntimeError, 'Não consegui baixar'): self.fetch(opener)

    def test_update_list_is_verified_with_sonys_own_certificate(self):
        import ssl
        for host, own in ((game_files.UPDATE_HOST, True), ('b0.ww.np.dl.playstation.net', False)):
            with patch('urllib.request.urlopen') as opened:
                game_files._open('https://' + host + '/a')
            context = opened.call_args.kwargs['context']
            self.assertEqual(context is not None, own, host)
            if own:
                self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
                self.assertEqual([dict(part[0] for part in item['subject'])['commonName'] for item in context.get_ca_certs()], ['SCEI DNAS Root 05'])

    def test_the_real_list_is_understood(self):
        """Sony's answer for BLJS10206, shortened to the parts that are read."""
        index = ("<?xml version='1.0' encoding='UTF-8'?>\n<titlepatch status=\"alive\" titleid=\"BLJS10206\"><tag name=\"BLJS10206_T13\" popup=\"true\">" +
                 ''.join('<package version="%s" size="%d" sha1sum="%s" url="http://b0.ww.np.dl.playstation.net/tppkg/%s.pkg" ps3_system_ver="04.3000"/>' % (v, s, h, v)
                         for v, s, h in (('01.10', 98464192, '49a5317d91ad29b4c1361a7f75e6d07e7eb6a630'), ('01.20', 102228416, 'ab4495f65cba73705e2dff776ce4bacb3cc63a39'),
                                         ('01.30', 190716688, '774e8eaea5a11494a72c63634f5a4f9ee93bebb7'))) + '</tag></titlepatch>')
        self.assertEqual({version: size for version, (_, size, _) in game_files.parse_update_index(index.encode(), 'BLJS10206').items()},
                         {'01.10': 98464192, '01.20': 102228416, '01.30': 190716688})


class InstallPlanTests(Temporary):
    def test_us_plan_downloads_the_update_and_prepares_the_image(self):
        disc(self.root / 'd2.iso', key=KEY)
        plan = game_files.make_plan([self.root / 'd2.iso', self.file('k.dkey', KEY.hex().encode()), self.file('dlc.pkg', package())])
        update = self.root / 'update.pkg'
        with patch.object(self.backend, 'download_updates', return_value=[update]) as download, \
             patch.object(self.backend, 'prepare') as prepare:
            self.assertTrue(self.backend.install_plan(plan, download=True))
        download.assert_called_once_with('us140', ['01.40'])
        (folder, packages), extra = prepare.call_args
        self.assertEqual((folder, packages), (None, [update, self.root / 'dlc.pkg']))
        self.assertEqual(extra['iso_path'].parent, self.home / 'iso-descriptografada')

    def test_packages_alone_go_to_the_game_already_prepared(self):
        plan = game_files.make_plan([self.file('dlc.pkg', package())])
        with self.assertRaisesRegex(RuntimeError, 'primeira vez'): self.backend.install_plan(plan)
        with patch.object(self.backend, 'saved_build', return_value={'hdd0_root': str(self.root / 'hdd0')}), \
             patch.object(self.backend, 'tool', side_effect=lambda name: ROOT / 'tools' / name):
            self.assertFalse(self.backend.install_plan(plan))
        self.assertTrue((self.root / 'hdd0/game/NPUB31321/USRDIR/Data/flag/flag00000001.edat').is_file())

    def test_european_executable_from_the_players_own_copy(self):
        elf = b'\x7fELF european'
        disc(self.root / 'eu.iso', 'BLES01939')   # encrypted executable inside a readable image
        def decrypt(args, **options): Path(args[-1]).with_suffix('.elf').write_bytes(elf)
        with patch.object(launcher, 'EU_ELF_SHA', hashlib.sha256(elf).hexdigest()), \
             patch.object(self.backend, 'helper', return_value=self.root / 'rpcs3/rpcs3.exe') as helper:
            with patch.object(self.backend, 'run', side_effect=decrypt):
                self.assertEqual(self.backend.european_executable(self.root / 'eu.iso').read_bytes(), elf)
            helper.assert_called_once_with(decrypt_only=True)
            chosen = self.file('mine/EBOOT.elf', elf)
            self.assertEqual(self.backend.european_executable(self.root / 'eu.iso', chosen), chosen)
            with patch.object(self.backend, 'run'), self.assertRaisesRegex(ValueError, 'BLES01939'):   # nothing came out
                self.backend.european_executable(self.root / 'eu.iso')


if __name__ == '__main__':
    unittest.main()
