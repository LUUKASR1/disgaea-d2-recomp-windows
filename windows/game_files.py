"""Recognize the player's own files by content (game, update, DLC, disc key, executable), for the quick install.

Accepted: PS3 disc images (decrypted, or encrypted together with the disc key dumped from the player's own disc),
PKG packages (US 1.40 and Japanese updates, NPUB31321 DLC, NPUB31321 digital game), the extracted game folder and
EBOOT.BIN / EBOOT.elf. No key, licence or game file is shipped, generated or looked up here. The only download is
the official game update, from Sony's own update server; the game and its DLC always come from the player.
"""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
import shutil
import ssl
import struct
import sys
import urllib.error
from urllib.parse import urlsplit
import urllib.request
import uuid
from xml.etree import ElementTree

SECTOR = 2048
SELF_MAGIC, ELF_MAGIC, PKG_MAGIC = b'SCE\0', b'\x7fELF', b'\x7fPKG'
EDITIONS = {'BLUS31313': 'us140', 'NPUB31321': 'us140', 'BLES01939': 'eu100', 'BLJS10206': 'jp130'}
UPDATES = {'us140': ('BLUS31313', ('01.40',)), 'jp130': ('BLJS10206', ('01.10', '01.20', '01.30'))}
KEY_SUFFIXES = ('.dkey', '.key')
UPDATE_HOST = 'a0.ww.np.dl.playstation.net'
UPDATE_LIMIT = 2 * 1024 ** 3


@dataclass
class Source:
    """One recognized file or folder. kind: iso, folder, game_pkg, update, dlc, key or eboot."""
    kind: str
    path: Path
    edition: str = None
    version: str = None
    encrypted: bool = False


@dataclass
class Plan:
    game: Source = None
    key: bytes = None
    eboot: Path = None
    updates: list = field(default_factory=list)
    dlc: list = field(default_factory=list)
    problems: list = field(default_factory=list)   # [(path, reason)]

    @property
    def edition(self):
        found = self.game.edition if self.game else None
        return found or next((source.edition for source in self.updates + self.dlc), None)

    @property
    def missing_updates(self):
        """Versions of the official update this edition still needs and that were not picked."""
        wanted = UPDATES.get(self.edition, (None, ()))[1]
        return [version for version in wanted if version not in {source.version for source in self.updates}]


# ---- folders ----------------------------------------------------------------------------------------------------

def _is_game(root):
    return (root / 'PS3_GAME/USRDIR/EBOOT.BIN').is_file()


def locate_game(path):
    """The folder that holds PS3_GAME, from any folder a player may pick: that one, PS3_GAME, USRDIR, or a folder
    with a single game inside. None when there is no game there."""
    path = Path(path).resolve()
    candidates = [path]
    if path.name.upper() == 'PS3_GAME':
        candidates.append(path.parent)
    elif path.name.upper() == 'USRDIR':
        candidates.append(path.parent.parent)
    for candidate in candidates:
        if _is_game(candidate):
            return candidate
    try:
        inside = [child for child in path.iterdir() if child.is_dir() and _is_game(child)]
    except OSError:
        return None
    return inside[0] if len(inside) == 1 else None


def images_in(path):
    """Names of the .iso files directly inside a folder."""
    try:
        return sorted(child.name for child in Path(path).iterdir() if child.suffix.lower() == '.iso' and child.is_file())
    except OSError:
        return []


# ---- disc images ------------------------------------------------------------------------------------------------

def _iso_entry(stream, *names):
    """(first sector, size) of a file in the ISO 9660 tree, or None."""
    from companion import _iso_find
    stream.seek(16 * SECTOR)
    volume = stream.read(SECTOR)
    if len(volume) != SECTOR or volume[:6] != b'\x01CD001':
        return None
    entry = (struct.unpack_from('<I', volume, 158)[0], struct.unpack_from('<I', volume, 166)[0])
    for position, name in enumerate(names):
        entry = _iso_find(stream, entry, name, position < len(names) - 1)
        if entry is None:
            return None
    return entry


def encrypted_regions(stream, sectors):
    """Sector ranges [(first, end)) a PS3 disc keeps encrypted, from the table in its first sector: the table lists
    the plain regions, and everything between two of them is encrypted."""
    stream.seek(0)
    head = stream.read(SECTOR)
    count = struct.unpack_from('>I', head)[0] if len(head) == SECTOR else 0
    if not 1 < count <= 32:
        return []
    plain = [struct.unpack_from('>II', head, 8 + 8 * index) for index in range(count)]
    regions = []
    for (_, last), (following, _) in zip(plain, plain[1:]):
        if not last < following <= sectors:
            return []
        if last + 1 < following:
            regions.append((last + 1, following))
    return regions


