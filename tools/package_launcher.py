"""Build a Windows launcher without including game-derived files."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

onefile = '--onefile' in sys.argv
official = '--official' in sys.argv
test_channel = '--test-channel' in sys.argv
folder = '--folder' in sys.argv   # plain folder without PyInstaller (package_folder.py): every official package
if official and not folder:
    raise RuntimeError('Official releases require --folder.')
package_name = 'DisgaeaD2Launcher-HUD-Output-Preview' if onefile and not official else 'DisgaeaD2Launcher'
if test_channel:
    package_name = 'DisgaeaD2Launcher-Teste'

root = Path(__file__).resolve().parents[1]
staging = root / 'launcher-package'
if staging.exists():
    shutil.rmtree(staging)
payload = staging / 'payload'
payload.mkdir(parents=True)
# Explicit source-only allowlist, independent of untracked local game files.
for directory in ('tools', 'port', 'patches', 'windows'):
    files = subprocess.check_output(['git', '-C', str(root), 'ls-files', '--', directory], text=True).splitlines()
    for name in files:
        if name.endswith(('.elf', '.bin', '.exe', '.dat', '.pkg')):
            raise RuntimeError('Game/binary input cannot be packaged: ' + name)
        source = root / name
        destination = payload / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Read committed bytes, preserving patch hashes across Windows CRLF checkout.
        destination.write_bytes(subprocess.check_output(['git', '-C', str(root), 'show', 'HEAD:' + name]))
release = (root / 'VERSION').read_text(encoding='utf-8').strip()
release_numbers = tuple(int(part) for part in release.split('.'))
for name in ('LICENSE', 'NOTICE.md', 'THIRD_PARTY_NOTICES.md', 'VERSION'):
    if (root / name).is_file():
        shutil.copy2(root / name, payload / name)
# The launcher's "Novidades" page shows the notes of the version it was built as.
if (root / 'docs' / ('RELEASE-' + release + '.md')).is_file():
    shutil.copy2(root / 'docs' / ('RELEASE-' + release + '.md'), payload / 'NOVIDADES.md')
vendor = staging / 'vendor'
(vendor / 'bin').mkdir(parents=True)
if onefile or folder:
    (vendor / 'standalone.json').write_text(json.dumps({'version': 1}), encoding='utf-8')
    (vendor / 'graphics.json').write_text(json.dumps({'version': 1}), encoding='utf-8')
if test_channel:
    (vendor / 'test-channel.json').write_text(json.dumps({'version': 1}), encoding='utf-8')
if official:
    (vendor / 'official-release.json').write_text(json.dumps({'version': release, 'graphics_api': 'd3d12'}), encoding='utf-8')
for name in ('cmake', 'ninja'):
    tool = shutil.which(name)
    if not tool:
        raise RuntimeError('Missing packaging tool: ' + name)
    if name == 'cmake':
        import cmake
        shutil.copytree(Path(cmake.CMAKE_BIN_DIR).parent, vendor / 'cmake')
        # CMake locates its share data relative to its binary.
    else:
        import ninja
        shutil.copy2(Path(ninja.BIN_DIR) / 'ninja.exe', vendor / 'bin/ninja.exe')
def fetch(url):
    # The file servers answer 502/503 now and then: wait and ask again before giving up on the whole package.
    for wait in (5, 15, 30, 60, 120, None):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except OSError as error:   # HTTPError and URLError included
            if wait is None or 400 <= getattr(error, 'code', 500) < 500 and error.code != 429:
                raise
            print('Download failed (%s); trying again in %d s: %s' % (error, wait, url), flush=True)
            time.sleep(wait)


url = 'https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp'
data = fetch(url)
if hashlib.sha256(data).hexdigest() != '9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6':
    raise RuntimeError('nlohmann/json header checksum mismatch')
header = vendor / 'include/nlohmann/json.hpp'
header.parent.mkdir(parents=True)
header.write_bytes(data)
(vendor / 'JSON-LICENSE.MIT').write_bytes(fetch('https://raw.githubusercontent.com/nlohmann/json/v3.11.3/LICENSE.MIT'))
(vendor / 'json-sha256.txt').write_text(hashlib.sha256(data).hexdigest() + '\n')
if folder:
    sys.path.insert(0, str(root / 'tools'))
    from package_folder import build
    print('Launcher ready:', build(root, staging, payload, vendor, release, package_name), '. No game executable was packaged.')
    sys.exit(0)
# Windows version resource: an executable with no company/product/description metadata is one of the signals that make
# antivirus heuristics distrust a PyInstaller launcher.
version_file = staging / 'version-info.txt'
version_file.write_text('''VSVersionInfo(
  ffi=FixedFileInfo(filevers=%(numbers)s, prodvers=%(numbers)s, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Disgaea D2 PC Port (open source community project)'),
      StringStruct('FileDescription', 'Disgaea D2 PC Port launcher'),
      StringStruct('FileVersion', '%(release)s.0'),
      StringStruct('InternalName', 'DisgaeaD2Launcher'),
      StringStruct('LegalCopyright', 'Open source, see LICENSE. No game content is included.'),
      StringStruct('OriginalFilename', 'DisgaeaD2Launcher.exe'),
      StringStruct('ProductName', 'Disgaea D2 PC Port'),
      StringStruct('ProductVersion', '%(release)s')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
''' % dict(numbers=release_numbers + (0,), release=release), encoding='utf-8')
subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                '--onefile' if onefile else '--onedir', '--windowed', '--name', package_name,
                '--version-file', str(version_file),
                '--icon', str(root / 'windows/assets/launcher.ico'), '--collect-all', 'capstone',
                '--collect-all', 'construct', '--collect-all', 'Crypto', '--collect-all', 'tabulate',
                '--collect-all', 'tqdm', '--collect-all', 'py7zr', '--add-data', str(payload) + ';payload',
                '--add-data', str(root / 'windows') + ';windows', '--add-data', str(vendor) + ';vendor',
                str(root / 'windows/launcher.py')], cwd=root, check=True)
print('Launcher ready:', package_name, '. No game executable was packaged.')
