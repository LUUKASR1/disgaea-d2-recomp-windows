"""Private, pinned Windows tools. No system installation or global PATH edits."""
import json
import os
from pathlib import Path
import shutil
import uuid
import zipfile

TOOLCHAIN_ID = 'llvm-mingw-20260616-ucrt-ms-extensions-static-v1'
TOOLS = {
    'llvm': (
        'https://github.com/mstorsjo/llvm-mingw/releases/download/20260616/llvm-mingw-20260616-ucrt-x86_64.zip',
        'b9b68a4d276e16fa25802aaba458e4638f64b3884c290aaccdc2d87083b6ca35',
        'llvm-mingw-20260616-ucrt-x86_64',
        ('bin/x86_64-w64-mingw32-clang.exe', 'bin/x86_64-w64-mingw32-clang++.exe',
         'bin/x86_64-w64-mingw32-windres.exe', 'include/windows.h')),
    'git': (
        'https://github.com/git-for-windows/git/releases/download/v2.56.0.windows.2/MinGit-2.56.0.2-64-bit.zip',
        'da35e72aa21c005a5a0d298cfbae110bc1609a815730ea0dde84b01a1b3cd3be',
        '', ('cmd/git.exe', 'ucrt64/bin/git.exe')),
    'realesrgan': (   # only for the option "Texturas em HD"
        'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip',
        'abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d',
        '', ('realesrgan-ncnn-vulkan.exe', 'vcomp140.dll', 'models/realesr-animevideov3-x2.bin', 'models/realesr-animevideov3-x2.param')),
}


def long_path(path):
    """Extended-length form on Windows: the toolchain has entries deep enough to
    cross the 260-character limit under a long user or folder name."""
    path = os.path.abspath(path)
    if os.name != 'nt' or path.startswith('\\\\'):
        return Path(path)
    return Path('\\\\?\\' + path)


def extract_checked(archive, staging, progress=None):
    """Reject traversal, Windows path aliases and symlinks before extraction."""
    with zipfile.ZipFile(archive) as package:
        for entry in package.infolist():
            name = entry.filename.replace('\\', '/')
            parts = name.rstrip('/').split('/')
            if (name.startswith('/') or any(p in ('', '.', '..') or ':' in p or
                    p.endswith((' ', '.')) for p in parts) or
                    (entry.external_attr >> 16) & 0o170000 == 0o120000):
                raise RuntimeError('Caminho inseguro no pacote de ferramentas: ' + name)
        total, done, shown = sum(entry.file_size for entry in package.infolist()), 0, -1
        for entry in package.infolist():
            package.extract(entry, staging)
            done += entry.file_size
            if progress and total and done * 100 // total != shown:
                shown = done * 100 // total
                progress(done, total, 'MB')


def ensure_tool(home, name, download, notify, progress=None):
    url, sha, prefix, required = TOOLS[name]
    root = Path(home) / 'ferramentas-portateis'
    target = root / (name + '-' + sha[:12])
    receipt = target / 'download.json'
    try:
        valid = json.loads(receipt.read_text()) == {'sha256': sha}
    except (OSError, ValueError):
        valid = False
    if valid and all((target / p).is_file() and (target / p).stat().st_size for p in required):
        return target
    root.mkdir(parents=True, exist_ok=True)
    archive = root / (sha + '.zip')
    notify('Baixando ferramentas portáteis: ' + name + '. Somente na primeira preparação.')
    download(url, archive, sha)
    staging = long_path(root / ('x-' + uuid.uuid4().hex[:8]))
    staging.mkdir()
    try:
        notify('Extraindo ferramentas portáteis: ' + name + '.')
        extract_checked(archive, staging, progress)
        source = staging / prefix if prefix else staging
        missing = [p for p in required if not (source / p).is_file() or not (source / p).stat().st_size]
        if missing:
            raise RuntimeError('Pacote de ferramentas incompleto: ' + name + ': ' + ', '.join(missing))
        (source / 'download.json').write_text(json.dumps({'sha256': sha}))
        if target.exists():
            target.rename(root / ('anterior-' + uuid.uuid4().hex))
        source.rename(target)
        return target
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        archive.unlink(missing_ok=True)


def portable_environment(home, bundled, download, notify, progress=None):
    llvm = ensure_tool(home, 'llvm', download, notify, progress)
    git = ensure_tool(home, 'git', download, notify, progress)
    env = {k: v for k, v in os.environ.items() if k.upper() not in
           ('PATH', 'LIB', 'INCLUDE', 'LIBPATH', 'CC', 'CXX', 'RC', 'CFLAGS', 'CXXFLAGS', 'LDFLAGS')}
    paths = [llvm / 'bin', git / 'cmd', git / 'ucrt64/bin',
             Path(bundled) / 'vendor/bin', Path(bundled) / 'vendor/cmake/bin']
    env['PATH'] = os.pathsep.join(map(str, paths)) + os.pathsep + os.environ.get('PATH', os.environ.get('Path', ''))
    env['D2_TOOLCHAIN_ID'] = TOOLCHAIN_ID
    # CMakeRCCompiler.cmake does not normalize backslashes before quoting.
    env['D2_PORTABLE_COMPILER'] = (llvm / 'bin/x86_64-w64-mingw32-clang.exe').as_posix()
    env['D2_PORTABLE_CXX'] = (llvm / 'bin/x86_64-w64-mingw32-clang++.exe').as_posix()
    env['D2_PORTABLE_RC'] = (llvm / 'bin/x86_64-w64-mingw32-windres.exe').as_posix()
    for name in ('git', 'cmake', 'ninja'):
        if not shutil.which(name, path=env['PATH']):
            raise RuntimeError('Ferramenta portátil ausente: ' + name)
    return env