def _decrypt_sectors(data, first, key):
    """AES-128-CBC with a fresh IV (the sector number) in every sector, done in one ECB pass per block."""
    from Crypto.Cipher import AES
    from Crypto.Util.strxor import strxor
    chain = bytearray(bytes(16) + data[:-16])
    for index in range(len(data) // SECTOR):
        chain[index * SECTOR:index * SECTOR + 16] = (first + index).to_bytes(16, 'big')
    return strxor(AES.new(key, AES.MODE_ECB).decrypt(data), bytes(chain))


def image_is_encrypted(path, key=None):
    """Whether the game's executable is still encrypted in the image; with a key, whether it still is after using it."""
    with open(path, 'rb') as stream:
        entry = _iso_entry(stream, 'PS3_GAME', 'USRDIR', 'EBOOT.BIN')
        if entry is None:
            # Encrypted folders look like noise: only call it encrypted when the disc table says part of it is.
            stream.seek(0, 2)
            return bool(encrypted_regions(stream, stream.tell() // SECTOR)) and _iso_entry(stream, 'PS3_GAME') is not None
        stream.seek(entry[0] * SECTOR)
        data = stream.read(SECTOR)
    if key and len(data) == SECTOR:
        data = _decrypt_sectors(data, entry[0], key)
    return data[:4] not in (SELF_MAGIC, ELF_MAGIC)


def image_edition(path, key=None):
    """The edition in the image's PARAM.SFO, which some discs keep inside an encrypted region."""
    with open(path, 'rb') as stream:
        entry = _iso_entry(stream, 'PS3_GAME', 'PARAM.SFO')
        if entry is None or not 0 < entry[1] <= 65536:
            return None
        stream.seek(entry[0] * SECTOR)
        data = stream.read((entry[1] + SECTOR - 1) // SECTOR * SECTOR)
    if key and data[:4] != b'\0PSF' and len(data) % SECTOR == 0:
        data = _decrypt_sectors(data, entry[0], key)
    return next((edition for title, edition in EDITIONS.items() if title.encode() in data), None)


def read_disc_key(path):
    """The 16-byte disc key of a .dkey (32 hexadecimal digits) or .key (16 bytes) file, or None."""
    try:
        if Path(path).stat().st_size > 256:
            return None
        data = Path(path).read_bytes()
    except OSError:
        return None
    if len(data) == 16:
        return data
    text = data.decode('ascii', 'ignore').strip()
    return bytes.fromhex(text) if re.fullmatch(r'[0-9A-Fa-f]{32}', text) else None


def disc_key_beside(image):
    """The key file with the same name as the image, in the same folder."""
    image = Path(image)
    for suffix in KEY_SUFFIXES:
        for candidate in (image.with_suffix(suffix), image.with_name(image.name + suffix)):
            key = read_disc_key(candidate) if candidate.is_file() else None
            if key:
                return key
    return None


def decrypt_image(source, key, target, progress=lambda done: None):
    """Write a decrypted copy of an encrypted image. The original is only read; target appears only when complete.
    progress receives the bytes done, once for each percent."""
    source, target = Path(source), Path(target)
    if image_is_encrypted(source, key):
        raise ValueError('A chave não abre esta ISO. Use a chave (.dkey) feita do mesmo disco.')
    total = source.stat().st_size
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < total + 512 * 1024 ** 2:
        raise ValueError('Falta espaço no disco para descriptografar a ISO. Libere pelo menos {size} GB.'.format(
            size=total // 1024 ** 3 + 1))
    pending = target.with_name(target.name + '.' + uuid.uuid4().hex + '.pending')
    try:
        with source.open('rb') as stream, pending.open('xb') as output:
            sectors = total // SECTOR
            regions = encrypted_regions(stream, sectors)
            if not regions:
                raise ValueError('A tabela de regiões do disco não foi encontrada nesta ISO.')
            edges = [(0, regions[0][0], False)]
            for index, (first, end) in enumerate(regions):
                following = regions[index + 1][0] if index + 1 < len(regions) else sectors
                edges += [(first, end, True), (end, following, False)]
            shown = -1
            for first, end, locked in edges:
                stream.seek(first * SECTOR)
                while first < end:
                    count = min(512, end - first)
                    data = stream.read(count * SECTOR)
                    if len(data) != count * SECTOR:
                        raise ValueError('ISO incompleta.')
                    output.write(_decrypt_sectors(data, first, key) if locked else data)
                    first += count
                    percent = first * 100 // sectors
                    if percent != shown:
                        shown = percent
                        progress(first * SECTOR)
            output.write(stream.read())   # a tail smaller than one sector, if the image has it
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    return target


def extract_executable(game, target):
    """Copy PS3_GAME/USRDIR/EBOOT.BIN out of an image or a game folder."""
    game, target = Path(game), Path(target)
    if game.is_dir():
        data = (game / 'PS3_GAME/USRDIR/EBOOT.BIN').read_bytes()
    else:
        with game.open('rb') as stream:
            entry = _iso_entry(stream, 'PS3_GAME', 'USRDIR', 'EBOOT.BIN')
            if entry is None or not 0 < entry[1] <= 64 * 1024 ** 2:
                raise ValueError('EBOOT.BIN não encontrado nesta ISO.')
            stream.seek(entry[0] * SECTOR)
            data = stream.read(entry[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


# ---- recognition ------------------------------------------------------------------------------------------------

def _package_module():
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    for folder in (root / 'payload/tools', root / 'tools'):
        if (folder / 'import_owned_pkg.py').is_file():
            if str(folder) not in sys.path:
                sys.path.append(str(folder))
            break
    import import_owned_pkg
    return import_owned_pkg


def _folder_edition(root):
    try:
        data = (root / 'PS3_GAME/PARAM.SFO').read_bytes()
    except OSError:
        return None
    return next((edition for title, edition in EDITIONS.items() if title.encode() in data), None)


def _identify_folder(path):
    root = locate_game(path)
    if root:
        edition = _folder_edition(root)
        if edition is None:
            raise ValueError('Esta pasta não é de uma versão suportada de Disgaea D2.')
        return Source('folder', root, edition)
    images = images_in(path)
    if images:
        raise ValueError('Esta pasta tem uma ISO ({name}), não o jogo extraído. Escolha o arquivo .iso.'.format(name=images[0]))
    raise ValueError('Não encontrei PS3_GAME/USRDIR/EBOOT.BIN nesta pasta.')


def identify(path):
    """What a chosen file or folder is, from its content. ValueError explains why it cannot be used."""
    path = Path(path).resolve()
    if path.is_dir():
        return _identify_folder(path)
    if not path.is_file():
        raise ValueError('Arquivo não encontrado.')
    with path.open('rb') as stream:
        head = stream.read(4)
        stream.seek(16 * SECTOR)
        volume = stream.read(6)
    if head == PKG_MAGIC:
        try:
            package = _package_module().Package(path)
        except ValueError as error:
            raise ValueError('Este PKG não pode ser usado: {error}'.format(error=error)) from error
        try:
            return Source('game_pkg' if package.kind == 'game' else package.kind, path, EDITIONS[package.title], package.app_ver)
        finally:
            package.close()
    if volume[1:6] == b'CD001':
        return Source('iso', path, image_edition(path), encrypted=image_is_encrypted(path))
    if head in (SELF_MAGIC, ELF_MAGIC):
        if path.name.upper() == 'EBOOT.BIN':
            root = locate_game(path.parent)
            if root and root == path.parent.parent.parent:
                return _identify_folder(root)   # the player picked the executable inside the extracted game
        return Source('eboot', path, encrypted=head == SELF_MAGIC)
    if path.suffix.lower() in KEY_SUFFIXES and read_disc_key(path):
        return Source('key', path)
    if path.suffix.lower() in ('.zip', '.7z', '.rar'):
        raise ValueError('Extraia primeiro e escolha os arquivos de dentro.')
    raise ValueError('Arquivo não reconhecido ou danificado.')


def make_plan(paths):
    """Sort the chosen files into one installation. Files that cannot be used are listed in problems, never ignored."""
    plan, keys, executables, packages = Plan(), [], [], []
    for path in dict.fromkeys(Path(p).resolve() for p in paths):
        try:
            source = identify(path)
        except (OSError, ValueError, struct.error) as error:
            plan.problems.append((path, str(error)))
            continue
        if source.kind in ('iso', 'folder', 'game_pkg'):
            if plan.game and plan.game.path != source.path:
                plan.problems.append((path, 'Já há outro jogo na lista; escolha só um.'))
            else:
                plan.game = source
        elif source.kind == 'key':
            keys.append(source)
        elif source.kind == 'eboot':
            executables.append(source)
        else:
            packages.append(source)
    game = plan.game
    if game and game.kind == 'iso' and game.encrypted:
        candidates = [read_disc_key(source.path) for source in keys] + [disc_key_beside(game.path)]
        plan.key = next((key for key in candidates if key and not image_is_encrypted(game.path, key)), None)
        if plan.key is None:
            plan.problems.append((game.path, 'ISO criptografada: escolha junto a chave do seu disco (.dkey).' if not any(candidates)
                                  else 'A chave não abre esta ISO. Use a chave (.dkey) feita do mesmo disco.'))
            plan.game = None
        else:
            game.edition = game.edition or image_edition(game.path, plan.key)
    if plan.game and game.kind == 'iso' and not game.edition:
        plan.problems.append((game.path, 'Esta ISO não é de uma versão suportada de Disgaea D2.'))
        plan.game = None
    if plan.game and game.kind == 'iso' and game.edition == 'jp130':
        plan.problems.append((game.path, 'A versão japonesa precisa da pasta extraída do jogo, não da ISO.'))
        plan.game = None
    for source in packages:
        if game and game.edition and source.edition != game.edition:
            plan.problems.append((source.path, 'Este pacote é de outra região do jogo.'))
        elif source.kind == 'update' and any(source.version == other.version and source.edition == other.edition for other in plan.updates):
            plan.problems.append((source.path, 'Já há outra atualização igual na lista.'))
        else:
            (plan.updates if source.kind == 'update' else plan.dlc).append(source)
    for source in executables:
        if plan.edition == 'eu100' and plan.eboot is None:
            plan.eboot = source.path
        else:   # the US and Japanese executables come inside the update package, with the data they need
            plan.problems.append((source.path, 'Este executável não é necessário: a atualização em PKG já traz o certo.'
                                  if plan.edition in ('us140', 'jp130') else 'Escolha junto a ISO ou a pasta do jogo.'))
    return plan


# ---- official update --------------------------------------------------------------------------------------------

# "SCEI DNAS Root 05", the authority that signs Sony's update list. It is not in any PC's store, so it is pinned here
# (SHA-256 51D5A7833F67F1D1C6212F75997E4B83DADA0F7910BA4B5A3FA4E9B7B9BC827C, valid until 2037).
SONY_ROOT = """-----BEGIN CERTIFICATE-----
MIID0jCCArqgAwIBAgIBADANBgkqhkiG9w0BAQUFADBUMQswCQYDVQQGEwJKUDEp
MCcGA1UEChMgU29ueSBDb21wdXRlciBFbnRlcnRhaW5tZW50IEluYy4xGjAYBgNV
BAMTEVNDRUkgRE5BUyBSb290IDA1MB4XDTA0MDcxMjA5MDExOVoXDTM3MTIwNjA5
MDExOVowVDELMAkGA1UEBhMCSlAxKTAnBgNVBAoTIFNvbnkgQ29tcHV0ZXIgRW50
ZXJ0YWlubWVudCBJbmMuMRowGAYDVQQDExFTQ0VJIEROQVMgUm9vdCAwNTCCASIw
DQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBANmPeza8PwCqlI7esOGIkoSESnIN
g72ZD3Ut63jy7SdothPIvGBqVZWYkIpqJYJd1I4Nh//IpXQCQL0PnJLrh9BBeowq
Muf5NNq3Us80Ihiu9CvNEAEO18g3OFV1TYdSwQ5zUsk33OUeI7h4aBPDVcZXYeHt
dbPLqe4K8igian5prrAD5S6h28t8aAm+qMWRo+bW25B/841XwDGBP7/IxZv8Yoio
rCo80CVYe6lGoU08eeqQiaHI5zAF281DWZSoVfLjJUEWmEnxqr8aOhszRGePi+Ei
7UQjHDuZX9rLhDI1zAND+BA259tn/iwOqVXe20OccJllHJcG4Ecmd98f5qMCAwEA
AaOBrjCBqzAdBgNVHQ4EFgQUxlahM1tPzoN3YgVEhm0gV7Wv2twwfAYDVR0jBHUw
c4AUxlahM1tPzoN3YgVEhm0gV7Wv2tyhWKRWMFQxCzAJBgNVBAYTAkpQMSkwJwYD
VQQKEyBTb255IENvbXB1dGVyIEVudGVydGFpbm1lbnQgSW5jLjEaMBgGA1UEAxMR
U0NFSSBETkFTIFJvb3QgMDWCAQAwDAYDVR0TBAUwAwEB/zANBgkqhkiG9w0BAQUF
AAOCAQEACZPihjwXA27wJ03tEKcHAeFLi8aBw2ysH4GwuH1dWb3UpuznWOB0iQT1
wQocnEFYCJx5XFEnj4aLWpSHLEq/sSO+my+aPoTEsy20ajF+YLYZm0bZxH50CJYh
rkET4C2aC0XvhGp9k1JQ1o0W6+cFT5LTlXapsq8Btt31t+XDPX7RqGV4WGekt3hM
T7xRc7JWXdAQijIrbYi8mtbM07KEGnPU6IT8C47+0mSurpwLOoWL1tPgo6ePpLNi
c4quUMgh9RXVjeTyXOMmyYdeUm2gt7qErvQONli+6Epmhm0A2khpIMHSpQjTE8gV
rZp42a6+zg1iYy2vFBOmiQ17GRUl0A==
-----END CERTIFICATE-----
"""


def _sony_context():
    """Full verification (chain and host name) against Sony's authority alone. Its 2004 signatures use SHA-1, which
    current OpenSSL only accepts at security level 0."""
    context = ssl.create_default_context(cadata=SONY_ROOT)
    context.set_ciphers('DEFAULT:@SECLEVEL=0')
    context.verify_flags &= ~getattr(ssl, 'VERIFY_X509_STRICT', 0)
    return context


def _open(url, timeout=60):
    """Open an address of Sony's update servers. The list comes over a verified connection; the packages it names come
    over plain HTTP, as on the console, and have to match the SHA-1 in that list."""
    request = urllib.request.Request(url, headers={'User-Agent': 'DisgaeaD2Launcher'})
    context = _sony_context() if urlsplit(url).hostname == UPDATE_HOST else None
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def parse_update_index(data, title):
    """{version: (url, size, sha1)} from Sony's <titlepatch> list."""
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise ValueError('Resposta inesperada do servidor de atualizações da Sony.') from error
    if root.tag != 'titlepatch' or root.get('titleid') != title:
        raise ValueError('Resposta inesperada do servidor de atualizações da Sony.')
    found = {}
    for package in root.iter('package'):
        url, size, sha1 = package.get('url', ''), package.get('size', ''), package.get('sha1sum', '').lower()
        address = urlsplit(url)
        if (address.scheme in ('http', 'https') and (address.hostname or '').endswith('.playstation.net') and
                size.isdigit() and 0 < int(size) <= UPDATE_LIMIT and re.fullmatch(r'[0-9a-f]{40}', sha1)):
            found[package.get('version')] = (url, int(size), sha1)
    return found


def package_matches(path, size, sha1):
    """The announced SHA-1 covers the package without its last 32 bytes, which hold that same digest."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size != size:
        return False
    digest, left = hashlib.sha1(), size - 32
    with path.open('rb') as stream:
        while left > 0:
            data = stream.read(min(1 << 20, left))
            if not data:
                return False
            digest.update(data)
            left -= len(data)
        partial = digest.hexdigest()
        digest.update(stream.read())
    return sha1 in (partial, digest.hexdigest())


def download_updates(edition, versions, folder, notify=lambda text: None, opener=_open,
                     progress=lambda done, total, unit: None):
    """Download the official update packages of an edition from Sony. Returns their paths, in version order."""
    title = UPDATES[edition][0]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with opener('https://{host}/tpl/np/{title}/{title}-ver.xml'.format(host=UPDATE_HOST, title=title)) as response:
            index = parse_update_index(response.read(1 << 20), title)
        paths = []
        for version in versions:
            if version not in index:
                raise ValueError('A Sony não oferece mais a atualização {version}. Escolha o seu arquivo .pkg.'.format(version=version))
            url, size, sha1 = index[version]
            target = folder / (title + '-' + version + '.pkg')
            if not package_matches(target, size, sha1):
                pending = target.with_suffix('.part')
                notify('Baixando a atualização {version} da Sony.'.format(version=version))
                try:
                    with opener(url) as response, pending.open('wb') as output:
                        done, shown = 0, -1
                        while data := response.read(1 << 18):
                            done += len(data)
                            if done > size:
                                break
                            output.write(data)
                            if done * 100 // size != shown:
                                shown = done * 100 // size
                                progress(done, size, 'MB')
                    if not package_matches(pending, size, sha1):
                        raise ValueError('A atualização baixada não confere com a da Sony e foi apagada. Tente de novo.')
                    pending.replace(target)
                finally:
                    pending.unlink(missing_ok=True)
            paths.append(target)
        return paths
    except OSError as error:   # URLError, timeouts and resets are all OSError
        raise RuntimeError('Não consegui baixar a atualização da Sony. Confira a internet ou escolha o seu arquivo .pkg. ({error})'.format(
            error=error)) from error
