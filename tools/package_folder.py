"""Lay the launcher out as a plain folder: our small executable (windows/host), the official Python and the scripts.

Nothing is packed inside the executable. Antivirus engines distrust the PyInstaller one: alone, without the rest of the
package, it was flagged by 10 of 70 engines on VirusTotal, while the files around it got 0 or 1."""
import compileall
from importlib import metadata
import json
import os
from pathlib import Path
import py_compile
import re
import shutil
import subprocess
import sys
import sysconfig
import zipfile

FILE_DATE = 1577880000   # 2020-01-01 12:00 UTC
PACKAGES = ('capstone', 'pycryptodome', 'construct', 'tabulate', 'tqdm', 'py7zr')   # what the launcher and tools import
SKIP_STDLIB = {'site-packages', 'test', 'idlelib', 'ensurepip', 'turtledemo', 'lib2to3', '__pycache__', 'venv', 'pydoc_data'}
SKIP_DLLS = re.compile(r'(_test|_ctypes_test|xxlimited|sqlite3|_sqlite3|_msi|winsound|py\.ico|pyc\.ico|pyd\.ico|.*\.cat$|.*_d\.)', re.I)


def installed_packages(names):
    """The distributions and everything they need on this Windows, from the environment that ran the tests."""
    found, queue = {}, list(names)
    while queue:
        name = queue.pop()
        key = re.sub(r'[-_.]+', '-', name).lower()
        if key in found:
            continue
        found[key] = distribution = metadata.distribution(name)
        for line in distribution.requires or ():
            requirement, _, marker = line.partition(';')
            if marker and not _applies(marker):
                continue
            queue.append(re.match(r'[A-Za-z0-9._-]+', requirement.strip()).group())
    return found


def _applies(marker):
    from pip._vendor.packaging.markers import Marker
    return Marker(marker.strip()).evaluate({'extra': ''})


def visual_studio():
    """The environment of the newest Visual C++ (x64), whatever its version: CMake's own generators know only some."""
    vswhere = Path(os.environ['ProgramFiles(x86)']) / 'Microsoft Visual Studio/Installer/vswhere.exe'
    where = subprocess.check_output([str(vswhere), '-latest', '-products', '*', '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                                     '-property', 'installationPath'], text=True).strip()
    script = Path(where) / 'VC/Auxiliary/Build/vcvars64.bat'
    listing = subprocess.check_output('call "%s" >nul && set' % script, shell=True, text=True, errors='replace')
    values = dict(line.split('=', 1) for line in listing.splitlines() if '=' in line)
    values['PATH'] = values.pop('Path', values.get('PATH', ''))
    return values


def compile_tree(directory):
    # Unchecked: the sources beside them never change, and nothing is written in the folder while it is used.
    if not compileall.compile_dir(directory, quiet=1, legacy=False, force=True, stripdir=str(directory.parent),
                                  invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH):
        raise RuntimeError('Could not compile ' + str(directory))


def build(root, staging, payload, vendor, name):
    base = Path(sys.base_prefix)
    digits = '%d%d' % sys.version_info[:2]
    dll = 'python' + digits + '.dll'
    out = root / 'dist' / name
    if out.exists():
        shutil.rmtree(out)
    inside = out / '_internal'
    inside.mkdir(parents=True)

    # Python itself, untouched files of the python.org build. These DLLs sit next to the executable, which links to them.
    for file in (dll, 'python3.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'):
        shutil.copy2(base / file, out / file)
    shutil.copy2(base / 'LICENSE.txt', inside / 'PYTHON-LICENSE.txt')
    for file in (base / 'DLLs').iterdir():
        if file.is_file() and not SKIP_DLLS.match(file.name):
            shutil.copy2(file, inside / file.name)
    for part in ('tcl8.6', 'tk8.6', 'tcl8'):
        shutil.copytree(base / 'tcl' / part, inside / 'tcl' / part, ignore=shutil.ignore_patterns('demos', 'tzdata'))
    library = staging / 'stdlib'
    shutil.copytree(base / 'Lib', library, ignore=lambda folder, names: SKIP_STDLIB & set(names) if Path(folder) == base / 'Lib'
                    else {'__pycache__', 'test', 'tests'} & set(names))
    with zipfile.ZipFile(inside / ('python' + digits + '.zip'), 'w', zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(library.rglob('*')):
            relative = file.relative_to(library)
            if file.suffix == '.py':
                compiled = staging / 'one.pyc'
                py_compile.compile(str(file), str(compiled), dfile=relative.as_posix(), doraise=True,
                                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                archive.write(compiled, relative.with_suffix('.pyc').as_posix())
            elif file.is_file():
                archive.write(file, relative.as_posix())
    # Isolated: neither the registry nor another Python on the PC changes what the launcher imports.
    (out / ('python' + digits + '._pth')).write_text(
        ''.join('_internal\\%s\n' % part for part in ('python%s.zip' % digits, '.', 'windows', 'site-packages')), encoding='utf-8')

    packages = inside / 'site-packages'
    site = Path(sysconfig.get_path('purelib')).resolve()
    listed = {}
    for key, distribution in sorted(installed_packages(PACKAGES).items()):
        listed[distribution.metadata['Name']] = distribution.version
        for entry in distribution.files or ():
            source = Path(distribution.locate_file(entry)).resolve()
            if site not in source.parents or '__pycache__' in source.parts or source.suffix in ('.lib', '.a', '.h'):
                continue
            target = packages / source.relative_to(site)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    compile_tree(packages)

    # The launcher, from the committed files only; the payload is what the preparation copies and builds.
    shutil.copytree(payload, inside / 'payload')
    shutil.copytree(payload / 'windows', inside / 'windows')
    compile_tree(inside / 'windows')
    shutil.copytree(vendor, inside / 'vendor', ignore=shutil.ignore_patterns('cmake-gui.exe', '*.qch'))
    shutil.copy2(root / 'windows/host/start.py', inside / 'start.py')

    build_directory = staging / 'host'
    configure = ['cmake', '-S', str(root / 'windows/host'), '-B', str(build_directory), '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
                 '-DCMAKE_C_COMPILER=cl', '-DPYTHON_LIB=' + (base / 'libs' / ('python' + digits + '.lib')).as_posix(),
                 '-DICON=' + (root / 'windows/assets/launcher.ico').as_posix()]
    environment = visual_studio()
    for command in (configure, ['cmake', '--build', str(build_directory)]):
        subprocess.run([shutil.which(command[0], path=environment['PATH']), *command[1:]], env=environment, check=True)
    shutil.copy2(build_directory / 'DisgaeaD2Launcher.exe', out / (name + '.exe'))
    # One old date for every file. ZIP and Inno Setup store the build machine's clock without a time zone (UTC on GitHub), so
    # west of it the files came from the future for some hours, and Ninja configured the game again and again, for ever.
    for file in out.rglob('*'):
        if file.is_file():
            os.utime(file, (FILE_DATE, FILE_DATE))
    print('Bundled packages:', json.dumps(listed))
    print('Host executable:', os.path.getsize(out / (name + '.exe')), 'bytes')
    return out
