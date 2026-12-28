#!/usr/bin/env python3
"""Reuse the on-device compiler of the published APK (android/release-apk.json) to assemble the next one.

The APK carries Python, Clang and LLD for Android plus the SDK and NDK headers (assets/ferramentas.zip). They do not
change between app versions, so they come from the APK already published, checked by hash, and only this project's own
scripts inside the zip are refreshed. With this and build_android_core.py --runtime-so, CI makes the full APK.

The files compiled into the player's game program (GAME_SOURCES) must match the published ones: then the program already
built on the device stays valid (assets/jogo.txt) and nobody has to build again. A difference has to be declared in
android/release-apk.json: "kept_game_sources" keeps the published file. Anything else stops the build."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_android_kit import HOOK_SOURCES as GAME_SOURCES

REPO = 'LUUKASR1/disgaea-d2-recomp-windows'
SCRIPTS = {'montar.py': 'android/aparelho/montar.py', 'tools/import_owned_pkg.py': 'tools/import_owned_pkg.py',
           'tools/prepare_owned_self.py': 'tools/prepare_owned_self.py'}
BINARIES = ('libd2python.so', 'libd2clang.so', 'libd2lld.so')


def text(data):
    return data.replace(b'\r\n', b'\n')


def refresh(old, base, kept=()):
    """New ferramentas.zip from the bytes of the published one; returns (zip bytes, key)."""
    source = zipfile.ZipFile(io.BytesIO(old))
    names = set(source.namelist())
    changed = [n for n in GAME_SOURCES if n not in names or text(source.read(n)) != text((base / n).read_bytes())]
    undeclared = [n for n in changed if n not in kept]
    if undeclared:
        raise SystemExit('Changed game-side sources: ' + ', '.join(undeclared) + '. Players would need to build the game '
                         'again: build the kit with tools/build_android_kit.py, or declare them in kept_game_sources.')
    out, digest = io.BytesIO(), hashlib.sha256()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as target:
        for item in source.infolist():
            data = source.read(item)
            if item.filename in SCRIPTS: data = text((base / SCRIPTS[item.filename]).read_bytes())
            info = zipfile.ZipInfo(item.filename)
            info.external_attr = item.external_attr
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, data, compresslevel=6)
            digest.update(item.filename.encode()); digest.update(data)
    missing = set(SCRIPTS) - names
    if missing: raise SystemExit('Missing in the published toolkit: ' + ', '.join(sorted(missing)))
    return out.getvalue(), digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apk', type=Path, help='the published APK, when already downloaded')
    parser.add_argument('--out', type=Path, default=ROOT / 'android/app/src/main')
    args = parser.parse_args()
    pin = json.loads((ROOT / 'android/release-apk.json').read_text(encoding='utf-8'))
    base = pin.get('toolkit', pin)
    if args.apk: apk = args.apk.read_bytes()
    else:
        url = f"https://github.com/{REPO}/releases/download/{base['from_release']}/{base['asset']}"
        with urllib.request.urlopen(url, timeout=300) as response: apk = response.read()
    if hashlib.sha256(apk).hexdigest() != base['sha256']: raise SystemExit('The published APK does not match its hash.')
    published = zipfile.ZipFile(io.BytesIO(apk))
    libs, assets = args.out / 'jniLibs/arm64-v8a', args.out / 'assets'
    libs.mkdir(parents=True, exist_ok=True); assets.mkdir(parents=True, exist_ok=True)
    for name in BINARIES: (libs / name).write_bytes(published.read('lib/arm64-v8a/' + name))
    tools, key = refresh(published.read('assets/ferramentas.zip'), ROOT, base.get('kept_game_sources', ()))
    (assets / 'ferramentas.zip').write_bytes(tools)
    (assets / 'dados.txt').write_text(key + '\n', encoding='utf-8')
    keys = [published.read('assets/dados.txt').decode().strip()]
    if 'assets/jogo.txt' in published.namelist(): keys += published.read('assets/jogo.txt').decode().split()
    (assets / 'jogo.txt').write_text('\n'.join(dict.fromkeys(keys)) + '\n', encoding='utf-8')
    shutil.copyfile(ROOT / 'android/novidades.json', assets / 'novidades.json')
    print(f'Toolkit ready: {len(tools) / 1e6:.1f} MB, key {key}, game programs still valid: {", ".join(k[:12] for k in keys)}')


if __name__ == '__main__':
    main()
